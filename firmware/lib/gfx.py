"""Drawing helpers on top of framebuf: scaled text, 7-segment digits, horizon.

All functions draw into any framebuf.FrameBuffer and only use framebuf
primitives (fill_rect, line, poly), which are implemented in C.
"""

import math
from array import array

import framebuf

# --- scaled text with the built-in 8 x 8 font ---------------------------------
_glyph_buf = bytearray(8)
_glyph = framebuf.FrameBuffer(_glyph_buf, 8, 8, framebuf.MONO_HLSB)


def text(fb, s, x, y, color, scale=1):
    """Draw text with the 8 x 8 font, enlarged by an integer factor."""
    if scale == 1:
        fb.text(s, x, y, color)
        return
    for ch in s:
        _glyph.fill(0)
        _glyph.text(ch, 0, 0, 1)
        for gy in range(8):
            row = _glyph_buf[gy]
            gx = 0
            while gx < 8:
                if row & (0x80 >> gx):
                    start = gx
                    while gx < 8 and row & (0x80 >> gx):
                        gx += 1
                    fb.fill_rect(x + start * scale, y + gy * scale,
                                 (gx - start) * scale, scale, color)
                else:
                    gx += 1
        x += 8 * scale


def text_width(s, scale=1):
    return len(s) * 8 * scale


def text_centered(fb, s, y, color, scale=1, width=320):
    text(fb, s, (width - text_width(s, scale)) // 2, y, color, scale)


# --- 7-segment digits ---------------------------------------------------------
# Segment bits: a=0x01 top, b=0x02 top right, c=0x04 bottom right,
# d=0x08 bottom, e=0x10 bottom left, f=0x20 top left, g=0x40 middle
_DIGITS = b"\x3f\x06\x5b\x4f\x66\x6d\x7d\x07\x7f\x6f"


def seg_char(fb, ch, x, y, w, h, t, color):
    """Draw one 7-segment character ('0'-'9', '-', ' ') in a w x h box, stroke t."""
    if "0" <= ch <= "9":
        m = _DIGITS[ord(ch) - 48]
    elif ch == "-":
        m = 0x40
    else:
        return
    g = 1                       # gap between segments
    hx = x + t + g
    hw = w - 2 * (t + g)
    mid = y + (h - t) // 2
    uy = y + t + g
    uh = mid - g - uy
    ly = mid + t + g
    lh = y + h - t - g - ly
    if m & 0x01:
        fb.fill_rect(hx, y, hw, t, color)
    if m & 0x40:
        fb.fill_rect(hx, mid, hw, t, color)
    if m & 0x08:
        fb.fill_rect(hx, y + h - t, hw, t, color)
    if m & 0x20:
        fb.fill_rect(x, uy, t, uh, color)
    if m & 0x02:
        fb.fill_rect(x + w - t, uy, t, uh, color)
    if m & 0x10:
        fb.fill_rect(x, ly, t, lh, color)
    if m & 0x04:
        fb.fill_rect(x + w - t, ly, t, lh, color)


def seg_width(s, w, t, spacing):
    n = 0
    for ch in s:
        n += (t if ch == "." else w) + spacing
    return n - spacing if n else 0


def seg_text(fb, s, x, y, w, h, t, spacing, color):
    """Draw a string of 7-segment characters; '.' is a square dot. Returns end x."""
    for ch in s:
        if ch == ".":
            fb.fill_rect(x, y + h - t, t, t, color)
            x += t + spacing
        else:
            seg_char(fb, ch, x, y, w, h, t, color)
            x += w + spacing
    return x


# --- artificial horizon -------------------------------------------------------
_poly = array("h", [0] * 8)
_DEG2RAD = math.pi / 180


def horizon(fb, roll_deg, pitch_deg, cx, cy, px_per_deg, sky, ground, line):
    """Fill the whole frame buffer with an artificial horizon.

    roll_deg > 0: right wing down -> the horizon turns counter-clockwise.
    pitch_deg > 0: nose up -> the horizon moves down.
    """
    a = roll_deg * _DEG2RAD
    dx = math.cos(a)              # direction of the horizon line
    dy = -math.sin(a)
    nx = -dy                      # normal pointing into the ground
    ny = dx
    off = pitch_deg * px_per_deg
    if off > 200:
        off = 200
    elif off < -200:
        off = -200
    px = cx + nx * off
    py = cy + ny * off
    big = 500
    x1 = int(px - dx * big)
    y1 = int(py - dy * big)
    x2 = int(px + dx * big)
    y2 = int(py + dy * big)
    p = _poly
    p[0] = x1
    p[1] = y1
    p[2] = x2
    p[3] = y2
    p[4] = int(x2 + nx * big)
    p[5] = int(y2 + ny * big)
    p[6] = int(x1 + nx * big)
    p[7] = int(y1 + ny * big)
    fb.fill(sky)
    fb.poly(0, 0, p, ground, True)
    fb.line(x1, y1, x2, y2, line)
    fb.line(x1, y1 + 1, x2, y2 + 1, line)


def aircraft_symbol(fb, cx, cy, color):
    fb.fill_rect(cx - 70, cy - 2, 45, 5, color)
    fb.fill_rect(cx + 25, cy - 2, 45, 5, color)
    fb.fill_rect(cx - 4, cy - 4, 9, 9, color)
