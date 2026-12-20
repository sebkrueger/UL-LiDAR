"""Run the application (lib/app.py) on the PC against a simulated aircraft.

Each scenario powers the unit up, plays a timeline (LIDAR distance, attitude,
engine vibration, button presses, faults) and checks what the firmware shows.
Screenshots of every view and state go to tests/screenshots/.

    python3 tests/sim_main.py              # from the firmware/ folder

Also checks that every text fits on the 320 x 240 display.
"""

import math
import os
import random
import shutil
import struct
import sys
import tempfile

import host_stubs
import render_fb

render_fb.install()          # before any firmware module creates a FrameBuffer

from fake_bno085 import FakeBNO085  # noqa: E402
from host_stubs import Hardware, _now_us  # noqa: E402

import config  # noqa: E402

OUT = os.path.join(host_stubs.HERE, "screenshots")
FONTS = os.path.join(host_stubs.FIRMWARE, "lib", "fonts")
S = 1_000_000          # one second in microseconds
GREEN = 14
RED = 15


class StopSim(BaseException):
    """Ends a scenario (not an Exception, so app.run() does not catch it)."""


# --- the simulated aircraft --------------------------------------------------------------
def rot_x(a):
    c, s = math.cos(a), math.sin(a)
    return [[1, 0, 0], [0, c, -s], [0, s, c]]


def rot_y(a):
    c, s = math.cos(a), math.sin(a)
    return [[c, 0, s], [0, 1, 0], [-s, 0, c]]


def rot_z(a):
    c, s = math.cos(a), math.sin(a)
    return [[c, -s, 0], [s, c, 0], [0, 0, 1]]


def mul(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)] for i in range(3)]


# Sensor axes in the aircraft frame (x forward, y left, z up): the BNO085 lies
# parallel to the display, which faces the pilot: sensor x = right, y = up, z = aft.
R_BODY_SENSOR = [[0, 0, -1], [-1, 0, 0], [0, 1, 0]]


def sensor_euler(roll_deg, pitch_deg, mount_roll_deg=0.0):
    """Euler angles (Z-Y-X) of the sensor for an aircraft attitude.

    roll > 0: right wing down; pitch > 0: nose up. mount_roll_deg turns the
    display unit on the panel (to simulate a changed mounting).
    """
    r_wb = mul(rot_z(math.radians(30)), mul(rot_y(-math.radians(pitch_deg)),
                                            rot_x(math.radians(roll_deg))))
    r_ws = mul(r_wb, mul(R_BODY_SENSOR, rot_z(math.radians(mount_roll_deg))))
    roll = math.degrees(math.atan2(r_ws[2][1], r_ws[2][2]))
    pitch = -math.degrees(math.asin(max(-1.0, min(1.0, r_ws[2][0]))))
    yaw = math.degrees(math.atan2(r_ws[1][0], r_ws[0][0]))
    return roll, pitch, yaw


class VibratingBNO(FakeBNO085):
    """Adds engine vibration to the accelerometer reports."""

    def __init__(self, world, **kw):
        super().__init__(attitude=world.sensor_attitude, **kw)
        self.world = world
        self.rng = random.Random(1)

    def _sample(self):
        p = super()._sample()
        amp = self.world.vibration_g
        if amp and 0x01 in self.enabled:
            # accelerometer report starts after the 5-byte timestamp: id, seq, status, delay
            x, y, z = struct.unpack_from("<hhh", p, 9)
            n = [round(self.rng.uniform(-amp, amp) * 9.80665 * 256) for _ in range(3)]
            struct.pack_into("<hhh", p, 9, x + n[0], y + n[1], z + n[2])
        return p


