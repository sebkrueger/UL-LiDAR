"""Hardware test for the UL-LIDAR ground clearance display.

Step 1 of firmware/README.md. Test sequence:
  1 display   2 buttons   3 supply voltages   4 IMU BNO085 (I2C)
  5 LIDAR TF02-Pro   6 performance (reduced stress test)   7 summary

Each check ends with PASS, FAIL, WARN (borderline or not confirmed) or SKIP.
Results are shown on the display and printed on the USB serial console.

Usage, from the firmware/ folder (copies config.py and lib/ to the Pico):
    mpremote cp config.py : + cp -r lib : + run hwtest/hwtest.py

Hold the GREEN button while the start screen is shown to skip tests 1 and 2,
e.g. when the test is repeated after connecting the LIDAR.
"""

import gc
import math
import os
import sys
import time

import machine
from machine import ADC, I2C, UART, Pin

import config as C
import gfx
import tf02pro
from bno085_shtp import BNO085SHTP
from st7789 import (BLACK, DARK_GREY, GREEN, GREY, GROUND, RED, SKY, WHITE,
                    YELLOW, ST7789, rgb)
from tf02pro import TF02Pro

W = C.LCD_WIDTH
H = C.LCD_HEIGHT

PASS = "PASS"
FAIL = "FAIL"
WARN = "WARN"
SKIP = "SKIP"
_COLOUR = {PASS: GREEN, FAIL: RED, WARN: YELLOW, SKIP: GREY}
_RANK = {PASS: 0, SKIP: 1, WARN: 2, FAIL: 3}
GROUPS = ("Display", "Buttons", "Supply", "IMU", "LIDAR", "Performance")
TITLES = ("1 DISPLAY", "2 BUTTONS", "3 SUPPLY", "4 IMU BNO085",
          "5 LIDAR TF02-Pro", "6 PERFORMANCE")

PRESSED = 1
RELEASED = 2

results = []          # (group, name, status, detail, hint)

lcd = None
green = None
red = None
lidar = None
imu = None
adc_ulidar = None
adc_vsys = None


# --- display fallback ------------------------------------------------------------
class NullLCD:
    """Stands in for the display if it cannot be initialised (console only)."""
    width = W
    height = H
    poll = None

    def fill(self, *a):
        pass

    def fill_rect(self, *a):
        pass

    def text(self, *a):
        pass

    def line(self, *a):
        pass

    def hline(self, *a):
        pass

    def vline(self, *a):
        pass

    def rect(self, *a):
        pass

    def poly(self, *a):
        pass

    def show(self, *a):
        pass

    def backlight(self, *a):
        pass

    def spi_baudrate(self):
        return 0


# --- buttons -------------------------------------------------------------------
class Button:
    def __init__(self, pin_no, name):
        self.name = name
        self.pin = Pin(pin_no, Pin.IN, Pin.PULL_UP)
        self.raw_edges = 0
        self._stable = self.pin.value()
        self._cand = self._stable
        self._since = time.ticks_ms()
        self.pin.irq(self._irq, Pin.IRQ_FALLING | Pin.IRQ_RISING)

    def _irq(self, _pin):
        self.raw_edges += 1

    def update(self):
        """Debounce (DEBOUNCE_MS). Returns PRESSED, RELEASED or None."""
        v = self.pin.value()
        now = time.ticks_ms()
        if v != self._cand:
            self._cand = v
            self._since = now
        elif v != self._stable and time.ticks_diff(now, self._since) >= C.DEBOUNCE_MS:
            self._stable = v
            return PRESSED if v == 0 else RELEASED
        return None

    def down(self):
        return self._stable == 0


# --- helpers -------------------------------------------------------------------
def poll_sensors():
    """Read both sensors. Also the poll hook of the display (lcd.poll), so the
    sensors are read before and between the bands of every SPI transfer."""
    if imu is not None:
        imu.poll()
    if lidar is not None:
        lidar.poll()


def pause(ms):
    """Wait while keeping the UART buffers empty and the buttons debounced."""
    t0 = time.ticks_ms()
    while time.ticks_diff(time.ticks_ms(), t0) < ms:
        poll_sensors()
        green.update()
        red.update()
        time.sleep_ms(5)


def wait_press(timeout_ms=None, live=None, period_ms=250):
    """Wait for a button press. Returns 'green', 'red' or None (timeout)."""
    t0 = time.ticks_ms()
    next_live = t0
    while True:
        poll_sensors()
        if green.update() == PRESSED:
            return "green"
        if red.update() == PRESSED:
            return "red"
        now = time.ticks_ms()
        if live is not None and time.ticks_diff(now, next_live) >= 0:
            live()
            next_live = time.ticks_add(now, period_ms)
        if timeout_ms is not None and time.ticks_diff(now, t0) >= timeout_ms:
            return None
        time.sleep_ms(2)


def wrap(s, width=19):
    lines = []
    cur = ""
    for word in s.split():
        if not cur:
            cur = word
        elif len(cur) + 1 + len(word) <= width:
            cur += " " + word
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


def page(title, lines=(), colours=None, footer=None, footer_colour=YELLOW, show=True):
    """Title bar plus up to 9 lines of scale-2 text (max. 19 characters each)."""
    lcd.fill(BLACK)
    lcd.fill_rect(0, 0, W, 26, DARK_GREY)
    gfx.text(lcd, title, 6, 5, WHITE, 2)
    y = 34
    for i, s in enumerate(lines):
        c = WHITE
        if colours is not None and i < len(colours) and colours[i] is not None:
            c = colours[i]
        gfx.text(lcd, s, 6, y, c, 2)
        y += 20
    if footer:
        gfx.text(lcd, footer, 6, H - 22, footer_colour, 2)
    if show:
        lcd.show()


