# Hardware decisions, pin assignment and power budget

**Project:** UL-LIDAR ground clearance display (Ikarus C42)
**Revision:** 2.3, 11 Dec 2026 · pin assignment v2.2 · enclosure v6
**Related:** [solder plan](solder-plan.md) · [enclosure](../case/README.md) · [software](../firmware/README.md)

---

## 1. Components and datasheet values

### 1.1 Benewake TF02-Pro (LIDAR)

| Parameter | Value |
|---|---|
| Supply | 5–12 V DC, **no reverse-polarity and no over-voltage protection** |
| Current | ≤ 200 mA average, 300 mA peak, ≤ 1 W |
| Interface | UART, LVTTL 3.3 V, 115200 Bd 8N1 (I²C also possible) |
| Cable | red +V · white RXD/SDA · green TXD/SCL · black GND |
| Range | 0.1–40 m at 90 % reflectivity, 0.1–13.5 m at 10 % reflectivity |
| Accuracy / resolution | ± 5 cm (0.1–5 m), ± 1 % (5–40 m) / 1 cm |
| Frame rate | 1–1000 Hz, default 100 Hz |
| Field of view | 3° → spot about 16 cm Ø at 3 m, about 1.6 m Ø at 30 m |
| Ambient light / protection | 100 klx / IP65 |
| Temperature | −20 … +60 °C |
| Laser | VCSEL 850 nm, class 1 (IEC 60825) |
| Size / weight | 69 × 41.5 × 26 mm, 50 g incl. 80 cm cable |

Consequence: on typical ground (grass, asphalt, well below 90 % reflectivity) the range often ends below 30 m. "No echo" is therefore **normal** in flight and must not be confused with a sensor failure (see the software concept in [`firmware/README.md`](../firmware/README.md)).

### 1.2 Raspberry Pi Pico 2 H

| Parameter | Value |
|---|---|
| MCU | RP2350, 150 MHz, 520 kB SRAM |
| Size | 51 × 21 × 1 mm, 4 mounting holes Ø 2.1 mm (2 mm from the short edges, 11.4 mm apart across) |
| Supply | VBUS (USB 5 V) → Schottky diode → VSYS → RT6150 buck-boost → 3V3 |
| 3V3 output | recommended load < 300 mA (depends on VSYS and RP2350 load) |
| Current | typ. 12.4 mA at 5 V (hello_serial example); about 25 mA assumed with MicroPython and graphics |
| Temperature | −20 … +85 °C |
| Erratum E9 | stepping A2: inputs held low only weakly, or left open, can stick at about 2.2 V. Fixed in stepping A4 (July 2025). The circuit therefore uses pull-ups only |

Mounted upside down: seen from above with USB on the left, pins 1–20 run along the wall on the green-button side and pins 21–40 face the step-up. The rows are mirrored compared with the usual pinout drawing (see [pin layout](images/pinout-top-view.svg)).

### 1.3 Waveshare 2inch LCD Module

| Parameter | Value |
|---|---|
| Controller / panel | ST7789V(W), IPS, 320 × 240, RGB565 |
| Active area | 40.8 × 30.6 mm |
| Module size | 58.5 × 35.5 mm (measured), PCB 2.0 mm, glass 2.2 mm above the PCB |
| Supply | 3.3 V **or** 5 V. **Supply and logic level must be equal**, therefore 3.3 V here |
| Connector | 8-pin: VCC, GND, DIN, CLK, CS, DC, RST, BL (pin header or PH2.0 socket) |
| Cable colours (supplied PH2.0 cable, checked) | VCC purple · GND white · DIN green · CLK orange · CS yellow · DC blue · RST brown · BL grey |
| Mounting | rests on ledges in the enclosure, held by press pads in the front cover; brass standoffs removed |
| Current | not specified; estimated 40–70 mA at full brightness → **measure** |

### 1.4 GY-BNO085 (9-axis IMU with sensor fusion)

| Parameter | Value |
|---|---|
| Board | measured 25.2 × 15.1 mm, 10 pads: VCC, GND, SCL, SDA, AD0, CS, INT, RST, PS1, PS0 |
| Supply | 3.3 V from 3V3(OUT) |
| Current | about 12 mA (literature value at 3.3 V, I²C, active) |
| Mode selection | PS0/PS1 = 0/0 I²C · **1/0 UART-RVC** · 0/1 UART (SHTP) · 1/1 SPI |
| UART-RVC | 115200 Bd, 100 Hz, yaw/pitch/roll (0.01°) and accelerations, one data line only |
| Accuracy (manufacturer) | game rotation vector: dynamic error typ. 2.5°, static 1.0° |

