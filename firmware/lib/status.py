"""State of the height display: what the main view shows.

Priority (highest first):

    FAULT      red, full screen. LIDAR sends no frames, IMU silent, LIDAR
               over-voltage. Shown in flight too: the pilot must know that
               no height information is coming.
    NO_CAL     red, full screen: no calibration stored.
    DISTURBED  yellow: frames arrive but no trustworthy reading (overexposed,
               no valid reading for STALE_MS, too few frames, checksum errors,
               tilt beyond TILT_MAX_DEG, LIDAR temperature out of range).
    IN_FLIGHT  grey, subtle: frames arrive without a ground echo, or the
               height is above the display range. Normal in flight.
    VALUE      the number.

A state with a higher priority is shown at once. Going back to a lower one
waits until the current state has been visible for BOX_HOLD_MS, so a warning
cannot flicker and the number reappears only when it is steady.
"""

import time

import tf02pro
from measure import age

VALUE = 0
IN_FLIGHT = 1
DISTURBED = 2
NO_CAL = 3
FAULT = 4

# reasons
R_NONE = 0
R_LIDAR_NODATA = 1
R_IMU = 2
R_OVERVOLTAGE = 3
R_OVEREXPOSED = 4
R_STALE = 5
R_RATE = 6
R_ERRORS = 7
R_TILT = 8
R_TEMP = 9
R_NO_ECHO = 10
R_ABOVE_RANGE = 11


class Inputs:
    """Snapshot handed to evaluate(); filled by the application every loop."""

    def __init__(self):
        self.calibrated = False
        self.u_lidar = 9.0
        self.lidar_rate = None
        self.lidar_error_share = 0.0
        self.tilt_deg = 0.0
        self.height = None          # filtered gear height in cm, or None
        self.imu_last_ms = None


def evaluate(now, lidar, inp, cfg, in_flight):
    """Raw state from the current readings. Returns (state, reason)."""
    if inp.u_lidar > cfg.ULIDAR_ALARM_HIGH:
        return FAULT, R_OVERVOLTAGE
    if age(now, lidar.last_ms) > cfg.LIDAR_FAIL_MS:
        return FAULT, R_LIDAR_NODATA
    if age(now, inp.imu_last_ms) > cfg.IMU_FAIL_MS:
        return FAULT, R_IMU
    if not inp.calibrated:
        return NO_CAL, R_NONE
    t = lidar.temp_c()
    if not cfg.LIDAR_TEMP_MIN_C <= t <= cfg.LIDAR_TEMP_MAX_C:
        return DISTURBED, R_TEMP
    if inp.lidar_rate is not None:
        if inp.lidar_rate < cfg.LIDAR_RATE_MIN_HZ:
            return DISTURBED, R_RATE
        if inp.lidar_error_share > cfg.LIDAR_ERROR_SHARE_MAX:
            return DISTURBED, R_ERRORS
    if inp.tilt_deg > cfg.TILT_MAX_DEG:
        return DISTURBED, R_TILT
    if inp.height is not None:
        if in_flight:
            return IN_FLIGHT, R_ABOVE_RANGE
        return VALUE, R_NONE
    if lidar.last_status == tf02pro.NO_ECHO and age(now, lidar.last_noecho_ms) <= cfg.STALE_MS:
        return IN_FLIGHT, R_NO_ECHO
    if age(now, lidar.last_over_ms) <= cfg.STALE_MS * 4:
        return DISTURBED, R_OVEREXPOSED
    return DISTURBED, R_STALE


class Status:
    def __init__(self, cfg):
        self.cfg = cfg
        self.state = None
        self.reason = R_NONE
        self.since = 0
        self.in_flight = False

    def update_in_flight(self, height):
        """Hysteresis between the number and 'in flight' at the top of the range."""
        if height is None:
            return self.in_flight
        if height >= self.cfg.INFLIGHT_ENTER_CM:
            self.in_flight = True
        elif height < self.cfg.INFLIGHT_LEAVE_CM:
            self.in_flight = False
        return self.in_flight

    def update(self, now, state, reason):
        """Apply the hold time. Returns True if the shown state or reason changed."""
        cur = self.state
        if cur is None or state > cur:
            changed = state != cur or reason != self.reason
            self.state = state
            self.reason = reason
            self.since = now
            return changed
        if state == cur:
            if reason != self.reason:
                self.reason = reason
                return True
            return False
        if time.ticks_diff(now, self.since) >= self.cfg.BOX_HOLD_MS:
            self.state = state
            self.reason = reason
            self.since = now
            return True
        return False