def record(group, name, status, detail="", hint=""):
    results.append((group, name, status, detail, hint))
    print("[{}] {} {}: {}".format(status, group, name, detail))
    if hint and status != PASS:
        print("       hint: " + hint)


def result(group, name, status, detail="", hint="", ms=None):
    """Record a result and show it on the display."""
    record(group, name, status, detail, hint)
    lcd.fill(BLACK)
    lcd.fill_rect(0, 0, W, 26, DARK_GREY)
    gfx.text(lcd, TITLES[group - 1], 6, 5, WHITE, 2)
    gfx.text(lcd, name, 6, 34, WHITE, 2)
    y = 56
    for s in wrap(detail)[:3]:
        gfx.text(lcd, s, 6, y, GREY, 2)
        y += 20
    gfx.text_centered(lcd, status, 122, _COLOUR[status], 4, W)
    if hint and status != PASS:
        y = 162
        for s in wrap(hint, 38)[:7]:
            lcd.text(s, 6, y, YELLOW)
            y += 10
    lcd.show()
    if ms is None:
        ms = 1500 if status == PASS else 5000
    wait_press(ms)        # any button skips the pause


def wrap_cd(d):
    """Wrap an angle difference in centidegrees to -18000 .. 17999."""
    return (d + 18000) % 36000 - 18000


def in_band(f, bands):
    for lo, hi in bands:
        if lo <= f <= hi:
            return True
    return False


class RateMeter:
    """Frames per second of a reader, updated about once per second."""

    def __init__(self, reader):
        self.r = reader
        self.t = time.ticks_ms()
        self.f = reader.frames
        self.rate = 0.0

    def update(self):
        now = time.ticks_ms()
        dt = time.ticks_diff(now, self.t)
        if self.r.frames < self.f:
            self.f = self.r.frames
            self.t = now
        elif dt >= 1000:
            self.rate = (self.r.frames - self.f) * 1000 / dt
            self.f = self.r.frames
            self.t = now
        return self.rate


def measure(reader, ms):
    """Count frames for ms milliseconds. Returns (rate_hz, frames, errors)."""
    poll_sensors()
    f0 = reader.frames
    e0 = reader.errors
    t0 = time.ticks_ms()
    while time.ticks_diff(time.ticks_ms(), t0) < ms:
        poll_sensors()
        time.sleep_ms(2)
    poll_sensors()
    dt = time.ticks_diff(time.ticks_ms(), t0)
    frames = reader.frames - f0
    return frames * 1000 / dt, frames, reader.errors - e0


def wait_first_frame(reader, ms):
    """Wait up to ms for a valid frame. Returns the waiting time or None."""
    t0 = time.ticks_ms()
    f0 = reader.frames
    while time.ticks_diff(time.ticks_ms(), t0) < ms:
        poll_sensors()
        if reader.frames > f0:
            return time.ticks_diff(time.ticks_ms(), t0)
        time.sleep_ms(2)
    return None


def rate_status(rate, errors, frames, lost=0):
    if not C.PERF_FRAMES_MIN <= rate <= C.PERF_FRAMES_MAX:
        return FAIL
    total = frames + errors
    if lost or (total and errors / total >= C.PERF_CHECKSUM_ERR_MAX):
        return WARN
    return PASS


