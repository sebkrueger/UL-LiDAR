"""pytest for the application logic: filter, quantizer, states, calibration, attitude.

    python3 -m pytest tests           # from the firmware/ folder
"""

# ruff: noqa: I001  (host_stubs must be imported before the firmware modules)
import math
import os

import host_stubs  # noqa: F401

import calib
import config
import machine
import measure
import status
import tf02pro
from fake_bno085 import quat_from_euler
from measure import Attitude, Median, Quantizer
from sim_main import mul, rot_x, rot_y, sensor_euler


# --- median and quantizer ------------------------------------------------------------
def test_median_rejects_single_outlier():
    m = Median(5)
    for v in (100, 101, 99, 400, 100):
        m.add(v)
    assert m.value() == 100


def test_median_partial_fill():
    m = Median(5)
    m.add(10.0)
    m.add(20.0)
    assert m.value() == 15.0
    m.reset()
    assert m.value() is None


def test_quantizer_steps_and_hysteresis():
    q = Quantizer(5, 2)
    assert q.update(123.0) == 125
    # stays while the value is within +/- (2.5 + 2) cm of the shown step
    for v in (121.0, 122.6, 126.0, 129.4):
        assert q.update(v) == 125
    assert q.update(129.6) == 130          # 4.6 cm above 125 -> next step
    assert q.update(125.6) == 130          # inside the band of 130
    assert q.update(125.4) == 125


def test_quantizer_negative_is_zero():
    q = Quantizer(5, 2)
    assert q.update(-3.0) == 0


def test_quantizer_follows_descent_without_lag():
    q = Quantizer(5, 2)
    shown = [q.update(300 - i * 2.0) for i in range(100)]   # 2 cm per reading
    # never more than step/2 + hysteresis behind the true value
    for i, s in enumerate(shown):
        assert abs(s - (300 - i * 2.0)) <= 4.5


# --- states ---------------------------------------------------------------------------
class FakeLidar:
    def __init__(self, now):
        self.last_ms = now
        self.last_status = tf02pro.OK
        self.last_noecho_ms = None
        self.last_over_ms = None
        self.temp = 30.0

    def temp_c(self):
        return self.temp


def make_inputs(now):
    i = status.Inputs()
    i.calibrated = True
    i.imu_last_ms = now
    i.height = 120.0
    i.lidar_rate = 100.0
    return i


def test_state_priorities():
    now = 10_000
    lid = FakeLidar(now)
    inp = make_inputs(now)
    assert status.evaluate(now, lid, inp, config, False) == (status.VALUE, status.R_NONE)
    assert status.evaluate(now, lid, inp, config, True)[0] == status.IN_FLIGHT
    inp.height = None
    lid.last_status = tf02pro.NO_ECHO
    lid.last_noecho_ms = now
    assert status.evaluate(now, lid, inp, config, False) == (status.IN_FLIGHT, status.R_NO_ECHO)
    lid.last_status = tf02pro.OVEREXPOSED
    lid.last_over_ms = now
    assert status.evaluate(now, lid, inp, config, False) == (status.DISTURBED,
                                                             status.R_OVEREXPOSED)
    inp.calibrated = False
    assert status.evaluate(now, lid, inp, config, False)[0] == status.NO_CAL
    inp.imu_last_ms = now - 2000
    assert status.evaluate(now, lid, inp, config, False) == (status.FAULT, status.R_IMU)
    lid.last_ms = now - 2000
    assert status.evaluate(now, lid, inp, config, False) == (status.FAULT,
                                                             status.R_LIDAR_NODATA)
    inp.u_lidar = 11.0
    assert status.evaluate(now, lid, inp, config, False) == (status.FAULT,
                                                             status.R_OVERVOLTAGE)