Mechanics (enclosure v6): the board is screwed to a 2 mm pad on the enclosure floor right of the Pico (2 × M2.5 × 5 with washers, stainless A2 or polyamide because of the magnetometer). Its hole row faces the Pico; a 3 mm strip under the row stays free for solder joints. No header is soldered in; the wires go straight into the holes.

### 1.5 Step-up converter

| Parameter | Value |
|---|---|
| Module | 36.5 × 17 mm, PCB 2.1 mm (MT3608 size), multi-turn trimmer |
| Setting | output **9.0 V**, ≥ 0.5 A |
| Mounting | snaps into the floor pocket, lower half, **OUT on the left** next to the M8 socket, IN on the right |

---

## 2. Decisions

| # | Topic | Decision | Reason | Alternative / reserve |
|---|---|---|---|---|
| E1 | IMU interface | **UART-RVC** (PS0 = 3.3 V, PS1 = GND, each as a wire bridge) on UART1, **GP20 (TX) / GP21 (RX)** | very simple protocol, one data line, 100 Hz, ready-made angles, no I²C clock-stretching issues | SCL → GP20 and INT → GP19 are wired anyway. Re-strapping to PS0 = 0, PS1 = 1 gives the full UART mode (SHTP) with quaternions, calibration status and tare |
| E2 | IMU mounting | screwed to the enclosure floor right of the Pico, axes parallel to the enclosure edges | set by enclosure v6; position unambiguous; zero attitude is calibrated in software | flat on the back of the Pico (rev. 2) |
| E3 | Display pins | SPI1 on GP8–GP13 (Waveshare standard) | existing MicroPython driver works unchanged | – |
| E4 | SPI clock | **37.5 MHz** (150 MHz peripheral clock / 4) | **Radio compatibility:** no harmonic n · f may fall into the aviation band (118–137 MHz). At 25 MHz the 5th harmonic (125 MHz) is right in the band, at 24/20/12 MHz the harmonic at 120 MHz. Suitable: about 34.3–39.3 MHz, 45.7–59 MHz or > 68.5 MHz. 37.5 MHz → 112.5 / 150 MHz are outside. A full frame takes about 33 ms. **Check the actual clock with `print(spi)`**, it depends on the firmware's peripheral clock | 50 MHz (also clear); 75 MHz overclocks the ST7789 |
| E5 | LIDAR connection | UART0 (GP0/GP1), 115200 Bd, 100 Hz; supply from **VBUS (pin 40) via step-up at 9.0 V** | the LIDAR needs ≥ 5 V. Straight from USB only about 4.7 V would arrive after cable losses. VSYS is one diode drop lower, 3V3 is too low | I²C mode of the TF02-Pro (not recommended on a long cable) |
| E6 | LIDAR line protection | PTC **0.75 A** before the step-up input. Ferrite FB1 in the 9 V wire; 220 µF/25 V + 100 nF/25 V and **TVS diode D1 (SMAJ10A)** on the filter board at the M8 socket. 220 Ω each in RX/TX | the cable runs outside along the fuselage. A short must not shut down the Pico or the power bank. A step-up has no short-circuit protection (current path through inductor and diode), so the PTC sits at the input. The TVS diode conducts from about 11 V if the trimmer is misadjusted, then the PTC trips. The ferrite damps switching edges towards the cable | TVS diode array (e.g. USBLC6) on RX/TX if ESD problems appear |
| E7 | Buttons | GP14 (green) / GP15 (red) to GND, external 10 kΩ pull-up + 100 nF, internal pull-up in addition, software debounce 30 ms | the external parts make the inputs more robust against interference than the weak internal pull-up alone | – |
| E8 | LIDAR connector | M8 A-coded, 4-pin, flange socket in the enclosure. Assignment: **1 BN +9 V · 2 WH LIDAR RX · 3 BK GND · 4 BU LIDAR TX** (lead colours of the actual socket; pins 3/4 differ from the usual sensor colour code). LIDAR side: 1 → red, 2 → white, 3 → black, 4 → green | ready-made shielded M8 sensor cables, locking, vibration-proof | – |
| E9 | Internal wiring | **all soldered**: wire 0.14 mm², supply 0.25 mm², heat shrink, strain relief with hot glue | Dupont connectors come loose under engine vibration | – |
| E10 | Power supply | USB power bank, **no connection to the aircraft's electrical system** | independent of the aircraft, no effect on its electrics. The 12 V system exceeds the TF02-Pro limit of 12 V while charging | aircraft power only via a DC/DC converter with filter |
| E11 | Enclosure material | PETG or ASA, **dark and matte** | PLA softens in the cockpit. Light colours reflect in the canopy | – |
| E12 | Firmware | MicroPython | existing experience, Waveshare driver available, fast iteration | C/C++ (Pico SDK) if performance is not sufficient |
| E13 | LIDAR voltage | **Step-up 5 → 9.0 V** in the enclosure; voltage at the M8 socket (after FB1) monitored via divider 100 k / 33 k on **GP26 / ADC0** | 9 V sits in the middle of the allowed 5–12 V: cable losses no longer matter, and 3 V margin remain to the 12 V limit. Monitoring detects a misadjusted trimmer or a failed converter | 5 V direct (rev. 2), but then the voltage at the sensor is critical |
| E14 | Display below 1 m | **5 cm steps**, rounded to 5 cm, values < 0 shown as `0 cm` | matches the sensor accuracy of ± 5 cm. Whole centimetres would jump and suggest an accuracy that does not exist | 1 cm steps (rejected) |
| E15 | BNO085 pins | **GP18–GP21 + GND = pins 23–27** at the right end of the bottom header row | right next to the BNO in the enclosure; wires about half as long, none across the back of the Pico | GP4–GP7 (rev. 2.1, rejected) |
| E16 | Step-up orientation | **OUT on the left** next to the M8 socket, IN on the right; filter board (C1, C2, D1, R5) on the back of the Pico between the header rows | all 9 V wiring stays at the left end, the right end of the bottom row is left to the BNO085. Up to 17 mm height between the header rows, only about 9 mm above the step-up | OUT on the right with a 9 V wire of about 40 mm back to the M8 socket |

