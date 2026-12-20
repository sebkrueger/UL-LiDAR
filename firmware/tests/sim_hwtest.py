"""Run hwtest.py on the PC against simulated hardware and a simulated operator.

Checks that every branch of the test script runs without a software error and
that all text fits on the display. Timing results are meaningless here.

    python3 firmware/tests/sim_hwtest.py
"""

import importlib.util
import struct
import sys

import host_stubs
from fake_bno085 import FakeBNO085
from host_stubs import Hardware, _now_us

MS = 1000


class Operator:
    """Reads the prompts on the display and reacts like a person would.

    imu: "ok", "silent" (answers on I2C but ignores Set Feature) or "absent".
    """

    def __init__(self, quick=False, lidar_at_start=False, imu="ok", u_lidar=9.0,
                 spi_fails=False):
        self.quick = quick
        self.lidar_on = lidar_at_start
        self.imu = imu
        self.u_lidar = u_lidar
        self.spi_fails = spi_fails
        self.presses = []         # (pin, t_on_us, t_off_us)
        self.last_key = None
        self.roll = 0.0
        self.pitch = 0.0
        self.dist = 150
        self.strength = 900
        self.next_lidar = 0
        self.prompts = []
        self.bno = FakeBNO085(attitude=lambda: (self.roll, self.pitch, 45.0),
                              respond=imu != "silent")

    # --- display hook ---------------------------------------------------------
    def on_page(self, title, lines, footer):
        text = " | ".join(list(lines) + [footer or ""])
        keys = ("GREEN", "RED", "target", "Turn", "TOP EDGE", "Keep still", "sky",
                "Connect", "Hold")
        foot = "".join(c for c in (footer or "") if not c.isdigit())   # live rates
        sig = title + "/" + "/".join(ln for ln in list(lines) + [foot]
                                     if any(k in ln for k in keys))
        if sig == self.last_key:
            return
        self.last_key = sig
        self.prompts.append(title + ": " + text)
        now = _now_us[0]
        if "Keep still" in text:
            self.roll, self.pitch = 0.0, 0.0
        elif "Turn ~20 deg RIGHT" in text:
            self.roll, self.pitch = 20.0, 0.0
        elif "TOP EDGE AWAY" in text:
            self.roll, self.pitch = 0.0, -20.0
        elif "Flat target 50 cm" in text:
            self.dist, self.strength = 52, 2500
        elif "Flat target 100 cm" in text:
            self.dist, self.strength = 97, 1500
        elif "Point at the sky" in text:
            self.dist, self.strength = 4500, 20
        elif "Stress test" in text:
            self.dist, self.strength = 123, 900
        if "Connect LIDAR now" in text:
            self.lidar_on = True
        if "LIDAR VOLTAGE" in text:
            self.press(14, now + 800 * MS, 120 * MS)
            return
        if "Hold GREEN now" in text:
            if self.quick:
                self.press(14, now, 3500 * MS)
            return
        if "Press RED" in text:
            self.press(15, now + 400 * MS, 150 * MS)
        elif "Press GREEN" in text:
            self.press(14, now + 400 * MS, 150 * MS)
        elif any(k in text for k in ("GREEN=yes", "GREEN=go", "press GREEN")):
            self.press(14, now + 600 * MS, 120 * MS)

    def press(self, pin, t_on, length):
        self.presses.append((pin, t_on, t_on + length))

    # --- hardware callbacks ---------------------------------------------------------
    def button_value(self, pin):
        now = _now_us[0]
        if now > 7200 * 1_000_000:
            raise RuntimeError("simulation stuck: no prompt answered for 2 h virtual time")
        for p, t_on, t_off in self.presses:
            if p == pin and t_on <= now < t_off:
                if now - t_on < 2000:            # contact bounce for 2 ms
                    return 0 if (now - t_on) // 300 % 2 == 0 else 1
                return 0
        return 1

    def adc_u16(self, pin):
        cfg = sys.modules["config"]           # same divider and correction as the firmware
        if pin == 26:
            return int(self.u_lidar / (3.3 * cfg.ULIDAR_DIVIDER * cfg.ULIDAR_CAL) * 65535)
        if pin == 29:
            return int(4.8 / (3.3 * cfg.VSYS_DIVIDER * cfg.VSYS_CAL) * 65535)
        return 0

    def lidar_bytes(self, now):
        out = bytearray()
        if not self.lidar_on:
            self.next_lidar = now
            return bytes(out)
        while self.next_lidar <= now:
            d = self.dist if self.dist >= 4500 else self.dist + (self.next_lidar // 10_000) % 3 - 1
            f = bytearray(struct.pack("<BBHHH", 0x59, 0x59, d, self.strength, (35 + 256) * 8))
            f.append(sum(f) & 0xFF)
            out += f
            self.next_lidar += 10_000
        return bytes(out)


def run(name, op, perf_seconds=5):
    print("\n" + "#" * 70 + "\n# scenario: " + name + "\n" + "#" * 70)
    _now_us[0] = 0
    Hardware.button_value = staticmethod(op.button_value)
    Hardware.adc_u16 = staticmethod(op.adc_u16)
    Hardware.uart_source = {0: op.lidar_bytes}
    Hardware.pin_input = staticmethod(op.bno.pin_input)
    Hardware.pin_output = staticmethod(op.bno.pin_output)
    Hardware.i2c_devices = {} if op.imu == "absent" else {0x4B: op.bno}

    for m in ("config", "gfx", "st7789", "framereader", "tf02pro", "bno085_shtp", "hwtest"):
        sys.modules.pop(m, None)
    import config
    config.HWTEST_PERF_SECONDS = perf_seconds
    import gfx
    spec = importlib.util.spec_from_file_location(
        "hwtest", host_stubs.os.path.join(host_stubs.FIRMWARE, "hwtest", "hwtest.py"))
    hwtest = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(hwtest)

    if op.spi_fails:
        import st7789

        def broken(*a, **k):
            raise OSError("simulated SPI failure")
        st7789.SPI = broken
        hwtest.ST7789 = st7789.ST7789

    # every scale-2 text must fit on the 320 px display
    orig_text = gfx.text

    def checked_text(fb, s, x, y, color, scale=1):
        if x + len(s) * 8 * scale > 320 or y + 8 * scale > 240:
            raise AssertionError("text does not fit: {!r} at x={} scale={}".format(s, x, scale))
        return orig_text(fb, s, x, y, color, scale)
    gfx.text = checked_text

    orig_centered = gfx.text_centered

    def centered(fb, s, y, color, scale=1, width=320):
        if "LIDAR VOLTAGE" in s:          # alarm screen, drawn without page()
            op.on_page("ALARM", [s], None)
        return orig_centered(fb, s, y, color, scale, width)
    gfx.text_centered = centered

    orig_page = hwtest.page

    def page(title, lines=(), colours=None, footer=None, footer_colour=None, show=True):
        op.on_page(title, lines, footer)
        kw = {} if footer_colour is None else {"footer_colour": footer_colour}
        return orig_page(title, lines, colours, footer, show=show, **kw)
    hwtest.page = page

    hwtest.main()
    errors = [r for r in hwtest.results if r[1] == "exception"]
    print("virtual time: {:.0f} s, prompts seen: {}".format(_now_us[0] / 1e6, len(op.prompts)))
    return hwtest.results, errors


def find(results, group, name):
    for r in results:
        if r[0] == group and r[1] == name:
            return r
    return None


def status_of(results, group, name):
    r = find(results, group, name)
    return r[2] if r else None


if __name__ == "__main__":
    failures = []

    res, err = run("normal run, LIDAR connected on request", Operator())
    failures += err
    for g, n in ((1, "SPI clock"), (1, "picture"), (2, "RED"), (2, "GREEN"),
                 (3, "U_LIDAR"), (4, "reports"), (4, "frame rate"), (4, "at rest"),
                 (4, "tilt"), (5, "frame rate"), (5, "50 cm"), (5, "100 cm"), (5, "no echo"),
                 (6, "P1 LIDAR frames"), (6, "P2 IMU frames"), (6, "P2 IMU read gap"),
                 (6, "P3 errors"), (6, "P4 UART buffer")):
        st = status_of(res, g, n)
        if st != "PASS":
            failures.append("normal run: {} {} = {}".format(g, n, st))
    # the 1 s windows must not count frames from before the measurement
    for n in ("P1 LIDAR frames", "P2 IMU frames"):
        r = find(res, 6, n)
        top = int(r[3].split(" max ")[1].split()[0]) if r else 999
        if top > 102:
            failures.append("normal run: {} window maximum {} > 102".format(n, top))

    res, err = run("quick start, LIDAR connected from the beginning",
                   Operator(quick=True, lidar_at_start=True))
    failures += err
    if status_of(res, 1, "display") != "SKIP":
        failures.append("quick start did not skip test 1")

    res, err = run("faults: 10.6 V on the LIDAR line, IMU ignores Set Feature",
                   Operator(u_lidar=10.6, imu="silent", lidar_at_start=True), 2)
    failures += err
    for g, n, want in ((3, "U_LIDAR", "FAIL"), (4, "reports", "FAIL"), (5, "LIDAR", "SKIP"),
                       (6, "stress test", "SKIP")):
        if status_of(res, g, n) != want:
            failures.append("fault run: {} {} != {}".format(g, n, want))
    r = find(res, 4, "reports")
    if r and r[3] != "no reports":
        failures.append("fault run: silent IMU reported as {!r}".format(r[3]))

    res, err = run("IMU missing on the I2C bus", Operator(imu="absent", lidar_at_start=True), 2)
    failures += err
    r = find(res, 4, "reports")
    if not r or r[2] != "FAIL" or "I2C errors" not in r[3]:
        failures.append("missing IMU not reported as I2C errors: {!r}".format(r))

    res, err = run("display broken (SPI error)", Operator(spi_fails=True), 2)
    failures += err
    if status_of(res, 1, "init") != "FAIL":
        failures.append("display failure not reported")

    print("\n" + "=" * 70)
    if failures:
        print("SIMULATION FAILURES:")
        for f in failures:
            print("  ", f)
        sys.exit(1)
    print("All simulated scenarios ran as expected.")
