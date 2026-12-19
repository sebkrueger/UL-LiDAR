"""Parser for the BNO085 UART-RVC frame (PS0 = 1, PS1 = 0).

Frame (19 bytes, 100 Hz): 0xAA 0xAA Index Yaw Pitch Roll X Y Z MI MR Res Checksum
- Index: 8-bit counter, +1 per frame (gaps = lost frames)
- Yaw, pitch, roll: int16 little-endian, 0.01 deg
- X, Y, Z acceleration: int16 little-endian, mg (gravity included)
- Checksum: low 8 bits of the sum of bytes 2..17 (header excluded)

Values are stored as integers (centidegrees, mg) so that decoding allocates
no memory; convert to float only for display.
"""

import time

from framereader import FrameReader


def _s16(lo, hi):
    v = lo | (hi << 8)
    return v - 0x10000 if v & 0x8000 else v


class BNO085RVC(FrameReader):
    def __init__(self, uart, rst_pin=None):
        super().__init__(uart, 0xAA, 19, False)
        self._rst = rst_pin
        self.index = 0
        self.yaw_cd = 0
        self.pitch_cd = 0
        self.roll_cd = 0
        self.ax_mg = 0
        self.ay_mg = 0
        self.az_mg = 0

    def reset_stats(self):
        super().reset_stats()
        self.lost = 0             # frames missing according to the index byte
        self._last_index = -1

    def hardware_reset(self):
        """Pulse RST low; the BNO085 starts streaming RVC frames afterwards."""
        if self._rst is None:
            return
        self._rst(0)
        time.sleep_ms(10)
        self._rst(1)
        self._last_index = -1

    def _decode(self, f):
        idx = f[2]
        if self._last_index >= 0:
            self.lost += (idx - self._last_index - 1) & 0xFF
        self._last_index = idx
        self.index = idx
        self.yaw_cd = _s16(f[3], f[4])
        self.pitch_cd = _s16(f[5], f[6])
        self.roll_cd = _s16(f[7], f[8])
        self.ax_mg = _s16(f[9], f[10])
        self.ay_mg = _s16(f[11], f[12])
        self.az_mg = _s16(f[13], f[14])
