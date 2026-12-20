# UL-LIDAR ground clearance display

A DIY instrument for an ultralight aircraft (Ikarus C42) that shows the height of the main landing gear above the runway during take-off and landing. A laser rangefinder (LIDAR) under the fuselage measures the distance to the ground; a small display on top of the instrument panel shows it in large digits. An IMU corrects the reading for pitch and roll and also drives a simple artificial horizon.

> **Information aid only.** This is a home-built, uncertified add-on. Landings are still flown by visual reference. See [Safety and legal notes](#safety-and-legal-notes).

---

## Goal

The exact height of the wheels above the runway (0–3 m) is hard to judge by eye, especially during the flare, on unfamiliar airfields and in poor contrast (snow, wet grass, low sun). The device should:

- show the gear height above ground in metres with two decimals, `0,00` to `9,95 m` in 5 cm steps (focus 0–3 m, sensor accuracy ± 5 cm); above 10 m it shows "in flight",
- correct the reading for pitch and roll,
- be readable in sunlight and simple to operate with two buttons,
- run independently from the aircraft's electrical system (USB power bank),
- detect sensor faults and show them clearly instead of a wrong number.

## How it works

```
   Cockpit (on top of the instrument panel)                Underside of fuselage / landing gear
  ┌────────────────────────────────────────────┐
  │  M8  ┌──────────────────────┐   [green]     │          ┌────────────────────┐
  │  ◄───┤  Display 2" (IPS)    │   view        │  cable   │  LIDAR TF02-Pro    │
  │  USB │      1,40 m          │   [red]       ├──────────┤  pointing straight │
  │      └──────────────────────┘   calibrate   │          │  down              │
  │  Pico 2 + IMU BNO085 + 9 V step-up          │          └────────────────────┘
  └──────▲──────────────────────────────────────┘
         │ USB
   ┌─────┴─────┐
   │ Power bank│
   └───────────┘
```

| Unit | Location | Task |
|---|---|---|
| **LIDAR** Benewake TF02-Pro | under the fuselage or at the landing gear, pointing straight down | measures the distance to the ground (0.1–40 m), 100 readings per second |
| **Display unit** (3D-printed enclosure) | on top of the instrument panel, screwed down | Raspberry Pi Pico 2 H, 2" display (320 × 240), IMU BNO085, two buttons, 9 V step-up for the LIDAR |
| **Power bank** | stowed securely in the cockpit | USB supply. **No** connection to the aircraft's electrical system |

Power demand: about 0.3 A at 5 V (≈ 1.5 W). A 10,000 mAh power bank lasts about 20 hours.

## Repository structure

```
.
├── README.md                     this file
├── docs/
│   ├── hardware-decisions.md     components, decisions, pin assignment, power budget
│   ├── solder-plan.md            wiring of the display unit, parts list, test sequence
│   ├── installation-guide-de.md  installation and commissioning in the aircraft (German, with figures)
│   └── images/
│       ├── pinout-top-view.svg   Pico pin layout as installed (upside down)
│       └── installation/         figures of the installation guide (SVG, German labels)
├── case/
│   ├── README.md                 enclosure v6: geometry, screws, assembly, printing
│   └── UL_LIDAR_Enclosure_v6.FCMacro   parametric FreeCAD model (macro)
└── firmware/
    ├── README.md                 software concept, performance criteria, test sequence, TODO
    ├── main.py                   step 2: application (started at power-up)
    ├── config.py                 pins, constants, limits, application settings
    ├── lib/                      application modules, drivers, fonts (lib/fonts)
    ├── hwtest/hwtest.py          step 1: hardware test (MicroPython)
    ├── tools/                    font generator (PC), B612 fonts
    └── tests/                    host tests on the PC (pytest, simulated hardware and aircraft)
```

| Part | Status | Where |
|---|---|---|
| Enclosure (case) | ✅ design v6 done, test print pending | [`case/`](case/README.md) |
| Hardware and wiring | ✅ pin assignment v2.3 (BNO085 on I²C), solder plan ready | [`docs/hardware-decisions.md`](docs/hardware-decisions.md), [`docs/solder-plan.md`](docs/solder-plan.md) |
| Software | 🟨 hardware test passed on the hardware; application 0.3.1 written and checked on the PC, run on the hardware pending | [`firmware/`](firmware/README.md) |
| Installation in the aircraft | ✅ guide written (German, 13 figures) | [`docs/installation-guide-de.md`](docs/installation-guide-de.md) |

## Hardware overview

| Component | Type |
|---|---|
| Microcontroller | Raspberry Pi Pico 2 H (RP2350, no Wi-Fi, pre-soldered headers), mounted upside down |
| Rangefinder | Benewake TF02-Pro, laser class 1, IP65, 100 Hz, UART |
| IMU | GY-BNO085 (9-axis with on-chip sensor fusion), I²C (the RVC mode does not work on this board) |
| Display | Waveshare 2inch LCD Module, IPS, 320 × 240, ST7789, SPI |
| Buttons | 2 × round, 13 mm panel cut-out (green, red) |
| LIDAR connector | M8 flange socket, 4-pin, A-coded |
| Power | USB power bank 5 V; LIDAR supplied with 9 V from a step-up converter |
| Enclosure | 3D print, PETG or ASA, dark and matte; back shell + front cover |

All details: [`docs/hardware-decisions.md`](docs/hardware-decisions.md). Wiring: [`docs/solder-plan.md`](docs/solder-plan.md).

## Operation

The device shows German texts; this section quotes them. Details: [firmware README, step 2](firmware/README.md#step-2-application).

### Controls

| Button | Position | Function |
|---|---|---|
| **green** | right of the display, top | next view · in every dialog: cancel / continue |
| **red** | right of the display, bottom | **hold 2 s** = calibration |
| **both** | held while plugging in the power | maintenance start (software updates over USB) |

### Views (green button cycles through them)

There is no automatic switching; the pilot chooses the view.

1. **Gear height, dark:** large digits, always in metres with two decimals: `0,00 m` … `9,95 m` in 5 cm steps (sensor accuracy ± 5 cm). Short outliers are rejected (median of 5 readings) and a hysteresis keeps the last digit from jumping; climb and descent are shown without delay.
2. **Gear height, light:** the same, black on white (both variants for the flight test).
3. **Artificial horizon:** for checking the IMU and rough orientation only, not a flight instrument.
4. **Diagnostics:** raw values: distance, signal strength, rates, temperature, voltages, calibration, uptime.

What the height view shows:

| Situation | Display |
|---|---|
| valid reading | the number |
| above 10 m or no ground echo (normal in flight) | subtle grey box "Im Flug – Messung unter 10 m" with green dots: LIDAR and attitude sensor work |
| frames arrive but no trustworthy reading (sun, reflector, stale or too few readings, tilt > 30°) | yellow screen "Messung gestört" with the reason |
| LIDAR sends nothing, attitude sensor failed, LIDAR over-voltage (also in flight) | red screen "GERÄT GESTÖRT" with the reason |
| no calibration stored | red screen "Kalibrierung erforderlich" |

The number is only shown when it is fresh and valid. A warning stays at least 0.5 s, so nothing flickers.

### Start-up

1. Connect the power bank. Start screen with version and self-test (1.5–4 s).
2. No calibration stored: red screen "Kalibrierung erforderlich" with the conditions.
3. Calibration stored: the height view appears at once. Only if the aircraft stands still on the ground during the first 15 s does the unit compare the measured values with the stored ones. If the sensor height differs by more than 10 cm or the attitude by more than 2°, a yellow note "Werte weichen ab" appears (red held = recalibrate, green = continue). It disappears by itself as soon as the aircraft moves.
4. Restart in flight (power interruption): no questions, the unit works with the stored values at once.

### Calibration (on the ground)

Conditions: aircraft on **level, firm ground** (runway, hangar; no grass) in its **normal ground attitude**, at rest, **engine off**, everything mounted.

1. **Hold red for 2 s** (a bar fills; release early or press green to cancel).
2. "Nicht bewegen": release the button; after a short pause the unit measures distance and attitude for 3 s.
3. It accepts the values only if the aircraft was at rest (a running engine fails the check), the readings are steady and the sensor height is 10–200 cm. Otherwise a yellow screen names the reason.
4. Green screen "Gespeichert – Sensorhöhe 42 cm". The values stay in the flash memory, also without power.

From then on the height view shows the **gear-to-ground** distance: reading minus stored sensor height, corrected for pitch and roll and, with the installation values entered in `config.py`, for the lever arm, the bank (lower wheel) and the unloaded gear. Recalibrate after every change to the LIDAR or the display unit. Calibration is not possible in flight.

## Installation in the aircraft

Step by step, with figures explaining each measurement error: **[installation guide (German)](docs/installation-guide-de.md)**.

### LIDAR (outside)

- **Position: centred under the fuselage, at the main gear axle.** There the lever arm is 0 and nothing needs correcting. Up to about 30 cm behind the axle is fine. Ahead of the axle only with `LIDAR_LEVER_ARM_CM` entered, otherwise the display reads too high in the flare (50 cm ahead at 8° nose up: 7 cm).
- **Straight down** in the ground attitude, 0° ± 2° lengthwise and crosswise; build the bracket with slots for fine adjustment. Tilt moves the measuring spot (about 26 cm at 3 m and 5°).
- **Rigid bracket on the fuselage structure**, not on the spring gear leg, fairings or rubber mounts. Secure the screws.
- Sensor-to-ground distance **> 15 cm**; optics clear, protected from nose-wheel spray (shield, or up to about 15 cm off centre), clean regularly.
- **Measure and enter in `config.py`** (on level ground, ground attitude): `LIDAR_LEVER_ARM_CM` (L, + ahead of the axle), `GEAR_HALF_TRACK_CM` (half track s/2, so a low wing refers to the lower wheel), `GEAR_DROP_CM` (D, how much lower the wheels hang in flight). Left at 0, all three show the wheels **higher** than they are. Check the horizon directions (`IMU_FORWARD_AXIS`) before entering L: a wrong sign doubles the lever-arm error.
- Cable: 4-wire shielded, strain relief at both ends, grommet in the skin, fixed every 15–20 cm, clear of controls and ignition leads. Plug or unplug the M8 connector only with the power bank disconnected.

### Display unit (cockpit)

- On top of the instrument panel, **screwed down** with the two M4 mounting lugs (hole pitch 117 mm). For vibration damping use rubber-metal buffers M4 under the lugs; the attitude must still stay stable because the IMU sits inside.
- Leave about **40 mm free on the left** for the USB and M8 plugs.
- Do not restrict the forward view; not in the head-impact area.
- Keep distance from the **magnetic compass** and check the deviation after installation. The electronics and especially the power bank can deflect the compass.
- Secure the power bank and cables so that nothing is loose and nothing interferes with the controls.

## Project status and TODO

- [x] Select components
- [x] Power budget and wiring concept (9 V step-up for the LIDAR)
- [x] Enclosure design v6 (FreeCAD, parametric)
- [x] Pin assignment v2.3 and solder plan (BNO085 switched to I²C on 19 Dec 2026)
- [x] Firmware language decided: MicroPython with performance acceptance criteria (E12)
- [x] Print the front cover first and test-fit window, buttons and display
- [x] Print the back shell, build and wire the display unit ([solder plan](docs/solder-plan.md))
- [ ] Update the schematic to pin assignment v2.2
- [x] **Software step 1: hardware test script** (MicroPython): display, buttons, supply voltages, IMU over I²C, LIDAR – passed on the hardware (19 Dec 2026), see [`firmware/README.md`](firmware/README.md)
- [ ] **Software step 2: application 0.3.1** (sensor reading, height calculation with installation corrections, views, calibration): written and checked on the PC (simulated flights with screenshots), run on the hardware pending
- [x] **Hardware installation guide (German)**: [`docs/installation-guide-de.md`](docs/installation-guide-de.md), steps 1–10 with 13 figures and a checklist (20 Dec 2026)
- [ ] Ground test at the aircraft (taxiing, engine run, radio interference)
- [ ] Agree the installation with the inspector / type supervisor
- [ ] Flight test with pilot feedback
- [ ] **User manual (German, about 3 A4 pages)**: write only after the application has been tested on the hardware, see [planned documents](#planned-documents-german)

### Planned documents (German)

Both documents address German-speaking pilots and installers and are therefore written in German. Code and technical documentation stay in English.

**User manual** (about 3 A4 pages), written once the application is tested so that it describes the real behaviour:

- what the unit does and what it does not do (information aid only)
- buttons: green = next view and cancel in dialogs, red = calibration (hold)
- the views and what each of them shows
- operating states and messages: valid reading, "in flight", disturbed measurement, device fault, calibration required
- calibration: conditions and sequence
- behaviour after a power loss, also in flight

**Hardware installation guide** (step-by-step handout for whoever installs and commissions the unit): written, see [`docs/installation-guide-de.md`](docs/installation-guide-de.md). Part A explains with figures how the reading works and where installation errors come from (tilt, lever arm, bank, unloaded gear, LIDAR alignment); part B covers clearance with the inspector, software upload, LIDAR position and bracket, cable, display unit and power bank, measuring and entering the installation values, first calibration, ground checks (horizon direction test, pitch test for the lever arm, engine run, radio, compass) and documentation. The figures are generated SVG files in `docs/images/installation/`.

Questions for the flight test, to agree with the test pilots:

- **Readability of the height view:** dark or light variant? Are digit size, font and contrast right, also in sunlight? Is a sun shade needed?
- **Resolution:** are 5 cm steps right, or are 1 cm or 10 cm better?
- **Speed and filter:** does the number follow the descent quickly enough during the flare, and is it calm enough? (Settings: median length, hysteresis, `STALE_MS`.)
- **Warnings:** are the yellow and red screens and the grey "Im Flug" box clear and not distracting?
- **View switching:** manual only, or one of the options: diagnostics return to the height view after a time, horizon returns to the height view below 10 m, small height readout in the horizon view?
- **Horizon:** is the damping (0.15 s) right? Does it match the aircraft attitude (trim)?
- How large is the difference between the display and the actual touchdown?

## Safety and legal notes

The notes refer to Germany (ultralight aircraft under DULV/DAeC).

- **Information aid only.** The device is not certified. Decisions are made by visual reference; if display and outside view disagree, the outside view always wins.
- **Installation on the aircraft:** the LIDAR bracket outside on the fuselage or gear is a **modification of the ultralight**. Before the first flight, clarify with a class 5 inspector (§ 104 LuftPersV) or the type supervisor whether it is a minor or a major modification, and document it. Basis: the inspector instruction for ultralights (PAUL) of DULV/DAeC.
- **Artificial horizon:** an IMU of this class can show too little bank in prolonged coordinated turns. The horizon is **no replacement** for attitude instruments and is not suitable for flight without outside visibility.
- **Laser:** the TF02-Pro is a class 1 laser and is eye-safe.
- **Measurement limits:** tall grass, crops, water, snow and very dark or wet surfaces can falsify or prevent the reading. Over water there is often no echo at all.
- **Radio:** after installation check for interference on the aviation radio (unit on/off, squelch open).
- **Power bank:** secure the lithium battery, keep it out of direct sun, use branded devices only.

## License

TODO: choose a license.