def test_state_disturbed_conditions():
    now = 10_000
    lid = FakeLidar(now)
    inp = make_inputs(now)
    inp.lidar_rate = 30.0
    assert status.evaluate(now, lid, inp, config, False) == (status.DISTURBED, status.R_RATE)
    inp.lidar_rate = 100.0
    inp.tilt_deg = 35.0
    assert status.evaluate(now, lid, inp, config, False) == (status.DISTURBED, status.R_TILT)
    inp.tilt_deg = 0.0
    lid.temp = 70.0
    assert status.evaluate(now, lid, inp, config, False) == (status.DISTURBED, status.R_TEMP)


def test_status_hold_time():
    st = status.Status(config)
    t = 0
    st.update(t, status.VALUE, status.R_NONE)
    assert st.update(t + 10, status.DISTURBED, status.R_STALE)      # up: at once
    assert st.state == status.DISTURBED
    assert not st.update(t + 200, status.VALUE, status.R_NONE)      # down: wait
    assert st.state == status.DISTURBED
    assert st.update(t + 10 + config.BOX_HOLD_MS, status.VALUE, status.R_NONE)
    assert st.state == status.VALUE


def test_in_flight_hysteresis():
    st = status.Status(config)
    assert not st.update_in_flight(995.0)
    assert st.update_in_flight(1000.0)
    assert st.update_in_flight(992.0)
    assert not st.update_in_flight(989.0)
    assert not st.update_in_flight(None)


# --- calibration storage ----------------------------------------------------------------
def test_calibration_round_trip(tmp_path):
    path = str(tmp_path / "calib.json")
    cal = calib.CalData(42.314, [0.01, 0.999, -0.02], 3, "0.3.0")
    calib.save(path, cal)
    back = calib.load(path)
    assert back is not None
    assert abs(back.d0 - 42.31) < 1e-6
    assert back.n == 3
    calib.save(path, calib.CalData(50.0, [0, 1, 0], 4, "0.3.0"))       # replace
    assert calib.load(path).d0 == 50.0
    assert not os.path.exists(path + ".tmp")


def test_calibration_corrupt_file_is_ignored(tmp_path):
    path = str(tmp_path / "calib.json")
    calib.save(path, calib.CalData(42.0, [0, 1, 0], 1, "0.3.0"))
    text = open(path).read().replace("42.0", "43.0")
    open(path, "w").write(text)
    assert calib.load(path) is None
    open(path, "w").write("{broken")
    assert calib.load(path) is None
    assert calib.load(str(tmp_path / "missing.json")) is None


def acc_at_rest(up, d=42, vib_mg=0, n=300):
    a = measure.Accumulator()
    a.reset(0)
    for i in range(n):
        g = 1000 + (vib_mg if i % 2 else -vib_mg)
        a.imu(up, round(up[0] * g), round(up[1] * g), round(up[2] * g))
        a.lidar(tf02pro.OK, d + (i % 3) - 1)
    return a


def test_calibration_evaluate():
    up = (0.0, 1.0, 0.0)

    def ok(u):
        return Attitude(config).set_calibration(u)

    reason, d0, u = calib.evaluate(acc_at_rest(up), config, 3000, ok)
    assert reason == calib.OK and abs(d0 - 42) < 0.5
    assert calib.evaluate(acc_at_rest(up, vib_mg=100), config, 3000, ok)[0] == calib.FAIL_MOTION
    assert calib.evaluate(acc_at_rest(up, d=400), config, 3000, ok)[0] == calib.FAIL_RANGE
    assert calib.evaluate(acc_at_rest(up, n=100), config, 3000, ok)[0] == calib.FAIL_IMU
    # unit lying flat: the nose axis (sensor z) points up -> mounting unclear
    flat = (0.0, 0.0, 1.0)
    assert calib.evaluate(acc_at_rest(flat), config, 3000, ok)[0] == calib.FAIL_MOUNT


# --- attitude -----------------------------------------------------------------------------
def att_for(roll, pitch, mount_roll=0.0):
    w, x, y, z = quat_from_euler(*sensor_euler(roll, pitch, mount_roll))
    return (w, x, y, z)


