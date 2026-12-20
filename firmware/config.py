"""Pins and constants of the UL-LIDAR ground clearance display.

Pin assignment: docs/hardware-decisions.md, section 3 (pin assignment v2.3).
Performance limits: firmware/README.md, "Performance acceptance criteria".
Application settings (views, filter, calibration): firmware/README.md, step 2.
"""

# 0.x until the first operational use in the aircraft, then 1.0
FIRMWARE_VERSION = "0.3.3"

# --- Clocks -----------------------------------------------------------------
CPU_FREQ = 150_000_000
# Peripheral clock for UART and SPI: MicroPython's default is 48 MHz. SPI can
# then run at 24 MHz at most, and its 5th harmonic (120 MHz) lies in the
# aviation band (E4). With 150 MHz, SPI gets 150 / 4 = 37.5 MHz.
# MicroPython allows only 48 MHz or the same value as CPU_FREQ.
PERI_FREQ = 150_000_000

# --- LIDAR Benewake TF02-Pro, UART0 -----------------------------------------
LIDAR_UART_ID = 0
LIDAR_TX_PIN = 0              # GP0 -> TF02-Pro RX (via R1 220 ohm)
LIDAR_RX_PIN = 1              # GP1 <- TF02-Pro TX (via R2 220 ohm)
LIDAR_BAUD = 115200
LIDAR_FRAME_RATE_HZ = 100

# TF02-Pro product manual A01: strength < 60 -> unreliable, distance = 4500 cm;
# strength = 65535 -> overexposed, distance = 0 cm. Zero point = lens surface.
LIDAR_STRENGTH_MIN = 60
LIDAR_STRENGTH_OVEREXPOSED = 65535
LIDAR_DIST_NO_ECHO_CM = 4500
LIDAR_TEMP_MIN_C = -20
LIDAR_TEMP_MAX_C = 60

# --- IMU BNO085 over I2C (SHTP), I2C0 ---------------------------------------
# UART-RVC does not work on the GY-BNO085 board in use (hardware decisions E1):
# PS0 = PS1 = GND, I2C mode.
IMU_I2C_ID = 0
IMU_SDA_PIN = 20              # GP20 <-> BNO SDA (I2C0 SDA)
IMU_SCL_PIN = 21              # GP21 -> BNO SCL (I2C0 SCL)
IMU_I2C_FREQ = 400_000        # maximum of the BNO08x
IMU_I2C_ADDR = 0x4B           # AD0 pulled high on the GY board (0x4A with AD0 low)
IMU_INT_PIN = 19              # GP19 <- BNO INT, active low, required
IMU_RST_PIN = 18              # GP18 -> BNO RST, active low
IMU_FRAME_RATE_HZ = 100
IMU_REPORT_INTERVAL_US = 1_000_000 // IMU_FRAME_RATE_HZ

UART_RXBUF = 512              # bytes, LIDAR UART; holds about 0.5 s of LIDAR data

# --- Display Waveshare 2inch LCD Module (ST7789), SPI1 ----------------------
LCD_SPI_ID = 1
LCD_SCK_PIN = 10
LCD_MOSI_PIN = 11
LCD_CS_PIN = 9
LCD_DC_PIN = 8
LCD_RST_PIN = 12
LCD_BL_PIN = 13               # backlight, PWM
LCD_SPI_BAUD = 37_500_000     # E4: no harmonic in the aviation band 118-137 MHz
LCD_WIDTH = 320
LCD_HEIGHT = 240
# MADCTL register (0x36): 0x70 = landscape as in the Waveshare demo,
# 0xB0 = landscape rotated by 180 deg. Picture mirrored -> try 0x30 or 0xF0.
# 0xB0: the module sits rotated by 180 deg in enclosure v6 (hwtest, 17 Dec 2026).
LCD_MADCTL = 0xB0
LCD_BGR = False               # True if red and blue are swapped
LCD_INVERT = True             # False if all colours look like a negative
BL_PWM_FREQ = 25_000          # Hz, above the audio band (no whine in the intercom)
BACKLIGHT_PERCENT = 100       # application; full brightness for sunlight
# show() sends the picture in bands of this many rows and reads the sensors
# before and between the bands: 60 rows = 38,400 bytes, about 8 ms at 37.5 MHz.
# A full frame in one piece takes 33 ms; together with the drawing the IMU
# then stayed unread for 60-90 ms (hwtest 20 Dec 2026: IMU reports lost).
LCD_SHOW_BAND_ROWS = 60

