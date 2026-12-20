"""Stand-ins for MicroPython modules so the firmware runs under CPython on a PC.

Import this module before any firmware module. It provides:
- a virtual clock (time.ticks_*, sleep_ms) that only advances when the code
  sleeps, transfers data over SPI or I2C or reads the clock; runs are deterministic
- fake machine.Pin/UART/I2C/ADC/PWM/SPI/WDT and framebuf.FrameBuffer
- gc.mem_free() and sys.print_exception()

The fake FrameBuffer rejects float coordinates, as MicroPython does.
Timing results from these stubs are meaningless; they only exercise the logic.
tests/render_fb.py replaces the FrameBuffer with one that really draws, for
screenshots.
"""

import gc
import os
import sys
import time
import traceback
import types

HERE = os.path.dirname(os.path.abspath(__file__))
FIRMWARE = os.path.dirname(HERE)
for p in (FIRMWARE, os.path.join(FIRMWARE, "lib")):
    if p not in sys.path:
        sys.path.insert(0, p)

# --- virtual clock -------------------------------------------------------------
_now_us = [0]
_TICKS_PERIOD = 1 << 30


def advance_us(us):
    _now_us[0] += int(us)


def _ticks_ms():
    advance_us(5)
    return (_now_us[0] // 1000) % _TICKS_PERIOD


def _ticks_us():
    advance_us(5)
    return _now_us[0] % _TICKS_PERIOD


def _ticks_diff(a, b):
    d = (a - b) % _TICKS_PERIOD
    return d - _TICKS_PERIOD if d >= _TICKS_PERIOD // 2 else d


def _ticks_add(a, b):
    return (a + b) % _TICKS_PERIOD


time.ticks_ms = _ticks_ms
time.ticks_us = _ticks_us
time.ticks_diff = _ticks_diff
time.ticks_add = _ticks_add
time.sleep_ms = lambda ms: advance_us(ms * 1000)
time.sleep_us = lambda us: advance_us(us)

gc.mem_free = lambda: 400_000
sys.print_exception = lambda e: traceback.print_exception(e)


def _check_ints(name, args):
    for a in args:
        if isinstance(a, float):
            raise TypeError("{}: float argument {!r} (MicroPython needs int)".format(name, a))


# --- framebuf ------------------------------------------------------------------
framebuf = types.ModuleType("framebuf")
framebuf.MONO_VLSB = 0
framebuf.RGB565 = 1
framebuf.GS4_HMSB = 2
framebuf.MONO_HLSB = 3


class FrameBuffer:
    def __init__(self, buffer, width, height, fmt):
        _check_ints("FrameBuffer", (width, height))
        self._fb_buf = buffer
        self._fb_w = width
        self._fb_h = height
        self._fb_fmt = fmt
        self.calls = 0

    def _op(self, name, *args):
        _check_ints(name, args)
        self.calls += 1
        advance_us(2)

    def fill(self, c):
        self._op("fill", c)
        if self._fb_fmt == framebuf.MONO_HLSB:
            for i in range(len(self._fb_buf)):
                self._fb_buf[i] = 0xFF if c else 0

    def fill_rect(self, x, y, w, h, c):
        self._op("fill_rect", x, y, w, h, c)

    def pixel(self, x, y, c=None):
        self._op("pixel", x, y)
        return 0

    def hline(self, x, y, w, c):
        self._op("hline", x, y, w, c)

    def vline(self, x, y, h, c):
        self._op("vline", x, y, h, c)

    def line(self, x1, y1, x2, y2, c):
        self._op("line", x1, y1, x2, y2, c)

    def rect(self, x, y, w, h, c, f=False):
        self._op("rect", x, y, w, h, c)

    def ellipse(self, x, y, xr, yr, c, f=False, m=15):
        self._op("ellipse", x, y, xr, yr, c, m)

    def poly(self, x, y, coords, c, f=False):
        self._op("poly", x, y, c, *coords)
        for v in coords:
            if not -32768 <= v <= 32767:
                raise OverflowError("poly coordinate out of int16 range")

    def blit(self, fbuf, x, y, key=-1, palette=None):
        self._op("blit", x, y, key)
        if not isinstance(fbuf, FrameBuffer):
            raise TypeError("blit needs a FrameBuffer")

    def text(self, s, x, y, c=1):
        self._op("text", x, y, c)
        if not isinstance(s, str):
            raise TypeError("text needs str")
        if self._fb_w > 8:
            on_text(s)
        if self._fb_fmt == framebuf.MONO_HLSB and self._fb_w == 8:
            # draw a simple box glyph so the scaled-text code has bits to render
            pattern = (0x00, 0x7E, 0x42, 0x5A, 0x5A, 0x42, 0x7E, 0x00)
            for i in range(8):
                self._fb_buf[i] = pattern[i] if s.strip() else 0


framebuf.FrameBuffer = FrameBuffer
sys.modules["framebuf"] = framebuf

# Hook for the simulated operator: called with every text drawn at scale 1.
on_text = lambda s: None  # noqa: E731


def set_text_hook(fn):
    global on_text
    on_text = fn


# --- machine -------------------------------------------------------------------
machine = types.ModuleType("machine")


class Hardware:
    """Behaviour of the simulated board; tests replace these callables."""
    button_value = staticmethod(lambda pin_no: 1)      # 1 = released
    adc_u16 = staticmethod(lambda pin_no: 0)
    uart_source = {}                                   # uart id -> callable(now_us) -> bytes
    pin_input = staticmethod(lambda pin_no: None)      # level of an input, None = last written
    pin_output = staticmethod(lambda pin_no, v: None)  # called when the firmware sets a pin
    i2c_devices = {}                                   # address -> object with i2c_read/i2c_write
    wdt_feeds = 0


machine.Hardware = Hardware


class Pin:
    IN = 0
    OUT = 1
    PULL_UP = 1
    IRQ_FALLING = 4
    IRQ_RISING = 8

    def __init__(self, n, mode=None, pull=None, value=None):
        self.n = n
        self._v = 1 if value is None else value
        self._irq = None
        self._last = None

    def value(self, v=None):
        if v is not None:
            self._v = v
            Hardware.pin_output(self.n, v)
            return None
        if self.n in (14, 15):
            v = Hardware.button_value(self.n)
            if self._last is not None and v != self._last and self._irq:
                self._irq(self)
            self._last = v
            return v
        v = Hardware.pin_input(self.n)
        return self._v if v is None else v

    def __call__(self, v=None):
        return self.value(v)

    def irq(self, handler=None, trigger=None):
        self._irq = handler


class UART:
    def __init__(self, uart_id, baudrate=115200, tx=None, rx=None, rxbuf=256, timeout=0, **kw):
        self.id = uart_id
        self.rxbuf = rxbuf
        self.buf = bytearray()
        self.dropped = 0

    def _fill(self):
        src = Hardware.uart_source.get(self.id)
        if src is None:
            return
        data = src(_now_us[0])
        room = self.rxbuf - len(self.buf)
        if len(data) > room:
            self.dropped += len(data) - room
            data = data[:room]
        self.buf += data

    def any(self):
        self._fill()
        return len(self.buf)

    def readinto(self, buf, nbytes=None):
        self._fill()
        n = len(buf) if nbytes is None else nbytes
        n = min(n, len(self.buf))
        if n == 0:
            return None
        buf[:n] = self.buf[:n]
        del self.buf[:n]
        return n


class I2C:
    """I2C controller; devices come from Hardware.i2c_devices, missing ones NACK."""

    def __init__(self, i2c_id, scl=None, sda=None, freq=400_000, **kw):
        self.id = i2c_id
        self.freq = freq

    def _device(self, addr, nbytes):
        advance_us((nbytes + 1) * 9 * 1e6 / self.freq)
        dev = Hardware.i2c_devices.get(addr)
        if dev is None:
            raise OSError(5)          # EIO: no ACK, as on the RP2
        return dev

    def readfrom_into(self, addr, buf):
        data = self._device(addr, len(buf)).i2c_read(len(buf))
        buf[:] = data

    def readfrom(self, addr, n):
        return bytes(self._device(addr, n).i2c_read(n))

    def writeto(self, addr, buf, stop=True):
        self._device(addr, len(buf)).i2c_write(bytes(buf))
        return len(buf)

    def scan(self):
        return sorted(Hardware.i2c_devices)


class ADC:
    def __init__(self, pin):
        self.n = pin.n if isinstance(pin, Pin) else pin

    def read_u16(self):
        return Hardware.adc_u16(self.n)


class PWM:
    def __init__(self, pin):
        self.pin = pin

    def freq(self, f=None):
        return 25_000

    def duty_u16(self, d):
        if not isinstance(d, int) or not 0 <= d <= 65535:
            raise ValueError("duty_u16 needs int 0..65535, got {!r}".format(d))


class SPI:
    def __init__(self, spi_id, baudrate=1_000_000, polarity=0, phase=0,
                 sck=None, mosi=None, miso=None):
        self.id = spi_id
        self.baudrate = baudrate

    def write(self, data):
        advance_us(len(data) * 8 * 1e6 / self.baudrate + 20)

    def __str__(self):
        return "SPI({}, baudrate={}, polarity=0, phase=0, bits=8, sck=10, mosi=11, miso=8)".format(
            self.id, self.baudrate)


class WDT:
    def __init__(self, id=0, timeout=5000):
        self.timeout = timeout

    def feed(self):
        Hardware.wdt_feeds += 1


class ResetRequest(Exception):
    """Raised by the fake machine.reset(), so a simulation can see the restart."""


def _reset():
    raise ResetRequest()


machine.Pin = Pin
machine.UART = UART
machine.I2C = I2C
machine.ADC = ADC
machine.PWM = PWM
machine.SPI = SPI
machine.WDT = WDT
machine.ResetRequest = ResetRequest
machine.reset = _reset
machine.PWRON_RESET = 1
machine.WDT_RESET = 3
machine.freq = lambda *f: 150_000_000
machine.reset_cause = lambda: 1
sys.modules["machine"] = machine
