"""Measurement pipeline: attitude, gear height, filtering, rest detection.

Attitude
    The BNO085 game rotation vector gives the orientation of the sensor. From
    it the firmware only uses the direction of "up" in the sensor frame. At
    calibration the aircraft stands on the ground; that "up" (up0) defines
    the ground attitude, and the LIDAR points straight down along -up0.

    LIDAR tilt:     cos(tilt) = up . up0
    pitch change:   sin(d_pitch) = up . f0   (f0: nose direction at calibration)
    roll change:    sin(d_roll) = -(up . y0) (y0: right wing at calibration,
                                              right wing down positive)
    horizon:        pitch and roll of the longitudinal axis against the true
                    horizontal, using AIRCRAFT_GROUND_PITCH_DEG

    No axis mapping is needed for the height; for the horizon only the rough
    nose direction IMU_FORWARD_AXIS.

Gear height (cm), per valid LIDAR reading d: height of the lowest main wheel
    h = (d - d0 - D) * cos(tilt) - L * sin(d_pitch) - T * |sin(d_roll)|

    d0  calibrated sensor height (aircraft standing, gear compressed)
    D   GEAR_DROP_CM: the wheels hang this much lower in flight (gear unloaded)
    L   LIDAR_LEVER_ARM_CM: LIDAR ahead of the main gear axle (+) or behind (-)
    T   GEAR_HALF_TRACK_CM: lateral distance from the LIDAR to a main wheel

    All four are measured on level ground in the ground attitude. The vertical
    position of any point fixed to the aircraft is its offset from the LIDAR
    projected on "up", so the formula is exact for a rigid aircraft over flat
    ground (the wheel radius adds less than 0.3 cm at 10 deg pitch). With
    D = L = T = 0 it is the plain tilt correction (d - d0) * cos(tilt).

Filter
    median of the last MEDIAN_N valid readings (rejects single outliers,
    about 20 ms delay at 100 Hz), then a quantizer in STEP_CM steps with
    hysteresis HYST_CM: the shown step changes only once the value is HYST_CM
    past the step boundary. No averaging, so climb and descent are shown
    without delay.
"""

import math
import time

import tf02pro
from tf02pro import TF02Pro

_DEG = math.pi / 180


# --- small vector helpers (3-tuples or lists) -----------------------------------
def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def normalize(a):
    n = math.sqrt(dot(a, a))
    if n == 0:
        return None
    return (a[0] / n, a[1] / n, a[2] / n)


def angle_deg(a, b):
    """Angle between two unit vectors in degrees."""
    c = dot(a, b)
    if c > 1:
        c = 1.0
    elif c < -1:
        c = -1.0
    return math.acos(c) / _DEG


def up_from_quaternion(w, x, y, z):
    """Direction of 'up' in the sensor frame (third row of the rotation matrix).

    Same convention as the Euler angles in bno085_shtp.py: roll = atan2(uy, uz),
    pitch = -asin(ux).
    """
    return normalize((2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)))


def wrap180(a):
    while a > 180:
        a -= 360
    while a < -180:
        a += 360
    return a