def calibrated_attitude():
    a = Attitude(config)
    a.update(att_for(0, 0), None)
    assert a.set_calibration(a.up)
    return a


def test_attitude_level_after_calibration():
    a = calibrated_attitude()
    assert abs(a.pitch) < 0.01 and abs(a.roll) < 0.01
    assert abs(a.cos_tilt - 1) < 1e-9


def test_attitude_signs():
    a = calibrated_attitude()
    a.update(att_for(20, 0), None)
    assert abs(a.roll - 20) < 0.1 and abs(a.pitch) < 0.1          # right wing down
    assert abs(a.sin_droll - math.sin(math.radians(20))) < 1e-3
    a.update(att_for(-20, 0), None)
    assert abs(a.sin_droll + math.sin(math.radians(20))) < 1e-3   # left wing down
    a.update(att_for(0, 10), None)
    assert abs(a.pitch - 10) < 0.1 and abs(a.roll) < 0.1           # nose up
    assert abs(a.sin_dpitch - math.sin(math.radians(10))) < 1e-3
    assert abs(a.sin_droll) < 1e-3
    a.update(att_for(20, 10), None)
    assert abs(a.cos_tilt - math.cos(math.radians(20)) * math.cos(math.radians(10))) < 1e-3


def test_ground_pitch_offset(monkeypatch):
    monkeypatch.setattr(config, "AIRCRAFT_GROUND_PITCH_DEG", 2.5)
    a = calibrated_attitude()
    assert abs(a.pitch - 2.5) < 0.05
    a.update(att_for(0, 5), None)
    assert abs(a.pitch - 7.5) < 0.1


def test_horizon_damping():
    a = calibrated_attitude()
    a.update(att_for(30, 0), 0)
    a.update(att_for(30, 0), 0)
    a._last_ms = 0
    a.roll = 0.0
    a.update(att_for(30, 0), 50)        # 50 ms with tau 150 ms: a quarter of the way
    assert 6 < a.roll < 9
    for t in range(100, 2000, 50):
        a.update(att_for(30, 0), t)
    assert abs(a.roll - 30) < 0.5


def test_gear_height_correction():
    """LIDAR reading on a tilted aircraft gives the vertical gear height."""
    a = calibrated_attitude()
    a.update(att_for(10, 8), None)
    d0 = 42.0
    gear = 100.0
    d = (gear + d0) / (math.cos(math.radians(10)) * math.cos(math.radians(8)))
    h = (d - d0) * a.cos_tilt
    assert abs(h - gear) < 1.5          # rest: d0 * (1 - cos(tilt)), about 1 cm


# --- gear height with installation offsets (lever arm, half track, unloaded gear) ------
D0 = 42.0                                # LIDAR above ground, aircraft standing


def rigid_aircraft(h_true, roll, pitch, lever, half_track, drop):
    """True LIDAR reading for a rigid aircraft whose LOWEST main wheel is h_true
    above flat ground. Independent of the firmware formula.

    Body frame as in sim_main: x forward, y left, z up, origin at the LIDAR lens,
    beam along -z. Main wheel contact points in flight (gear unloaded):
    x = -lever (axle behind a LIDAR that sits ahead), y = +/- half_track,
    z = -(D0 + drop).
    """
    r = mul(rot_y(-math.radians(pitch)), rot_x(math.radians(roll)))
    lowest = None
    for side in (1, -1):
        w = (-lever, side * half_track, -(D0 + drop))
        z = r[2][0] * w[0] + r[2][1] * w[1] + r[2][2] * w[2]
        lowest = z if lowest is None else min(lowest, z)
    lens_height = h_true - lowest
    return lens_height / r[2][2]         # slant range along the tilted beam


def lidar_height(lid, a, d_cm):
    """Feed one frame through measure.Lidar (the real per-frame path)."""
    lid.cos_tilt = a.cos_tilt
    lid.offset_cm = a.gear_offset_cm
    lid.median.reset()
    f = bytearray([0x59, 0x59, 0, 0, 0xE8, 0x03, 0xF8, 0x08, 0])
    lid.dist_cm = 0
    f[2] = d_cm & 0xFF
    f[3] = d_cm >> 8
    lid._decode(f)
    return lid.height(lid.last_valid_ms)


