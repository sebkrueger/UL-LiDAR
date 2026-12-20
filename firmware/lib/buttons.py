"""Debounced push buttons (active low) with press duration."""

import time

from machine import Pin

PRESSED = 1
RELEASED = 2


class Button:
    def __init__(self, pin_no, debounce_ms):
        self.pin = Pin(pin_no, Pin.IN, Pin.PULL_UP)
        self._debounce = debounce_ms
        self._stable = self.pin.value()
        self._cand = self._stable
        self._since = time.ticks_ms()
        self.pressed_ms = None      # ticks_ms of the last debounced press

    def update(self, now):
        """Returns PRESSED, RELEASED or None."""
        v = self.pin.value()
        if v != self._cand:
            self._cand = v
            self._since = now
        elif v != self._stable and time.ticks_diff(now, self._since) >= self._debounce:
            self._stable = v
            if v == 0:
                self.pressed_ms = now
                return PRESSED
            return RELEASED
        return None

    def down(self):
        return self._stable == 0

    def raw_down(self):
        return self.pin.value() == 0

    def held_ms(self, now):
        if not self.down() or self.pressed_ms is None:
            return 0
        return time.ticks_diff(now, self.pressed_ms)
