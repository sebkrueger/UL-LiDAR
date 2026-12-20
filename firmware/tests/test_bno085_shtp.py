"""Host tests for the BNO085 I2C driver (run on the PC: pytest firmware/tests)."""

import math
import time

import pytest

import host_stubs  # noqa: F401  (must come before the firmware imports)
from fake_bno085 import FakeBNO085
from host_stubs import Hardware, _now_us
from machine import I2C, Pin

import bno085_shtp
from bno085_shtp import BNO085SHTP


@pytest.fixture
def bus():
    """Returns a function that wires a FakeBNO085 to a fresh driver."""
    saved = (Hardware.pin_input, Hardware.pin_output, dict(Hardware.i2c_devices))

    def make(fake=None, present=True, int_pin=True, rst_pin=True):
        _now_us[0] = 0
        fake = fake or FakeBNO085()
        Hardware.pin_input = staticmethod(fake.pin_input)
        Hardware.pin_output = staticmethod(fake.pin_output)
        Hardware.i2c_devices = {0x4B: fake} if present else {}
        drv = BNO085SHTP(I2C(0, sda=Pin(20), scl=Pin(21)), 0x4B,
                         Pin(19, Pin.IN, Pin.PULL_UP) if int_pin else None,
                         Pin(18, Pin.OUT, value=1) if rst_pin else None, 10_000)
        return fake, drv

    yield make
    Hardware.pin_input, Hardware.pin_output, Hardware.i2c_devices = (
        staticmethod(saved[0]), staticmethod(saved[1]), saved[2])


def run_ms(drv, ms, step_ms=3):
    t0 = time.ticks_ms()
    while time.ticks_diff(time.ticks_ms(), t0) < ms:
        drv.poll()
        time.sleep_ms(step_ms)


def test_reports_start_without_get_feature_response(bus):
    fake, drv = bus(FakeBNO085(attitude=lambda: (10.0, -5.0, 30.0)))
    drv.hardware_reset()
    run_ms(drv, 1000)
    assert drv.resets == 1                    # "reset complete" seen
    assert drv.enables == 1                   # Set Feature sent once, no 0xFC needed
    assert 85 <= drv.frames <= 95             # ~ 100 Hz minus the boot time
    assert drv.errors == 0
    assert drv.lost == 0
    assert drv.accuracy == 3
    assert abs(drv.roll_cd - 1000) <= 2
    assert abs(drv.pitch_cd + 500) <= 2
    assert abs(drv.yaw_cd - 3000) <= 2
    # gravity in the sensor frame: (-sin p, sin r cos p, cos r cos p) in mg
    p, r = math.radians(-5), math.radians(10)
    assert abs(drv.ax_mg - 1000 * -math.sin(p)) <= 2
    assert abs(drv.ay_mg - 1000 * math.sin(r) * math.cos(p)) <= 2
    assert abs(drv.az_mg - 1000 * math.cos(r) * math.cos(p)) <= 2
    # both reports requested at 10 ms
    sets = [w for w in fake.writes if w[2] == 2 and w[4] == 0xFD]
    assert sorted(w[5] for w in sets) == [0x01, 0x08]
    assert all(w[9:13] == (10_000).to_bytes(4, "little") for w in sets)


def test_get_feature_response_is_ignored(bus):
    _, drv = bus(FakeBNO085(send_fc=True))
    drv.hardware_reset()
    run_ms(drv, 500)
    assert drv.frames > 30
    assert drv.errors == 0


def test_angles_follow_the_attitude(bus):
    att = [0.0, 0.0, 0.0]
    _, drv = bus(FakeBNO085(attitude=lambda: tuple(att)))
    drv.hardware_reset()
    run_ms(drv, 300)
    for roll, pitch, yaw in ((20, 0, 0), (0, -20, 0), (-35, 15, -120), (0, 89.9, 0),
                             (179, 0, 179)):
        att[:] = [roll, pitch, yaw]
        run_ms(drv, 50)
        assert abs(drv.roll_cd - roll * 100) <= 3 or pitch > 89
        assert abs(drv.pitch_cd - pitch * 100) <= 3
        if pitch < 89:
            assert abs(drv.yaw_cd - yaw * 100) <= 3