---

## 3. Pin assignment Pico 2 H

| Pico pin | GPIO / function | Net | Connected to | Note |
|---|---|---|---|---|
| 1 | GP0 · UART0 TX | LIDAR_RX | M8 pin 2 (white) → TF02-Pro RX | via R1 220 Ω |
| 2 | GP1 · UART0 RX | LIDAR_TX | M8 pin 4 (blue) ← TF02-Pro TX | via R2 220 Ω; optional R7 10 kΩ to 3V3 |
| 3 | GND | GND | M8 pin 3 (black) | signal ground LIDAR |
| 11 | GP8 | LCD_DC | display DC | |
| 12 | GP9 · SPI1 CSn | LCD_CS | display CS | |
| 13 | GND | GND | display GND | |
| 14 | GP10 · SPI1 SCK | LCD_CLK | display CLK | 37.5 MHz |
| 15 | GP11 · SPI1 TX | LCD_DIN | display DIN | |
| 16 | GP12 | LCD_RST | display RST | |
| 17 | GP13 · PWM6 B | LCD_BL | display BL | brightness via PWM |
| 18 | GND | GND | buttons S1/S2 | |
| 19 | GP14 | BTN_GREEN | S1 green | 10 kΩ to 3V3, 100 nF to GND |
| 20 | GP15 | BTN_RED | S2 red | 10 kΩ to 3V3, 100 nF to GND |
| 23 | GND | GND | BNO GND | |
| 24 | GP18 | BNO_RST | BNO RST | output, active low |
| 25 | GP19 | BNO_INT | BNO INT | spare |
| 26 | GP20 · UART1 TX | BNO_RXI | BNO SCL | spare (full UART mode only) |
| 27 | GP21 · UART1 RX | BNO_TXO | BNO SDA | RVC data stream |
| 31 | GP26 · ADC0 | ADC_ULIDAR | divider R5/R6 from +9V_LIDAR | 9 V → 2.23 V; range up to 13.3 V |
| 33 | AGND | AGND | R6, C5 | |
| 36 | 3V3(OUT) | 3V3 | display VCC, BNO VCC, R3/R4, optional R7 | load about 50–85 mA |
| 38 | GND | GND | step-up IN− | |
| 40 | VBUS | VBUS | F1 → step-up → FB1 → M8 pin 1 (+9 V) | **do not use VSYS** |
| (internal) | GP29 · ADC3 | – | measures VSYS/3 | supply monitoring in the diagnostics view |

BNO085: **PS0 → VCC**, **PS1 → GND** (wire bridges on the BNO board), **AD0 and CS open**.
Never connect: pin 39 (VSYS), 37 (3V3_EN), 30 (RUN), 35 (ADC_VREF).

MicroPython:

