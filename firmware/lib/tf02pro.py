"""Parser for the Benewake TF02-Pro standard UART frame.

Frame (9 bytes): 0x59 0x59 Dist_L Dist_H Strength_L Strength_H Temp_L Temp_H
Checksum. Checksum = low 8 bits of the sum of bytes 0..7.
Distance in cm from the lens surface; temperature in deg C = Temp / 8 - 256.
"""

from framereader import FrameReader

OK = 0
NO_ECHO = 1        # signal too weak or out of range: normal in flight
OVEREXPOSED = 2    # strength 65535: sunlight or retro-reflector


class TF02Pro(FrameReader):
    def __init__(self, uart, strength_min=60, strength_overexposed=65535,
                 dist_no_echo_cm=4500):
        super().__init__(uart, 0x59, 9, True)
        self.strength_min = strength_min
        self.strength_overexposed = strength_overexposed
        self.dist_no_echo_cm = dist_no_echo_cm
        self.dist_cm = 0
        self.strength = 0
        self.temp_raw = 0

    def _decode(self, f):
        self.dist_cm = f[2] | (f[3] << 8)
        self.strength = f[4] | (f[5] << 8)
        self.temp_raw = f[6] | (f[7] << 8)

    def temp_c(self):
        return self.temp_raw / 8 - 256

    def status(self):
        """OK, NO_ECHO or OVEREXPOSED for the last frame."""
        if self.strength >= self.strength_overexposed:
            return OVEREXPOSED
        if (self.strength < self.strength_min or self.dist_cm == 0
                or self.dist_cm >= self.dist_no_echo_cm):
            return NO_ECHO
        return OK


STATUS_TEXT = ("OK", "NO ECHO", "OVEREXPOSED")
