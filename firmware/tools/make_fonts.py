"""Generate the anti-aliased bitmap fonts for the firmware (run on the PC).

    python3 tools/make_fonts.py        # from the firmware/ folder

Reads the B612 TrueType fonts in tools/fonts/ (SIL Open Font License, see
tools/fonts/OFL.txt) and writes lib/fonts/*.bf4. B612 was designed for
cockpit displays (Airbus / Intactile Design); its digits are easy to tell
apart at a glance.

File format .bf4 (little-endian), read by lib/font.py:

    header  4 s  magic b"BF4\\x01"
            H    cell height in pixels (same for every glyph)
            H    baseline: rows from the top of the cell to the baseline
            H    number of glyphs
            H    reserved (0)
    table   per glyph: H code point, H width, h x offset, H advance, I data offset
    data    per glyph: height rows of width / 2 bytes, framebuf.GS4_HMSB
            (4 bits per pixel, first pixel in the high nibble, 0 = background,
            15 = full ink)

Widths are always even, so every row starts on a byte boundary (framebuf
GS4_HMSB addresses pixels as (x + y * stride) >> 1).

Tabular fonts (the large digits) give every digit the same cell width and
centre the glyph in it, so the number does not shift sideways when a digit
changes.
"""

import os
import struct

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
FIRMWARE = os.path.dirname(HERE)
TTF_DIR = os.path.join(HERE, "fonts")
OUT_DIR = os.path.join(FIRMWARE, "lib", "fonts")

BOLD = os.path.join(TTF_DIR, "B612-Bold.ttf")
REGULAR = os.path.join(TTF_DIR, "B612-Regular.ttf")

# Printable ASCII plus what the German user interface needs
TEXT_CHARS = "".join(chr(c) for c in range(32, 127)) + "ÄÖÜäöüß°±–…·"
DIGIT_CHARS = "0123456789,-"

# Layout budget of the main view (lib/views.py): "8,88" + gap + "m" in 316 px
MAIN_WIDTH = 316
UNIT_RATIO = 0.40          # size of the "m" relative to the digits
GAP_RATIO = 0.04           # gap between number and unit, relative to the digit size
SQUEEZE = 0.62             # condensed digits: width factor, so they fill more of the height


def _even(n):
    return n + (n & 1)


def _pad(size):
    return max(1, round(size * 0.035))


def _ink(font, ch):
    """Ink box (x0, y0, x1, y1) relative to the baseline origin."""
    return font.getbbox(ch, anchor="ls")


def tabular_cell(font, size, chars):
    widths = [_ink(font, c)[2] - _ink(font, c)[0] for c in chars if c.isdigit()]
    return _even(max(widths) + 2 * _pad(size))


def build(path, ttf, size, chars, tabular=False, squeeze=1.0):
    """squeeze < 1 narrows the glyphs (condensed digits that fill the display)."""
    font = ImageFont.truetype(ttf, size)
    boxes = {c: _ink(font, c) for c in chars}
    inked = [b for c, b in boxes.items() if c != " "]
    top = min(b[1] for b in inked)
    bottom = max(b[3] for b in inked)
    height = bottom - top
    baseline = -top
    cell = tabular_cell(font, size, chars) if tabular else 0
    glyphs = []
    for c in chars:
        x0, _y0, x1, _y1 = boxes[c]
        ink_w = x1 - x0
        if tabular and (c.isdigit() or c == "-"):
            width = cell
            xoff = 0
            advance = cell
            draw_x = (cell - ink_w) // 2 - x0
        elif tabular:
            width = _even(ink_w + 2 * _pad(size))
            xoff = 0
            advance = width
            draw_x = (width - ink_w) // 2 - x0
        else:
            advance = round(font.getlength(c))
            xoff = min(0, x0)
            width = _even(max(advance, x1) - xoff)
            draw_x = -xoff
        img = Image.new("L", (max(width, 2), height), 0)
        if c != " ":
            ImageDraw.Draw(img).text((draw_x, baseline), c, font=font, fill=255, anchor="ls")
        if squeeze != 1.0:
            narrow = _even(round(width * squeeze))
            img = img.resize((narrow, height), Image.LANCZOS)
            xoff = round(xoff * squeeze)
            advance = narrow if tabular else round(advance * squeeze)
            width = narrow
        px = img.load()
        data = bytearray()
        for y in range(height):
            for x in range(0, width, 2):
                hi = (px[x, y] * 15 + 127) // 255
                lo = (px[x + 1, y] * 15 + 127) // 255
                data.append((hi << 4) | lo)
        glyphs.append((ord(c), width, xoff, advance, bytes(data)))

    table = bytearray()
    blob = bytearray()
    for code, width, xoff, advance, data in glyphs:
        table += struct.pack("<HHhHI", code, width, xoff, advance, len(blob))
        blob += data
    with open(path, "wb") as f:
        f.write(b"BF4\x01")
        f.write(struct.pack("<HHHH", height, baseline, len(glyphs), 0))
        f.write(table)
        f.write(blob)
    size_bytes = 12 + len(table) + len(blob)
    print("{:<16} {:>3} px  cell height {:>3}  {:>3} glyphs  {:>6} bytes".format(
        os.path.basename(path), size, height, len(glyphs), size_bytes))
    return font


def main_width(size):
    """Width of '8,88' + gap + 'm' at a digit size (tabular layout as in build())."""
    font = ImageFont.truetype(BOLD, size)
    cell = _even(round(tabular_cell(font, size, DIGIT_CHARS) * SQUEEZE))
    cx0, _a, cx1, _b = _ink(font, ",")
    comma = _even(round(_even(cx1 - cx0 + 2 * _pad(size)) * SQUEEZE))
    unit_size = round(size * UNIT_RATIO)
    ufont = ImageFont.truetype(BOLD, unit_size)
    ux0, _a, ux1, _b = _ink(ufont, "m")
    unit = _even(round((ux1 - ux0 + 2) * SQUEEZE))
    return 3 * cell + comma + round(size * GAP_RATIO) + unit, unit_size


def check_coverage(ttf, chars):
    try:
        from fontTools.ttLib import TTFont
    except ImportError:
        return
    cmap = TTFont(ttf).getBestCmap()
    missing = [c for c in chars if ord(c) not in cmap]
    if missing:
        raise SystemExit("{} lacks the characters {!r}".format(os.path.basename(ttf), missing))


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    for ttf in (BOLD, REGULAR):
        check_coverage(ttf, TEXT_CHARS)
    size = 220
    while main_width(size)[0] > MAIN_WIDTH:
        size -= 1
    width, unit_size = main_width(size)
    print("main view: digits {} px, unit {} px, total width {} px".format(size, unit_size, width))
    build(os.path.join(OUT_DIR, "digits_xl.bf4"), BOLD, size, DIGIT_CHARS, tabular=True,
          squeeze=SQUEEZE)
    build(os.path.join(OUT_DIR, "unit.bf4"), BOLD, unit_size, "m", squeeze=SQUEEZE)
    build(os.path.join(OUT_DIR, "text_l.bf4"), BOLD, 30, TEXT_CHARS)
    build(os.path.join(OUT_DIR, "text_m.bf4"), BOLD, 20, TEXT_CHARS)
    build(os.path.join(OUT_DIR, "text_s.bf4"), REGULAR, 15, TEXT_CHARS)


if __name__ == "__main__":
    main()
