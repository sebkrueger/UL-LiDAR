"""Driver for the BNO085 over I2C (SH-2 reports via SHTP), PS0 = PS1 = 0.

Why I2C and not UART-RVC: on the GY-BNO085 board in use the RVC strap has no
effect, the sensor always starts in I2C mode (docs/hardware-decisions.md, E1).

Reports enabled (SH-2 reference manual, section 6.5):
- 0x08 game rotation vector: quaternion i, j, k, real as int16 Q14
  (gyro and accelerometer fusion without magnetometer, as in RVC mode)
- 0x01 accelerometer: x, y, z as int16 Q8 in m/s^2, gravity included

I2C transfer: the host first reads the 4-byte SHTP header (length LSB, length
MSB with bit 15 = continuation, channel, sequence number), then the whole
packet, header included. Input reports arrive on channel 3. Each packet starts
with a 0xFB base timestamp (5 bytes), followed by one or more reports.

The firmware of this sensor (version 2.6.6) does not answer Set Feature with a
Get Feature Response (0xFC). The driver therefore never waits for one. It sends
Set Feature when the sensor reports "reset complete" (channel 1, 0x01) or after
BOOT_TIMEOUT_MS, again whenever the sensor restarts on its own, and again when
no report has arrived for REPORT_TIMEOUT_MS.

INT (H_INTN, active low) means "packet waiting". poll() reads the pin level,
not its edges, so a missed edge cannot stall the stream.

The sensor queues one packet per sample (10 ms) and buffers only a few of
them: if the host does not read for too long, reports are dropped. The driver
counts the gaps in the sequence number (lost, loss_events, max_burst) and the
longest interval between two poll() calls (poll_gap_max), so a test can tell
whether the main loop reads often enough.

Like the RVC parser, the driver stores integers (centidegrees, mg). Roll, pitch
and yaw are computed from the quaternion only when they are read, so poll()
does no floating-point work and, once every packet length has been seen,
allocates no memory.
"""

import math
import time

_CHAN_EXECUTABLE = 1
_CHAN_CONTROL = 2
_CHAN_REPORTS = 3

_EXE_RESET_COMPLETE = 0x01
_SET_FEATURE = 0xFD
_BASE_TIMESTAMP = 0xFB
_TIMESTAMP_REBASE = 0xFA

ACCELEROMETER = 0x01
GAME_ROTATION_VECTOR = 0x08

# Length of the input reports that can appear in a channel 3 packet (SH-2 6.5)
_REPORT_LEN = {0x01: 10, 0x02: 10, 0x03: 10, 0x04: 10, 0x05: 14, 0x06: 10,
               0x08: 12, 0x09: 14, 0x28: 14, 0x29: 12}

BOOT_TIMEOUT_MS = 500       # send Set Feature even if "reset complete" got lost
REPORT_TIMEOUT_MS = 1000    # no report for this long -> send Set Feature again
_MAX_PACKETS_PER_POLL = 8
_BUF_SIZE = 256

_Q14 = 1 / 16384
_RAD2CD = 18000 / math.pi
_MG_Q14 = 6526              # 1000 / (256 * 9.80665) * 2^14: Q8 m/s^2 -> mg


def _s16(lo, hi):
    v = lo | (hi << 8)
    return v - 0x10000 if v & 0x8000 else v


