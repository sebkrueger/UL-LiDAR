"""Host tests for the banded display transfer with sensor polling (ST7789.show).

Background: hardware test of 20 Dec 2026, IMU reports lost. A full frame takes
33 ms over SPI; with the drawing before it the IMU stayed unread for 60-90 ms,
and the BNO085 drops reports when its small queue is full. show() now sends
in bands and calls lcd.poll before and between them.
"""

import time

import pytest

import host_stubs  # noqa: F401  (must come before the firmware imports)
from fake_bno085 import FakeBNO085
from host_stubs import Hardware, _now_us
from machine import I2C, Pin

from bno085_shtp import BNO085SHTP
from st7789 import ST7789

import config as C


def make_lcd(band_rows=C.LCD_SHOW_BAND_ROWS):
    return ST7789(C.LCD_SPI_ID, C.LCD_SCK_PIN, C.LCD_MOSI_PIN, C.LCD_CS_PIN, C.LCD_DC_PIN,
                  C.LCD_RST_PIN, C.LCD_BL_PIN, C.LCD_SPI_BAUD, C.LCD_WIDTH, C.LCD_HEIGHT,
                  C.LCD_MADCTL, C.LCD_BGR, C.LCD_INVERT, C.BL_PWM_FREQ, band_rows=band_rows)


def record(lcd):
    """Capture SPI writes and poll calls; returns (pixel_writes, events)."""
    events = []
    orig = lcd.spi.write

    def write(data):
        events.append(("spi", bytes(data)))
        orig(data)

    lcd.spi.write = write
    lcd.poll = lambda: events.append(("poll", None))
    return events


def pixel_bands(events):
    # commands are 1 byte, window data 4 bytes; pixel bands are much longer
    return [d for kind, d in events if kind == "spi" and len(d) > 4]


@pytest.mark.parametrize("y0, y1, bands", [(0, 240, 4), (46, 196, 3), (0, 26, 1), (100, 160, 1)])
def test_bands_carry_exactly_the_requested_rows(y0, y1, bands):
    lcd = make_lcd()
    lcd.buffer[:] = bytes(range(256)) * (len(lcd.buffer) // 256)
    events = record(lcd)
    lcd.show(y0, y1)
    data = pixel_bands(events)
    row = C.LCD_WIDTH * 2
    assert len(data) == bands
    assert b"".join(data) == bytes(lcd.buffer[y0 * row:y1 * row])
    polls = [i for i, (kind, _) in enumerate(events) if kind == "poll"]
    assert len(polls) == bands                # once before, then between the bands
    assert events[-1][0] == "spi"             # no poll after the last band
    first_band = next(i for i, (k, d) in enumerate(events) if k == "spi" and len(d) > 4)
    assert polls[0] < first_band


def test_without_hook_and_without_bands():
    lcd = make_lcd(band_rows=0)
    lcd.buffer[:] = bytes(range(256)) * (len(lcd.buffer) // 256)
    events = record(lcd)
    lcd.poll = None
    lcd.show()
    assert pixel_bands(events) == [bytes(lcd.buffer)]
    assert not any(kind == "poll" for kind, _ in events)


def test_poll_now_calls_the_hook_only_if_set():
    lcd = make_lcd()
    lcd.poll_now()                            # no hook: nothing happens
    calls = []
    lcd.poll = lambda: calls.append(1)
    lcd.poll_now()
    assert calls == [1]


@pytest.fixture
def imu():
    saved = (Hardware.pin_input, Hardware.pin_output, dict(Hardware.i2c_devices))
    _now_us[0] = 0
    fake = FakeBNO085()                       # queue of 8 packets, as in the model
    Hardware.pin_input = staticmethod(fake.pin_input)
    Hardware.pin_output = staticmethod(fake.pin_output)
    Hardware.i2c_devices = {0x4B: fake}
    drv = BNO085SHTP(I2C(0, sda=Pin(20), scl=Pin(21)), 0x4B, Pin(19, Pin.IN, Pin.PULL_UP),
                     Pin(18, Pin.OUT, value=1), 10_000)
    drv.hardware_reset()
    t0 = time.ticks_ms()
    while time.ticks_diff(time.ticks_ms(), t0) < 300:
        drv.poll()
        time.sleep_ms(3)
    assert drv.frames > 0
    yield drv
    Hardware.pin_input, Hardware.pin_output, Hardware.i2c_devices = (
        staticmethod(saved[0]), staticmethod(saved[1]), saved[2])


def horizon_loop(lcd, drv, draw_ms, seconds):
    """Like the horizon view: read the sensors, draw for draw_ms (CPU busy in
    framebuf), then send the full frame."""
    t0 = time.ticks_ms()
    while time.ticks_diff(time.ticks_ms(), t0) < 100:   # drain the gap of the LCD init
        drv.poll()
        time.sleep_ms(3)
    drv.reset_stats()
    t0 = time.ticks_ms()
    while time.ticks_diff(time.ticks_ms(), t0) < seconds * 1000:
        drv.poll()
        time.sleep_ms(draw_ms)
        lcd.show()


def test_full_frames_without_hook_lose_imu_reports(imu):
    lcd = make_lcd(band_rows=0)               # 0.3.1 behaviour: one 33 ms transfer
    lcd.poll = None
    horizon_loop(lcd, imu, 45, 5)
    assert imu.poll_gap_max > 80
    assert imu.lost > 0


def test_banded_frames_with_hook_keep_every_report(imu):
    lcd = make_lcd()
    lcd.poll = imu.poll
    horizon_loop(lcd, imu, 45, 5)
    assert imu.lost == 0
    assert imu.poll_gap_max < 60              # the drawing time plus one read
    assert 480 <= imu.frames <= 510
