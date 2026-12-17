# UL-LIDAR ground clearance display

A DIY instrument for an ultralight aircraft (Ikarus C42) that shows the height of the main landing gear above the runway during take-off and landing. A laser rangefinder (LIDAR) under the fuselage measures the distance to the ground; a small display on top of the instrument panel shows it in large digits. An IMU corrects the reading for pitch and roll and also drives a simple artificial horizon.

> **Information aid only.** This is a home-built, uncertified add-on. Landings are still flown by visual reference. See [Safety and legal notes](#safety-and-legal-notes).

---

## Goal

The exact height of the wheels above the runway (0–3 m) is hard to judge by eye, especially during the flare, on unfamiliar airfields and in poor contrast (snow, wet grass, low sun). The device should:

- show the gear height above ground from 0 to 3 m with ± 5 cm accuracy, and coarser up to about 30 m,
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
  │  USB │       1.4 m          │   [red]       ├──────────┤  pointing straight │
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
├── README.md                             this file
├── docs/
│   ├── hardware-decisions.md             components, decisions, pin assignment, power budget
│   ├── solder-plan.md                    wiring of the display unit, parts list, test sequence
│   └── images/
│       └── pinout-top-view.svg           Pico pin layout as installed (upside down)
├── case/
│   ├── README.md                         enclosure v6: geometry, screws, assembly, printing
│   └── UL_LIDAR_Enclosure_v6.FCMacro     parametric FreeCAD model (macro)
│   └── orcaslicer/
│       └── ...                           Profiles and project files
└── firmware/
    └── README.md                 placeholder: software concept and TODO list
```

| Part | Status | Where |
|---|---|---|
| Enclosure (case) | ✅ design v6 done, test print pending | [`case/`](case/README.md) |
| Hardware and wiring | ✅ pin assignment v2.2, solder plan ready | [`docs/hardware-decisions.md`](docs/hardware-decisions.md), [`docs/solder-plan.md`](docs/solder-plan.md) |
| Software | ⬜ next step: hardware test script, then the application | [`firmware/`](firmware/README.md) |

## Hardware overview

| Component | Type |
|---|---|
| Microcontroller | Raspberry Pi Pico 2 H (RP2350, no Wi-Fi, pre-soldered headers), mounted upside down |
| Rangefinder | Benewake TF02-Pro, laser class 1, IP65, 100 Hz, UART |
| IMU | GY-BNO085 (9-axis with on-chip sensor fusion), UART-RVC mode |
| Display | Waveshare 2inch LCD Module, IPS, 320 × 240, ST7789, SPI |
| Buttons | 2 × round, 13 mm panel cut-out (green, red) |
| LIDAR connector | M8 flange socket, 4-pin, A-coded |
| Power | USB power bank 5 V; LIDAR supplied with 9 V from a step-up converter |
| Enclosure | 3D print, PETG or ASA, dark and matte; back shell + front cover |

All details: [`docs/hardware-decisions.md`](docs/hardware-decisions.md). Wiring: [`docs/solder-plan.md`](docs/solder-plan.md).

## Operation

### Controls

| Button | Position | Function |
|---|---|---|
| **green** | right of the display, top | next view · in the calibration dialog: **hold > 2 s = confirm** |
| **red** | right of the display, bottom | start calibration · in the calibration dialog: **cancel** |

### Views (green button cycles through them)

1. **Main view: gear height above ground**, large digits, unit always shown:

   | Distance | Display (example) |
   |---|---|
   | above 30 m or no ground echo | `> 30 m` (subdued) |
   | 5–30 m | `12 m` (whole metres) |
   | 1–5 m | `3.4 m` (one decimal) |
   | below 1 m | `85 cm` (5 cm steps, matching the sensor accuracy of ± 5 cm) |

   If the sensor delivers no data or implausible data, a **large red warning** replaces the number (for example `LIDAR FAILURE`).
2. **Artificial horizon**: sky/ground, bank scale, pitch lines. For orientation only, not a flight instrument.
3. **Diagnostics**: raw values for testing: distance in cm, LIDAR signal strength and rate, attitude angles and accelerations, stored calibration, supply voltages.

Proposal, to be decided in flight testing: above 30 m the unit switches to the horizon automatically; below 10 m it returns to the main view, whatever view was selected.

### Start-up

1. Connect the power bank. The unit starts and runs a self-test (about 2 s).
2. If a sensor is missing or sends no data, a large error message with a concrete hint appears (for example "LIDAR: no data – check M8 plug and cable").
3. On the very first start (no calibration yet) the unit asks for a calibration and explains the conditions.
4. If the attitude differs strongly from the stored calibration, it asks: "Mounting changed? → recalibrate (red)".
5. Otherwise the main view appears directly.

After a restart in flight (for example a loose contact) the unit skips all questions and shows the main view immediately.

### Calibration (on the ground)

Conditions: aircraft on **level, firm ground** (no tall grass) in its **normal ground attitude**, everything mounted, aircraft not moving.

1. Press **red**.
2. Confirmation prompt: "Aircraft on the ground in normal attitude?"
3. Hold **green for more than 2 s** to confirm; **red** cancels.
4. The unit measures distance and attitude for a few seconds and checks that the values are steady and plausible.
5. For 10 s it shows the stored **sensor-to-ground distance** (for example "Sensor height 42 cm stored").

From then on the main view shows the **gear-to-ground** distance: reading minus stored sensor height, corrected for pitch and roll. Recalibrate after every change to the LIDAR or the display unit.

## Installation in the aircraft

### LIDAR (outside)

- Point it **exactly straight down** with the aircraft in its normal attitude. A few degrees of tilt already falsify the reading and move the measuring spot.
- **Rigid, play-free mount.** Vibration, airflow or stones must not be able to turn the bracket. Secure the screws.
- **Close to the main landing gear**, so that during the flare (nose up) it measures where the wheels touch first.
- Sensor-to-ground distance **> 15 cm**; the measuring range starts at 10 cm.
- Keep the optics clear: not in the spray of the nose wheel, clean regularly.
- Route the cable (4-wire, shielded) with strain relief through the fuselage; it must not chafe on moving parts.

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
- [x] Pin assignment v2.2 and solder plan
- [x] Print the front cover first and test-fit window, buttons and display
- [x] Print the back shell, build and wire the display unit ([solder plan](docs/solder-plan.md))
- [x] Update the schematic to pin assignment v2.2
- [ ] **Software step 1: hardware test script** (MicroPython): display, buttons, IMU, LIDAR, supply voltages – see [`firmware/README.md`](firmware/README.md)
- [ ] Software step 2: application (sensor reading, height calculation, views, calibration)
- [ ] Ground test at the aircraft (taxiing, engine run, radio interference)
- [ ] Agree the installation with the inspector / type supervisor
- [ ] Flight test with pilot feedback

Questions for the flight test:

- Is the change of unit (m → cm) during the flare easy to read, or does it cause reading errors?
- Is the display readable in sunlight? Is a sun shade needed?
- Is the automatic switching between views helpful or distracting?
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

MIT License
