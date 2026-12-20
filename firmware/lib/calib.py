"""Calibration: stored values and the check of a calibration measurement.

Stored in the flash file system as JSON (CAL_FILE):
    {"v": 1, "d0": 42.31, "up": [x, y, z], "n": 3, "fw": "0.3.0", "crc": ...}

    d0   sensor height above ground in cm (LIDAR reading on the ground)
    up   direction of "up" in the IMU frame on the ground (ground attitude)
    n    number of calibrations so far
    crc  CRC-32 over a canonical text of the values (see _canonical)

Writing is atomic: the new file is written as CAL_FILE + ".tmp" and then
renamed over the old one (littlefs replaces the target in one step). A power
loss while saving leaves either the old or the new values, never a broken
file. A file with a wrong checksum counts as "no calibration".
"""

import json
import os

from measure import angle_deg

FORMAT_VERSION = 1

# reasons why a calibration was refused (texts in texts.py)
OK = 0
FAIL_IMU = 1          # too few IMU reports
FAIL_MOTION = 2       # aircraft moved or engine running
FAIL_LIDAR = 3        # too few valid LIDAR readings
FAIL_SPREAD = 4       # LIDAR readings not steady
FAIL_RANGE = 5        # distance outside CAL_DIST_MIN_CM .. CAL_DIST_MAX_CM
FAIL_AXES = 6         # rotation vector and accelerometer disagree
FAIL_MOUNT = 7        # nose direction (IMU_FORWARD_AXIS) points up or down
FAIL_SAVE = 8         # could not write the file
CANCELLED = 9


def crc32(data):
    crc = 0xFFFFFFFF
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = (crc >> 1) ^ (0xEDB88320 if crc & 1 else 0)
    return crc ^ 0xFFFFFFFF


def _canonical(d0, up, n, fw):
    return "{}|{:.2f}|{:.6f}|{:.6f}|{:.6f}|{}|{}".format(
        FORMAT_VERSION, d0, up[0], up[1], up[2], n, fw).encode()


class CalData:
    def __init__(self, d0, up, n=1, fw=""):
        self.d0 = d0
        self.up = up
        self.n = n
        self.fw = fw


def load(path):
    """Return CalData, or None if there is no valid file."""
    try:
        with open(path) as f:
            d = json.load(f)
        if d.get("v") != FORMAT_VERSION:
            return None
        d0 = float(d["d0"])
        up = [float(v) for v in d["up"]]
        n = int(d["n"])
        fw = str(d.get("fw", ""))
        if len(up) != 3 or crc32(_canonical(d0, up, n, fw)) != d["crc"]:
            return None
        return CalData(d0, up, n, fw)
    except (OSError, ValueError, KeyError, TypeError):
        return None


def save(path, cal):
    """Write atomically. Raises OSError if the flash cannot be written."""
    d0 = round(cal.d0, 2)
    up = [round(v, 6) for v in cal.up]
    text = json.dumps({"v": FORMAT_VERSION, "d0": d0, "up": up, "n": cal.n, "fw": cal.fw,
                       "crc": crc32(_canonical(d0, up, cal.n, cal.fw))})
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        f.write(text)
    try:
        os.rename(tmp, path)
    except OSError:
        # file systems that do not replace an existing target
        try:
            os.remove(path)
        except OSError:
            pass
        os.rename(tmp, path)


def evaluate(acc, cfg, ms, forward_ok):
    """Check a calibration measurement (measure.Accumulator over ms).

    Returns (reason, d0, up); reason OK means the values may be stored.
    """
    if acc.n_imu < cfg.IMU_FRAME_RATE_HZ * ms / 1000 * cfg.CAL_VALID_SHARE_MIN:
        return FAIL_IMU, None, None
    if not acc.still(cfg, ms):
        return FAIL_MOTION, None, None
    need = cfg.LIDAR_FRAME_RATE_HZ * ms / 1000 * cfg.CAL_VALID_SHARE_MIN
    if acc.n_lidar < need or acc.n_valid < acc.n_lidar * cfg.CAL_VALID_SHARE_MIN:
        return FAIL_LIDAR, None, None
    if acc.d_max - acc.d_min > cfg.CAL_DIST_SPREAD_CM:
        return FAIL_SPREAD, None, None
    d0 = acc.mean_d()
    if not cfg.CAL_DIST_MIN_CM <= d0 <= cfg.CAL_DIST_MAX_CM:
        return FAIL_RANGE, None, None
    up = acc.mean_up()
    acc_up = acc.mean_acc_up()
    if up is None or acc_up is None:
        return FAIL_IMU, None, None
    if angle_deg(up, acc_up) > cfg.IMU_ACC_CHECK_DEG:
        return FAIL_AXES, None, None
    if not forward_ok(up):
        return FAIL_MOUNT, None, None
    return OK, d0, up