class BNO085SHTP:
    """Same interface as BNO085RVC: poll(), frames, errors, lost, *_cd, *_mg."""

    def __init__(self, i2c, address=0x4B, int_pin=None, rst_pin=None, interval_us=10_000):
        self._i2c = i2c
        self._addr = address
        self._int = int_pin         # None: poll() tries one read every call
        self._rst = rst_pin         # None: hardware_reset() sends a soft reset
        self._interval_us = interval_us
        self._hdr = bytearray(4)
        self._buf = bytearray(_BUF_SIZE)
        self._mv = memoryview(self._buf)
        self._views = {}            # packet length -> memoryview, created once
        self._cmd = bytearray(21)
        self._tx_seq = bytearray(6)
        self._booting = True
        self._boot_ms = time.ticks_ms()
        self._watch_ms = self._boot_ms
        self.last_ms = None         # ticks_ms of the last rotation report
        self.resets = 0             # "reset complete" messages seen (ours included)
        self.enables = 0            # Set Feature rounds sent
        self.peak_packets = 0       # most packets handled in one poll()
        self.index = 0              # sequence number of the last rotation report
        self.accuracy = 0           # status bits 1:0 of the last rotation report
        self.ax_mg = 0
        self.ay_mg = 0
        self.az_mg = 0
        self._qi = 0
        self._qj = 0
        self._qk = 0
        self._qr = 16384
        self._euler_ok = False
        self._roll_cd = 0
        self._pitch_cd = 0
        self._yaw_cd = 0
        self.reset_stats()

    # --- statistics -------------------------------------------------------------
    def reset_stats(self):
        self.frames = 0             # rotation reports, one per IMU sample
        self.errors = 0             # I2C errors and undecodable packets
        self.lost = 0               # rotation reports missing by sequence number
        self.loss_events = 0        # gaps in the sequence (one gap may lose several)
        self.max_burst = 0          # most reports lost in one gap
        self.poll_gap_max = 0       # ms, longest interval between two poll() calls
        self.loss_gap = 0           # ms, longest of the two poll intervals before
        #                             the last gap was seen (the sensor may report
        #                             the gap only one poll after the pause)
        self._gap = 0
        self._gap_prev = 0
        self._poll_ms = time.ticks_ms()
        self._last_seq = -1

    def age_ms(self):
        """Milliseconds since the last rotation report (None if there was none)."""
        if self.last_ms is None:
            return None
        return time.ticks_diff(time.ticks_ms(), self.last_ms)

    # --- control ----------------------------------------------------------------
    def hardware_reset(self):
        """Restart the sensor. Reports start in poll() once it has booted."""
        if self._rst is not None:
            self._rst(0)
            time.sleep_ms(10)
            self._rst(1)
        else:
            c = self._cmd
            c[0] = 5
            c[1] = 0
            c[2] = _CHAN_EXECUTABLE
            c[3] = self._tx_seq[_CHAN_EXECUTABLE]
            c[4] = 1                # command "reset"
            self._write(_CHAN_EXECUTABLE, self._mv_cmd(5))
        self._booting = True
        self._boot_ms = time.ticks_ms()
        self._watch_ms = self._boot_ms
        self._last_seq = -1

    def flush(self):
        """Read and discard every waiting packet."""
        for _ in range(32):
            if self._read() <= 0:
                break

    def _mv_cmd(self, n):
        return memoryview(self._cmd)[:n]

    def _write(self, chan, data):
        try:
            self._i2c.writeto(self._addr, data)
        except OSError:
            self.errors += 1
        self._tx_seq[chan] = (self._tx_seq[chan] + 1) & 0xFF

    def _enable(self):
        """Send Set Feature for the rotation vector and the accelerometer."""
        self._booting = False
        self._watch_ms = time.ticks_ms()
        self.enables += 1
        c = self._cmd
        iv = self._interval_us
        for rid in (GAME_ROTATION_VECTOR, ACCELEROMETER):
            for i in range(21):
                c[i] = 0
            c[0] = 21
            c[2] = _CHAN_CONTROL
            c[3] = self._tx_seq[_CHAN_CONTROL]
            c[4] = _SET_FEATURE
            c[5] = rid
            c[9] = iv & 0xFF
            c[10] = (iv >> 8) & 0xFF
            c[11] = (iv >> 16) & 0xFF
            c[12] = (iv >> 24) & 0xFF
            self._write(_CHAN_CONTROL, c)

    # --- reading ----------------------------------------------------------------
    def _read(self):
        """Read one packet into _buf. Returns its length, 0 if none, -1 on an error."""
        if self._int is not None and self._int():
            return 0
        h = self._hdr
        try:
            self._i2c.readfrom_into(self._addr, h)
            n = (h[0] | (h[1] << 8)) & 0x7FFF
            if n == 0x7FFF:         # bus held high: no valid header
                self.errors += 1
                return -1
            if n < 4:
                return 0
            if n > _BUF_SIZE:
                n = _BUF_SIZE       # the sensor sends the rest as a continuation
            mv = self._views.get(n)
            if mv is None:
                mv = self._mv[:n]
                self._views[n] = mv
            self._i2c.readfrom_into(self._addr, mv)
        except OSError:
            self.errors += 1
            return -1
        return n

    def poll(self):
        """Handle all waiting packets. Returns the number of new rotation reports."""
        t = time.ticks_ms()
        gap = time.ticks_diff(t, self._poll_ms)
        self._poll_ms = t
        self._gap_prev = self._gap
        self._gap = gap
        if gap > self.poll_gap_max:
            self.poll_gap_max = gap
        new = 0
        count = 0
        while count < _MAX_PACKETS_PER_POLL:
            n = self._read()
            if n <= 0:
                break
            count += 1
            if self._hdr[1] & 0x80:
                continue            # tail of a long packet (advertisement)
            chan = self._hdr[2]
            if chan == _CHAN_REPORTS:
                new += self._reports(n)
            elif chan == _CHAN_EXECUTABLE and self._buf[4] == _EXE_RESET_COMPLETE:
                self.resets += 1
                self._last_seq = -1
                self._enable()
        if count > self.peak_packets:
            self.peak_packets = count
        now = time.ticks_ms()
        if new:
            self.last_ms = now
            self._watch_ms = now
        elif self._booting:
            if time.ticks_diff(now, self._boot_ms) >= BOOT_TIMEOUT_MS:
                self._enable()
        elif time.ticks_diff(now, self._watch_ms) >= REPORT_TIMEOUT_MS:
            self._enable()
        return new

    def _reports(self, n):
        b = self._buf
        i = 4
        new = 0
        while i < n:
            rid = b[i]
            if rid == _BASE_TIMESTAMP or rid == _TIMESTAMP_REBASE:
                i += 5
                continue
            length = _REPORT_LEN.get(rid, 0)
            if length == 0 or i + length > n:
                self.errors += 1    # unknown report or truncated packet
                break
            if rid == GAME_ROTATION_VECTOR:
                seq = b[i + 1]
                if self._last_seq >= 0:
                    d = (seq - self._last_seq - 1) & 0xFF
                    if d:
                        self.lost += d
                        self.loss_events += 1
                        if d > self.max_burst:
                            self.max_burst = d
                        g = self._gap if self._gap > self._gap_prev else self._gap_prev
                        self.loss_gap = g
                self._last_seq = seq
                self.index = seq
                self.accuracy = b[i + 2] & 3
                self._qi = _s16(b[i + 4], b[i + 5])
                self._qj = _s16(b[i + 6], b[i + 7])
                self._qk = _s16(b[i + 8], b[i + 9])
                self._qr = _s16(b[i + 10], b[i + 11])
                self._euler_ok = False
                self.frames += 1
                new += 1
            elif rid == ACCELEROMETER:
                self.ax_mg = (_s16(b[i + 4], b[i + 5]) * _MG_Q14 + 8192) >> 14
                self.ay_mg = (_s16(b[i + 6], b[i + 7]) * _MG_Q14 + 8192) >> 14
                self.az_mg = (_s16(b[i + 8], b[i + 9]) * _MG_Q14 + 8192) >> 14
            i += length
        return new

    # --- attitude ---------------------------------------------------------------
    def quaternion(self):
        """Last rotation as (real, i, j, k), each scaled to 1.0."""
        return self._qr * _Q14, self._qi * _Q14, self._qj * _Q14, self._qk * _Q14

    def _update_euler(self):
        """Roll about x, pitch about y, yaw about z (Z-Y-X order), as in RVC."""
        self._euler_ok = True
        w, x, y, z = self.quaternion()
        n = math.sqrt(w * w + x * x + y * y + z * z)
        if n == 0:
            return
        w /= n
        x /= n
        y /= n
        z /= n
        sinp = 2 * (w * y - z * x)
        if sinp > 1:
            sinp = 1.0
        elif sinp < -1:
            sinp = -1.0
        self._roll_cd = round(math.atan2(2 * (w * x + y * z), 1 - 2 * (x * x + y * y)) * _RAD2CD)
        self._pitch_cd = round(math.asin(sinp) * _RAD2CD)
        self._yaw_cd = round(math.atan2(2 * (w * z + x * y), 1 - 2 * (y * y + z * z)) * _RAD2CD)

    @property
    def roll_cd(self):
        if not self._euler_ok:
            self._update_euler()
        return self._roll_cd

    @property
    def pitch_cd(self):
        if not self._euler_ok:
            self._update_euler()
        return self._pitch_cd

    @property
    def yaw_cd(self):
        if not self._euler_ok:
            self._update_euler()
        return self._yaw_cd
