"""Everything that is drawn on the display (320 x 240).

Views, cycled with the green button:
    0  height, dark  (white digits on black)
    1  height, light (black digits on white)
    2  artificial horizon
    3  diagnostics

Dialogs (calibration, start-up check) cover the whole screen while they run.

Colours are (r, g, b) tuples; font.rgb565() turns them into framebuf values.
Only framebuf primitives (C) and Font.draw (blit, C) are used.
"""

import math
from array import array

import gfx
import status
import texts as T
from font import Font, rgb565

W = 320
H = 240
STRIP_H = 26

BLACK = (0, 0, 0)
WHITE = (255, 255, 255)
YELLOW = (255, 205, 0)
RED = (205, 0, 0)
GREEN_OK = (0, 190, 70)
GREEN_DARK = (0, 105, 45)
GREY_TEXT = (170, 170, 170)
PANEL = (40, 40, 40)
SKY = (40, 110, 200)
GROUND = (125, 82, 40)
AIRCRAFT = (255, 205, 0)


class Theme:
    def __init__(self, bg, fg, dim, box, box_fg, box_sub):
        self.bg = bg
        self.fg = fg
        self.dim = dim
        self.box = box
        self.box_fg = box_fg
        self.box_sub = box_sub


DARK = Theme(BLACK, WHITE, (150, 150, 150), (62, 62, 62), (235, 235, 235), (175, 175, 175))
LIGHT = Theme(WHITE, BLACK, (90, 90, 90), (205, 205, 205), (35, 35, 35), (85, 85, 85))
THEMES = (DARK, LIGHT)

_BANK_TICKS = (-60, -45, -30, -20, -10, 10, 20, 30, 45, 60)
_DEG = math.pi / 180