def test_lost_reports_counted_by_sequence_number(bus):
    fake = FakeBNO085()
    fake.drop_every = 10
    fake, drv = bus(fake)
    drv.hardware_reset()
    run_ms(drv, 1000)
    assert drv.lost >= 8
    assert drv.frames + drv.lost >= 85
    assert drv.loss_events == drv.lost        # single drops: one report per gap
    assert drv.max_burst == 1


def test_long_pause_is_one_loss_event_with_its_read_interval(bus):
    """The finding of the hardware test (20 Dec 2026): the main loop does not
    read for a while, the sensor queue (8 packets in the model) overflows and
    several reports are lost in one gap."""
    _, drv = bus()
    drv.hardware_reset()
    run_ms(drv, 300)
    drv.reset_stats()
    run_ms(drv, 100)
    assert drv.poll_gap_max < 10
    time.sleep_ms(150)                        # 15 samples, the sensor keeps 8
    run_ms(drv, 100)
    assert drv.loss_events == 1
    assert drv.lost == drv.max_burst
    assert drv.lost >= 5
    assert drv.poll_gap_max >= 150
    assert drv.loss_gap >= 150                # the pause, not the short poll after it
    drv.reset_stats()
    assert (drv.lost, drv.loss_events, drv.max_burst, drv.poll_gap_max, drv.loss_gap) == (
        0, 0, 0, 0, 0)


def test_spontaneous_sensor_reset_is_recovered(bus):
    fake, drv = bus()
    drv.hardware_reset()
    run_ms(drv, 300)
    f0 = drv.frames
    fake.spontaneous_reset()
    run_ms(drv, 400)
    assert drv.resets == 2
    assert drv.enables == 2
    assert drv.frames - f0 > 25               # stream runs again after the restart


def test_lost_reset_complete_falls_back_to_timeout(bus):
    fake, drv = bus(FakeBNO085(boot_us=20_000))
    drv.hardware_reset()
    time.sleep_ms(50)
    fake.pin_input(19)                        # sensor has booted, packets waiting
    fake.queue = []                           # "reset complete" lost
    run_ms(drv, 1200)
    assert drv.resets == 0
    assert drv.enables == 1                   # sent after BOOT_TIMEOUT_MS
    assert drv.frames > 50


def test_reports_stop_then_set_feature_again(bus):
    fake, drv = bus()
    drv.hardware_reset()
    run_ms(drv, 300)
    fake.enabled = {}                         # sensor silently stops reporting
    fake.next_report = None
    run_ms(drv, bno085_shtp.REPORT_TIMEOUT_MS + 300)
    assert drv.enables == 2
    assert drv.age_ms() < 100


def test_missing_sensor_counts_errors_without_exception(bus):
    _, drv = bus(present=False)
    drv.hardware_reset()
    run_ms(drv, 700)
    assert drv.frames == 0
    assert drv.errors > 0


def test_unknown_report_counts_one_error_and_stream_continues(bus):
    fake, drv = bus()
    drv.hardware_reset()
    run_ms(drv, 200)
    fake.extra_report = bytes([0x7E, 0, 0, 0])
    run_ms(drv, 200)
    assert drv.errors == 1
    assert drv.lost == 0
    f0 = drv.frames
    run_ms(drv, 200)
    assert drv.frames - f0 > 15


def test_without_int_and_rst_pins(bus):
    _, drv = bus(int_pin=False, rst_pin=False)
    drv.hardware_reset()                      # soft reset over I2C
    run_ms(drv, 600)
    assert drv.resets >= 1
    assert drv.frames > 30
    assert drv.errors == 0


def test_flush_discards_waiting_packets(bus):
    fake, drv = bus()
    drv.hardware_reset()
    run_ms(drv, 300)
    time.sleep_ms(50)                         # let packets pile up
    assert fake.pin_input(19) == 0            # INT low: packets waiting
    f0 = drv.frames
    drv.flush()
    assert not fake.queue
    assert drv.frames == f0
