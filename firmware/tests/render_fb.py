"""A FrameBuffer for the PC that really draws, for screenshots of the views.

Replaces host_stubs.FrameBuffer. Supports what the firmware uses: RGB565
targets, GS4_HMSB glyphs, blit with key and palette, fill_rect, line, poly,
ellipse, pixel. The built-in 8 x 8 text font is not emulated (drawn as boxes).

Drawing into the big display buffer can be switched off (RENDER[0] = False)
so long simulations stay fast; small buffers (palettes) always work.

    import host_stubs, render_fb
    render_fb.install()            # before importing st7789 / font / views
"""

import host_stubs
import numpy as np

RENDER = [True]
_fb_mod = host_stubs.framebuf


def _rgb565_view(fb):
    a = np.frombuffer(fb._fb_buf, dtype="<u2")
    return a[:fb._fb_w * fb._fb_h].reshape(fb._fb_h, fb._fb_w)


class RenderFrameBuffer(host_stubs.FrameBuffer):
    def _big(self):
        return self._fb_w * self._fb_h > 1000

    def _active(self):
        return self._fb_fmt == _fb_mod.RGB565 and (RENDER[0] or not self._big())

    # --- basic operations ----------------------------------------------------------
    def fill(self, c):
        super().fill(c)
        if self._active():
            _rgb565_view(self)[:, :] = c

    def fill_rect(self, x, y, w, h, c):
        super().fill_rect(x, y, w, h, c)
        if not self._active():
            return
        x0 = max(0, x)
        y0 = max(0, y)
        x1 = min(self._fb_w, x + w)
        y1 = min(self._fb_h, y + h)
        if x1 > x0 and y1 > y0:
            _rgb565_view(self)[y0:y1, x0:x1] = c

    def pixel(self, x, y, c=None):
        host_stubs._check_ints("pixel", (x, y))
        if self._fb_fmt != _fb_mod.RGB565:
            return 0
        if not (0 <= x < self._fb_w and 0 <= y < self._fb_h):
            return 0
        v = _rgb565_view(self)
        if c is None:
            return int(v[y, x])
        v[y, x] = c
        return None

    def hline(self, x, y, w, c):
        self.fill_rect(x, y, w, 1, c)

    def vline(self, x, y, h, c):
        self.fill_rect(x, y, 1, h, c)

    def rect(self, x, y, w, h, c, f=False):
        if f:
            self.fill_rect(x, y, w, h, c)
        else:
            self.fill_rect(x, y, w, 1, c)
            self.fill_rect(x, y + h - 1, w, 1, c)
            self.fill_rect(x, y, 1, h, c)
            self.fill_rect(x + w - 1, y, 1, h, c)

    def line(self, x1, y1, x2, y2, c):
        super().line(x1, y1, x2, y2, c)
        if not self._active():
            return
        v = _rgb565_view(self)
        dx = abs(x2 - x1)
        dy = -abs(y2 - y1)
        sx = 1 if x1 < x2 else -1
        sy = 1 if y1 < y2 else -1
        err = dx + dy
        x, y = x1, y1
        w, h = self._fb_w, self._fb_h
        for _ in range(4000):
            if 0 <= x < w and 0 <= y < h:
                v[y, x] = c
            if x == x2 and y == y2:
                break
            e2 = 2 * err
            if e2 >= dy:
                err += dy
                x += sx
            if e2 <= dx:
                err += dx
                y += sy

    def ellipse(self, x, y, xr, yr, c, f=False, m=15):
        super().ellipse(x, y, xr, yr, c, f, m)
        if not self._active():
            return
        v = _rgb565_view(self)
        h, w = v.shape
        ys, xs = np.mgrid[max(0, y - yr):min(h, y + yr + 1), max(0, x - xr):min(w, x + xr + 1)]
        if xs.size == 0:
            return
        d = ((xs - x) / max(xr, 0.5)) ** 2 + ((ys - y) / max(yr, 0.5)) ** 2
        mask = d <= 1.0 + 1e-9 if f else (d <= 1.0 + 1e-9) & (d >= 0.75)
        q = np.zeros_like(mask)
        if m & 1:
            q |= (xs >= x) & (ys <= y)
        if m & 2:
            q |= (xs <= x) & (ys <= y)
        if m & 4:
            q |= (xs <= x) & (ys >= y)
        if m & 8:
            q |= (xs >= x) & (ys >= y)
        mask &= q
        v[ys[mask], xs[mask]] = c

    def poly(self, x, y, coords, c, f=False):
        super().poly(x, y, coords, c, f)
        if not self._active():
            return
        pts = [(coords[i] + x, coords[i + 1] + y) for i in range(0, len(coords), 2)]
        if not f:
            for i in range(len(pts)):
                a = pts[i]
                b = pts[(i + 1) % len(pts)]
                self.line(a[0], a[1], b[0], b[1], c)
            return
        v = _rgb565_view(self)
        h, w = v.shape
        ymin = max(0, min(p[1] for p in pts))
        ymax = min(h - 1, max(p[1] for p in pts))
        n = len(pts)
        for row in range(ymin, ymax + 1):
            xs = []
            for i in range(n):
                (x1, y1), (x2, y2) = pts[i], pts[(i + 1) % n]
                if (y1 <= row < y2) or (y2 <= row < y1):
                    xs.append(x1 + (row - y1) * (x2 - x1) / (y2 - y1))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                a = max(0, int(round(xs[i])))
                b = min(w - 1, int(round(xs[i + 1])))
                if b >= a:
                    v[row, a:b + 1] = c

    def blit(self, fbuf, x, y, key=-1, palette=None):
        super().blit(fbuf, x, y, key, palette)
        if not self._active():
            return
        src = _decode(fbuf)
        if palette is not None:
            pal = np.frombuffer(palette._fb_buf, dtype="<u2")[:palette._fb_w]
            src = pal[src]
        v = _rgb565_view(self)
        h, w = v.shape
        sh, sw = src.shape
        x0, y0 = max(0, x), max(0, y)
        x1, y1 = min(w, x + sw), min(h, y + sh)
        if x1 <= x0 or y1 <= y0:
            return
        part = src[y0 - y:y1 - y, x0 - x:x1 - x]
        dst = v[y0:y1, x0:x1]
        if key == -1:
            dst[:, :] = part
        else:
            mask = part != key
            dst[mask] = part[mask]

    def text(self, s, x, y, c=1):
        super().text(s, x, y, c)
        if self._active() and isinstance(c, int):
            for i, ch in enumerate(s):
                if ch != " ":
                    self.fill_rect(x + i * 8 + 1, y + 1, 6, 6, c)