# Allowed SPI clock bands from E4 (Hz): no harmonic n * f in 118-137 MHz
SPI_ALLOWED_BANDS = (
    (34_300_000, 39_300_000),
    (45_700_000, 59_000_000),
)

# --- Buttons ----------------------------------------------------------------
BTN_GREEN_PIN = 14            # active low, 10 k pull-up + 100 nF
BTN_RED_PIN = 15              # active low, 10 k pull-up + 100 nF
DEBOUNCE_MS = 30

# --- Voltage monitoring -----------------------------------------------------
ADC_ULIDAR_PIN = 26           # ADC0, divider R5 100 k / R6 22 k (1 %), range 18.3 V
ADC_VSYS_PIN = 29             # ADC3, internal divider 3:1
ADC_VREF = 3.3
ULIDAR_DIVIDER = 122 / 22      # (R5 + R6) / R6, 9 V -> 1.62 V at GP26
VSYS_DIVIDER = 3.0
# Correction factors: compare once with a multimeter, then set
# CAL = U_multimeter / U_displayed.
ULIDAR_CAL = 0.9713           # 19 Dec 2026: display 9.41 V, multimeter 9.14 V
VSYS_CAL = 1.0

ULIDAR_TEST_MIN = 8.8         # V, hardware test (step-up set to 9.0 V)
ULIDAR_TEST_MAX = 9.2
ULIDAR_WARN_LOW = 8.0         # V, application: yellow note
ULIDAR_ALARM_HIGH = 10.5      # V, application: red alarm
VSYS_MIN = 4.25               # Powerbank deliver 4.48 V in normal usage
VSYS_MAX = 5.2
VSYS_WARN_LOW = 4.25           # V, application: yellow note
VOLTAGE_PERIOD_MS = 200       # application: read both ADCs this often
VOLTAGE_SAMPLES = 16

# --- Performance acceptance criteria P1-P6 (firmware/README.md) -------------
PERF_FRAMES_MIN = 95          # P1/P2: valid frames in every 1 s window
PERF_FRAMES_MAX = 105
# P2: longest interval between two IMU reads (WARN above). The BNO085 queues
# one packet per 10 ms and buffers only a few; pauses of roughly 80 ms and
# more lost reports in the hwtest of 20 Dec 2026. 50 ms leaves about a factor 2.
PERF_POLL_GAP_MAX_MS = 50
PERF_CHECKSUM_ERR_MAX = 0.001  # P3: share of frames
PERF_RXBUF_FILL_MAX = 0.5     # P4: share of UART_RXBUF
PERF_DIGITS_RATE_MIN = 15     # P5: updates per second, main view
PERF_DIGITS_GAP_MAX_MS = 100
PERF_HORIZON_RATE_MIN = 10    # P6: updates per second, horizon view
PERF_HORIZON_GAP_MAX_MS = 150

# --- Hardware test ----------------------------------------------------------
HWTEST_PERF_SECONDS = 60      # per view in test 6 (final acceptance: 300 s)
HWTEST_BUTTON_TIMEOUT_MS = 10_000
HWTEST_CONFIRM_TIMEOUT_MS = 60_000
HWTEST_COLOUR_MS = 2_000
HWTEST_IMU_START_MS = 3_000   # boot of the BNO085 plus Set Feature

# ============================================================================
# Application (main.py)
# ============================================================================

# --- Aircraft and installation: measure these, see the installation guide ---
# (docs/installation-guide-de.md). All distances in cm, measured with the
# aircraft standing on level ground in its normal ground attitude.
#
# Pitch of the aircraft's longitudinal reference line on level ground, nose up
# positive. Only used by the artificial horizon.
AIRCRAFT_GROUND_PITCH_DEG = 0.0
# Fine adjustment of the horizon after the first test flight, like the knob of
# a mechanical attitude indicator (positive: aircraft symbol higher).
HORIZON_TRIM_DEG = 0.0
# Pitch (flare): horizontal distance from the main gear axle to the LIDAR along
# the fuselage, positive if the LIDAR sits AHEAD of the axle, negative if
# behind. 0 = LIDAR exactly at the axle (best: nothing to correct).
# Uses the pitch sign of IMU_FORWARD_AXIS: check the horizon directions first.
LIDAR_LEVER_ARM_CM = 0
# Roll (wing low): half the track of the main gear, i.e. the horizontal
# distance across the fuselage from the LIDAR to the contact point of one main
# wheel. In a bank the lower wheel is closer to the ground than the point below
# the LIDAR; with this value the gear height refers to the lower wheel. If the
# LIDAR is off the centre line, enter the larger of the two distances (safe
# side). 0 = no correction (height of the point below the LIDAR).
GEAR_HALF_TRACK_CM = 0
# Unloaded gear: how much lower the main wheels hang in flight than when the
# aircraft stands on them (tyres and gear legs compressed): distance from a
# fixed point on the fuselage to the bottom of the tyre with the wheels hanging
# free minus the same distance standing. Subtracted from the gear height, so
# the display reaches 0 when the free-hanging wheel touches. 0 = no correction.
GEAR_DROP_CM = 0
# Axis of the IMU (sensor frame) that points roughly to the aircraft's nose.
# The BNO085 lies parallel to the display, so its z axis runs along the
# fuselage. Check in the horizon view after calibration: lower the nose
# (tilt the top edge of the unit away from you) -> the horizon must move UP,
# and bank right (turn the unit clockwise) -> the horizon must turn
# counter-clockwise. If both are inverted, flip the sign.
IMU_FORWARD_AXIS = (0.0, 0.0, -1.0)