# --- attitude -------------------------------------------------------------------------
class Attitude:
    def __init__(self, cfg):
        self.cfg = cfg
        self.up = (0.0, 0.0, 1.0)
        self.has_data = False
        self.calibrated = False
        self.cos_tilt = 1.0
        self.sin_dpitch = 0.0
        self.sin_droll = 0.0
        self.gear_offset_cm = 0.0  # L * sin(d_pitch) + T * |sin(d_roll)|
        self.tilt_deg = 0.0
        self.pitch = 0.0          # horizon, damped, degrees
        self.roll = 0.0
        self._last_ms = None
        self._up0 = None

    def set_calibration(self, up0):
        """Define the ground attitude. Returns False if the nose direction is unclear."""
        cfg = self.cfg
        up0 = normalize(up0)
        if up0 is None:
            return False
        f = cfg.IMU_FORWARD_AXIS
        k = dot(f, up0)
        ff = dot(f, f)
        if ff - k * k < 0.09 * ff:            # nose direction nearly vertical
            return False
        f0 = normalize((f[0] - k * up0[0], f[1] - k * up0[1], f[2] - k * up0[2]))
        d0 = (-up0[0], -up0[1], -up0[2])
        y0 = cross(d0, f0)                    # right wing
        g = cfg.AIRCRAFT_GROUND_PITCH_DEG * _DEG
        cg = math.cos(g)
        sg = math.sin(g)
        # longitudinal axis and normal axis of the aircraft at ground attitude
        self._xb = (cg * f0[0] - sg * d0[0], cg * f0[1] - sg * d0[1], cg * f0[2] - sg * d0[2])
        self._zb = (sg * f0[0] + cg * d0[0], sg * f0[1] + cg * d0[1], sg * f0[2] + cg * d0[2])
        self._y0 = y0
        self._f0 = f0
        self._up0 = up0
        self.calibrated = True
        self._last_ms = None
        self._update_derived(True)
        return True

    def clear_calibration(self):
        self.calibrated = False
        self._up0 = None
        self.cos_tilt = 1.0
        self.sin_dpitch = 0.0
        self.sin_droll = 0.0
        self.gear_offset_cm = 0.0
        self.tilt_deg = 0.0

    def update(self, quat, now_ms):
        u = up_from_quaternion(*quat)
        if u is None:
            return
        self.up = u
        self.has_data = True
        self._update_derived(False, now_ms)

    def _update_derived(self, reset, now_ms=None):
        if not self.calibrated:
            return
        cfg = self.cfg
        u = self.up
        c = dot(u, self._up0)
        if c > 1:
            c = 1.0
        self.cos_tilt = c
        self.tilt_deg = math.acos(c) / _DEG if c > -1 else 180.0
        self.sin_dpitch = dot(u, self._f0)
        self.sin_droll = -dot(u, self._y0)
        self.gear_offset_cm = (cfg.LIDAR_LEVER_ARM_CM * self.sin_dpitch
                               + cfg.GEAR_HALF_TRACK_CM * abs(self.sin_droll))
        sp = dot(u, self._xb)
        if sp > 1:
            sp = 1.0
        elif sp < -1:
            sp = -1.0
        pitch = math.asin(sp) / _DEG + cfg.HORIZON_TRIM_DEG
        roll = math.atan2(-dot(u, self._y0), -dot(u, self._zb)) / _DEG
        if reset or now_ms is None or self._last_ms is None:
            self.pitch = pitch
            self.roll = roll
        else:
            dt = time.ticks_diff(now_ms, self._last_ms) / 1000
            if dt > 0:
                a = dt / (cfg.HORIZON_TAU_S + dt)
                self.pitch += a * (pitch - self.pitch)
                self.roll = wrap180(self.roll + a * wrap180(roll - self.roll))
        if now_ms is not None:
            self._last_ms = now_ms

    def deviation_deg(self, up):
        """Angle between an 'up' vector and the calibrated one."""
        if self._up0 is None:
            return 0.0
        return angle_deg(up, self._up0)