class Screen:
    def __init__(self, lcd, font_dir):
        self.lcd = lcd
        p = font_dir + "/"
        self.xl = Font(p + "digits_xl.bf4")
        self.unit = Font(p + "unit.bf4")
        self.tl = Font(p + "text_l.bf4")
        self.tm = Font(p + "text_m.bf4")
        self.ts = Font(p + "text_s.bf4")
        # main view layout: "8,88 m", centred
        xl = self.xl
        self._cell = xl.width("0")
        self._comma = xl.width(",")
        gap = max(4, self._cell // 14)
        total = 3 * self._cell + self._comma + gap + self.unit.width("m")
        self.mx = (W - total) // 2
        self.my = STRIP_H + (H - STRIP_H - xl.baseline) // 2 - 2
        if self.my + xl.height > H:
            self.my = H - xl.height
        self.ux = self.mx + 3 * self._cell + self._comma + gap
        self.uy = self.my + xl.baseline - self.unit.baseline
        self._poly = array("h", [0] * 6)
        self._arc = self._bank_arc()

    # --- helpers --------------------------------------------------------------------
    def fill(self, c):
        self.lcd.fill(rgb565(c))

    def rect(self, x, y, w, h, c):
        self.lcd.fill_rect(x, y, w, h, rgb565(c))

    def rbox(self, x, y, w, h, r, c):
        """Filled rectangle with rounded corners."""
        v = rgb565(c)
        lcd = self.lcd
        lcd.fill_rect(x + r, y, w - 2 * r, h, v)
        lcd.fill_rect(x, y + r, r, h - 2 * r, v)
        lcd.fill_rect(x + w - r, y + r, r, h - 2 * r, v)
        lcd.ellipse(x + r, y + r, r, r, v, True, 2)
        lcd.ellipse(x + w - r - 1, y + r, r, r, v, True, 1)
        lcd.ellipse(x + r, y + h - r - 1, r, r, v, True, 4)
        lcd.ellipse(x + w - r - 1, y + h - r - 1, r, r, v, True, 8)

    def dot(self, x, y, r, c):
        self.lcd.ellipse(x, y, r, r, rgb565(c), True)

    def centered(self, f, s, y, fg, bg):
        f.draw_centered(self.lcd, s, 0, W, y, fg, bg)

    def fit(self, f, s, maxw):
        """Shorten s with '…' until it fits into maxw pixels."""
        if f.width(s) <= maxw:
            return s
        while s and f.width(s + "…") > maxw:
            s = s[:-1]
        return s + "…"

    def wrap(self, f, s, maxw):
        lines = []
        cur = ""
        for word in s.split():
            t = word if not cur else cur + " " + word
            if f.width(t) <= maxw:
                cur = t
            else:
                if cur:
                    lines.append(cur)
                cur = self.fit(f, word, maxw)
        if cur:
            lines.append(cur)
        return lines

    def bar(self, x, y, w, h, frac, fg, bg):
        if frac < 0:
            frac = 0
        elif frac > 1:
            frac = 1
        self.rect(x, y, w, h, bg)
        n = int(w * frac)
        if n:
            self.rect(x, y, n, h, fg)

    # --- start screens --------------------------------------------------------------
    def splash(self, version):
        self.fill(BLACK)
        self.centered(self.tl, T.TITLE, 36, WHITE, BLACK)
        self.centered(self.tm, T.SUBTITLE, 80, GREY_TEXT, BLACK)
        self.centered(self.ts, T.VERSION.format(version), 116, GREY_TEXT, BLACK)
        self.centered(self.ts, T.SELFTEST, 146, YELLOW, BLACK)
        self.centered(self.ts, T.NOT_INSTRUMENT, 206, GREY_TEXT, BLACK)
        self.lcd.show()

    def maintenance(self, version):
        self.fill(BLACK)
        self.centered(self.tl, T.MAINTENANCE, 20, YELLOW, BLACK)
        y = 76
        for s in T.MAINTENANCE_LINES:
            self.centered(self.tm, s, y, WHITE, BLACK)
            y += 30
        self.centered(self.ts, T.VERSION.format(version), 206, GREY_TEXT, BLACK)
        self.lcd.show()

    def crash(self, text):
        self.fill(RED)
        self.centered(self.tl, T.CRASH, 20, WHITE, RED)
        y = 74
        for s in self.wrap(self.ts, text, W - 16)[:5]:
            self.ts.draw(self.lcd, s, 8, y, WHITE, RED)
            y += 20
        self.centered(self.tm, T.CRASH_RESTART, 200, WHITE, RED)
        self.lcd.show()

    # --- main view --------------------------------------------------------------------
    def _strip(self, th, banner):
        self.rect(0, 0, W, STRIP_H, th.bg)
        if banner:
            self.rbox(4, 2, W - 8, STRIP_H - 4, 6, YELLOW)
            self.centered(self.ts, banner, 4, BLACK, YELLOW)
        else:
            self.ts.draw(self.lcd, T.MAIN_LABEL, 8, 4, th.dim, th.bg)

    def main(self, variant, st, reason, cm, banner, full):
        """Draw the height view. full=False redraws only the digits (value changed)."""
        th = THEMES[variant]
        lcd = self.lcd
        if st == status.VALUE:
            if full:
                self.fill(th.bg)
                self._strip(th, banner)
            else:
                self.rect(0, self.my, W, self.xl.height, th.bg)
            m = cm // 100
            c = cm % 100
            s = "{},{}{}".format(m, c // 10, c % 10)
            self.xl.draw(lcd, s, self.mx, self.my, th.fg, th.bg)
            self.unit.draw(lcd, T.UNIT, self.ux, self.uy, th.fg, th.bg)
            if full:
                lcd.show()
            else:
                lcd.show(self.my, self.my + self.xl.height)
            return
        if st == status.IN_FLIGHT:
            self.fill(th.bg)
            self._strip(th, banner)
            self.rbox(16, 36, W - 32, 176, 16, th.box)
            self.centered(self.tl, T.IN_FLIGHT, 60, th.box_fg, th.box)
            self.centered(self.tm, T.IN_FLIGHT_SUB, 108, th.box_sub, th.box)
            y = 162
            x = 78
            for name in (T.SENSOR_LIDAR, T.SENSOR_IMU):
                self.dot(x, y + 9, 7, GREEN_OK)
                self.ts.draw(lcd, name, x + 14, y, th.box_sub, th.box)
                x += 100
        elif st == status.DISTURBED:
            self.fill(YELLOW)
            self.centered(self.tl, T.DISTURBED, 30, BLACK, YELLOW)
            line1, line2 = T.REASON.get(reason, ("", ""))
            self.centered(self.tm, line1, 96, BLACK, YELLOW)
            if line2:
                self.centered(self.ts, line2, 128, BLACK, YELLOW)
            self.rect(40, 168, W - 80, 2, BLACK)
            self.centered(self.tm, T.DISTURBED_SUB, 184, BLACK, YELLOW)
        elif st == status.NO_CAL:
            self.no_cal()
            return
        else:
            self.fault(reason)
            return
        lcd.show()

    def fault(self, reason):
        self.fill(RED)
        self.centered(self.tl, T.FAULT, 28, WHITE, RED)
        line1, line2 = T.REASON.get(reason, ("", ""))
        self.centered(self.tm, line1, 94, WHITE, RED)
        if line2:
            self.centered(self.tm, line2, 126, WHITE, RED)
        self.rect(40, 172, W - 80, 2, WHITE)
        self.centered(self.tm, T.FAULT_SUB, 186, WHITE, RED)
        self.lcd.show()

    def no_cal(self):
        self.fill(RED)
        self.centered(self.tl, T.NO_CAL_1, 6, WHITE, RED)
        self.centered(self.tl, T.NO_CAL_2, 40, WHITE, RED)
        self.centered(self.tm, T.NO_CAL_SUB, 84, WHITE, RED)
        y = 118
        for s in T.CAL_CONDITIONS:
            self.centered(self.ts, s, y, WHITE, RED)
            y += 20
        self.rbox(70, 204, W - 140, 30, 8, WHITE)
        self.centered(self.tm, T.CAL_HOLD, 207, RED, WHITE)
        self.lcd.show()

    # --- horizon ------------------------------------------------------------------------
    def _bank_arc(self):
        pts = []
        for t in range(-60, 61, 5):
            a = t * _DEG
            pts.append((int(160 + 100 * math.sin(a)), int(120 - 100 * math.cos(a))))
        ticks = []
        for t in _BANK_TICKS:
            a = t * _DEG
            n = 14 if t in (-60, -30, 30, 60) else 9
            s = math.sin(a)
            c = math.cos(a)
            ticks.append((int(160 + 100 * s), int(120 - 100 * c),
                          int(160 + (100 + n) * s), int(120 - (100 + n) * c)))
        return pts, ticks

    def _tri(self, x0, y0, x1, y1, x2, y2, c):
        p = self._poly
        p[0] = int(x0)
        p[1] = int(y0)
        p[2] = int(x1)
        p[3] = int(y1)
        p[4] = int(x2)
        p[5] = int(y2)
        self.lcd.poly(0, 0, p, rgb565(c), True)

    def horizon(self, pitch, roll, k, banner, height_text):
        lcd = self.lcd
        cx = 160
        cy = 120
        white = rgb565(WHITE)
        gfx.horizon(lcd, roll, pitch, cx, cy, k, rgb565(SKY), rgb565(GROUND), white)
        poll = getattr(lcd, "poll", None)
        if poll is not None:
            poll()                  # fill and polygon take a while: read the sensors
        a = roll * _DEG
        ca = math.cos(a)
        sa = math.sin(a)
        # pitch ladder every 5 deg, numbers every 10 deg
        for p in range(-30, 31, 5):
            if not p:
                continue
            off = (pitch - p) * k
            if not -84 <= off <= 84:
                continue
            half = 28 if p % 10 == 0 else 12
            mx = cx + sa * off
            my = cy + ca * off
            x1 = int(mx - ca * half)
            y1 = int(my + sa * half)
            x2 = int(mx + ca * half)
            y2 = int(my - sa * half)
            lcd.line(x1, y1, x2, y2, white)
            lcd.line(x1, y1 + 1, x2, y2 + 1, white)
            if p % 10 == 0:
                s = str(abs(p))
                tw = self.ts.width(s)
                for sign in (-1, 1):
                    tx = mx + sign * ca * (half + 14)
                    ty = my - sign * sa * (half + 14)
                    self.ts.draw(lcd, s, int(tx) - tw // 2, int(ty) - 9, WHITE)
        # bank scale (fixed) and sky pointer (turns with the horizon)
        pts, ticks = self._arc
        for i in range(len(pts) - 1):
            lcd.line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], white)
        for x1, y1, x2, y2 in ticks:
            lcd.line(x1, y1, x2, y2, white)
            lcd.line(x1 + 1, y1, x2 + 1, y2, white)
        self._tri(cx, cy - 101, cx - 7, cy - 114, cx + 7, cy - 114, WHITE)
        b = -roll * _DEG
        sb = math.sin(b)
        cb = math.cos(b)
        tip_x = cx + 98 * sb
        tip_y = cy - 98 * cb
        bx = cx + 86 * sb
        by = cy - 86 * cb
        self._tri(tip_x, tip_y, bx - 7 * cb, by - 7 * sb, bx + 7 * cb, by + 7 * sb, AIRCRAFT)
        # aircraft symbol, fixed, with a black outline
        black = rgb565(BLACK)
        lcd.fill_rect(cx - 71, cy - 3, 47, 7, black)
        lcd.fill_rect(cx + 24, cy - 3, 47, 7, black)
        lcd.fill_rect(cx - 5, cy - 5, 11, 11, black)
        gfx.aircraft_symbol(lcd, cx, cy, rgb565(AIRCRAFT))
        self.ts.draw(lcd, T.HORIZON_NOTE, 6, H - 20, WHITE)
        if height_text:
            w = self.tm.width(height_text) + 12
            self.rect(W - w - 4, H - 54, w, 28, BLACK)
            self.tm.draw(lcd, height_text, W - w + 2, H - 52, WHITE, BLACK)
        if banner:
            self.rect(0, 0, W, 22, RED)
            self.centered(self.ts, banner, 2, WHITE, RED)
        lcd.show()

    # --- diagnostics -------------------------------------------------------------------
    def debug(self, lines, raw, raw_col, height, signal, version):
        """lines: list of (text, colour) for the lower part."""
        lcd = self.lcd
        self.fill(BLACK)
        self.rect(0, 0, W, STRIP_H, PANEL)
        self.tm.draw(lcd, T.DBG_TITLE, 8, 1, WHITE, PANEL)
        self.ts.draw_right(lcd, "FW " + version, W - 8, 4, GREY_TEXT, PANEL)
        self.ts.draw(lcd, T.DBG_RAW, 8, 34, GREY_TEXT, BLACK)
        self.tm.draw_right(lcd, raw, W - 8, 31, raw_col, BLACK)
        self.ts.draw(lcd, T.DBG_HEIGHT, 8, 60, GREY_TEXT, BLACK)
        self.tm.draw_right(lcd, height, W - 8, 57, WHITE, BLACK)
        self.ts.draw(lcd, T.DBG_SIGNAL, 8, 86, GREY_TEXT, BLACK)
        if signal is not None:
            frac = (math.log10(signal if signal > 10 else 10) - 1) / 3.8165
            if signal >= 65535:
                col = YELLOW
            elif signal < 60:
                col = RED
            else:
                col = GREEN_OK
            self.bar(80, 90, 160, 12, frac, col, PANEL)
            t = int(160 * (math.log10(60) - 1) / 3.8165)
            self.rect(80 + t, 87, 2, 18, WHITE)
            self.ts.draw_right(lcd, str(signal), W - 8, 86, col, BLACK)
        y = 110
        for s, c in lines:
            self.ts.draw(lcd, self.fit(self.ts, s, W - 16), 8, y, c, BLACK)
            y += 19
        lcd.show()

    # --- dialogs -----------------------------------------------------------------------
    def cal_hold(self, frac):
        """Red is held; frac = 0..1 of CAL_HOLD_MS."""
        lcd = self.lcd
        self.fill(BLACK)
        self.centered(self.tl, T.CAL_TITLE, 6, WHITE, BLACK)
        y = 50
        for s in T.CAL_CONDITIONS:
            self.centered(self.ts, s, y, WHITE, BLACK)
            y += 20
        self.bar(20, 142, W - 40, 20, frac, RED, PANEL)
        self.centered(self.tm, T.CAL_HOLDING, 172, WHITE, BLACK)
        self.centered(self.ts, T.GREEN_CANCEL, 214, GREY_TEXT, BLACK)
        lcd.show()

    def cal_progress(self, line, frac):
        lcd = self.lcd
        self.fill(BLACK)
        self.centered(self.tl, T.CAL_STILL, 30, YELLOW, BLACK)
        self.centered(self.tm, line, 90, WHITE, BLACK)
        self.bar(20, 140, W - 40, 20, frac, YELLOW, PANEL)
        self.centered(self.ts, T.GREEN_CANCEL, 214, GREY_TEXT, BLACK)
        lcd.show()

    def cal_ok(self, d0_cm):
        self.fill(GREEN_DARK)
        self.centered(self.tl, T.CAL_OK, 30, WHITE, GREEN_DARK)
        self.centered(self.tm, T.CAL_OK_HEIGHT.format(d0_cm), 92, WHITE, GREEN_DARK)
        self.centered(self.tm, T.CAL_OK_ATTITUDE, 124, WHITE, GREEN_DARK)
        self.centered(self.ts, T.GREEN_CONTINUE, 214, WHITE, GREEN_DARK)
        self.lcd.show()

    def cal_failed(self, reason_text):
        self.fill(YELLOW)
        self.centered(self.tl, T.CAL_FAILED_1, 10, BLACK, YELLOW)
        self.centered(self.tl, T.CAL_FAILED_2, 44, BLACK, YELLOW)
        self.centered(self.tm, reason_text, 104, BLACK, YELLOW)
        self.centered(self.ts, T.CAL_RETRY, 176, BLACK, YELLOW)
        self.centered(self.ts, T.GREEN_CONTINUE, 202, BLACK, YELLOW)
        self.lcd.show()

    def deviation(self, line1, line2):
        self.fill(YELLOW)
        self.centered(self.tl, T.DEV_TITLE, 20, BLACK, YELLOW)
        if line1:
            self.centered(self.tm, line1, 82, BLACK, YELLOW)
        if line2:
            self.centered(self.tm, line2, 114, BLACK, YELLOW)
        self.centered(self.ts, T.DEV_RECAL, 176, BLACK, YELLOW)
        self.centered(self.ts, T.GREEN_CONTINUE, 202, BLACK, YELLOW)
        self.lcd.show()


def fmt_m(cm, decimals=2):
    """Metres with a decimal comma: 123.4 cm -> '1,23 m'."""
    if decimals == 2:
        s = "{:.2f}".format(cm / 100)
    else:
        s = "{:.1f}".format(cm / 100)
    return s.replace(".", ",") + " m"


def fmt_dec(v, decimals):
    return ("{:." + str(decimals) + "f}").format(v).replace(".", ",")