# --- 1 display -------------------------------------------------------------------
def test_display(init_error):
    g = 1
    if init_error is not None:
        result(g, "init", FAIL, repr(init_error),
               "Display could not be initialised. Check SPI wiring GP8-GP13, "
               "3.3 V supply and the module cable.")
        return False

    baud = lcd.spi_baudrate()
    print("  " + str(lcd.spi))
    ok = in_band(baud, C.SPI_ALLOWED_BANDS)
    result(g, "SPI clock", PASS if ok else FAIL,
           "{:.2f} MHz, peri {:.0f} MHz".format(baud / 1e6, C.PERI_FREQ / 1e6),
           "" if ok else "Outside the E4 bands: harmonics may reach the aviation "
           "band. Check LCD_SPI_BAUD and PERI_FREQ (must be 150 MHz, "
           "MicroPython default 48 MHz gives only 24 MHz).")

    # Backlight ramp
    page(TITLES[0], ["Backlight ramp", "0 -> 100 %"])
    lcd.fill_rect(20, 90, W - 40, 110, WHITE)
    lcd.show()
    for p in range(0, 101, 2):
        lcd.backlight(p)
        pause(40)
    lcd.backlight(100)

    # Full-screen colours
    for name, col in (("red", RED), ("green", GREEN), ("blue", rgb(0, 0, 255)),
                      ("white", WHITE), ("black", BLACK)):
        print("  full screen " + name)
        lcd.fill(col)
        lcd.show()
        pause(C.HWTEST_COLOUR_MS)

    # Border, grid and orientation
    lcd.fill(BLACK)
    for x in range(20, W, 20):
        lcd.vline(x, 0, H, DARK_GREY)
    for y in range(20, H, 20):
        lcd.hline(0, y, W, DARK_GREY)
    lcd.line(0, 0, W - 1, H - 1, GREY)
    lcd.line(W - 1, 0, 0, H - 1, GREY)
    lcd.rect(0, 0, W, H, WHITE)            # 1 pixel on the outermost rows/columns
    gfx.text_centered(lcd, "TOP", 8, YELLOW, 2, W)
    gfx.text(lcd, "L", 8, H // 2 - 8, YELLOW, 2)
    gfx.text(lcd, "R", W - 24, H // 2 - 8, YELLOW, 2)
    gfx.text_centered(lcd, "BOTTOM", H - 24, YELLOW, 2, W)
    lcd.show()
    pause(5000)

    # Checkerboard
    lcd.fill(BLACK)
    for y in range(0, H, 10):
        for x in range((y // 10) % 2 * 10, W, 20):
            lcd.fill_rect(x, y, 10, 10, WHITE)
    lcd.show()
    pause(3000)

    # Colour gradients: red and blue must not be swapped
    lcd.fill(BLACK)
    gfx.text(lcd, "R=red G=grn B=blue", 6, 6, WHITE, 2)
    for i in range(3):
        y0 = 32 + i * 68
        for x in range(32, W):
            v = (x - 32) * 255 // (W - 33)
            c = rgb(v, 0, 0) if i == 0 else rgb(0, v, 0) if i == 1 else rgb(0, 0, v)
            lcd.vline(x, y0, 58, c)
        gfx.text(lcd, "RGB"[i], 8, y0 + 21, WHITE, 2)
    lcd.show()
    pause(4000)

    page(TITLES[0], ["Did you see:", "- clean colours", "- no dead pixels",
                     "- white border on", "  all 4 sides", "- TOP at the top",
                     "- R/G/B bars right", "- smooth ramp"],
         footer="GREEN=yes  RED=no")
    ans = wait_press(C.HWTEST_CONFIRM_TIMEOUT_MS)
    if ans == "green":
        result(g, "picture", PASS, "confirmed")
    elif ans == "red":
        result(g, "picture", FAIL, "not confirmed",
               "Upside down: LCD_MADCTL = 0xB0. Mirrored: 0x30 or 0xF0. "
               "Red/blue swapped: LCD_BGR = True. Negative colours: "
               "LCD_INVERT = False. Dark: BL wire GP13. Stripes or noise: "
               "SPI wires, try a lower clock.")
    else:
        result(g, "picture", WARN, "no answer",
               "No button pressed within 60 s. See test 2.")
    return True


# --- 2 buttons -------------------------------------------------------------------
def test_buttons():
    g = 2
    for btn, other, colour in ((red, green, RED), (green, red, GREEN)):
        name = btn.name
        if btn.down():
            result(g, name, FAIL, "low without press",
                   "Input reads pressed at rest: short to GND, or the wire is "
                   "on the NC lug instead of NO.")
            continue
        page(TITLES[1], ["Press " + name, "and release it."], [colour, None],
             footer="timeout 10 s", footer_colour=GREY)
        btn.raw_edges = 0
        t0 = time.ticks_ms()
        pressed = False
        status = FAIL
        detail = ""
        hint = ""
        while True:
            poll_sensors()
            e = btn.update()
            o = other.update()
            if o == PRESSED and not pressed:
                detail = other.name + " pressed instead"
                hint = "Wrong button, or wires GP14 (green) / GP15 (red) swapped."
                break
            if e == PRESSED:
                pressed = True
                t0 = time.ticks_ms()
                page(TITLES[1], [name + " pressed"], [colour])
            elif e == RELEASED and pressed:
                edges = btn.raw_edges
                page(TITLES[1], [name + " pressed", "released"], [colour, WHITE])
                status = PASS if edges <= 10 else WARN
                detail = "raw edges {} (ideal 2)".format(edges)
                if status == WARN:
                    hint = "Contacts bounce a lot: check the RC filter (C3/C4 100 nF)."
                pause(500)
                break
            if time.ticks_diff(time.ticks_ms(), t0) > C.HWTEST_BUTTON_TIMEOUT_MS:
                if pressed:
                    detail = "not released"
                    hint = "Button stuck or input held low."
                else:
                    detail = "no press"
                    hint = ("Check the wire, pull-up R3/R4 and the button lugs "
                            "(C and NO).")
                break
            time.sleep_ms(2)
        result(g, name, status, detail, hint)
    return True


# --- 3 supply voltages -------------------------------------------------------------
def read_volts(adc, divider, cal, n=64):
    total = 0
    for _ in range(n):
        total += adc.read_u16()
    return total / n / 65535 * C.ADC_VREF * divider * cal


def test_supply():
    g = 3
    page(TITLES[2], ["Measuring..."])
    u_l = read_volts(adc_ulidar, C.ULIDAR_DIVIDER, C.ULIDAR_CAL)
    u_s = read_volts(adc_vsys, C.VSYS_DIVIDER, C.VSYS_CAL)
    poll_sensors()
    lidar_on = lidar.frames > 0

    detail = "{:.2f} V ({}-{})".format(u_l, C.ULIDAR_TEST_MIN, C.ULIDAR_TEST_MAX)
    hint = ""
    if C.ULIDAR_TEST_MIN <= u_l <= C.ULIDAR_TEST_MAX:
        st = PASS
    else:
        st = FAIL
        if u_l > C.ULIDAR_TEST_MAX:
            hint = ("TOO HIGH. Do NOT connect the LIDAR (no over-voltage "
                    "protection). Set the step-up trimmer to 9.0 V.")
            if lidar_on:
                hint = "DISCONNECT THE LIDAR NOW! " + hint
        elif u_l < 1.0:
            hint = ("No voltage: PTC F1, step-up input (pin 40/38), FB1, "
                    "divider R5/R6.")
        else:
            hint = ("Too low: set the step-up trimmer to 9.0 V. If a multimeter "
                    "shows 9.0 V, correct ULIDAR_CAL in config.py.")
    if lidar_on and u_l > C.ULIDAR_ALARM_HIGH:
        # Same limit as the application alarm. Blocks until acknowledged.
        print("!!! LIDAR OVER-VOLTAGE {:.2f} V - DISCONNECT THE LIDAR !!!".format(u_l))
        lcd.fill(RED)
        gfx.text_centered(lcd, "LIDAR VOLTAGE", 24, WHITE, 3, W)
        gfx.text_centered(lcd, "{:.1f} V".format(u_l), 64, WHITE, 4, W)
        gfx.text_centered(lcd, "DISCONNECT", 120, WHITE, 3, W)
        gfx.text_centered(lcd, "THE LIDAR NOW", 150, WHITE, 3, W)
        gfx.text_centered(lcd, "then press GREEN", 204, WHITE, 2, W)
        lcd.show()
        while wait_press(None) != "green":
            pass
    result(g, "U_LIDAR", st, detail + (" LIDAR on" if lidar_on else ""), hint)
    supply_ok = st == PASS

    detail = "{:.2f} V ({}-{})".format(u_s, C.VSYS_MIN, C.VSYS_MAX)
    if C.VSYS_MIN <= u_s <= C.VSYS_MAX:
        result(g, "VSYS", PASS, detail)
    elif u_s < C.VSYS_MIN:
        result(g, "VSYS", FAIL, detail,
               "Too low: weak power bank or thin USB cable (VSYS = VBUS minus "
               "the Schottky diode).")
    else:
        result(g, "VSYS", FAIL, detail,
               "Too high: check the measurement and VSYS_CAL.")
    return supply_ok


# --- 4 IMU BNO085 ------------------------------------------------------------------
def imu_lines():
    a = math.sqrt(imu.ax_mg * imu.ax_mg + imu.ay_mg * imu.ay_mg
                  + imu.az_mg * imu.az_mg) / 1000
    return ["roll  {:+8.2f}".format(imu.roll_cd / 100),
            "pitch {:+8.2f}".format(imu.pitch_cd / 100),
            "yaw   {:+8.2f}".format(imu.yaw_cd / 100),
            "a {:+.2f} {:+.2f} {:+.2f}".format(imu.ax_mg / 1000, imu.ay_mg / 1000,
                                             imu.az_mg / 1000),
            "|a| {:6.3f} g  A{}".format(a, imu.accuracy)]


def collect_imu(ms):
    """Average roll/pitch and |a| over ms. Returns a dict (None if no frames)."""
    n = 0
    ref_r = ref_p = None
    sr = sp = 0
    sa = 0.0
    rmin = rmax = pmin = pmax = 0
    t0 = time.ticks_ms()
    while time.ticks_diff(time.ticks_ms(), t0) < ms:
        lidar.poll()
        if imu.poll():
            if ref_r is None:
                ref_r = imu.roll_cd
                ref_p = imu.pitch_cd
            dr = wrap_cd(imu.roll_cd - ref_r)
            dp = wrap_cd(imu.pitch_cd - ref_p)
            sr += dr
            sp += dp
            rmin = min(rmin, dr)
            rmax = max(rmax, dr)
            pmin = min(pmin, dp)
            pmax = max(pmax, dp)
            sa += math.sqrt(imu.ax_mg * imu.ax_mg + imu.ay_mg * imu.ay_mg
                            + imu.az_mg * imu.az_mg)
            n += 1
        time.sleep_ms(2)
    if n == 0:
        return None
    return {"roll": ref_r + sr / n, "pitch": ref_p + sp / n, "a": sa / n / 1000,
            "pp_roll": (rmax - rmin) / 100, "pp_pitch": (pmax - pmin) / 100, "n": n}


def test_imu():
    g = 4
    page(TITLES[3], ["Reset BNO085,", "waiting for I2C", "reports..."])
    imu.flush()
    imu.reset_stats()
    imu.hardware_reset()
    dt = wait_first_frame(imu, C.HWTEST_IMU_START_MS)
    if dt is None:
        if imu.errors:
            result(g, "reports", FAIL, "{} I2C errors".format(imu.errors),
                   "Bus errors: BNO SDA -> GP20, SCL -> GP21 (swapped?), "
                   "3V3 and GND, I2C address 0x4B (AD0).")
        else:
            result(g, "reports", FAIL, "no reports",
                   "Check PS0 = PS1 = GND (I2C mode), INT -> GP19, RST -> GP18.")
        return False
    result(g, "reports", PASS, "first report after {} ms".format(dt))

    lost0 = imu.lost
    rate, frames, errors = measure(imu, 2000)
    lost = imu.lost - lost0
    st = rate_status(rate, errors, frames, lost)
    result(g, "frame rate", st,
           "{:.1f} Hz, err {}, lost {}".format(rate, errors, lost),
           "Expected 100 Hz without errors. Check SDA/SCL (GP20/GP21) and INT (GP19).")
    if st == FAIL:
        return False

    meter = RateMeter(imu)

    def live(prompt):
        def draw():
            meter.update()
            page(TITLES[3], imu_lines() + prompt,
                 footer="{:.0f} Hz".format(meter.rate), footer_colour=GREY)
        return draw

    wait_press(None, live(["Keep still, then", "press GREEN"]))
    s0 = collect_imu(1000)
    if s0 is None:
        result(g, "at rest", FAIL, "frames stopped", "IMU stream interrupted.")
        return False
    ok = 0.90 <= s0["a"] <= 1.10
    result(g, "at rest", PASS if ok else FAIL,
           "|a| {:.3f} g, noise {:.2f}/{:.2f} deg".format(
               s0["a"], s0["pp_roll"], s0["pp_pitch"]),
           "Expected 1 g at rest. Was the unit moved? Check the report decoding.")

    wait_press(None, live(["Turn ~20 deg RIGHT", "like a steering",
                           "wheel, press GREEN"]), 300)
    s1 = collect_imu(500)
    wait_press(None, live(["Level, then tilt", "TOP EDGE AWAY ~20", "deg, press GREEN"]), 300)
    s2 = collect_imu(500)
    if s1 is None or s2 is None:
        result(g, "tilt", FAIL, "frames stopped", "IMU stream interrupted.")
        return False

    def change(s):
        dr = wrap_cd(int(s["roll"] - s0["roll"])) / 100
        dp = wrap_cd(int(s["pitch"] - s0["pitch"])) / 100
        return ("roll", dr) if abs(dr) >= abs(dp) else ("pitch", dp)

    ax1, d1 = change(s1)
    ax2, d2 = change(s2)
    ok = abs(d1) > 10 and abs(d2) > 10 and ax1 != ax2
    result(g, "tilt", PASS if ok else FAIL,
           "wheel: {} {:+.1f}, top away: {} {:+.1f}".format(ax1, d1, ax2, d2),
           "Each tilt must change one angle by more than 10 deg, and the two "
           "tilts must change different angles. Tilt about 20 deg and hold "
           "still while pressing.")
    print("  axis mapping for step 2: steering wheel right -> {} {:+.1f} deg, "
          "top edge away -> {} {:+.1f} deg".format(ax1, d1, ax2, d2))
    print("  IMU: {} sensor restarts, {} Set Feature rounds, up to {} packets per poll".format(
        imu.resets, imu.enables, imu.peak_packets))
    return True


# --- 5 LIDAR TF02-Pro ----------------------------------------------------------------
def lidar_lines():
    return ["dist  {:5d} cm".format(lidar.dist_cm),
            "str   {:5d}".format(lidar.strength),
            "temp  {:5.1f} C".format(lidar.temp_c()),
            "state " + tf02pro.STATUS_TEXT[lidar.status()]]


def collect_lidar(ms):
    """Collect frames for ms. Returns (n, valid distances, strengths, status counts)."""
    dists = []
    strengths = []
    counts = [0, 0, 0]
    n = 0
    t0 = time.ticks_ms()
    while time.ticks_diff(time.ticks_ms(), t0) < ms:
        imu.poll()
        if lidar.poll():
            n += 1
            st = lidar.status()
            counts[st] += 1
            if st == tf02pro.OK:
                dists.append(lidar.dist_cm)
                strengths.append(lidar.strength)
        time.sleep_ms(2)
    return n, dists, strengths, counts


def median(values):
    v = sorted(values)
    return v[len(v) // 2]


def test_lidar(supply_ok):
    g = 5
    if not supply_ok:
        result(g, "LIDAR", SKIP, "supply test not passed",
               "Fix the 9 V supply first. Do NOT connect the LIDAR.")
        return False

    lidar.flush()
    lidar.reset_stats()
    if wait_first_frame(lidar, 500) is None:
        page(TITLES[4], ["Connect LIDAR now.", "Safest: USB off,", "connect, restart",
                         "and hold GREEN at", "start (skips 1+2)."],
             footer="GREEN=go RED=skip")
        if wait_press(None) == "red":
            result(g, "LIDAR", SKIP, "skipped by user")
            return False
        page(TITLES[4], ["Waiting for", "frames..."])
        lidar.flush()
        lidar.reset_stats()
        if wait_first_frame(lidar, 3000) is None:
            if lidar.errors:
                result(g, "frames", FAIL, "{} checksum errors".format(lidar.errors),
                       "Bytes arrive but no valid frame: baud rate 115200? "
                       "Noise on the cable, shield connected on the device side?")
            else:
                result(g, "frames", FAIL, "no data on GP1",
                       "Check the M8 pinout (1 +9 V, 2 RX, 3 GND, 4 TX), RX/TX "
                       "swapped?, R1/R2, LIDAR plug locked.")
            return False
    result(g, "frames", PASS, "valid frames on UART0")

    rate, frames, errors = measure(lidar, 2000)
    st = rate_status(rate, errors, frames)
    result(g, "frame rate", st, "{:.1f} Hz, err {}".format(rate, errors),
           "Expected 100 Hz without errors. Check the cable and its shield.")
    if st == FAIL:
        return False

    t = lidar.temp_c()
    ok = C.LIDAR_TEMP_MIN_C <= t <= C.LIDAR_TEMP_MAX_C
    result(g, "temperature", PASS if ok else FAIL, "{:.1f} C".format(t),
           "Outside -20 ... 60 C: sensor out of its operating range.")

    meter = RateMeter(lidar)

    def live(prompt):
        def draw():
            meter.update()
            page(TITLES[4], lidar_lines() + [""] + prompt,
                 footer="{:.0f} Hz   RED=skip".format(meter.rate), footer_colour=GREY)
        return draw

    for target in (50, 100):
        name = "{} cm".format(target)
        if wait_press(None, live(["Flat target {} cm".format(target),
                                  "from the lens, then", "press GREEN"])) == "red":
            result(g, name, SKIP, "skipped by user")
            continue
        n, dists, strengths, counts = collect_lidar(500)
        if n == 0:
            result(g, name, FAIL, "frames stopped", "LIDAR stream interrupted.")
            continue
        if len(dists) < 0.8 * n:
            result(g, name, FAIL,
                   "valid {} of {} (no echo {}, overexp. {})".format(
                       len(dists), n, counts[tf02pro.NO_ECHO],
                       counts[tf02pro.OVEREXPOSED]),
                   "Signal strength outside the valid range. Target too small "
                   "or too dark? Lens clean?")
            continue
        d = median(dists)
        err = d - target
        ok = abs(err) <= 5
        result(g, name, PASS if ok else FAIL,
               "{} cm (err {:+d}), str {}".format(d, err, median(strengths)),
               "More than 5 cm off: measure from the lens surface, target flat "
               "and perpendicular to the beam.")

    if wait_press(None, live(["Point at the sky", "or cover the lens,", "press GREEN"])) == "red":
        result(g, "no echo", SKIP, "skipped by user")
        return True
    n, dists, strengths, counts = collect_lidar(1000)
    no_echo = counts[tf02pro.NO_ECHO] + counts[tf02pro.OVEREXPOSED]
    if n < 0.8 * C.LIDAR_FRAME_RATE_HZ:
        result(g, "no echo", FAIL, "only {} frames in 1 s".format(n),
               "Frames must keep coming without an echo; otherwise the "
               "application would report LIDAR FAILURE.")
    elif no_echo >= 0.8 * n:
        result(g, "no echo", PASS,
               "recognised in {} of {} frames".format(no_echo, n))
    else:
        result(g, "no echo", FAIL,
               "echo in {} of {} frames".format(n - no_echo, n),
               "Cover the lens completely or point at the open sky.")
    return True


# --- 6 performance ---------------------------------------------------------------------
DIGITS = 0
HORIZON = 1
DIG_Y0 = 46
DIG_Y1 = 196


def draw_status_bar(status):
    lcd.fill_rect(0, 0, W, 26, DARK_GREY)
    lcd.text(status, 6, 9, WHITE)
    lcd.show(0, 26)


def draw_digits():
    lcd.fill_rect(0, DIG_Y0, W, DIG_Y1 - DIG_Y0, BLACK)
    if lidar.status() == tf02pro.OK:
        s = ("    " + str(lidar.dist_cm))[-4:]
        colour = WHITE
    else:
        s = "----"
        colour = GREY
    gfx.seg_text(lcd, s, 22, DIG_Y0 + 20, 52, 110, 12, 10, colour)
    gfx.text(lcd, "cm", 270, DIG_Y0 + 114, colour, 2)
    lcd.show(DIG_Y0, DIG_Y1)


def draw_horizon(status):
    gfx.horizon(lcd, imu.roll_cd / 100, imu.pitch_cd / 100, W // 2, H // 2, 3,
                SKY, GROUND, WHITE)
    poll_sensors()          # fill and polygon take a while: read the sensors in between
    gfx.aircraft_symbol(lcd, W // 2, H // 2, YELLOW)
    lcd.fill_rect(0, 0, W, 14, BLACK)
    lcd.text(status, 4, 3, WHITE)
    lcd.show()


def run_view(kind, seconds, readers):
    """Redraw one view as fast as possible (worst case) for 'seconds'.

    Returns (updates_per_s_min, updates_per_s_mean, max_gap_ms, sensor windows)
    or None if aborted with RED. Sensor windows: per reader [min, max, sum, count]
    of frames per second. Lost IMU reports are printed on the console as soon
    as they are seen, with the longest IMU read interval before them.
    """
    gc.collect()
    name = "P5 main view" if kind == DIGITS else "P6 horizon"
    events = imu.loss_events
    lost = imu.lost
    windows = [[None, None, 0.0, 0] for _ in readers]
    upd_min = None
    upd_total = 0
    upd_win = 0
    max_gap = 0
    status = "measuring ..."
    if kind == DIGITS:
        lcd.fill(BLACK)
        gfx.text_centered(lcd, "P5 main view", DIG_Y1 + 14, GREY, 2, W)
        lcd.show()
        draw_status_bar(status)
    # Start the frame counts and the clock together, after a fresh read: what
    # arrived during the preparation (gc.collect, clearing the screen) must not
    # count in the first second (hwtest 20 Dec 2026: 109 frames/s in one window).
    for r in readers:
        r.poll()
    last_frames = [r.frames for r in readers]
    t_start = time.ticks_ms()
    t_win = t_start
    last_us = time.ticks_us()
    first = True
    while time.ticks_diff(time.ticks_ms(), t_start) < seconds * 1000:
        for r in readers:
            r.poll()
        if imu.loss_events != events:
            print("  {} at {:.1f} s: {} IMU reports lost, longest read interval "
                  "before: {} ms".format(name, time.ticks_diff(time.ticks_ms(), t_start) / 1000,
                                         imu.lost - lost, imu.loss_gap))
            events = imu.loss_events
            lost = imu.lost
        if kind == DIGITS:
            draw_digits()
        else:
            draw_horizon(status)
        now_us = time.ticks_us()
        gap = time.ticks_diff(now_us, last_us) // 1000
        last_us = now_us
        if first:
            first = False
        elif gap > max_gap:
            max_gap = gap
        upd_total += 1
        upd_win += 1
        green.update()
        if red.update() == PRESSED:
            return None
        now = time.ticks_ms()
        dt = time.ticks_diff(now, t_win)
        if dt >= 1000:
            rates = []
            for i, r in enumerate(readers):
                rate = (r.frames - last_frames[i]) * 1000 / dt
                last_frames[i] = r.frames
                w = windows[i]
                w[0] = rate if w[0] is None or rate < w[0] else w[0]
                w[1] = rate if w[1] is None or rate > w[1] else w[1]
                w[2] += rate
                w[3] += 1
                rates.append(rate)
            ur = upd_win * 1000 / dt
            upd_win = 0
            t_win = now
            upd_min = ur if upd_min is None or ur < upd_min else upd_min
            status = "{:.1f} upd/s  LIDAR {:.0f}  IMU {:.0f} /s".format(ur, rates[0], rates[1])
            if kind == DIGITS:
                draw_status_bar(status)
    elapsed = time.ticks_diff(time.ticks_ms(), t_start)
    return upd_min or 0.0, upd_total * 1000 / elapsed, max_gap, windows


def merge(a, b):
    """Merge two per-second window lists [min, max, sum, count]."""
    out = []
    for wa, wb in zip(a, b):  # noqa: B905 (no strict= in MicroPython)
        mins = [v for v in (wa[0], wb[0]) if v is not None]
        maxs = [v for v in (wa[1], wb[1]) if v is not None]
        out.append([min(mins) if mins else 0.0, max(maxs) if maxs else 0.0,
                    wa[2] + wb[2], wa[3] + wb[3]])
    return out


def test_performance():
    g = 6
    secs = C.HWTEST_PERF_SECONDS
    page(TITLES[5], ["Stress test:", "main view and", "horizon, {} s each.".format(secs),
                     "Point the LIDAR at", "a target, move the", "unit now and then.",
                     "RED aborts."],
         footer="GREEN=go  RED=skip")
    if wait_press(None) == "red":
        result(g, "stress test", SKIP, "skipped by user")
        return False

    readers = (lidar, imu)
    for r in readers:
        r.poll()
        r.reset_stats()
    mem0 = gc.mem_free()

    d = run_view(DIGITS, secs, readers)
    if d is None:
        result(g, "stress test", SKIP, "aborted by user")
        return False
    h = run_view(HORIZON, secs, readers)
    if h is None:
        result(g, "stress test", SKIP, "aborted by user")
        return False
    # Take every counter now: the result screens below take a while to draw and
    # keep reading the sensors, which must not count against the stress test.
    counts = [(r.frames, r.errors) for r in readers]
    lidar_peak = lidar.peak_fill
    imu_lost = imu.lost
    imu_events = imu.loss_events
    imu_burst = imu.max_burst
    imu_gap = imu.poll_gap_max
    print("  free memory: {} bytes before, {} after".format(mem0, gc.mem_free()))
    print("  IMU: up to {} packets per poll, {} sensor restarts, longest read interval "
          "{} ms, {} reports lost in {} gaps (largest {})".format(
              imu.peak_packets, imu.resets, imu_gap, imu_lost, imu_events, imu_burst))

    win = merge(d[3], h[3])
    names = ("P1 LIDAR frames", "P2 IMU frames")
    for i, r in enumerate(readers):
        w = win[i]
        mean = w[2] / w[3] if w[3] else 0.0
        ok = w[3] > 0 and C.PERF_FRAMES_MIN <= w[0] and w[1] <= C.PERF_FRAMES_MAX
        detail = "min {:.0f} max {:.0f} mean {:.1f}/s".format(w[0], w[1], mean)
        hint = ("Every 1 s window needs {}-{} frames. Fewer: the main loop does "
                "not keep up.".format(C.PERF_FRAMES_MIN, C.PERF_FRAMES_MAX))
        if r is imu:
            ok = ok and imu_lost == 0
            detail += ", lost {}".format(imu_lost)
            if imu_lost:
                detail += " ({}x, max {})".format(imu_events, imu_burst)
                hint += " Lost reports: the IMU was read too rarely, see the console."
        result(g, names[i], PASS if ok else FAIL, detail, hint, 2500)

    ok = imu_gap <= C.PERF_POLL_GAP_MAX_MS
    result(g, "P2 IMU read gap", PASS if ok else WARN,
           "longest {} ms (limit {} ms)".format(imu_gap, C.PERF_POLL_GAP_MAX_MS),
           "The IMU was left unread for too long. The BNO085 buffers only a few "
           "packets and drops reports when it is full. Read the sensors during "
           "long drawing steps (lcd.poll).", 2500)

    parts = []
    ok = True
    for label, (frames, errors) in zip(("L", "I"), counts):  # noqa: B905
        total = frames + errors
        share = errors / total if total else 1.0
        ok = ok and share < C.PERF_CHECKSUM_ERR_MAX
        parts.append("{} {:.2f} %".format(label, share * 100))
    result(g, "P3 errors", PASS if ok else FAIL, ", ".join(parts),
           "Limit 0.1 %. LIDAR: bytes lost (buffer overflow) or noise. "
           "IMU: I2C bus errors.", 2500)

    limit = int(C.UART_RXBUF * C.PERF_RXBUF_FILL_MAX)
    ok = lidar_peak < limit
    result(g, "P4 UART buffer", PASS if ok else FAIL,
           "LIDAR {} B (limit {} B), IMU on I2C".format(lidar_peak, limit),
           "The main loop leaves the LIDAR UART alone for too long.", 2500)

    ok = d[0] >= C.PERF_DIGITS_RATE_MIN and d[2] <= C.PERF_DIGITS_GAP_MAX_MS
    result(g, "P5 main view", PASS if ok else FAIL,
           "min {:.1f}/s mean {:.1f}/s gap {} ms".format(d[0], d[1], d[2]),
           "Needs >= {}/s and no gap > {} ms. Draw less, see the implementation "
           "rules in the README.".format(C.PERF_DIGITS_RATE_MIN,
                                          C.PERF_DIGITS_GAP_MAX_MS), 2500)

    ok = h[0] >= C.PERF_HORIZON_RATE_MIN and h[2] <= C.PERF_HORIZON_GAP_MAX_MS
    result(g, "P6 horizon", PASS if ok else FAIL,
           "min {:.1f}/s mean {:.1f}/s gap {} ms".format(h[0], h[1], h[2]),
           "Needs >= {}/s and no gap > {} ms.".format(C.PERF_HORIZON_RATE_MIN,
                                                     C.PERF_HORIZON_GAP_MAX_MS), 2500)
    return True


# --- 7 summary -------------------------------------------------------------------------
def group_status(g):
    worst = None
    for grp, _n, st, _d, _h in results:
        if grp == g and (worst is None or _RANK[st] > _RANK[worst]):
            worst = st
    return worst or SKIP


def summary():
    print()
    print("=" * 60)
    print("SUMMARY  UL-LIDAR hardware test, firmware " + C.FIRMWARE_VERSION)
    print("=" * 60)
    for grp, name, st, detail, _hint in results:
        print("{} {:<12} {:<20} {}  {}".format(grp, GROUPS[grp - 1], name, st, detail))
    print("=" * 60)

    lines = []
    colours = []
    n_fail = n_warn = 0
    for g in range(1, 7):
        st = group_status(g)
        n_fail += st == FAIL
        n_warn += st == WARN
        lines.append("{} {:<12} {}".format(g, GROUPS[g - 1], st))
        colours.append(_COLOUR[st])
    if n_fail == 0 and n_warn == 0:
        verdict = "ALL PASSED"
        vc = GREEN
    else:
        verdict = "{} FAIL, {} WARN".format(n_fail, n_warn)
        vc = RED if n_fail else YELLOW
    lines += ["", verdict]
    colours += [None, vc]
    page("7 SUMMARY", lines, colours, footer="details: console", footer_colour=GREY)
    print(verdict)


# --- main ------------------------------------------------------------------------------
def run(group, fn, *args):
    try:
        return fn(*args)
    except Exception as e:
        print("Exception in test {}:".format(group))
        sys.print_exception(e)
        result(group, "exception", FAIL, repr(e),
               "Software error in the test script, see the serial console.")
        return False


def main():
    global lcd, green, red, lidar, imu, adc_ulidar, adc_vsys
    # Must come before any UART or SPI is created: both take their clock from
    # the peripheral clock (see PERI_FREQ in config.py).
    machine.freq(C.CPU_FREQ, C.PERI_FREQ)
    print()
    print("UL-LIDAR hardware test, firmware " + C.FIRMWARE_VERSION)
    print("  " + str(os.uname()))
    print("  CPU {} MHz, free memory {} bytes, reset cause {}".format(
        machine.freq() // 1_000_000, gc.mem_free(), machine.reset_cause()))

    green = Button(C.BTN_GREEN_PIN, "GREEN")
    red = Button(C.BTN_RED_PIN, "RED")
    adc_ulidar = ADC(Pin(C.ADC_ULIDAR_PIN))
    adc_vsys = ADC(Pin(C.ADC_VSYS_PIN))
    uart_l = UART(C.LIDAR_UART_ID, baudrate=C.LIDAR_BAUD, tx=Pin(C.LIDAR_TX_PIN),
                  rx=Pin(C.LIDAR_RX_PIN), rxbuf=C.UART_RXBUF, timeout=0)
    lidar = TF02Pro(uart_l, C.LIDAR_STRENGTH_MIN, C.LIDAR_STRENGTH_OVEREXPOSED,
                    C.LIDAR_DIST_NO_ECHO_CM)
    i2c_i = I2C(C.IMU_I2C_ID, sda=Pin(C.IMU_SDA_PIN), scl=Pin(C.IMU_SCL_PIN),
                freq=C.IMU_I2C_FREQ)
    imu = BNO085SHTP(i2c_i, C.IMU_I2C_ADDR, Pin(C.IMU_INT_PIN, Pin.IN, Pin.PULL_UP),
                     Pin(C.IMU_RST_PIN, Pin.OUT, value=1), C.IMU_REPORT_INTERVAL_US)

    init_error = None
    try:
        lcd = ST7789(C.LCD_SPI_ID, C.LCD_SCK_PIN, C.LCD_MOSI_PIN, C.LCD_CS_PIN,
                     C.LCD_DC_PIN, C.LCD_RST_PIN, C.LCD_BL_PIN, C.LCD_SPI_BAUD,
                     W, H, C.LCD_MADCTL, C.LCD_BGR, C.LCD_INVERT, C.BL_PWM_FREQ,
                     band_rows=C.LCD_SHOW_BAND_ROWS)
        lcd.backlight(100)
    except Exception as e:
        print("Display init failed:")
        sys.print_exception(e)
        lcd = NullLCD()
        init_error = e
    lcd.poll = poll_sensors      # read the sensors during every SPI transfer

    page("UL-LIDAR HWTEST", ["firmware " + C.FIRMWARE_VERSION, "",
                             "Hold GREEN now to", "skip tests 1 + 2.", "",
                             "Starting ..."])
    pause(3000)
    quick = green.down()
    while green.down():          # wait until released, so it is not taken as an answer
        pause(20)

    if quick:
        record(1, "display", SKIP, "quick start")
        record(2, "buttons", SKIP, "quick start")
        if init_error is not None:
            record(1, "init", FAIL, repr(init_error))
    else:
        run(1, test_display, init_error)
        run(2, test_buttons)
    supply_ok = run(3, test_supply)
    imu_ok = run(4, test_imu)
    lidar_ok = run(5, test_lidar, supply_ok)
    if imu_ok and lidar_ok:
        run(6, test_performance)
    else:
        result(6, "stress test", SKIP, "needs tests 4 and 5")
    summary()


if __name__ == "__main__":
    main()
