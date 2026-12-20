"""Minimal ST7789 driver for the Waveshare 2inch LCD Module (320 x 240, RGB565).

The whole picture lives in one framebuf.FrameBuffer (153,600 bytes), so every
framebuf drawing function (fill_rect, line, poly, text, ...) can be used.
show() sends either the whole buffer or a band of full-width rows.

Sensor polling during the transfer: a full frame takes 33 ms at 37.5 MHz, and
the CPU waits for it. show() therefore sends the rows in bands of band_rows
(default 60 rows = 38,400 bytes, about 8 ms) and calls the hook self.poll, if
set, before the first band and between two bands. The application and the
hardware test set it to their sensor polling, so a long redraw never leaves the
IMU unread for long (the BNO085 buffers only a few packets and drops reports
when it is full; hardware test of 20 Dec 2026). CS stays low between the bands;
the ST7789 simply continues the RAMWR stream.

framebuf stores RGB565 pixels little-endian, the ST7789 expects big-endian.
rgb() therefore returns byte-swapped colours. Always build colours with rgb().
"""

import time

import framebuf
from machine import PWM, SPI, Pin


def rgb(r, g, b):
    """Return a byte-swapped RGB565 colour for framebuf (r, g, b in 0..255)."""
    c = ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3)
    return ((c & 0xFF) << 8) | (c >> 8)


BLACK = rgb(0, 0, 0)
WHITE = rgb(255, 255, 255)
RED = rgb(255, 0, 0)
GREEN = rgb(0, 255, 0)
BLUE = rgb(0, 0, 255)
YELLOW = rgb(255, 220, 0)
ORANGE = rgb(255, 140, 0)
GREY = rgb(128, 128, 128)
DARK_GREY = rgb(48, 48, 48)
SKY = rgb(40, 110, 200)
GROUND = rgb(120, 80, 40)

# ST7789 commands
_SWRESET = 0x01
_SLPOUT = 0x11
_NORON = 0x13
_INVOFF = 0x20
_INVON = 0x21
_DISPON = 0x29
_CASET = 0x2A
_RASET = 0x2B
_RAMWR = 0x2C
_MADCTL = 0x36
_COLMOD = 0x3A

# Typical ST7789V power and gamma settings for 2 inch IPS panels
_INIT = (
    (0xB2, b"\x0c\x0c\x00\x33\x33"),  # porch control
    (0xB7, b"\x35"),                  # gate control
    (0xBB, b"\x1f"),                  # VCOM
    (0xC0, b"\x2c"),                  # LCM control
    (0xC2, b"\x01"),                  # VDV/VRH enable
    (0xC3, b"\x12"),                  # VRH
    (0xC4, b"\x20"),                  # VDV
    (0xC6, b"\x0f"),                  # frame rate 60 Hz
    (0xD0, b"\xa4\xa1"),              # power control
    (0xE0, b"\xd0\x08\x11\x08\x0c\x15\x39\x33\x50\x36\x13\x14\x29\x2d"),
    (0xE1, b"\xd0\x08\x10\x08\x06\x06\x39\x44\x51\x0b\x16\x14\x2f\x31"),
)


