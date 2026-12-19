"""Pins and constants of the UL-LIDAR ground clearance display.

Pin assignment: docs/hardware-decisions.md, section 3 (pin assignment v2.3).
Performance limits: firmware/README.md, "Performance acceptance criteria".
"""

FIRMWARE_VERSION = "0.2.0"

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
VSYS_MIN = 4.4
VSYS_MAX = 5.2

# --- Performance acceptance criteria P1-P6 (firmware/README.md) -------------
PERF_FRAMES_MIN = 95          # P1/P2: valid frames in every 1 s window
PERF_FRAMES_MAX = 105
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