class World:
    def __init__(self, name, sensor_height=42.0):
        self.name = name
        self.sensor_height = sensor_height   # cm, LIDAR lens above ground on the gear
        self.gear = 0.0                      # cm, gear height above ground
        self.roll = 0.0
        self.pitch = 0.0
        self.mount_roll = 0.0
        self.vibration_g = 0.0
        self.lidar_on = True
        self.overexposed = False
        self.u_lidar = 9.05
        self.u_vsys = 4.95
        self.imu_present = True
        self.presses = []                    # (pin, t_on_us, t_off_us)
        self.events = []                     # (t_us, callable)
        self.shots = []                      # (t_us, file name)
        self.checks = []                     # (t_us, callable(app) -> error text or None)
        self.end_us = 10 * S
        self.app = None
        self.next_lidar = 0
        self.rng = random.Random(7)
        self.errors = []
        self._pending_shot = None
        self.texts_seen = []

    # timeline helpers
    def at(self, t, fn):
        self.events.append((int(t * S), fn))

    def press(self, pin, t, length):
        self.presses.append((pin, int(t * S), int((t + length) * S)))

    def shot(self, t, name):
        self.shots.append((int(t * S), name))

    def check(self, t, fn):
        self.checks.append((int(t * S), fn))

    # hardware callbacks
    def sensor_attitude(self):
        return sensor_euler(self.roll, self.pitch, self.mount_roll)

    def button_value(self, pin):
        now = _now_us[0]
        for p, t_on, t_off in self.presses:
            if p == pin and t_on <= now < t_off:
                return 0
        return 1

    def adc_u16(self, pin):
        if pin == 26:
            return int(self.u_lidar / (3.3 * config.ULIDAR_DIVIDER * config.ULIDAR_CAL) * 65535)
        if pin == 29:
            return int(self.u_vsys / (3.3 * 3) * 65535)
        return 0

    def lidar_bytes(self, now):
        out = bytearray()
        if not self.lidar_on:
            self.next_lidar = now
            return bytes(out)
        while self.next_lidar <= now:
            if self.overexposed:
                d, strength = 0, 65535
            else:
                tilt = math.radians(math.hypot(self.roll, self.pitch))
                true = (self.gear + self.sensor_height) / max(math.cos(tilt), 0.2)
                if true > 4000:
                    d, strength = 4500, 20
                else:
                    d = int(round(true + self.rng.uniform(-1.4, 1.4)))
                    strength = int(3000 * (100 / max(true, 50)) ** 2) + 80
            f = bytearray(struct.pack("<BBHHH", 0x59, 0x59, d, min(strength, 65535),
                                      (31 + 256) * 8))
            f.append(sum(f) & 0xFF)
            out += f
            self.next_lidar += 10_000
        return bytes(out)

    def on_feed(self):
        """Called once per main-loop pass (watchdog feed)."""
        now = _now_us[0]
        app = self.app
        if self._pending_shot is not None and app is not None:
            render_fb.to_png(app.lcd, os.path.join(OUT, self._pending_shot))
            self._pending_shot = None
            render_fb.RENDER[0] = False
        while self.events and self.events[0][0] <= now:
            self.events.pop(0)[1]()
        while self.checks and self.checks[0][0] <= now and app is not None:
            err = self.checks.pop(0)[1](app)
            if err:
                self.errors.append("{} @ {:.1f} s: {}".format(self.name, now / S, err))
        if self.shots and self.shots[0][0] <= now and app is not None:
            self._pending_shot = self.shots.pop(0)[1]
            render_fb.RENDER[0] = True
            app.dirty = True
        if now >= self.end_us:
            raise StopSim()


def run(world, reset_cause=1, cal_file=None):
    print("\n### scenario: " + world.name)
    _now_us[0] = 0
    world.events.sort(key=lambda e: e[0])
    world.checks.sort(key=lambda e: e[0])
    world.shots.sort(key=lambda e: e[0])
    bno = VibratingBNO(world)
    Hardware.button_value = staticmethod(world.button_value)
    Hardware.adc_u16 = staticmethod(world.adc_u16)
    Hardware.uart_source = {0: world.lidar_bytes}
    Hardware.pin_input = staticmethod(bno.pin_input)
    Hardware.pin_output = staticmethod(bno.pin_output)
    Hardware.i2c_devices = {0x4B: bno} if world.imu_present else {}
    machine = sys.modules["machine"]
    machine.reset_cause = lambda: reset_cause

    class FeedingWDT(machine.WDT):
        def feed(self):
            super().feed()
            world.on_feed()

    machine.WDT = FeedingWDT
    import app as app_mod

    class Captured(app_mod.App):
        def __init__(self, *a, **k):
            super().__init__(*a, **k)
            world.app = self

    app_mod.App = Captured
    render_fb.RENDER[0] = True             # the start screen is drawn once
    try:
        app_mod.run(FONTS)
        if world.app is None:              # maintenance start: no loop
            render_fb.to_png(_last_lcd[0], os.path.join(OUT, world.shots[0][1]))
    except StopSim:
        pass
    except machine.ResetRequest:
        world.errors.append(world.name + ": the firmware crashed (see above)")
    finally:
        app_mod.App = Captured.__bases__[0]
        machine.WDT = FeedingWDT.__bases__[0]
    print("  virtual time {:.1f} s".format(_now_us[0] / S))
    return world


_last_lcd = [None]