# --- Views ------------------------------------------------------------------
# Order of the views when cycling with the green button:
# 0 = height dark, 1 = height light, 2 = horizon, 3 = diagnostics
VIEW_START = 0
# Options for the flight test (flight-test questions in the README):
DEBUG_AUTO_RETURN_S = 0       # > 0: diagnostics return to the height view after N s
HORIZON_AUTO_RETURN = False   # True: horizon returns to the height view below 10 m
HORIZON_SHOW_HEIGHT = False   # True: small height readout in the horizon view

# --- Height processing --------------------------------------------------------
MEDIAN_N = 5                  # median over the last N valid LIDAR readings (50 ms)
STEP_CM = 2                   # display resolution (sensor accuracy +/- 5 cm)
HYST_CM = 2                   # change the shown step only 2 cm past the step boundary
INFLIGHT_ENTER_CM = 1000      # gear height from which "in flight" is shown
INFLIGHT_LEAVE_CM = 990       # back to the number below this height
TILT_MAX_DEG = 30             # beyond this the tilt correction is not trusted

# --- Plausibility -------------------------------------------------------------
STALE_MS = 150                # no valid reading for longer -> number hidden
LIDAR_FAIL_MS = 1000          # no LIDAR frame at all for longer -> red alarm
IMU_FAIL_MS = 1000            # no IMU report for longer -> red alarm
BOX_HOLD_MS = 500             # a warning stays at least this long (no flicker)
LIDAR_RATE_MIN_HZ = 50        # fewer frames per second -> "measurement disturbed"
LIDAR_ERROR_SHARE_MAX = 0.05  # more checksum errors per second -> disturbed

# --- Horizon ----------------------------------------------------------------
HORIZON_TAU_S = 0.15          # low-pass time constant (damping) of pitch and roll
HORIZON_PX_PER_DEG = 4        # pitch scale
HORIZON_MIN_INTERVAL_MS = 50  # redraw at most every 50 ms (20 per second)

# --- Calibration --------------------------------------------------------------
CAL_FILE = "calib.json"
CAL_HOLD_MS = 2000            # hold red this long to start
CAL_SETTLE_MS = 600           # pause after releasing the button
CAL_MEASURE_MS = 3000         # averaging and rest check
CAL_DIST_MIN_CM = 10          # plausible sensor height above ground
CAL_DIST_MAX_CM = 200
CAL_DIST_SPREAD_CM = 4        # max - min of the readings while measuring
CAL_VALID_SHARE_MIN = 0.8     # share of valid LIDAR / IMU readings
CAL_RESULT_MS = 8000          # show the result this long
REST_WINDOW_MS = 1000         # rest detection window
REST_ANGLE_MAX_DEG = 0.3      # attitude change within the window
REST_ACC_PP_MG = 40           # acceleration peak to peak (engine vibration)
IMU_ACC_CHECK_DEG = 5         # rotation vector and accelerometer must agree
BOOT_CHECK_WINDOW_MS = 15000  # start-up check of the stored values only this long
BOOT_DEV_HEIGHT_CM = 10       # warn if the sensor height differs more
BOOT_DEV_ANGLE_DEG = 2        # warn if the attitude differs more
DEVIATION_TIMEOUT_MS = 60000  # the deviation note disappears after this

# --- Start-up and robustness ----------------------------------------------------
SPLASH_MS = 3000              # start screen at least this long
SPLASH_MAX_MS = 5000          # ... and at most this long while the sensors start
WATCHDOG_ENABLED = True
WATCHDOG_TIMEOUT_MS = 2000
CONSOLE_STATS = True          # print P1-P6 once per second on the USB console
ERROR_FILE = "lasterr.txt"    # last software error (written only after a crash)
