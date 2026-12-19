"""Host tests for the frame parsers (run on the PC: pytest firmware/tests)."""

import random
import struct

import host_stubs  # noqa: F401  (must come before the firmware imports)
from bno085_rvc import BNO085RVC
from tf02pro import NO_ECHO, OK, OVEREXPOSED, TF02Pro


class FakeUART:
    """Delivers a byte stream in random chunk sizes."""

    def __init__(self, data, seed=1):
        self.data = bytearray(data)
        self.rnd = random.Random(seed)
        self.window = 0

    def any(self):
        if self.window == 0 and self.data:
            self.window = min(len(self.data), self.rnd.randint(1, 40))
        return self.window

    def readinto(self, buf, nbytes=None):
        n = min(nbytes or len(buf), self.window)
        if n == 0:
            return None
        buf[:n] = self.data[:n]
        del self.data[:n]
        self.window -= n
        return n


def tf02_frame(dist, strength, temp_c):
    raw_t = int((temp_c + 256) * 8)
    f = bytearray(struct.pack("<BBHHH", 0x59, 0x59, dist, strength, raw_t))
    f.append(sum(f) & 0xFF)
    return bytes(f)


def rvc_frame(index, yaw, pitch, roll, ax, ay, az):
    body = struct.pack("<Bhhhhhh", index & 0xFF, yaw, pitch, roll, ax, ay, az) + b"\x00\x00\x00"
    return b"\xaa\xaa" + body + bytes([sum(body) & 0xFF])


def drain(reader):
    for _ in range(10_000):
        if not reader.uart.data and reader.uart.window == 0:
            break
        reader.poll()


def test_tf02_valid_frames_and_values():
    stream = b"".join(tf02_frame(123 + i, 800, 31.5) for i in range(50))
    r = TF02Pro(FakeUART(b"\x12\x59\x00" + stream))
    drain(r)
    assert r.frames == 50
    assert r.errors == 0
    assert r.dist_cm == 172
    assert r.strength == 800
    assert abs(r.temp_c() - 31.5) < 0.2
    assert r.status() == OK


def test_tf02_corrupt_frame_counts_error_and_resyncs():
    good = tf02_frame(200, 500, 25)
    bad = bytearray(tf02_frame(201, 500, 25))
    bad[4] ^= 0x01                       # flip one bit in the strength
    r = TF02Pro(FakeUART(good + bytes(bad) + good + good))
    drain(r)
    assert r.frames == 3
    assert r.errors == 1


def test_tf02_status():
    r = TF02Pro(FakeUART(tf02_frame(4500, 20, 25)))
    drain(r)
    assert r.status() == NO_ECHO
    r = TF02Pro(FakeUART(tf02_frame(0, 65535, 25)))
    drain(r)
    assert r.status() == OVEREXPOSED
    r = TF02Pro(FakeUART(tf02_frame(80, 59, 25)))
    drain(r)
    assert r.status() == NO_ECHO


def test_rvc_values_signs_and_index_gaps():
    frames = [rvc_frame(i, -12345, 250, -9000, 10, -20, 998) for i in range(250, 260)]
    del frames[3]                        # one lost frame
    # A stray header byte in front: the first frame must still be recovered.
    r = BNO085RVC(FakeUART(b"\xaa" + b"".join(frames)))
    drain(r)
    assert r.frames == 9
    assert r.errors == 1                 # the shifted frame is counted once
    assert r.lost == 1
    assert r.yaw_cd == -12345
    assert r.pitch_cd == 250
    assert r.roll_cd == -9000
    assert (r.ax_mg, r.ay_mg, r.az_mg) == (10, -20, 998)
    assert r.index == (259 & 0xFF)


def test_resync_on_random_noise():
    rnd = random.Random(7)
    good = [rvc_frame(i, rnd.randint(-18000, 17999), rnd.randint(-9000, 9000),
                      rnd.randint(-18000, 17999), 0, 0, 1000) for i in range(200)]
    stream = bytearray()
    for i, fr in enumerate(good):
        if i % 20 == 5:                  # noise burst between frames
            stream += bytes(rnd.randint(0, 255) for _ in range(rnd.randint(1, 30)))
        stream += fr
    r = BNO085RVC(FakeUART(stream, seed=3))
    drain(r)
    assert r.frames >= 195               # at most a few frames lost to the noise


def test_rvc_checksum_error():
    bad = bytearray(rvc_frame(1, 0, 0, 0, 0, 0, 1000))
    bad[-1] ^= 0xFF
    r = BNO085RVC(FakeUART(bytes(bad) + rvc_frame(2, 0, 0, 0, 0, 0, 1000)))
    drain(r)
    assert r.frames == 1
    assert r.errors == 1


def test_rgb_byte_swap():
    from st7789 import rgb
    assert rgb(255, 0, 0) == 0x00F8      # 0xF800 byte-swapped
    assert rgb(0, 0, 255) == 0x1F00      # 0x001F byte-swapped
    assert rgb(255, 255, 255) == 0xFFFF