def install_text_check():
    """Every text drawn onto the display must fit (letters only; ladder numbers may clip)."""
    import font
    import st7789
    orig = font.Font.draw

    def draw(self, fb, s, x, y, fg, bg=None, edge=(0, 0, 0)):
        end = orig(self, fb, s, x, y, fg, bg, edge)
        if isinstance(fb, st7789.ST7789) and any(c.isalpha() for c in s):
            if x < 0 or end > 320 or y < 0 or y + self.height > 240:
                raise AssertionError("text does not fit: {!r} x {}..{} y {}".format(s, x, end, y))
        return end

    font.Font.draw = draw
    orig_init = st7789.ST7789.__init__

    def init(self, *a, **k):
        orig_init(self, *a, **k)
        _last_lcd[0] = self

    st7789.ST7789.__init__ = init


# --- scenarios ------------------------------------------------------------------------------
def ramp(world, attr, t0, t1, v0, v1, steps_per_s=20):
    n = max(1, int((t1 - t0) * steps_per_s))
    for i in range(n + 1):
        world.at(t0 + (t1 - t0) * i / n, lambda v=v0 + (v1 - v0) * i / n: setattr(world, attr, v))


def expect_state(state, label):

    def fn(app):
        if app.status.state != state:
            return "expected {} but state is {} (reason {})".format(
                label, app.status.state, app.status.reason)
        return None
    return fn


def expect_value(cm, tol=10):
    def fn(app):
        if app.shown_cm is None or abs(app.shown_cm - cm) > tol:
            return "expected about {} cm, shown {}".format(cm, app.shown_cm)
        return None
    return fn


def expect_dialog(d, label):
    def fn(app):
        if app.dialog != d:
            return "expected dialog {} but it is {}".format(label, app.dialog)
        return None
    return fn


def scenario_first_flight():
    import app as A
    import status as St
    w = World("first start, calibration, flight, faults")
    w.end_us = 92 * S
    w.shot(0.6, "01_start_screen.png")
    w.shot(3.0, "02_calibration_required.png")
    w.check(3.0, expect_state(St.NO_CAL, "NO_CAL"))
    w.press(RED, 4.0, 2.6)
    w.shot(5.2, "03_calibration_hold.png")
    w.shot(8.4, "04_calibration_measuring.png")
    w.check(8.4, expect_dialog(A.D_MEASURE, "MEASURE"))
    w.shot(11.0, "05_calibration_saved.png")
    w.check(11.0, lambda app: None if app.cal is not None and abs(app.cal.d0 - 42) < 2
            else "calibration not stored correctly: {}".format(app.cal and app.cal.d0))
    w.press(GREEN, 11.5, 0.15)
    w.shot(12.5, "06_height_dark_on_ground.png")
    w.check(12.5, expect_value(0, 5))
    w.at(13.0, lambda: setattr(w, "gear", 123.0))
    w.shot(13.5, "07_height_dark_1m23.png")
    w.check(13.5, expect_value(125, 5))
    w.press(GREEN, 14.0, 0.15)
    w.shot(14.6, "08_height_light.png")
    w.press(GREEN, 15.0, 0.15)
    w.at(15.0, lambda: (setattr(w, "roll", 15.0), setattr(w, "pitch", 6.0)))
    w.shot(16.0, "09_horizon.png")
    w.check(16.0, lambda app: None if abs(app.att.roll - 15) < 1.5 and abs(app.att.pitch - 6) < 1.5
            else "horizon roll {:.1f} pitch {:.1f}".format(app.att.roll, app.att.pitch))
    w.press(GREEN, 16.5, 0.15)
    w.shot(17.5, "10_diagnostics.png")
    w.press(GREEN, 18.0, 0.15)
    w.at(18.0, lambda: (setattr(w, "roll", 0.0), setattr(w, "pitch", 0.0),
                        setattr(w, "gear", 0.0)))
    # take-off: engine on, climb to 15 m with 8 deg nose up
    w.at(20.0, lambda: setattr(w, "vibration_g", 0.25))
    ramp(w, "pitch", 20, 22, 0, 8)
    ramp(w, "gear", 22, 42, 0, 1500)
    w.check(26.0, expect_state(St.VALUE, "VALUE"))
    w.check(26.05, lambda app: expect_value(300, 15)(app))
    w.shot(26.1, "11_climb_3m.png")
    w.shot(40.0, "12_in_flight.png")
    w.check(40.0, expect_state(St.IN_FLIGHT, "IN_FLIGHT"))
    ramp(w, "pitch", 42, 43, 8, 3)
    ramp(w, "roll", 43, 45, 0, 25)
    w.press(GREEN, 44.0, 0.15)
    w.press(GREEN, 44.4, 0.15)
    w.shot(46.0, "13_horizon_bank_25.png")
    w.press(GREEN, 47.0, 0.15)
    w.press(GREEN, 47.4, 0.15)
    ramp(w, "roll", 48, 50, 25, 0)
    # approach: from 15 m down to the ground
    ramp(w, "pitch", 50, 52, 3, -2)
    ramp(w, "gear", 52, 82, 1500, 0)
    w.at(66.0, lambda: setattr(w, "overexposed", True))
    w.shot(66.3, "14_disturbed_overexposed.png")
    w.check(66.3, expect_state(St.DISTURBED, "DISTURBED"))
    w.at(67.0, lambda: setattr(w, "overexposed", False))
    w.check(68.0, expect_state(St.VALUE, "VALUE after overexposure"))
    w.at(70.0, lambda: setattr(w, "lidar_on", False))
    w.shot(71.5, "15_fault_lidar.png")
    w.check(71.5, expect_state(St.FAULT, "FAULT"))
    w.at(73.0, lambda: setattr(w, "lidar_on", True))
    w.check(75.5, expect_state(St.VALUE, "VALUE after reconnect"))
    ramp(w, "pitch", 78, 82, -2, 7)
    w.shot(80.0, "16_flare_0m.png")
    ramp(w, "pitch", 83, 85, 7, 0)
    w.at(86.0, lambda: setattr(w, "vibration_g", 0.0))
    w.at(87.0, lambda: setattr(w, "u_lidar", 7.7))
    w.shot(88.5, "17_low_voltage_banner.png")
    w.check(88.5, expect_value(0, 5))
    return run(w)