class ST7789(framebuf.FrameBuffer):
    def __init__(self, spi_id, sck, mosi, cs, dc, rst, bl, baudrate,
                 width=320, height=240, madctl=0x70, bgr=False, invert=True,
                 bl_freq=25_000, band_rows=60):
        self.width = width
        self.height = height
        self.buffer = bytearray(width * height * 2)
        self._mv = memoryview(self.buffer)
        super().__init__(self.buffer, width, height, framebuf.RGB565)
        self.poll = None            # called before and between the bands of show()
        self._band_bytes = band_rows * width * 2 if band_rows > 0 else 0

        # Create the SPI first: MicroPython assigns the default SPI1 MISO pin
        # (GP8) to the SPI. GP8 is our DC pin; the Pin() call below takes it back.
        self.spi = SPI(spi_id, baudrate=baudrate, polarity=0, phase=0,
                       sck=Pin(sck), mosi=Pin(mosi))
        self.cs = Pin(cs, Pin.OUT, value=1)
        self.dc = Pin(dc, Pin.OUT, value=1)
        self.rst = Pin(rst, Pin.OUT, value=1)
        self._bl = PWM(Pin(bl))
        self._bl.freq(bl_freq)
        self.backlight(0)

        self._madctl = madctl | (0x08 if bgr else 0)
        self._invert = invert
        self._cmd_buf = bytearray(1)
        self._win_buf = bytearray(4)
        self.reset()
        self.init_display()

    # --- low level ------------------------------------------------------------
    def _cmd(self, cmd, data=None):
        self.cs(0)
        self.dc(0)
        self._cmd_buf[0] = cmd
        self.spi.write(self._cmd_buf)
        if data:
            self.dc(1)
            self.spi.write(data)
        self.cs(1)

    def reset(self):
        self.rst(1)
        time.sleep_ms(10)
        self.rst(0)
        time.sleep_ms(10)
        self.rst(1)
        time.sleep_ms(120)

    def init_display(self):
        self._cmd(_SWRESET)
        time.sleep_ms(150)
        self._cmd(_SLPOUT)
        time.sleep_ms(120)
        self._cmd(_MADCTL, bytes((self._madctl,)))
        self._cmd(_COLMOD, b"\x05")   # 16 bit per pixel
        for cmd, data in _INIT:
            self._cmd(cmd, data)
        self._cmd(_INVON if self._invert else _INVOFF)
        self._cmd(_NORON)
        self.fill(0)
        self.show()
        self._cmd(_DISPON)

    def _window(self, x0, y0, x1, y1):
        b = self._win_buf
        b[0] = x0 >> 8
        b[1] = x0 & 0xFF
        b[2] = x1 >> 8
        b[3] = x1 & 0xFF
        self._cmd(_CASET, b)
        b[0] = y0 >> 8
        b[1] = y0 & 0xFF
        b[2] = y1 >> 8
        b[3] = y1 & 0xFF
        self._cmd(_RASET, b)

    # --- public -----------------------------------------------------------------
    def poll_now(self):
        """Call the poll hook now (for long drawing steps before show())."""
        if self.poll is not None:
            self.poll()

    def show(self, y0=0, y1=None):
        """Send rows y0 .. y1-1 (full width) from the frame buffer to the panel.

        The rows go out in bands; self.poll is called before the first band
        and between two bands (see the module docstring).
        """
        if y1 is None:
            y1 = self.height
        if y0 < 0:
            y0 = 0
        if y1 > self.height:
            y1 = self.height
        if y1 <= y0:
            return
        poll = self.poll
        if poll is not None:
            poll()
        self._window(0, y0, self.width - 1, y1 - 1)
        row = self.width * 2
        a = y0 * row
        end = y1 * row
        step = self._band_bytes or end - a
        mv = self._mv
        spi = self.spi
        self.cs(0)
        self.dc(0)
        self._cmd_buf[0] = _RAMWR
        spi.write(self._cmd_buf)
        self.dc(1)
        while True:
            b = a + step
            if b >= end:
                spi.write(mv[a:end])
                break
            spi.write(mv[a:b])
            if poll is not None:
                poll()
            a = b
        self.cs(1)

    def backlight(self, percent):
        """Set the backlight in percent (0..100)."""
        if percent < 0:
            percent = 0
        elif percent > 100:
            percent = 100
        self._bl.duty_u16(int(percent * 65535 // 100))

    def spi_baudrate(self):
        """Actual SPI clock in Hz, read from the SPI object (0 if unknown)."""
        s = str(self.spi)
        i = s.find("baudrate=")
        if i < 0:
            return 0
        i += 9
        j = i
        while j < len(s) and s[j].isdigit():
            j += 1
        return int(s[i:j]) if j > i else 0
