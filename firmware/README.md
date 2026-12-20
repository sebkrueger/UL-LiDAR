# Firmware

> **Status (20 Dec 2026):** step 1 (hardware test) has run on the hardware: display, buttons, IMU over I²C, LIDAR and enclosure work. Step 2, the **application 0.3.2**, is complete and checked on the PC (unit tests, simulated flights with screenshots, `mpy-cross`); the first run on the hardware is pending. 0.3.1 adds the installation corrections for bank (half track) and unloaded gear. 0.3.2 reads the sensors during every display transfer: the first stress test on the hardware (test 6) lost 5 IMU reports in 120 s (P2 failed, everything else passed), because the IMU stayed unread for up to about 85 ms per redraw.

Platform: **MicroPython** on the Raspberry Pi Pico 2 H (RP2350). Upload with Thonny or `mpremote`.
Decision and escalation path: [E12 in the hardware decisions](../docs/hardware-decisions.md#2-decisions). MicroPython is kept as long as the [performance acceptance criteria](#performance-acceptance-criteria) are met.

**Versions:** 0.x until the first operational use in the aircraft, then 1.0. The version is `FIRMWARE_VERSION` in `config.py`; the start screen and the diagnostics view show it.

> **Flash MicroPython before the Pico is mounted.** The Pico sits upside down in the enclosure, so its BOOTSEL button faces the floor and cannot be pressed once it is screwed in. BOOTSEL is only needed for the very first MicroPython install; after that, updates run over USB (see [Updating MicroPython later](#updating-micropython-later-without-bootsel)).

## Layout

```
firmware/
├── main.py              application entry point, started by MicroPython at power-up
├── config.py            pins, constants, limits (P1–P6), application settings
├── lib/                 shared by main.py and hwtest
│   ├── app.py           main loop, views, calibration flow, start-up check
│   ├── measure.py       attitude, gear height, median, quantizer, rest detection
│   ├── status.py        state of the height display (value / in flight / disturbed / fault)
│   ├── calib.py         stored calibration (atomic JSON with CRC), acceptance check
│   ├── views.py         everything drawn on the display
│   ├── texts.py         all user-interface texts (German)
│   ├── font.py          anti-aliased bitmap fonts, drawn with framebuf.blit
│   ├── fonts/*.bf4      generated fonts (B612), see tools/make_fonts.py
│   ├── buttons.py       debounced buttons with press duration
│   ├── st7789.py        display: full frame buffer, updates of full-width bands
│   ├── gfx.py           scaled text, 7-segment digits, artificial horizon
│   ├── framereader.py   UART frame synchronisation with resync after errors
│   ├── tf02pro.py       TF02-Pro frame parser and echo status
│   ├── bno085_shtp.py   BNO085 over I²C (SHTP): rotation vector, accelerometer, lost reports
│   └── bno085_rvc.py    BNO085 UART-RVC frame parser (reserve for a board with working RVC)
├── hwtest/
│   └── hwtest.py        step 1: hardware test
├── tools/               on the PC only
│   ├── make_fonts.py    generates lib/fonts/*.bf4 from the B612 TrueType fonts
│   └── fonts/           B612 Regular and Bold (SIL Open Font License, OFL.txt)
└── tests/               host tests on the PC (not copied to the Pico)
    ├── host_stubs.py    stand-ins for machine (including I2C, WDT), framebuf and time
    ├── render_fb.py     frame buffer that really draws, for screenshots
    ├── fake_bno085.py   simulated BNO085 in I²C mode, as found on the bench
    ├── test_parsers.py  pytest for the frame parsers
    ├── test_bno085_shtp.py  pytest for the BNO085 I²C driver
    ├── test_st7789_poll.py  pytest for the banded display transfer with sensor polling
    ├── test_app_logic.py    pytest for filter, quantizer, states, calibration, attitude
    ├── sim_hwtest.py    runs hwtest.py against simulated hardware
    └── sim_main.py      runs the application against a simulated aircraft, writes screenshots
```

## Pins and interfaces

From [hardware decisions, section 3](../docs/hardware-decisions.md#3-pin-assignment-pico-2-h):

| Function | GPIO | Interface |
|---|---|---|
| LIDAR TF02-Pro | GP0 TX, GP1 RX | UART0, 115200 Bd, 100 Hz frames `0x59 0x59` |
| IMU BNO085 (I²C, SHTP) | GP20 SDA, GP21 SCL, GP19 INT (active low, required), GP18 RST (active low) | I2C0, 400 kHz, address 0x4B; game rotation vector and accelerometer at 100 Hz |
| Display ST7789 (320 × 240) | GP8 DC, GP9 CS, GP10 SCK, GP11 MOSI, GP12 RST, GP13 BL (PWM) | SPI1, 37.5 MHz |
| Button green | GP14, active low | internal pull-up + external 10 kΩ |
| Button red | GP15, active low | internal pull-up + external 10 kΩ |
| LIDAR supply | GP26 / ADC0 | divider 100 k / 22 k: U = `read_u16()` / 65535 × 3.3 V × 122 / 22 (range up to 18.3 V) |
| Pico supply VSYS | GP29 / ADC3 | internal divider: U = `read_u16()` / 65535 × 3.3 V × 3 |

## Performance acceptance criteria

The firmware stays in MicroPython only if it reaches the update rates below on the target hardware. The sensor criteria show that no data is lost; the display criteria show that the pilot sees changes quickly enough during the flare.

Data load for reference: TF02-Pro 9 bytes × 100 Hz ≈ 0.9 kB/s on UART0; a `rxbuf` of 512 bytes holds about 0.5 s of LIDAR data. BNO085 over I²C: per sample a 4-byte header read plus one packet of about 31 bytes (timestamp, accelerometer, rotation vector), about 1 ms on the bus at 400 kHz, during which the CPU waits. INT stays low until a packet has been read; P2 shows whether the main loop keeps up.

The BNO085 queues one packet per sample and buffers only a few of them (not documented; `tests/fake_bno085.py` models 8). If the IMU is not read for longer, reports are dropped. The first stress test on the hardware (20 Dec 2026) lost 5 reports in 120 s with redraws of up to 84 ms in the horizon view (a full frame alone takes 33 ms over SPI). Since 0.3.2 no drawing step may leave the sensors unread for long, see the implementation rules.

### Criteria

| # | Criterion | Pass if | Measured by |
|---|---|---|---|
| P1 | LIDAR frames processed | 95–105 valid frames in every 1 s window (valid = header and checksum correct; a "no echo" frame counts as valid) | frame counter, read and reset every second |
| P2 | IMU reports processed | 95–105 rotation reports in every 1 s window, **no gaps** in the report sequence number; longest interval between two IMU reads ≤ 50 ms (`PERF_POLL_GAP_MAX_MS`, WARN above: less than a factor of 2 to the sensor queue) | report counter, gap counter (`lost`, `loss_events`, `max_burst`), `poll_gap_max` of the driver |
| P3 | Errors | < 0.1 % of the frames, per sensor (LIDAR: checksum errors; IMU: I²C errors and undecodable packets) | error counter |
| P4 | UART receive buffer (LIDAR) | peak fill level < 50 % of `rxbuf` (512 bytes) | maximum of `uart.any()`; the IMU on I²C has no receive buffer (`peak_packets` shows how many packets waited per poll) |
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

`main.py` prints one line per second on the USB console (`CONSOLE_STATS`): LIDAR and IMU rate and errors (P1–P3), the longest IMU read interval of that second (P2, "read gap"), peak UART fill (P4), redraws per second and the longest gap of the current view (P5/P6), the longest main-loop pass and the free memory. Note: the height view redraws only when the shown value changes, so for P5 the distance must keep changing by more than 2 cm.

### Implementation rules

- Draw with `framebuf` (implemented in C): `fill_rect`, `line`, `poly`, `ellipse`, `blit`. No pixel loops in Python.
- Text and large digits are pre-rendered anti-aliased bitmap fonts (`lib/fonts`, 16 grey levels), drawn with `blit` and a 16-colour palette. Redraw only the digit area and send only that band over SPI (`ST7789.show(y0, y1)`).
- Never leave the sensors unread for more than about 50 ms. `ST7789.show()` sends in bands of `LCD_SHOW_BAND_ROWS` (60 rows, about 8 ms) and calls the hook `lcd.poll` before the first band and between the bands; the application sets it to `App.poll_during_draw`, the hardware test to `poll_sensors`. Long drawing sequences call the hook in between as well (`views.Screen.horizon` after the filled horizon), and `count_draw()` reads the sensors before `gc.collect()`.
- Allocate buffers at start-up, read with `uart.readinto()` and `i2c.readfrom_into()`, create the UART with `rxbuf=512`. The parsers store integers; floating-point work happens once per loop pass, not per byte.
- `gc.collect()` runs at a fixed point right after every display update, so collections do not fall into a measurement.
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

1. **Flash MicroPython before the Pico is mounted** (see the note at the top): use the build for the **Pico 2** (RP2350, version 1.24 or newer). Hold BOOTSEL, plug in USB, release; the `RP2350` drive appears; copy the `.uf2` onto it. The Pico restarts with MicroPython. Install `mpremote` on the PC (`pip install mpremote`) and check that `mpremote` reaches the REPL. Only then screw the Pico in ([solder plan, step 1](../docs/solder-plan.md#soldering-and-test-sequence)).
2. Set the step-up to 9.0 V **without the LIDAR** ([hardware decisions, 5.1](../docs/hardware-decisions.md#51-setting-up-the-step-up-before-the-lidar-is-connected)).
3. First run **without the LIDAR**. The LIDAR test asks for it after the supply test has confirmed 9 V.

### Updating MicroPython later (without BOOTSEL)

Once MicroPython runs, BOOTSEL is no longer needed:

- **New MicroPython version:** `mpremote bootloader` restarts the Pico into the UF2 bootloader, exactly as if BOOTSEL were pressed. The `RP2350` drive appears; copy the new `.uf2` onto it. Files in the flash file system (`config.py`, `lib/`, `main.py`, calibration) stay in place.
- **Own code:** copy as usual with `mpremote cp …` (see [Usage](#usage)).
- **Keep the REPL reachable:** once `main.py` has started the watchdog, it can no longer be stopped and resets the Pico about 2 s after a Ctrl-C, which breaks longer transfers. Use the **maintenance start**: hold **both buttons** while plugging in the power. `main.py` then shows "WARTUNG" and ends without starting the watchdog; `mpremote` works normally.
- **Emergency route** if MicroPython no longer starts at all: test pad **TP6 (BOOTSEL)** on the back of the Pico, which faces up when installed. Remove the front cover and display, bridge TP6 to GND (TP1 or any GND pin) with tweezers or a wire, plug in USB, remove the bridge. The `RP2350` drive appears; flash MicroPython again. The Pico itself does not need to be unscrewed.

### Usage

From the `firmware/` folder:

```sh
mpremote cp config.py : + cp -r lib : + run hwtest/hwtest.py
```

- **Quick start:** hold **green** while the start screen is shown. Tests 1 and 2 are skipped. Use this for the second run after connecting the LIDAR with the power off (the safest way).
- The test script itself writes nothing to the flash file system.
- If `main.py` is already on the Pico, start the unit with the maintenance start first (both buttons held), so the application does not run.
- Settings that may need adjusting after the first run, all in `config.py`: `LCD_MADCTL` (orientation), `LCD_BGR` (red/blue swapped), `LCD_INVERT` (negative colours), `ULIDAR_CAL` / `VSYS_CAL` (ADC correction against a multimeter), `HWTEST_PERF_SECONDS` (duration of test 6).

### Test sequence

The checkboxes are ticked once the test has passed on the real hardware.

1. **Display**
   - [x] SPI clock read back from the SPI object and checked against the E4 bands (34.3–39.3 MHz or 45.7–59 MHz).
   - [x] Backlight PWM ramp 0 → 100 % (BL pin works). PWM at 25 kHz, above the audio band.
   - [x] Full-screen red, green, blue, white, black, 2 s each: look for dead or stuck pixels.
   - [x] 1-pixel border frame, 20 px grid, diagonals and labels TOP / BOTTOM / L / R, then a checkerboard: no missing rows or columns, correct orientation, nothing cut off at the edges.
   - [x] Colour gradients R / G / B: red and blue not swapped.
   - [x] Prompt "Did you see ...? green = yes, red = no" (timeout 60 s → WARN).
2. **Buttons**
   - [x] Input already low before the prompt → FAIL (short to GND or wire on the NC lug).
   - [x] Prompt "Press RED" → screen shows "RED pressed" in red, and "released" on release.
   - [x] Prompt "Press GREEN" → screen shows "GREEN pressed" in green. Wrong button → FAIL (GP14/GP15 swapped?).
   - [x] Raw edges per press and release counted by interrupt (ideal 2; more than 10 → WARN, check the RC filter). Software debounce 30 ms.
   - [x] Timeout 10 s → FAIL with hint (wire, pull-up, button lugs C/NO).
3. **Supply voltages** (mean of 64 ADC samples)
   - [x] ADC0: LIDAR supply 8.8–9.2 V (else FAIL: step-up setting, F1, FB1, R5/R6).
   - [x] ADC3: VSYS 4.4–5.2 V.
   - [x] LIDAR connected and U_LIDAR > 10.5 V → full-screen red alarm "DISCONNECT THE LIDAR NOW", acknowledged with green.
4. **IMU BNO085**
   - [x] Pulse RST (GP18), wait up to 3 s for rotation reports on I2C0 (the driver enables them as soon as the sensor reports "reset complete").
   - [x] Report rate 95–105 Hz, no I²C errors, no gaps in the sequence number.
   - [x] Live roll, pitch, yaw, accelerations and the accuracy status (A0–A3) on screen.
   - [x] At rest: acceleration magnitude 0.90–1.10 g; angle noise (peak to peak) is reported.
   - [x] Tilt 1: "turn about 20° right like a steering wheel"; tilt 2: "top edge away about 20°". Each tilt must change one angle by more than 10°, and the two tilts must change different angles. The console prints the axis mapping and signs for step 2.
5. **LIDAR TF02-Pro** (only if test 3 passed)
   - [x] If no frames arrive: prompt "Connect LIDAR now" (or power off, connect and restart with quick start).
   - [x] Frames on UART0, header and checksum valid, rate 95–105 Hz.
   - [x] Live distance, signal strength, sensor temperature and echo status.
   - [x] Sensor temperature −20 … 60 °C.
   - [x] Plausibility with a tape measure: flat target at 50 cm and at 100 cm from the lens surface → median of 0.5 s within ± 5 cm, and at least 80 % of the frames with valid signal strength.
   - [x] No target (point at the sky, or cover the lens completely): "no echo" is recognised in at least 80 % of the frames, and frames keep coming (no failure).
6. **Performance, reduced stress test** (only if tests 4 and 5 passed)
   - [ ] Main view: LIDAR distance as 7-segment digits, band of 150 rows redrawn and sent as fast as possible for 60 s.
   - [ ] Horizon view: full screen with `poly`, redrawn as fast as possible for 60 s.
   - [ ] P1–P6 from the [performance acceptance criteria](#performance-acceptance-criteria) evaluated, with minimum, maximum and mean, plus the line **P2 IMU read gap** (longest interval between two IMU reads, WARN above 50 ms). All counters are taken right after the measurement, before the result screens are drawn.
   - [ ] Every IMU loss is printed on the console at once: view, time, number of reports, longest read interval before it. The summary line `IMU: up to … packets per poll, … sensor restarts, longest read interval … ms, … reports lost in … gaps` follows the measurement.
   - First run 20 Dec 2026 (firmware 0.3.1): P1, P3–P6 passed; P2 failed with 5 lost IMU reports (window minimum 94/s). Repeat with 0.3.2.
7. **Summary screen**: worst status per test group on the display, the full table on the serial console.

## Step 2: application

### Installing

From the `firmware/` folder, with the unit started in maintenance mode (both buttons held while plugging in) if an older `main.py` is already running:

```sh
mpremote cp config.py : + cp main.py : + cp -r lib : + reset
```

`lib/fonts/*.bf4` must be present. They are generated files; after changing a font size or the character set run `python3 tools/make_fonts.py` (needs Pillow and fontTools: `pip install pillow fonttools`).

At start-up the console prints the free memory. The frame buffer (150 KB) and the fonts (about 135 KB) are allocated first. If MicroPython ever reports a `MemoryError` while importing, compile the modules with the matching `mpy-cross` version (`mpy-cross lib/app.py` and so on) and copy the `.mpy` files instead of the `.py` files.

### Operating concept

| Button | Function |
|---|---|
| **green**, short | next view · in every dialog: cancel / continue |
| **red**, hold 2 s | calibration (from any view and from the notes) |
| **both**, held while plugging in | maintenance start (no watchdog, USB free for `mpremote`) |

The user interface is German; texts are in `lib/texts.py`.

**Views** (green cycles 1 → 2 → 3 → 4 → 1). There is **no automatic switching** by default: the pilot chooses the view.

1. **Height, dark:** gear height above ground, white digits on black, always in metres with two decimals and a decimal comma, `0,00 m` … `9,95 m`, in 2 cm steps.
2. **Height, light:** the same, black on white. Both variants are offered for the flight test; one may be dropped later.
3. **Artificial horizon:** sky blue / ground brown, pitch ladder every 5° (numbers every 10°), fixed bank scale at 10/20/30/45/60° with a sky pointer, yellow aircraft symbol, note "Kein Fluginstrument". Damped with a 0.15 s low-pass (`HORIZON_TAU_S`). Main purpose: check the IMU and its calibration; rough attitude orientation only.
4. **Diagnostics:** raw distance in cm (no limit, or "kein Echo" / "übersteuert" / "keine Daten"), corrected gear height in m, signal strength as a logarithmic bar (red below 60, green, yellow at overexposure), LIDAR rate, errors and temperature, IMU rate and lost reports, U LIDAR and VSYS with two decimals, calibration, longest loop pass and redraws per second, uptime, reason of the last start (power / watchdog), last software error.

**States of the height view** (`lib/status.py`). The number is shown only if it is fresh and valid; otherwise it disappears.

| State | Condition | Display |
|---|---|---|
| Value | valid reading not older than 150 ms (`STALE_MS`) | the number |
| In flight (grey, subtle) | frames arrive without a ground echo, or the height is 10 m or more (back below 9.90 m) | grey box "Im Flug", "Messung unter 10 m", green dots for LIDAR and attitude sensor: the unit works |
| Disturbed (yellow) | frames arrive but no trustworthy reading for 150 ms: overexposed (sun, reflector), stale readings, LIDAR rate below 50 Hz, more than 5 % checksum errors, tilt beyond 30°, LIDAR temperature outside −20 … 60 °C | yellow screen "Messung gestört" with the reason, "Keine Höhenanzeige" |
| Fault (red) | no LIDAR frame for 1 s, no IMU report for 1 s, U_LIDAR above 10.5 V | red screen "GERÄT GESTÖRT" with the reason and a hint, also in flight |
| No calibration (red) | no valid calibration stored | red screen "Kalibrierung erforderlich" with the conditions |

A warning appears at once; the return to a lower state waits until the warning has been visible for 0.5 s (`BOX_HOLD_MS`), so nothing flickers. Single missing LIDAR frames (10 ms) trigger nothing. A low LIDAR supply (< 8.0 V) or VSYS (< 4.25 V) shows a yellow note in the top line while the number stays.

In the horizon view a LIDAR fault shows a red strip "LIDAR gestört"; an IMU fault or a missing calibration replaces the horizon by the red screen.

### Height calculation and filter

The displayed value is the height of the **lowest main wheel** above the ground:

```
h_gear = (d − d0 − D) · cos(tilt) − L · sin(Δθ) − T · |sin(Δφ)|
```

- `d`: LIDAR reading along the beam, `d0`: calibrated sensor height above ground (aircraft standing, gear compressed)
- `tilt`: angle between the current "up" direction of the IMU and the one stored at calibration (the LIDAR points straight down at calibration), `cos(tilt) = up · up0`
- `Δθ`, `Δφ`: pitch and roll change since calibration
- `L`: `LIDAR_LEVER_ARM_CM`, horizontal distance from the main gear axle to the LIDAR, positive if the LIDAR sits ahead of the axle. Corrects the flare.
- `T`: `GEAR_HALF_TRACK_CM`, half the main gear track (lateral distance LIDAR → wheel). In a bank the lower wheel is closer to the ground than the point below the LIDAR. The absolute value makes the correction independent of the bank direction and of the sign of `IMU_FORWARD_AXIS`.
- `D`: `GEAR_DROP_CM`, how much lower the wheels hang in flight (gear unloaded) than standing on them, so the display reaches 0 when the free wheel touches.

All four values are measured on level ground in the ground attitude; with `L = T = D = 0` (default) the formula is the plain tilt correction. The vertical position of any point fixed to the aircraft is its offset from the LIDAR projected on "up", so the formula is exact for a rigid aircraft over flat ground. `tests/test_app_logic.py` checks it against an independent rigid-body model (lever arm ahead and behind, track, drop, pitch −3 … 10°, bank ± 12°, 0–3 m) and documents the error when the values are left at 0: a lever arm of 50 cm at 8° flare gives about 7 cm too much, half a track of 80 cm at 5° bank about 7 cm too much. Uncorrected, all three errors show the wheels **higher** than they are. Background and measuring instructions: [installation guide (German)](../docs/installation-guide-de.md).

Filter: median of the last 5 valid readings (rejects single outliers from vibration or grass, about 20 ms delay at 100 Hz), then rounding to 2 cm with a hysteresis of 2 cm: the shown step changes only once the value is 2 cm past the step boundary. There is no averaging, so climb and descent are shown without delay; the hysteresis stops the last digit from jumping back and forth. Median length, step and hysteresis are in `config.py` for the flight test.

The attitude only uses the direction of "up" from the game rotation vector, so the height correction needs no axis mapping. For the horizon, `IMU_FORWARD_AXIS` gives the rough nose direction in the IMU frame (default `(0, 0, -1)`: the BNO085 lies parallel to the display, which faces the pilot), and `AIRCRAFT_GROUND_PITCH_DEG` the pitch of the longitudinal axis on the ground. `HORIZON_TRIM_DEG` adjusts the aircraft symbol like the knob of a mechanical attitude indicator.

**Check after the first calibration:** in the horizon view, lower the nose (tilt the top edge of the unit away from you): the horizon must move **up**. Bank right (turn the unit clockwise): the horizon must turn **counter-clockwise** and the yellow pointer moves to the left. If both are inverted, change the sign of `IMU_FORWARD_AXIS`. Do this before setting `LIDAR_LEVER_ARM_CM`, which uses the same pitch sign: with a wrong sign the lever-arm correction doubles the error instead of removing it (2 · 50 cm · sin 8° ≈ 14 cm). `GEAR_HALF_TRACK_CM` and `GEAR_DROP_CM` do not depend on the sign.

### Calibration

Conditions (shown on the display): aircraft on the ground and at rest, engine off, level firm ground (runway, hangar).

1. **Hold red.** A bar fills for 2 s with the conditions on screen; releasing early or green cancels.
2. "Nicht bewegen – Taste loslassen": the measurement starts only after the button is released and a pause of 0.6 s, because pressing the button moves the unit.
3. Measurement for 3 s with a progress bar. Accepted only if: at least 80 % of the IMU reports and of the LIDAR readings are valid, attitude change < 0.3° and acceleration peak-to-peak < 40 mg (a running engine fails this), LIDAR spread ≤ 4 cm, sensor height 10–200 cm, rotation vector and accelerometer agree within 5°, the nose direction is not vertical.
4. Result: green screen "Gespeichert, Sensorhöhe 42 cm, Bodenlage gespeichert", or yellow screen "Kalibrierung nicht möglich" with the reason ("Flugzeug nicht in Ruhe", "Kein gültiger LIDAR-Wert", …). Green continues; red held again repeats.

Calibration is impossible in flight: there is no valid LIDAR reading below 2 m at rest.

**Storage:** `calib.json` in the flash file system with sensor height, ground attitude, counter, firmware version and a CRC-32. Written atomically (temporary file, then renamed), so a power loss while saving keeps the old values. A damaged file counts as "no calibration".

### Start-up

1. Start screen with version and "Selbsttest" for at least 3 s, until LIDAR and IMU deliver data (at most 5 s).
2. **No calibration stored:** red "Kalibrierung erforderlich" in the height view (also in flight: without values the unit cannot be used).
3. **Calibration stored:** the height view appears at once. During the first 15 s the unit checks the stored values, **only** if it stands still on the ground (IMU at rest and LIDAR steady between 10 and 200 cm for a full second). If the sensor height differs by more than 10 cm or the attitude by more than 2°, a yellow note "Werte weichen ab" shows both values: red held = recalibrate, green = continue with the stored values. The note does not block: it disappears as soon as the aircraft moves, and after 60 s.
4. **Restart in flight** (power interruption, loose contact): the aircraft moves or there is no ground echo, so the check does not run. After a watchdog restart it is skipped in any case. The unit works with the stored values at once.

### Robustness

- Watchdog 2 s (`WATCHDOG_TIMEOUT_MS`), fed once per main-loop pass.
- A software error shows a red screen "SOFTWAREFEHLER" with the error text, is saved to `lasterr.txt` (shown in the diagnostics view) and restarts the unit within about 2 s.
- No logging to flash during operation (wear). Statistics go to the USB console.

### Settings for the flight test (`config.py`)

| Setting | Default | Meaning |
|---|---|---|
| `DEBUG_AUTO_RETURN_S` | 0 (off) | diagnostics return to the height view after N s without a button press |
| `HORIZON_AUTO_RETURN` | False | horizon returns to the height view when the height falls below 10 m |
| `HORIZON_SHOW_HEIGHT` | False | small height readout in the horizon view |
| `VIEW_START` | 0 | view after start-up (0 dark, 1 light) |
| `MEDIAN_N`, `STEP_CM`, `HYST_CM` | 5, 5, 2 | filter and display resolution |
| `STALE_MS`, `BOX_HOLD_MS` | 150, 500 | when the number disappears; minimum time of a warning |
| `HORIZON_TAU_S` | 0.15 | damping of the horizon |
| `AIRCRAFT_GROUND_PITCH_DEG`, `HORIZON_TRIM_DEG`, `IMU_FORWARD_AXIS` | 0, 0, (0, 0, −1) | aircraft attitude for the horizon, see the [installation guide](../docs/installation-guide-de.md) |
| `LIDAR_LEVER_ARM_CM`, `GEAR_HALF_TRACK_CM`, `GEAR_DROP_CM` | 0, 0, 0 | installation corrections of the gear height (lever arm, half track, unloaded gear), see [height calculation](#height-calculation-and-filter) and the [installation guide](../docs/installation-guide-de.md) |

## Host tests on the PC

The drivers, the test script and the application run under CPython with stand-ins for `machine`, `framebuf` and `time` (`tests/host_stubs.py`). Timing results from the stand-ins are meaningless; the tests only check the logic.

```sh
cd firmware
python3 -m pytest tests            # parsers, IMU driver, display transfer, application logic
python3 tests/sim_hwtest.py        # hwtest.py against simulated hardware and a simulated operator
python3 tests/sim_main.py          # application against a simulated aircraft, screenshots
ruff check --line-length 100 .
```

`sim_main.py` (needs numpy and Pillow) plays six scenarios: first start with calibration, views, take-off, flight above 10 m, approach with overexposure and a disconnected LIDAR, flare and landing, low LIDAR voltage; restart with a moved LIDAR bracket (deviation note); watchdog restart in flight at 300 m; calibration refused with the engine running; IMU missing; maintenance start. It checks the shown values and states, that no software error occurs and that every text fits on the display, and writes screenshots of every view and state to `tests/screenshots/`.

Before uploading, `mpy-cross` (`pip install mpy-cross`) checks that every file compiles for MicroPython.

## TODO

- [x] Run `main.py` on the hardware; check the horizon directions (`IMU_FORWARD_AXIS`), first calibration
- [ ] Performance acceptance P1–P7 with `main.py` on the target hardware (at least 5 min per view)
- [ ] hwtest test 6 (stress test) on the hardware (first run 20 Dec 2026 with 0.3.1: P2 failed, repeat with 0.3.2)
- [ ] Measure and enter `AIRCRAFT_GROUND_PITCH_DEG`, `LIDAR_LEVER_ARM_CM`, `GEAR_HALF_TRACK_CM` and `GEAR_DROP_CM` after installation ([installation guide](../docs/installation-guide-de.md), step 7)