# --- height filter ------------------------------------------------------------------
class Median:
    """Median of the last n values, without allocating memory."""

    def __init__(self, n):
        self._n = n
        self._ring = [0.0] * n
        self._tmp = [0.0] * n
        self._i = 0
        self.count = 0

    def reset(self):
        self.count = 0
        self._i = 0

    def add(self, v):
        self._ring[self._i] = v
        self._i = (self._i + 1) % self._n
        if self.count < self._n:
            self.count += 1

    def value(self):
        c = self.count
        if c == 0:
            return None
        t = self._tmp
        r = self._ring
        for i in range(c):
            t[i] = r[i]
        # insertion sort of at most n values (n = 5)
        for i in range(1, c):
            v = t[i]
            j = i - 1
            while j >= 0 and t[j] > v:
                t[j + 1] = t[j]
                j -= 1
            t[j + 1] = v
        if c & 1:
            return t[c // 2]
        return (t[c // 2 - 1] + t[c // 2]) / 2


class Quantizer:
    """Round to `step` cm with hysteresis; returns the shown value in cm (int)."""

    def __init__(self, step, hyst):
        self.step = step
        self.hyst = hyst
        self.shown = None

    def reset(self):
        self.shown = None

    def update(self, h):
        if h < 0:
            h = 0.0
        s = self.shown
        lim = self.step / 2 + self.hyst
        if s is None or h > s + lim or h < s - lim:
            self.shown = int((h + self.step / 2) // self.step) * self.step
        return self.shown


# --- LIDAR with per-reading processing ----------------------------------------------
class Lidar(TF02Pro):
    """TF02-Pro parser that classifies and filters every single frame.

    FrameReader.poll() calls _decode() once per valid frame, so the median sees
    all 100 readings per second even if the main loop runs slower.
    """

    def __init__(self, uart, cfg):
        super().__init__(uart, cfg.LIDAR_STRENGTH_MIN, cfg.LIDAR_STRENGTH_OVEREXPOSED,
                         cfg.LIDAR_DIST_NO_ECHO_CM)
        self.cfg = cfg
        self.median = Median(cfg.MEDIAN_N)
        self.d0 = 0.0              # calibrated sensor height, cm
        self.drop = cfg.GEAR_DROP_CM
        self.cos_tilt = 1.0        # set by the application from the attitude
        self.offset_cm = 0.0       # Attitude.gear_offset_cm, set by the application
        self.last_status = None
        self.last_valid_ms = None
        self.last_noecho_ms = None
        self.last_over_ms = None
        self.sinks = []            # objects with .lidar(status, dist_cm)

    def _decode(self, f):
        TF02Pro._decode(self, f)
        now = time.ticks_ms()
        st = self.status()
        self.last_status = st
        if st == tf02pro.OK:
            last = self.last_valid_ms
            if last is None or time.ticks_diff(now, last) > self.cfg.STALE_MS:
                self.median.reset()      # do not mix in old readings after a gap
            self.last_valid_ms = now
            self.median.add((self.dist_cm - self.d0 - self.drop) * self.cos_tilt
                            - self.offset_cm)
        elif st == tf02pro.NO_ECHO:
            self.last_noecho_ms = now
        else:
            self.last_over_ms = now
        for s in self.sinks:
            s.lidar(st, self.dist_cm)

    def height(self, now):
        """Filtered gear height in cm, or None if there is no recent valid reading."""
        last = self.last_valid_ms
        if last is None or time.ticks_diff(now, last) > self.cfg.STALE_MS:
            return None
        return self.median.value()


def age(now, t):
    """Milliseconds since t, or a very large number if t is None."""
    if t is None:
        return 1 << 29
    return time.ticks_diff(now, t)


# --- rest detection and averaging ---------------------------------------------------
class Accumulator:
    """Collects LIDAR and IMU readings over a period (rest check, calibration)."""

    def __init__(self):
        self.reset(0)

    def reset(self, now):
        self.t0 = now
        self.n_imu = 0
        self.up_first = None
        self.min_dot = 1.0
        self.acc_min = 1 << 30
        self.acc_max = -1
        self.ux = self.uy = self.uz = 0.0
        self.ax = self.ay = self.az = 0
        self.n_lidar = 0
        self.n_valid = 0
        self.d_min = 1 << 30
        self.d_max = -1
        self.d_sum = 0

    def imu(self, up, ax, ay, az, n=1):
        """n: number of new IMU reports since the last call (the loop may be slower)."""
        self.n_imu += n
        if self.up_first is None:
            self.up_first = up
        else:
            c = dot(up, self.up_first)
            if c < self.min_dot:
                self.min_dot = c
        a = math.sqrt(ax * ax + ay * ay + az * az)
        if a < self.acc_min:
            self.acc_min = a
        if a > self.acc_max:
            self.acc_max = a
        self.ux += up[0]
        self.uy += up[1]
        self.uz += up[2]
        self.ax += ax
        self.ay += ay
        self.az += az

    def lidar(self, st, d):
        self.n_lidar += 1
        if st == tf02pro.OK:
            self.n_valid += 1
            self.d_sum += d
            if d < self.d_min:
                self.d_min = d
            if d > self.d_max:
                self.d_max = d

    # --- results ----------------------------------------------------------------
    def still(self, cfg, ms):
        """IMU at rest: enough reports, no attitude change, no vibration."""
        need = cfg.IMU_FRAME_RATE_HZ * ms / 1000 * cfg.CAL_VALID_SHARE_MIN
        if self.n_imu < need:
            return False
        if self.acc_max - self.acc_min > cfg.REST_ACC_PP_MG:
            return False
        return self.min_dot >= math.cos(cfg.REST_ANGLE_MAX_DEG * _DEG)

    def ground(self, cfg, ms):
        """LIDAR shows a short, steady distance (aircraft standing on the ground)."""
        need = cfg.LIDAR_FRAME_RATE_HZ * ms / 1000 * cfg.CAL_VALID_SHARE_MIN
        if self.n_lidar < need or self.n_valid < self.n_lidar * cfg.CAL_VALID_SHARE_MIN:
            return False
        if self.d_max - self.d_min > cfg.CAL_DIST_SPREAD_CM:
            return False
        m = self.mean_d()
        return cfg.CAL_DIST_MIN_CM <= m <= cfg.CAL_DIST_MAX_CM

    def mean_d(self):
        return self.d_sum / self.n_valid if self.n_valid else None

    def mean_up(self):
        return normalize((self.ux, self.uy, self.uz)) if self.n_imu else None

    def mean_acc_up(self):
        return normalize((self.ax, self.ay, self.az)) if self.n_imu else None


class RestMonitor:
    """Tumbling windows of REST_WINDOW_MS; the result of the last full window."""

    def __init__(self, cfg, now):
        self.cfg = cfg
        self.acc = Accumulator()
        self.acc.reset(now)
        self.windows = 0           # completed windows
        self.still = False
        self.ground = False
        self.mean_d = None
        self.mean_up = None

    def lidar(self, st, d):
        self.acc.lidar(st, d)

    def imu(self, up, ax, ay, az, n=1):
        self.acc.imu(up, ax, ay, az, n)

    def update(self, now):
        """Returns True when a window has just been completed."""
        ms = self.cfg.REST_WINDOW_MS
        if time.ticks_diff(now, self.acc.t0) < ms:
            return False
        a = self.acc
        self.still = a.still(self.cfg, ms)
        self.ground = a.ground(self.cfg, ms)
        self.mean_d = a.mean_d()
        self.mean_up = a.mean_up()
        self.windows += 1
        a.reset(now)
        return True


class RateWindow:
    """Frames per second and error share of one reader, per 1 s window."""

    def __init__(self, reader, now):
        self.r = reader
        self.t = now
        self.f = reader.frames
        self.e = reader.errors
        self.rate = None           # None until the first window is complete
        self.error_share = 0.0
        self.errors = 0

    def update(self, now):
        dt = time.ticks_diff(now, self.t)
        if dt < 1000:
            return False
        frames = self.r.frames - self.f
        errors = self.r.errors - self.e
        if frames < 0 or errors < 0:        # statistics were reset
            frames = errors = 0
        self.rate = frames * 1000 / dt
        total = frames + errors
        self.error_share = errors / total if total else 0.0
        self.errors = errors
        self.f = self.r.frames
        self.e = self.r.errors
        self.t = now
        return True