```python
from machine import UART, Pin
lidar = UART(0, baudrate=115200, tx=Pin(0), rx=Pin(1))
imu = UART(1, baudrate=115200, tx=Pin(20), rx=Pin(21))
```

---

## 4. Additional parts

| Ref. | Part | Value / type | Location |
|---|---|---|---|
| U4 | step-up module | output **9.0 V**, ≥ 0.5 A, 36.5 × 17 mm | floor pocket, OUT left, IN right |
| F1 | PTC fuse (polyfuse) | **0.75 A hold**, ≥ 6 V | inline between VBUS (pin 40) and U4 IN+ |
| FB1 | ferrite (SMD or slip-on) | ≈ 600 Ω at 100 MHz, ≥ 0.5 A | in the wire U4 OUT+ → filter board |
| C1 | electrolytic | 220 µF / **25 V**, low ESR | filter board, M8 pin 1 ↔ 3 |
| C2 | ceramic | 47 nF / **25 V** X7R | filter board |
| D1 | TVS diode | SMAJ10A (unidirectional, stand-off 10 V) | filter board, parallel to C1, cathode to +9 V |
| R5, R6 | resistor | 100 kΩ / 33 kΩ, 1 % | R5 on the filter board (+9 V after FB1), R6 at GP26 ↔ AGND |
| C5 | ceramic | 47 nF | GP26 to AGND |
| R1, R2 | resistor | 220 Ω | in LIDAR RX/TX, near the Pico |
| R3, R4 | resistor | 10 kΩ | button pull-ups |
| R7 | resistor | 10 kΩ, optional | pull-up GP1 (LIDAR RX) |
| C3, C4 | ceramic | 47 nF | button inputs to GND |
| X1 | M8 flange socket, 4-pin, A-coded, with leads | wall ≤ 4 mm | left wall, lower half |
| – | M8 cable, 4-wire, shielded, plug | length as installed | shield connected on the device side only |
| S1, S2 | push button, round, 13 mm cut-out | green / red, normally open | front cover, right |
| – | perfboard about 15 × 25 mm, Kapton tape | – | filter board |
| – | screws | see [`case/README.md`](../case/README.md) | |

---

## 5. Power budget

For the 3.3 V loads an RT6150 efficiency of 85 % is assumed.

| Load | Voltage | typical | worst case | Source |
|---|---|---|---|---|
| Pico 2 (RP2350 + regulator) | 5 V | 13 mA | 25 mA | datasheet / MicroPython reserve |
| Display incl. backlight | 3.3 V | 40 mA | 70 mA | **estimate** |
| BNO085 | 3.3 V | 12 mA | 15 mA | literature value |
| **Sum 3V3 rail** | 3.3 V | **52 mA** | **85 mA** | limit 300 mA → ok |

LIDAR via the step-up at 9 V (step-up efficiency 85 %):

| Quantity | typical | worst case |
|---|---|---|
| LIDAR current at 9 V (≤ 1 W) | ≈ 110 mA | – |
| Current through F1 / step-up input | ≈ 235 mA | peak ≤ 635 mA (300 mA × 9 V assumed, very conservative) |
| **Total from USB** | **≈ 290 mA / 1.45 W** | **≈ 330 mA / 1.6 W**, peak ≤ 730 mA |

| Power bank | Run time |
|---|---|
| 5,000 mAh | ≈ 10–11 h |
| 10,000 mAh | ≈ 20–22 h |
| 20,000 mAh | ≈ 39–43 h |

Any USB output from 1 A is sufficient. The short current peaks do not trip the PTC (0.75 A hold). The base load of about 0.3 A is well above the threshold at which common power banks switch off for "too little load".

### 5.1 Setting up the step-up (before the LIDAR is connected!)

The TF02-Pro has **no over-voltage protection**. Most step-up modules arrive with a trimmer and an unknown output voltage.

