"""Simulated BNO085 in I2C mode, as seen on the GY-BNO085 board (firmware 2.6.6).

Behaviour modelled from the bench tests on 19 Dec 2026:
- after RST goes high again: command response (channel 2, 0xF1) and
  "reset complete" (channel 1, 0x01) after boot_us
- Set Feature (channel 2, 0xFD) is executed but NOT answered with 0xFC
  (send_fc=True adds the answer, as other firmware versions do)
- input packets on channel 3: 0xFB base timestamp, accelerometer (0x01),
  game rotation vector (0x08)
- INT is low while a packet is waiting
- a 4-byte read returns the header and keeps the packet; a full read removes it

Driven by the virtual clock of host_stubs.
"""

import math
import struct

from host_stubs import _now_us

G = 9.80665


def quat_from_euler(roll_deg, pitch_deg, yaw_deg):
    """(w, x, y, z) for Z-Y-X rotation: yaw about z, then pitch about y, then roll about x."""
    r = math.radians(roll_deg) / 2
    p = math.radians(pitch_deg) / 2
    y = math.radians(yaw_deg) / 2
    cr, sr = math.cos(r), math.sin(r)
    cp, sp = math.cos(p), math.sin(p)
    cy, sy = math.cos(y), math.sin(y)
    return (cr * cp * cy + sr * sp * sy,
            sr * cp * cy - cr * sp * sy,
            cr * sp * cy + sr * cp * sy,
            cr * cp * sy - sr * sp * cy)


class FakeBNO085:
    def __init__(self, attitude=None, rst_pin=18, int_pin=19, boot_us=60_000,
                 respond=True, send_fc=False, queue_max=8):
        self.attitude = attitude or (lambda: (0.0, 0.0, 45.0))   # roll, pitch, yaw in deg
        self.rst_pin = rst_pin
        self.int_pin = int_pin
        self.boot_us = boot_us
        self.respond = respond        # False: ignores Set Feature
        self.send_fc = send_fc
        self.queue_max = queue_max
        self.queue = []
        self.seq = [0] * 6
        self.rep_seq = {}
        self.enabled = {}             # report id -> interval in us
        self.next_report = None
        self.rst_low = False
        self.boot_at = 0              # power-up: boots at t = 0 + boot_us
        self.generated = 0
        self.drop_every = 0           # drop every n-th sample (simulated loss)
        self.extra_report = None      # bytes of an unknown report added once
        self.writes = []

    # --- pins ---------------------------------------------------------------------
    def pin_output(self, pin, v):
        if pin != self.rst_pin:
            return
        if v == 0:
            self.rst_low = True
            self._clear()
        elif self.rst_low:
            self.rst_low = False
            self.boot_at = _now_us[0] + self.boot_us

    def pin_input(self, pin):
        if pin == self.int_pin:
            self._update()
            return 0 if self.queue else 1
        return None

    def spontaneous_reset(self):
        """The sensor restarts on its own (brown-out, watchdog)."""
        self._clear()
        self.boot_at = _now_us[0] + self.boot_us

    def _clear(self):
        self.queue = []
        self.enabled = {}
        self.next_report = None
        self.boot_at = None

    # --- packets ------------------------------------------------------------------
    def _packet(self, chan, payload):
        n = len(payload) + 4
        self.queue.append(bytes([n & 0xFF, n >> 8, chan, self.seq[chan]]) + bytes(payload))
        self.seq[chan] = (self.seq[chan] + 1) & 0xFF

    def _report_head(self, rid):
        s = self.rep_seq.get(rid, 0)
        self.rep_seq[rid] = (s + 1) & 0xFF
        return bytes([rid, s, 0x03, 0x00])        # id, sequence, status (accuracy 3), delay

    def _sample(self):
        roll, pitch, yaw = self.attitude()
        payload = bytearray([0xFB, 0x09, 0, 0, 0])
        if 0x01 in self.enabled:
            r = math.radians(roll)
            p = math.radians(pitch)
            g = (-math.sin(p), math.sin(r) * math.cos(p), math.cos(r) * math.cos(p))
            payload += self._report_head(0x01) + struct.pack(
                "<hhh", *(round(v * G * 256) for v in g))
        if 0x08 in self.enabled:
            w, x, y, z = quat_from_euler(roll, pitch, yaw)
            payload += self._report_head(0x08) + struct.pack(
                "<hhhh", *(round(v * 16384) for v in (x, y, z, w)))
        if self.extra_report is not None:
            payload += self.extra_report
            self.extra_report = None
        return payload

    def _update(self):
        now = _now_us[0]
        if self.rst_low:
            return
        if self.boot_at is not None and now >= self.boot_at:
            self.boot_at = None
            self._packet(2, bytes([0xF1, 0x00, 0x84]) + bytes(17))
            self._packet(1, bytes([0x01]))
        if self.next_report is None:
            return
        iv = min(self.enabled.values())
        while self.next_report <= now:
            payload = self._sample()
            self.generated += 1
            dropped = self.drop_every and self.generated % self.drop_every == 0
            if not dropped and len(self.queue) < self.queue_max:
                self._packet(3, payload)
            self.next_report += iv

    # --- I2C ----------------------------------------------------------------------
    def i2c_read(self, n):
        self._update()
        if not self.queue:
            return bytes(n)                       # header with length 0
        p = self.queue[0]
        out = p[:n] + bytes(max(0, n - len(p)))
        if n >= len(p):
            self.queue.pop(0)
        return out

    def i2c_write(self, buf):
        self._update()
        self.writes.append(buf)
        if self.rst_low or self.boot_at is not None or len(buf) < 5:
            return                                # still booting: command ignored
        chan = buf[2]
        if chan == 2 and buf[4] == 0xFD and self.respond:
            rid = buf[5]
            iv = struct.unpack_from("<I", buf, 9)[0]
            self.enabled[rid] = iv
            if self.next_report is None:
                self.next_report = _now_us[0] + iv
            if self.send_fc:
                self._packet(2, bytes([0xFC, rid, 0, 0, 0]) + buf[9:13] + bytes(8))
        elif chan == 1 and buf[4] == 0x01:        # soft reset
            self.spontaneous_reset()