def make_lidar(monkeypatch, lever, half_track, drop):
    monkeypatch.setattr(config, "LIDAR_LEVER_ARM_CM", lever)
    monkeypatch.setattr(config, "GEAR_HALF_TRACK_CM", half_track)
    monkeypatch.setattr(config, "GEAR_DROP_CM", drop)
    lid = measure.Lidar(machine.UART(0), config)
    lid.d0 = D0
    return lid


ATTITUDES = [(0, 0), (0, 8), (0, -3), (5, 0), (-5, 0), (5, 8), (-4, 10), (12, 6)]
HEIGHTS = [0.0, 50.0, 150.0, 300.0]


def test_gear_height_rigid_aircraft(monkeypatch):
    """Firmware height = lowest main wheel, for lever arm ahead/behind, track, drop."""
    for lever, half_track, drop in ((50, 80, 4), (-30, 80, 0), (0, 0, 6), (120, 0, 0)):
        lid = make_lidar(monkeypatch, lever, half_track, drop)
        a = calibrated_attitude()
        for roll, pitch in ATTITUDES:
            a.update(att_for(roll, pitch), None)
            for h_true in HEIGHTS:
                d = rigid_aircraft(h_true, roll, pitch, lever, half_track, drop)
                h = lidar_height(lid, a, round(d))
                # 0.5 cm from the integer reading, plus float rounding
                assert abs(h - h_true) < 0.8, (lever, half_track, drop, roll, pitch, h_true, h)


def test_offsets_zero_is_plain_tilt_correction(monkeypatch):
    lid = make_lidar(monkeypatch, 0, 0, 0)
    a = calibrated_attitude()
    a.update(att_for(6, 9), None)
    assert a.gear_offset_cm == 0.0
    assert abs(lidar_height(lid, a, 200) - (200 - D0) * a.cos_tilt) < 1e-9


def test_uncorrected_error_matches_installation_guide(monkeypatch):
    """Error tables of the installation guide: what happens if the values are left at 0."""
    lid = make_lidar(monkeypatch, 0, 0, 0)
    a = calibrated_attitude()
    # LIDAR 50 cm ahead of the axle, 8 deg flare: display about 7 cm too high
    a.update(att_for(0, 8), None)
    d = rigid_aircraft(100.0, 0, 8, 50, 0, 0)
    assert 6.0 < lidar_height(lid, a, round(d)) - 100.0 < 8.0
    # 80 cm half track, 5 deg bank: display about 7 cm too high (lower wheel)
    a.update(att_for(5, 0), None)
    d = rigid_aircraft(100.0, 5, 0, 0, 80, 0)
    assert 6.0 < lidar_height(lid, a, round(d)) - 100.0 < 8.0
    # wheels hang 5 cm lower in flight: display 5 cm too high at touchdown
    a.update(att_for(0, 0), None)
    d = rigid_aircraft(0.0, 0, 0, 0, 0, 5)
    assert abs(lidar_height(lid, a, round(d)) - 5.0) < 0.6


def test_lever_arm_sign_error_doubles(monkeypatch):
    """A wrong IMU_FORWARD_AXIS sign turns the lever correction the wrong way."""
    lid = make_lidar(monkeypatch, 50, 0, 0)
    monkeypatch.setattr(config, "IMU_FORWARD_AXIS", (0.0, 0.0, 1.0))
    a = calibrated_attitude()
    a.update(att_for(0, 8), None)
    d = rigid_aircraft(100.0, 0, 8, 50, 0, 0)
    err = lidar_height(lid, a, round(d)) - 100.0
    assert 12.0 < err < 16.0            # 2 * 50 * sin(8 deg) = 13.9 cm too high
