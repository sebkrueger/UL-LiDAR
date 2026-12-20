"""Anti-aliased bitmap fonts (.bf4 files from tools/make_fonts.py).

Each glyph is a framebuf.GS4_HMSB image (16 grey levels). Drawing uses
FrameBuffer.blit() with a 16-colour palette, so the glyph is blended from the
background to the text colour in C, without a pixel loop in Python.

Colours are given as (r, g, b) tuples. Palettes are cached per colour pair;
the first use of a new pair allocates 32 bytes, later uses allocate nothing.

Transparent text (bg=None) leaves the background visible: palette entry 0 is
the key colour that blit() skips, and the soft edge is blended towards
`edge`, which gives a thin dark outline on any background.
"""

import os
import struct

import framebuf

_KEY = 0xF81F            # magenta, never produced by the palettes below


def rgb565(c):
    """Byte-swapped RGB565 value as st7789.rgb() returns it, from an (r, g, b) tuple."""
    v = ((c[0] & 0xF8) << 8) | ((c[1] & 0xFC) << 3) | (c[2] >> 3)
    return ((v & 0xFF) << 8) | (v >> 8)


_palettes = {}


def palette(fg, bg, edge=(0, 0, 0)):
    """16-entry palette from bg (index 0) to fg (index 15). bg=None: transparent."""
    k = (fg, bg, edge)
    p = _palettes.get(k)
    if p is not None:
        return p
    p = framebuf.FrameBuffer(bytearray(32), 16, 1, framebuf.RGB565)
    base = edge if bg is None else bg
    for i in range(16):
        r = base[0] + (fg[0] - base[0]) * i // 15
        g = base[1] + (fg[1] - base[1]) * i // 15
        b = base[2] + (fg[2] - base[2]) * i // 15
        p.pixel(i, 0, rgb565((r, g, b)))
    if bg is None:
        p.pixel(0, 0, _KEY)
    _palettes[k] = p
    return p


class Font:
    def __init__(self, path):
        size = os.stat(path)[6]
        buf = bytearray(size)
        with open(path, "rb") as f:
            f.readinto(buf)
        if buf[0] != 0x42 or buf[1] != 0x46 or buf[2] != 0x34 or buf[3] != 1:
            raise ValueError("not a BF4 font: " + path)
        h, base, n, _r = struct.unpack_from("<HHHH", buf, 4)
        self.height = h
        self.baseline = base
        self._buf = buf
        mv = memoryview(buf)
        data0 = 12 + 12 * n
        self._index = {}
        self._fb = []
        self._width = []
        self._xoff = []
        self._adv = []
        for i in range(n):
            code, w, xoff, adv, off = struct.unpack_from("<HHhHI", buf, 12 + 12 * i)
            start = data0 + off
            self._fb.append(framebuf.FrameBuffer(mv[start:start + w * h // 2], w, h,
                                                 framebuf.GS4_HMSB))
            self._width.append(w)
            self._xoff.append(xoff)
            self._adv.append(adv)
            self._index[code] = i
        self._fallback = self._index.get(63, 0)          # "?"

    def width(self, s):
        """Advance width of a string in pixels."""
        idx = self._index
        fb = self._fallback
        adv = self._adv
        w = 0
        for ch in s:
            w += adv[idx.get(ord(ch), fb)]
        return w

    def draw(self, fb, s, x, y, fg, bg=None, edge=(0, 0, 0)):
        """Draw s with the top of the cell at y. Returns the x after the last glyph."""
        pal = palette(fg, bg, edge)
        key = _KEY if bg is None else -1
        idx = self._index
        fallback = self._fallback
        glyphs = self._fb
        xoff = self._xoff
        adv = self._adv
        for ch in s:
            i = idx.get(ord(ch), fallback)
            fb.blit(glyphs[i], x + xoff[i], y, key, pal)
            x += adv[i]
        return x

    def draw_centered(self, fb, s, x0, width, y, fg, bg=None, edge=(0, 0, 0)):
        """Draw s centred in the span x0 .. x0 + width."""
        return self.draw(fb, s, x0 + (width - self.width(s)) // 2, y, fg, bg, edge)

    def draw_right(self, fb, s, x1, y, fg, bg=None, edge=(0, 0, 0)):
        """Draw s so that it ends at x1."""
        return self.draw(fb, s, x1 - self.width(s), y, fg, bg, edge)