def _decode(fb):
    """Source pixels of a FrameBuffer as a 2-D array of colour values."""
    if fb._fb_fmt == _fb_mod.GS4_HMSB:
        raw = np.frombuffer(bytes(fb._fb_buf), dtype=np.uint8)
        out = np.empty(raw.size * 2, dtype=np.uint16)
        out[0::2] = raw >> 4
        out[1::2] = raw & 15
        return out[:fb._fb_w * fb._fb_h].reshape(fb._fb_h, fb._fb_w)
    if fb._fb_fmt == _fb_mod.RGB565:
        return _rgb565_view(fb).astype(np.uint16)
    raise NotImplementedError("blit source format {}".format(fb._fb_fmt))


def install():
    _fb_mod.FrameBuffer = RenderFrameBuffer


def to_png(fb, path, scale=2):
    """Save an RGB565 frame buffer (byte-swapped colours, as st7789 stores them)."""
    from PIL import Image
    v = _rgb565_view(fb).astype(np.uint16)
    v = ((v & 0xFF) << 8) | (v >> 8)          # undo the byte swap of st7789.rgb()
    r = ((v >> 11) & 0x1F) * 255 // 31
    g = ((v >> 5) & 0x3F) * 255 // 63
    b = (v & 0x1F) * 255 // 31
    img = Image.fromarray(np.dstack([r, g, b]).astype(np.uint8), "RGB")
    if scale != 1:
        img = img.resize((img.width * scale, img.height * scale), Image.NEAREST)
    img.save(path)
