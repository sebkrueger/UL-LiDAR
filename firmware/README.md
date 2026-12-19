# Firmware

> **Status:** step 1 (hardware test) is written and checked on the PC (unit tests, simulated run, `mpy-cross`), **not yet run on the hardware**. Step 2 (application) is not started.

Platform: **MicroPython** on the Raspberry Pi Pico 2 H (RP2350). Upload with Thonny or `mpremote`.
Decision and escalation path: [E12 in the hardware decisions](../docs/hardware-decisions.md#2-decisions). MicroPython is kept as long as the [performance acceptance criteria](#performance-acceptance-criteria) are met.

## Layout

```
firmware/
├── config.py            pins, constants, limits (P1–P6)
├── lib/                 drivers, shared by hwtest and main
│   ├── st7789.py        display: full frame buffer, updates of full-width bands
│   ├── gfx.py           scaled text, 7-segment digits, artificial horizon
│   ├── framereader.py   UART frame synchronisation with resync after errors
│   ├── tf02pro.py       TF02-Pro frame parser and echo status
│   └── bno085_rvc.py    BNO085 UART-RVC frame parser, lost-frame counter
├── hwtest/
│   └── hwtest.py        step 1: hardware test
├── tests/               host tests on the PC (not copied to the Pico)
│   ├── host_stubs.py    stand-ins for machine, framebuf and time
│   ├── test_parsers.py  pytest for the frame parsers
│   └── sim_hwtest.py    runs hwtest.py against simulated hardware
└── main.py              step 2: application (TODO)
```

## Pins and interfaces

From [hardware decisions, section 3](../docs/hardware-decisions.md#3-pin-assignment-pico-2-h):

| Function | GPIO | Interface |
|---|---|---|
| LIDAR TF02-Pro | GP0 TX, GP1 RX | UART0, 115200 Bd, 100 Hz frames `0x59 0x59` |
| IMU BNO085 (UART-RVC) | GP20 TX, GP21 RX, GP18 RST (active low), GP19 INT (spare) | UART1, 115200 Bd, 100 Hz frames `0xAA 0xAA` |
| Display ST7789 (320 × 240) | GP8 DC, GP9 CS, GP10 SCK, GP11 MOSI, GP12 RST, GP13 BL (PWM) | SPI1, 37.5 MHz |
| Button green | GP14, active low | internal pull-up + external 10 kΩ |
| Button red | GP15, active low | internal pull-up + external 10 kΩ |
| LIDAR supply | GP26 / ADC0 | divider 100 k / 33 k: U = `read_u16()` / 65535 × 3.3 V × 133 / 33 |
| Pico supply VSYS | GP29 / ADC3 | internal divider: U = `read_u16()` / 65535 × 3.3 V × 3 |

## Performance acceptance criteria

The firmware stays in MicroPython only if it reaches the update rates below on the target hardware. The sensor criteria show that no data is lost; the display criteria show that the pilot sees changes quickly enough during the flare.

Data load for reference: TF02-Pro 9 bytes × 100 Hz ≈ 0.9 kB/s, BNO085 RVC 19 bytes × 100 Hz ≈ 1.9 kB/s. A `rxbuf` of 512 bytes holds about 250 ms of IMU data.

### Criteria

| # | Criterion | Pass if | Measured by |
|---|---|---|---|
| P1 | LIDAR frames processed | 95–105 valid frames in every 1 s window (valid = header and checksum correct; a "no echo" frame counts as valid) | frame counter, read and reset every second |
| P2 | IMU frames processed | 95–105 valid frames in every 1 s window, **no gaps** in the RVC index byte | frame counter, gap counter |
| P3 | Checksum errors | < 0.1 % of the frames, per sensor | error counter |
| P4 | UART receive buffer | peak fill level < 50 % of `rxbuf` (512 bytes), per UART | maximum of `uart.any()` |
| P5 | Main view, distance < 5 m | ≥ 15 digit updates per second, **no gap > 100 ms** between two updates | `time.ticks_us()` per update |
| P6 | Horizon view | ≥ 10 updates per second, **no gap > 150 ms** between two updates | `time.ticks_us()` per update |
| P7 | Stability | no watchdog reset and no exception during the whole test | `machine.reset_cause()`, exception counter |

### Test conditions (worst case)

- Target hardware, final firmware (`main.py`), USB power bank, backlight 100 %.
- LIDAR and IMU both streaming at 100 Hz.
- Distance below 5 m and changing all the time (hand or board moving in front of the sensor), so every digit update is a real redraw.
- Unit moved by hand so the horizon changes all the time.
- At least 5 minutes per view, so that several garbage-collection runs fall into the measurement.
- Results as minimum, maximum and mean per criterion, on the serial console and in the debug view.

The hardware test script runs a reduced stress test early on (step 1, test 6). The final acceptance is done with `main.py`.

### Implementation rules

- Draw with `framebuf` (implemented in C): `fill_rect`, `line`, `poly`. No pixel loops in Python.
- Large digits in 7-segment style built from `fill_rect`, or pre-rendered bitmap fonts. Redraw only the digit area and send only that band over SPI (`ST7789.show(y0, y1)`).
- No memory allocation in the main loop: allocate buffers at start-up, read with `uart.readinto()`, create the UARTs with `rxbuf=512`. The parsers store integers (cm, centidegrees, mg), not floats.
- If P5/P6 show gaps caused by garbage collection: call `gc.collect()` at a fixed point right after a display update.
- Speed up measured hot spots with `@micropython.native` or `@micropython.viper`.
- Main loop wrapped in `try/except`: show the error on the display. The watchdog is fed only in the main loop, so a hang leads to a reset.
- On the PC: check the code with `ruff`, run the host tests (see [Host tests](#host-tests-on-the-pc)).

### If a criterion is not met

1. Optimise along the rules above and measure again.
2. Move the display rendering into a C user module compiled into the MicroPython firmware; the rest stays in Python.
3. Only then rewrite in C/C++ (Pico SDK), see [E12](../docs/hardware-decisions.md#2-decisions).

## Step 1: hardware test script

Goal: upload one script, run it, and see on the display whether every part is wired correctly, before starting on calibration and the application. Results also go to the USB serial console. Each check ends with **PASS**, **FAIL**, **WARN** (borderline or not confirmed) or **SKIP**, plus a hint where to look.

### Before the first run

1. Flash MicroPython for the **Pico 2** (RP2350 build, version 1.24 or newer) and install `mpremote` on the PC (`pip install mpremote`).
2. Set the step-up to 9.0 V **without the LIDAR** ([hardware decisions, 5.1](../docs/hardware-decisions.md#51-setting-up-the-step-up-before-the-lidar-is-connected)).
3. First run **without the LIDAR**. The LIDAR test asks for it after the supply test has confirmed 9 V.

### Usage

From the `firmware/` folder:

```sh
mpremote cp config.py : + cp -r lib : + run hwtest/hwtest.py
```

- **Quick start:** hold **green** while the start screen is shown. Tests 1 and 2 are skipped. Use this for the second run after connecting the LIDAR with the power off (the safest way).
- The test script itself writes nothing to the flash file system.
- Settings that may need adjusting after the first run, all in `config.py`: `LCD_MADCTL` (orientation), `LCD_BGR` (red/blue swapped), `LCD_INVERT` (negative colours), `ULIDAR_CAL` / `VSYS_CAL` (ADC correction against a multimeter), `HWTEST_PERF_SECONDS` (duration of test 6).

### Test sequence

The checkboxes are ticked once the test has passed on the real hardware.

1. **Display**
   - [ ] SPI clock read back from the SPI object and checked against the E4 bands (34.3–39.3 MHz or 45.7–59 MHz).
   - [ ] Backlight PWM ramp 0 → 100 % (BL pin works). PWM at 25 kHz, above the audio band.
   - [ ] Full-screen red, green, blue, white, black, 2 s each: look for dead or stuck pixels.
   - [ ] 1-pixel border frame, 20 px grid, diagonals and labels TOP / BOTTOM / L / R, then a checkerboard: no missing rows or columns, correct orientation, nothing cut off at the edges.
   - [ ] Colour gradients R / G / B: red and blue not swapped.
   - [ ] Prompt "Did you see ...? green = yes, red = no" (timeout 60 s → WARN).
2. **Buttons**
   - [ ] Input already low before the prompt → FAIL (short to GND or wire on the NC lug).
   - [ ] Prompt "Press RED" → screen shows "RED pressed" in red, and "released" on release.
   - [ ] Prompt "Press GREEN" → screen shows "GREEN pressed" in green. Wrong button → FAIL (GP14/GP15 swapped?).
   - [ ] Raw edges per press and release counted by interrupt (ideal 2; more than 10 → WARN, check the RC filter). Software debounce 30 ms.
   - [ ] Timeout 10 s → FAIL with hint (wire, pull-up, button lugs C/NO).
3. **Supply voltages** (mean of 64 ADC samples)
   - [ ] ADC0: LIDAR supply 8.8–9.2 V (else FAIL: step-up setting, F1, FB1, R5/R6).
   - [ ] ADC3: VSYS 4.4–5.2 V.
   - [ ] LIDAR connected and U_LIDAR > 10.5 V → full-screen red alarm "DISCONNECT THE LIDAR NOW", acknowledged with green.
4. **IMU BNO085**
   - [ ] Pulse RST (GP18), wait up to 2 s for RVC frames on UART1, check header and checksum.
   - [ ] Frame rate 95–105 Hz, no checksum errors, no gaps in the index byte.
   - [ ] Live roll, pitch, yaw and accelerations on screen.
   - [ ] At rest: acceleration magnitude 0.90–1.10 g; angle noise (peak to peak) is reported.
   - [ ] Tilt 1: "turn about 20° right like a steering wheel"; tilt 2: "top edge away about 20°". Each tilt must change one angle by more than 10°, and the two tilts must change different angles. The console prints the axis mapping and signs for step 2.
5. **LIDAR TF02-Pro** (only if test 3 passed)
   - [ ] If no frames arrive: prompt "Connect LIDAR now" (or power off, connect and restart with quick start).
   - [ ] Frames on UART0, header and checksum valid, rate 95–105 Hz.
   - [ ] Live distance, signal strength, sensor temperature and echo status.
   - [ ] Sensor temperature −20 … 60 °C.
   - [ ] Plausibility with a tape measure: flat target at 50 cm and at 100 cm from the lens surface → median of 0.5 s within ± 5 cm, and at least 80 % of the frames with valid signal strength.
   - [ ] No target (point at the sky, or cover the lens completely): "no echo" is recognised in at least 80 % of the frames, and frames keep coming (no failure).
6. **Performance, reduced stress test** (only if tests 4 and 5 passed)
   - [ ] Main view: LIDAR distance as 7-segment digits, band of 150 rows redrawn and sent as fast as possible for 60 s.
   - [ ] Horizon view: full screen with `poly`, redrawn as fast as possible for 60 s.
   - [ ] P1–P6 from the [performance acceptance criteria](#performance-acceptance-criteria) evaluated, with minimum, maximum and mean.
7. **Summary screen**: worst status per test group on the display, the full table on the serial console.

## Host tests on the PC

The drivers and the test script run under CPython with stand-ins for `machine`, `framebuf` and `time` (`tests/host_stubs.py`). Timing results from the stand-ins are meaningless; the tests only check the logic.

```sh
cd firmware
python3 -m pytest tests            # frame parsers: values, signs, checksum errors, resync, lost frames
python3 tests/sim_hwtest.py        # hwtest.py against simulated hardware and a simulated operator
ruff check --line-length 100 .
```

`sim_hwtest.py` runs four scenarios: a normal run, the quick start, faults (10.6 V on the LIDAR line, IMU in the wrong mode) and a broken display. It also checks that every text fits on the 320 × 240 display.

Before uploading, `mpy-cross` (`pip install mpy-cross`) checks that every file compiles for MicroPython.

## Step 2: application (TODO)

Software concept, carried over from the hardware decisions.

### Data acquisition

- **TF02-Pro:** Benewake standard frame of 9 bytes (header `0x59 0x59`, distance, signal strength, temperature, checksum). Read non-blocking from the UART buffer, synchronise on the header, check the checksum. Echo status per the product manual A01: strength < 60 → no echo (distance reads 4500 cm); strength = 65535 → overexposed (distance reads 0 cm). Zero point of the distance is the lens surface.
- **BNO085 RVC:** frame of 19 bytes with header `0xAA 0xAA`, index byte, yaw / pitch / roll in 0.01° and accelerations in mg, checksum; 100 Hz. Gaps in the index byte count as lost frames (P2).

### Plausibility (states)

| State | Condition | Display |
|---|---|---|
| OK | valid frames, signal strength in the valid range | distance |
| NO ECHO | frames arrive, but signal strength invalid or distance out of range | `> 30 m` (subdued, **no** alarm) |
| LIDAR FAILURE | no valid frame for > 300 ms, or frequent checksum errors | **large red alarm** with hint |
| LIDAR FAULT | implausible jumps (e.g. > 2 m in 10 ms below 5 m), sensor temperature outside −20 … 60 °C | large red alarm |
| ATTITUDE FAILURE | no IMU frames for > 300 ms | horizon replaced by a warning; height without tilt correction, with a note |
| SUPPLY | VSYS < 4.5 V | yellow note |
| LIDAR VOLTAGE | U_LIDAR (ADC0) < 8.0 V | yellow note "check step-up" |
| LIDAR OVER-VOLTAGE | U_LIDAR > 10.5 V | **red alarm** "LIDAR voltage too high – disconnect" |

Signal strength limits: see data acquisition above. Smoothing: median of 5 values (50 ms), no longer averaging, because reaction time matters during the flare.

### Height calculation

```
h_gear = d · cos(Δθ) · cos(Δφ) − d0   [− L · sin(Δθ), optional]
```

- `d`: measured distance along the sensor axis
- `d0`: calibrated sensor height above ground in the normal attitude
- `Δθ`, `Δφ`: pitch and roll relative to the calibrated zero attitude
- `L`: optional lever arm between LIDAR and main gear along the fuselage (only if the sensor is far from the main gear)

The correction is valid up to |Δθ|, |Δφ| < 30°; beyond that the note "Attitude – value inaccurate" appears.

### Display format

| Range | Format |
|---|---|
| > 30 m / no echo | `> 30 m` |
| 5–30 m | whole metres |
| 1–5 m | 0.1 m |
| < 1 m | **5 cm steps** (rounded), values < 0 → `0 cm` |

- Hysteresis of ± 5 % at every boundary so the display does not flicker.
- Digit update: 15–20 Hz below 5 m (minimum see P5), 2 Hz above.
- Horizon view: at least 10 Hz (P6).
- Redraw only the digit area.
- The sensor always runs at 100 Hz; a lower rate saves hardly any power but slows the reaction during descent.

### Calibration

1. Red → prompt → green > 2 s.
2. Measure for 2 s.
3. Accept if: spread of `d` < 2 cm, angle change < 0.3°, 0.15 m < `d` < 1.5 m, signal strength valid.
4. Store as JSON (`d0`, `roll0`, `pitch0`, date, firmware version, CRC). Write atomically: temporary file first, then rename.
5. Show the stored value for 10 s.

At start-up: attitude differs from the zero attitude by more than 10° → note "Mounting changed?". Optional: `d` differs from `d0` by more than 10 cm → note "Sensor moved?".

### Robustness

- Feed `machine.WDT(timeout=2000)` in the main loop.
- After a watchdog reset (`machine.reset_cause()`) go straight to the main view, without prompts.
- No continuous logging to flash (wear). Logging only for test flights, e.g. over USB.
- The debug view shows the measured values of P1–P6 live, so the performance can be checked at any time, also with the engine running.

### View switching (proposal)

- Green short press = next view.
- Automatically above 30 m → horizon, below 10 m → main view.
- After a manual selection the automatic switching is blocked for 30 s.

## TODO

- [x] Drivers in `lib/`: ST7789, graphics helpers, TF02-Pro and BNO085 RVC parsers
- [x] `config.py` with pins and constants
- [x] Step 1: hardware test script `hwtest/hwtest.py` (including the reduced stress test, test 6)
- [x] Host tests: parser unit tests, simulated run of `hwtest.py`
- [ ] Run `hwtest.py` on the hardware; adjust `LCD_MADCTL`, `LCD_BGR`, `LCD_INVERT`, ADC calibration
- [ ] Verify the SPI clock on the hardware (test 1 reads it back)
- [ ] Step 2: application `main.py` (views, calibration, plausibility, watchdog)
- [ ] Performance acceptance P1–P7 with `main.py` on the target hardware (at least 5 min per view)
- [ ] Decide the decimal separator (comma or point)
