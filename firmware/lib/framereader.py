"""Synchronise on fixed-length UART frames that start with two equal header bytes.

Used by the TF02-Pro (0x59 0x59, 9 bytes) and the BNO085 UART-RVC
(0xAA 0xAA, 19 bytes) parsers. Reading is non-blocking: poll() takes what is
in the UART receive buffer and returns at once. No memory is allocated per
byte or per frame.
"""

import time


class FrameReader:
    def __init__(self, uart, header, length, sum_from_header, chunk=64):
        """sum_from_header: True if the checksum includes the two header bytes."""
        self.uart = uart
        self._hdr = header
        self._len = length
        self._hdr_sum = 2 * header if sum_from_header else 0
        self._rx = bytearray(chunk)
        self.frame = bytearray(length)
        self._pos = 0
        self._sum = 0
        self.last_ms = None       # ticks_ms of the last valid frame
        self.reset_stats()

    def reset_stats(self):
        self.frames = 0           # valid frames
        self.errors = 0           # checksum errors
        self.peak_fill = 0        # highest uart.any() seen

    def flush(self):
        """Throw away everything in the UART buffer and restart synchronisation."""
        while self.uart.any():
            self.uart.readinto(self._rx)
        self._pos = 0
        self._sum = 0

    def age_ms(self):
        """Milliseconds since the last valid frame (None if there was none)."""
        if self.last_ms is None:
            return None
        return time.ticks_diff(time.ticks_ms(), self.last_ms)

    def _decode(self, f):
        pass

    def _resync(self):
        """After a checksum error, look for a header inside the rejected frame.

        A stray header byte in front of a real frame (e.g. when reading starts
        in the middle of the stream) shifts the frame by one byte. Instead of
        losing the real frame, its bytes are moved to the front and reading
        continues. Returns the new (pos, sum). Only runs after errors.
        """
        f = self.frame
        hdr = self._hdr
        n = self._len
        for j in range(1, n):
            if f[j] == hdr and (j == n - 1 or f[j + 1] == hdr):
                k = n - j
                for i in range(k):
                    f[i] = f[j + i]
                s = 0
                for i in range(2, k):
                    s += f[i]
                return k, s
        return 0, 0

    def poll(self):
        """Process all waiting bytes. Returns the number of new valid frames."""
        uart = self.uart
        rx = self._rx
        size = len(rx)
        f = self.frame
        hdr = self._hdr
        last = self._len - 1
        pos = self._pos
        s = self._sum
        new = 0
        n = uart.any()
        if n > self.peak_fill:
            self.peak_fill = n
        while n > 0:
            k = uart.readinto(rx, n if n < size else size)
            if not k:
                break
            for i in range(k):
                b = rx[i]
                if pos < 2:
                    if b == hdr:
                        f[pos] = b
                        pos += 1
                    else:
                        pos = 0
                elif pos < last:
                    f[pos] = b
                    s += b
                    pos += 1
                else:
                    f[pos] = b
                    if ((s + self._hdr_sum) & 0xFF) == b:
                        self.frames += 1
                        new += 1
                        self._decode(f)
                        pos = 0
                        s = 0
                    else:
                        self.errors += 1
                        pos, s = self._resync()
            n = uart.any()
        self._pos = pos
        self._sum = s
        if new:
            self.last_ms = time.ticks_ms()
        return new