1. Supply the module without the LIDAR (via the Pico's USB and pin 40/38), measure the output voltage.
2. Turn the trimmer to **9.0 V**. Some multi-turn trimmers need many turns.
3. Check under load (for example 82 Ω / 2 W ≈ 110 mA). The voltage should stay within 8.8–9.2 V.
4. Seal the trimmer with thread-locking varnish or nail varnish.
5. Only then connect the LIDAR. Measure again after the first engine run; the diagnostics view shows the value continuously (ADC0).
6. Repeat the radio check: switching converters are interference sources. Short wires, ferrite FB1 and the shielded cable help.

---

## 6. Enclosure

Enclosure v6 (FreeCAD, parametric): outside 99 × 45 × 32 mm, back shell + front cover, two M4 mounting lugs. Geometry, screws, assembly and printing: [`case/README.md`](../case/README.md). Position of the parts and wiring: [`solder-plan.md`](solder-plan.md).

---

## 7. Installation and mechanics

**LIDAR**

- Straight down in the normal attitude. Bracket stiff and free of play, screws secured.
- Close to the main landing gear, distance to the ground > 15 cm.
- If possible with adjustable tilt (two slots) so the vertical can be set.

**Display unit**

- Screwed down with the M4 lugs. The 4.5 mm holes do not take rubber grommets; for decoupling use rubber-metal buffers M4 under the lugs. Alternatively full-surface VHB tape.
- Calibrate after installation and after every change.

**Vibration**

- The BNO085 sensor fusion filters strongly. Still check the angle noise in the diagnostics view with the engine running.
- If it is too high: softer mounting (rubber buffers) while keeping the position rigid.

**Compass and radio**

- Check the compass deviation after installation.
- Check for radio interference with the engine running: unit on/off, several frequencies.

**Cable**

- Strain relief at both ends.
- Not routed along ignition leads.
- Not in the area of control rods and pedals.

---

## 8. Open points and measurements

- [ ] Print the front cover first: window position, button holes, fit of the display
- [ ] Button datasheet: thread, nut, depth
- [ ] M8 flange socket: thread, depth, wall thickness
- [ ] GY-BNO085: measure PS0/PS1 to GND (open or ≈ 10 kΩ expected) before setting the wire bridges
- [ ] Measure the display current (USB meter, brightness 100 %)
- [ ] Map the wire colours of the M8 cable to the pin numbers (**no reverse-polarity protection!**)
- [ ] Enter the step-up type, check output current ≥ 0.5 A
- [ ] Set the step-up to 9.0 V, check under load, seal the trimmer (5.1)
- [ ] Update the schematic to rev. 2.3
- [ ] Decimal separator on the display: comma or point
- [ ] Agree the installation with the inspector / type supervisor
- [x] Display cable colours checked (11 Dec 2026)
- [x] Step-up module dimensions: 36.5 × 17 mm
- [x] Display below 1 m: 5 cm steps (decided 5 Dec 2026)

---

## 9. Sources

- Benewake TF02-Pro datasheet BP-DS-24 A02: https://evelta.com/content/datasheets/BP-DS-24%20A02%20TF02-Pro%20Datasheet.pdf
- Benewake TF02-Pro datasheet 2024 (PD-TF02-Pro-Datasheet-A02): https://en.benewake.com/uploadfiles/2024/04/20240426135509321.pdf
- TF02-Pro user manual (no reverse-polarity / over-voltage protection): https://manuals.plus/benewake/tf02-pro-lidar-distance-ranging-sensor-manual.pdf
- TF02-Pro product manual A01 (wire colours): https://xcopter.com/download/TF02-Pro_A01_Product_Manual.pdf
- Raspberry Pi Pico 2 datasheet: https://pip-assets.raspberrypi.com/categories/1005-raspberry-pi-pico-2/documents/RP-008299-DS-3-pico-2-datasheet.pdf
- Raspberry Pi: RP2350 A4 fixes erratum E9: https://www.raspberrypi.com/news/rp2350-a4/
- Waveshare 2inch LCD Module wiki: https://www.waveshare.com/wiki/2inch_LCD_Module
- Waveshare 2inch LCD Module product page (dimensions, active area): https://www.waveshare.com/2inch-LCD-Module.htm
- Adafruit BNO085 guide (UART-RVC, pin functions): https://learn.adafruit.com/adafruit-9-dof-orientation-imu-fusion-breakout-bno085
- SparkFun BNO086 hookup guide (PS0/PS1 table): https://docs.sparkfun.com/SparkFun_VR_IMU_Breakout_BNO086_QWIIC/hardware_hookup/
- Wolles Elektronikkiste, BNO08x (current draw): https://wolles-elektronikkiste.de/en/bno08x-9-dof-imus
- CEVA FSM30x datasheet (rotation vector accuracy, same fusion as BNO08x): https://xdevs.com/doc/CEVA/FSM30x-Datasheet.pdf
- DULV/DAeC PAUL – inspector instruction for ultralights, 09/2023: https://www.DULV.de/sites/default/files/Downloads/DULV-DAeC-PAUL%202023-09%20Rev1_0.pdf
- § 104 LuftPersV: https://www.gesetze-im-internet.de/luftpersv/__104.html