def scenario_deviation():
    import app as A
    w = World("restart on the ground, LIDAR bracket moved by 15 cm", sensor_height=57.0)
    w.end_us = 12 * S
    w.shot(5.0, "18_deviation_note.png")
    w.check(5.0, expect_dialog(A.D_DEVIATION, "DEVIATION"))
    w.press(GREEN, 6.0, 0.15)
    w.check(7.0, expect_dialog(A.D_NONE, "none after green"))
    w.shot(8.0, "19_height_after_deviation.png")
    w.check(8.0, expect_value(15, 5))
    return run(w)


def scenario_restart_in_flight():
    import app as A
    import status as St
    w = World("watchdog restart in flight at 300 m")
    w.gear = 30000.0
    w.vibration_g = 0.3
    w.roll = 10.0
    w.end_us = 8 * S
    w.shot(5.0, "20_restart_in_flight.png")
    w.check(5.0, expect_state(St.IN_FLIGHT, "IN_FLIGHT"))
    w.check(7.9, expect_dialog(A.D_NONE, "no dialog"))
    return run(w, reset_cause=3)


def scenario_calibration_refused():
    w = World("calibration with the engine running is refused")
    w.vibration_g = 0.3
    w.end_us = 12 * S
    w.press(RED, 4.0, 2.4)
    w.shot(10.5, "21_calibration_refused.png")

    def refused(app):
        import app as A
        import calib
        if app.dialog != A.D_RESULT or app.cal_reason != calib.FAIL_MOTION:
            return "calibration not refused (dialog {}, reason {})".format(app.dialog,
                                                                         app.cal_reason)
        return None
    w.check(10.5, refused)
    return run(w)


def scenario_imu_missing():
    import status as St
    w = World("IMU missing")
    w.imu_present = False
    w.end_us = 7 * S
    w.shot(6.0, "22_fault_imu.png")
    w.check(6.0, expect_state(St.FAULT, "FAULT"))
    return run(w)


def scenario_maintenance():
    w = World("maintenance start (both buttons held)")
    w.press(GREEN, 0.0, 3.0)
    w.press(RED, 0.0, 3.0)
    w.shot(0.0, "23_maintenance.png")
    run(w)
    if w.app is not None:
        w.errors.append("maintenance start did not end main.py")
    return w


def main():
    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    os.makedirs(OUT)
    tmp = tempfile.mkdtemp()
    config.CAL_FILE = os.path.join(tmp, "calib.json")
    config.ERROR_FILE = os.path.join(tmp, "lasterr.txt")
    install_text_check()
    worlds = [scenario_first_flight()]
    worlds.append(scenario_deviation())          # uses the calibration stored above
    worlds.append(scenario_restart_in_flight())
    worlds.append(scenario_calibration_refused())
    if os.path.exists(config.CAL_FILE):
        os.remove(config.CAL_FILE)
    worlds.append(scenario_imu_missing())
    worlds.append(scenario_maintenance())
    errors = [e for w in worlds for e in w.errors]
    if os.path.exists(config.ERROR_FILE):
        errors.append("a software error was recorded: " + open(config.ERROR_FILE).read())
    print("\nscreenshots: " + OUT)
    if errors:
        print("SIMULATION FAILURES:")
        for e in errors:
            print("  ", e)
        sys.exit(1)
    print("All scenarios ran as expected.")


if __name__ == "__main__":
    main()
