# Solder plan – display unit

**Date:** 12 Dec 2026, BOOTSEL note added 16 Dec 2026 · pin assignment v2.2 · enclosure v6
**Related:** [hardware decisions](hardware-decisions.md) · [enclosure](../case/README.md)

## Contents

1. [Pin layout seen from above](#pin-layout-seen-from-above-pico-upside-down)
2. [Summary](#summary)
3. [Parts list](#parts-list)
4. [Wiring list by Pico pin](#wiring-list-by-pico-pin)
5. [LIDAR connection (M8)](#lidar-connection-m8)
6. [Step-up, fuse and voltage monitoring](#step-up-fuse-and-voltage-monitoring)
7. [9-axis sensor BNO085 (UART-RVC)](#9-axis-sensor-bno085-uart-rvc)
8. [Display](#display)
9. [Buttons](#buttons)
10. [Pull-ups and pull-downs](#pull-ups-and-pull-downs)
11. [Pins that must stay free](#pins-that-must-stay-free)
12. [Soldering and test sequence](#soldering-and-test-sequence)

---

## Pin layout seen from above (Pico upside down)

The Pico sits upside down: components face the rear, the header pins point up towards the display. Seen from above (front cover off, USB on the left) the rows are mirrored compared with the usual pinout drawing: pins 1–20 run along the wall on the green-button side, pins 21–40 face the step-up.

![Pin layout of the Pico 2 H as installed, seen from above](images/pinout-top-view.svg)

Pins 1 (GP0) and 40 (VBUS) both sit right at the USB socket. Before the first joint, plug in USB and measure against pin 38: pin 40 ≈ 5 V, pin 36 ≈ 3.3 V.

---

## Summary

Every module is soldered straight to the header pins of the upside-down Pico 2 H; the only plug inside is the display's PH2.0 connector. The top header row carries the LIDAR UART, the display and the buttons; the bottom row carries power, ADC0 and the BNO085. All 9 V parts sit at the left end next to the M8 socket, so the right end of the bottom row belongs to the 9-axis sensor (BNO085) alone.

| Board | Position in enclosure v6 | Pico pins | Wiring |
|---|---|---|---|
| Raspberry Pi Pico 2 H | upside down on 4 standoffs, upper half, USB at the left wall | – | – |
| Waveshare 2inch LCD | on the ledges above everything, connector at its left end | 11–17, 36 | PH2.0 cable, 8 wires, 5–6 cm |
| 9-axis sensor GY-BNO085 | screwed to the floor right of the Pico, hole row facing the Pico | 24–28, 36 | 6 wires, about 5 cm |
| Step-up (36.5 × 17 mm) | snapped into the floor pocket, lower half; OUT left, IN right | 40 (via F1), 38 | 5 V pair about 7 cm, 9 V pair about 4 cm |
| M8 socket (LIDAR) | left wall, lower half, next to the left end of the step-up | 1, 2, 3 | 4 leads, shortened |
| LIDAR supply board (perfboard about 15 × 25 mm) | on Kapton tape over the Pico, between the header rows, left half | 3, 31 (via R5) | carries C1, C2, D1, R5 for the 9 V LIDAR supply; FB1 sits in the 9 V wire |
| Push buttons green / red | in the front cover, right | 18, 19, 20 | 3 wires, about 10 cm |

---

## Parts list

| Qty | Part | Note |
|---|---|---|
| 1 | Raspberry Pi Pico 2 H | headers pre-soldered |
| 1 | Waveshare 2inch LCD Module with 8-wire PH2.0 cable | wire colours checked on 11 Dec 2026 |
| 1 | 9-axis sensor GY-BNO085 | no header soldered in |
| 1 | Step-up module 36.5 × 17 mm (MT3608 size) | set to 9.0 V before the LIDAR is connected |
| 1 | M8 flange socket, 4-pin, A-coded, with leads | 1 brown, 2 white, 3 blue, 4 black |
| 1 | M8 cable, 4-wire, shielded, with plug | LIDAR side |
| 2 | Push button Ø 13 mm, normally open, green and red | – |
| 1 | Benewake TF02-Pro | connected last |

| Ref | Value | Where |
|---|---|---|
| R1, R2 | 220 Ω | inline in the wires from pins 1 and 2 |
| R3, R4 | 10 kΩ | pin 19 / 20 → 3V3 |
| R5 | 100 kΩ, 1 % | LIDAR supply board, +9 V → wire to pin 31 |
| R6 | 33 kΩ, 1 % | pin 31 → pin 33 |
| R7 (optional) | 10 kΩ | pin 2 → 3V3 |
| C1 | 220 µF / 25 V, low ESR · 33 µF electrolytic ≥ 16 V also fine · **no tantalum** | LIDAR supply board, minus stripe to GND (black, M8 pin 4) |
| C2 | 100 nF / 25 V, X7R · 47 nF also fine | LIDAR supply board |
| C3, C4 | 100 nF · 47 nF also fine | pin 19 / 20 → pin 18 |
| C5 | 100 nF · 47 nF also fine | pin 31 → pin 33 |
| D1 | SMAJ10A | LIDAR supply board, band (cathode) to +9 V |
| F1 | PTC fuse 0.75 A hold, ≥ 6 V · bench tests possible without, **fit before installation in the aircraft** | inline between pin 40 and step-up IN+ |
| FB1 | Ferrite ≈ 600 Ω at 100 MHz, ≥ 0.5 A · optional: fit if the radio check shows interference, or use a clip-on ferrite on the M8 cable | in the wire from step-up OUT+ to the LIDAR supply board |

Also needed: wire 0.14 mm² and 0.25 mm², heat shrink 1.5 mm and 3 mm, perfboard about 15 × 25 mm, Kapton tape, continuity tester. Screws for the assembly: 4 × M2 × 6 (Pico), 2 × M2.5 × 5 with washers (BNO085, stainless A2), 3 × M3 × 10 countersunk (front cover); details in [`case/README.md`](../case/README.md).

---

## Wiring list by Pico pin

23 of the 40 pins are used. "Top" is the header row along the wall on the green-button side, "bottom" the row facing the step-up. Signal wires 0.14 mm², supply wires 0.25 mm².

| Pin | Row | Signal | Goes to | In between | Wire |
|---|---|---|---|---|---|
| 1 | top | GP0 · UART0 TX | M8 pin 2 (white) → LIDAR RX | R1 220 Ω inline | 0.14 mm² |
| 2 | top | GP1 · UART0 RX | M8 pin 3 (blue) ← LIDAR TX | R2 220 Ω inline · optional R7 10 kΩ to 3V3 | 0.14 mm² |
| 3 | top | GND | LIDAR supply board GND = M8 pin 4 (black) | – | 0.14 mm² |
| 11 | top | GP8 | display DC | – | display cable, blue |
| 12 | top | GP9 · SPI1 CSn | display CS | – | display cable, yellow |
| 13 | top | GND | display GND | – | display cable, white |
| 14 | top | GP10 · SPI1 SCK | display CLK | – | display cable, orange |
| 15 | top | GP11 · SPI1 TX | display DIN | – | display cable, green |
| 16 | top | GP12 | display RST | – | display cable, brown |
| 17 | top | GP13 · PWM | display BL | – | display cable, grey |
| 18 | top | GND | both buttons (common ground) | C3, C4 from pins 19 / 20 | 0.14 mm² |
| 19 | top | GP14 | green button | R3 10 kΩ to 3V3 · C3 100 nF to pin 18 | 0.14 mm² |
| 20 | top | GP15 | red button | R4 10 kΩ to 3V3 · C4 100 nF to pin 18 | 0.14 mm² |
| 24 | bottom | GP18 | BNO RST | – | 0.14 mm² |
| 25 | bottom | GP19 | BNO INT (spare) | – | 0.14 mm² |
| 26 | bottom | GP20 · UART1 TX | BNO SCL (spare) | – | 0.14 mm² |
| 27 | bottom | GP21 · UART1 RX | BNO SDA (RVC data) | – | 0.14 mm² |
| 28 | bottom | GND | BNO GND (any GND pin works) | – | 0.14 mm² |
| 31 | bottom | GP26 · ADC0 | R5 (100 kΩ) on the LIDAR supply board | R6 33 kΩ and C5 100 nF to pin 33 | 0.14 mm² |
| 33 | bottom | AGND | R6, C5 | – | – |
| 36 | bottom | 3V3(OUT) | display VCC (purple), BNO VCC, R3 / R4, optional R7 | up to 4 wires: twist the ends, solder together | 0.14 mm² |
| 38 | bottom | GND | step-up IN− | twisted with the pin-40 wire | 0.25 mm² |
| 40 | bottom | VBUS (5 V) | step-up IN+ | F1 PTC 0.75 A inline | 0.25 mm² |

---

## LIDAR connection (M8)

Final M8 assignment (12 Dec 2026): pin 1 +9 V, pin 2 LIDAR RX, pin 3 LIDAR TX, pin 4 GND. The socket uses the usual sensor colour code (1 brown, 2 white, 3 blue, 4 black), and the wiring follows the colours: black is ground on the LIDAR, at the cable and inside the enclosure; red runs to brown, white to white, green to blue. In enclosure v6 the socket sits at the left wall in the lower half, right next to the left end of the step-up.

### Enclosure side (M8 flange socket)

| M8 pin | Lead | Signal | Connection inside |
|---|---|---|---|
| 1 | brown | +9 V to the LIDAR (LIDAR red) | LIDAR supply board +9 V (C1 +, C2, D1 band, R5) |
| 2 | white | LIDAR RX, data to the LIDAR (LIDAR white) | R1 220 Ω → Pico pin 1 (GP0) |
| 3 | blue | LIDAR TX, data from the LIDAR (LIDAR green) | R2 220 Ω → Pico pin 2 (GP1) |
| 4 | black | GND (LIDAR black) | LIDAR supply board GND (C1 −, C2, D1 anode); from there step-up OUT− and Pico pin 3 |

- Shorten brown and black to about 4 cm so they reach the LIDAR supply board. Keep white and blue about 5 cm long; R1 / R2 follow, then a short wire to pin 1 / 2 on the top row.
- LIDAR supply board: perfboard about 15 × 25 mm on Kapton tape, lying on the back of the Pico between the header rows, left half. There is up to 17 mm of height below the display there; on top of the step-up only about 9 mm remain, too little for C1.
- C1 is an electrolytic capacitor and polarised: minus stripe to GND (black, M8 pin 4). Do not use a tantalum capacitor here; it can fail short when the LIDAR is plugged in. D1 is polarised: band (cathode) to brown. Reversed, D1 shorts the 9 V and F1 trips.
- Do not stand R1 and R2 on the pins: the cone of the front-cover boss sits over pins 1 and 2, leaving only about 4 mm above the pin tips. Solder them inline 1–2 cm from the pin, under heat shrink.
- Twist white, blue and the GND wire from Pico pin 3 together; they cross the Pico from the M8 socket to the top row.

### LIDAR side (M8 plug to TF02-Pro)

| M8 pin | Signal | TF02-Pro wire | M8 cable wire (soldered 12 Dec 2026) |
|---|---|---|---|
| 1 | +9 V | red | brown |
| 2 | LIDAR RX | white (RXD) | white |
| 3 | LIDAR TX | green (TXD) | blue |
| 4 | GND | black | black |

Map the wire colours of the M8 cable to the pin numbers with a continuity tester before soldering. The TF02-Pro has neither reverse-polarity nor over-voltage protection ([TF02-Pro product manual](https://xcopter.com/download/TF02-Pro_A01_Product_Manual.pdf)). Leave the cable shield open at the LIDAR end and insulate it.

The colours are defined by Benewake, not by a general standard. White and green are named from the LIDAR's point of view: white (RXD) receives and goes to the Pico TX, green (TXD) transmits and goes to the Pico RX. The TF02-Pro cable (80 cm) ends in a 4-pin 1.25 mm plug (Molex 51021 type); on the plug the wires run black, green, white, red, the manual's order read from the other end.

- Cut the plug off and solder the four wires to the M8 cable. Stagger the joints, use heat shrink with adhesive and add strain relief, ideally inside the fuselage.
- To find the pin numbers of the M8 cable, plug it into the flange socket and measure continuity from each socket lead (1 brown, 2 white, 3 blue, 4 black) to the free wire ends of the cable. With the wiring above the check must give: socket brown ↔ LIDAR red, white ↔ white, blue ↔ green, black ↔ black. If black does not reach black, the cable has pins 3 and 4 the other way round; then swap blue and black inside the enclosure.
- Before the LIDAR is connected for the first time: measure 9.0 V at the cut end of the M8 cable between the wire for red (+) and the wire for black (−). Swapped polarity destroys the LIDAR. Also check continuity end to end: Pico GND → the wire for black, Pico pin 2 (via R2) → the wire for green, Pico pin 1 (via R1) → the wire for white.

---

## Step-up, fuse and voltage monitoring

Snap the step-up in with its output (OUT+ / OUT−) on the left, next to the M8 socket, and its input (IN+ / IN−) on the right. All 9 V wiring then stays at the left end, and the right end of the bottom header row is left to the BNO085.

| From | To | In between | Wire |
|---|---|---|---|
| Pico pin 40 (VBUS) | step-up IN+ | F1 PTC 0.75 A, lying flat on top of the step-up (fit before installation in the aircraft) | 0.25 mm², about 7 cm |
| Pico pin 38 (GND) | step-up IN− | – | 0.25 mm², twisted with the pin-40 wire |
| step-up OUT+ | LIDAR supply board +9 V | FB1 ferrite (optional) | 0.25 mm², about 4 cm |
| step-up OUT− | LIDAR supply board GND | – | 0.25 mm², twisted with OUT+ |
| LIDAR supply board +9 V | Pico pin 31 (GP26 · ADC0) | R5 100 kΩ on the LIDAR supply board | 0.14 mm² |
| Pico pin 31 | Pico pin 33 (AGND) | R6 33 kΩ and C5 100 nF (or 47 nF) in parallel | – |

- Read the pad labels (IN+ / IN− / OUT+ / OUT− or VIN / VOUT / GND) on the module first.
- The 5 V pair runs from pins 40 / 38 over the top of the step-up to its right end. Twist it: the input current of about 0.25 A ends only 4 mm from the BNO085, and a twisted pair keeps its magnetic field away from the magnetometer.
- R5 sits on the LIDAR supply board, not at the Pico. The wire to the Pico then carries only the divided voltage (9 V → 2.23 V), and ADC0 measures the voltage at the M8 socket after FB1.
- R6 and C5 span pin 32 (GP27, unused): insulate the legs with heat shrink. Keep clear of pin 30 (RUN).
- Solder the wires to the step-up pads before it snaps in and cut them flush underneath; the ribs leave 4 mm.
- Connect the output to the LIDAR supply board only after the step-up is set to 9.0 V and checked under load ([hardware decisions, 5.1](hardware-decisions.md#51-setting-up-the-step-up-before-the-lidar-is-connected)).
- **Without F1** the unit works, which is fine for bench tests. But a short on the LIDAR side (for example a chafed cable outside the fuselage) then makes the power bank switch off and the whole unit goes dark. With F1 only the 9 V side drops out and the display shows LIDAR FAILURE. Fit F1 before installation in the aircraft; it simply goes inline in the pin-40 wire.
- **Without FB1** the unit works too; the ferrite only damps interference. Run the radio check (engine on, squelch open, unit on and off) and add a ferrite only if needed. A clip-on ferrite on the M8 cable next to the socket is the easiest retrofit.

---

## 9-axis sensor BNO085 (UART-RVC)

The 9-axis sensor BNO085 runs in UART-RVC mode: PS0 tied to 3V3 and PS1 tied to GND, each as a wire bridge without a resistor. Its five signal and ground wires go to the block of pins 24–28 at the right end of the bottom row, right next to the BNO. Only VCC comes from pin 36.

| BNO pin | Connection | Note |
|---|---|---|
| VCC | Pico pin 36 (3V3) | about 12 mA |
| GND | Pico pin 28 (next to GP21; any GND pin works) | – |
| SCL | Pico pin 26 (GP20 · UART1 TX) | spare for the full UART mode |
| SDA | Pico pin 27 (GP21 · UART1 RX) | RVC data, 115200 Bd |
| RST | Pico pin 24 (GP18) | firmware drives GP18 high as an output |
| INT | Pico pin 25 (GP19) | spare |
| PS0 | bridge to VCC on the BNO board | = 3.3 V |
| PS1 | bridge to GND on the BNO board | = 0 V |
| AD0 | open | – |
| CS | open | – |

- Measure first, unpowered: PS0 → GND and PS1 → GND. Expect open or about 10 kΩ. If PS0 reads close to 0 Ω, do not tie it to 3V3 (short circuit); check the board's solder jumpers first.
- No header. Solder the wires into the holes from the top and cut them flush underneath; the pad leaves a 3 mm strip free under the hole row. The PS bridges can share a hole with the VCC or GND wire.
- Solder the wires before the board is screwed down (2 × M2.5 × 5 with washers, stainless A2 or polyamide because of the magnetometer).
- Routing: the hole row faces the Pico. The five wires go up from the BNO, past the right end of the Pico and along the bottom header row to pins 24–28. About 5 cm is enough; twist them into a bundle.
- The VCC wire runs from pin 36 along the bottom row and joins the bundle at pin 28.
- Firmware: `UART(1, baudrate=115200, tx=Pin(20), rx=Pin(21))`, RST on GP18, INT on GP19.

---

## Display

The display connects with the supplied 8-wire PH2.0 cable. Leave the plug in the display, cut off the Dupont ends and solder the wires straight to the Pico pins. VCC goes to 3.3 V because supply and logic level must match ([Waveshare wiki](https://www.waveshare.com/wiki/2inch_LCD_Module)).

| Display pin | Pico pin | Signal | Wire colour (checked) |
|---|---|---|---|
| VCC | 36 | 3V3 | purple |
| GND | 13 | GND | white |
| DIN | 15 | GP11 · SPI1 TX | green |
| CLK | 14 | GP10 · SPI1 SCK | orange |
| CS | 12 | GP9 · SPI1 CSn | yellow |
| DC | 11 | GP8 | blue |
| RST | 16 | GP12 | brown |
| BL | 17 | GP13 · PWM | grey |

- Colours checked on the supplied cable (11 Dec 2026); order at the socket as in the table. Careful: VCC is purple and GND is white, there is no red or black wire.
- Before cutting, plug the cable in and check continuity from the purple and white wires to the VCC and GND pins of the display's own pin header.
- The socket sits at the left end of the display, above pins 11–17. Shorten the wires to 5–6 cm so the display can still be lifted when it goes onto the ledges.
- Short wires matter at the 37.5 MHz SPI clock. Keep CLK and DIN away from the 5 V and 9 V wires.

---

## Buttons

Both buttons switch to GND. Pull-up and capacitor sit at the Pico pins, so only three wires go into the front cover.

| Button | Lug A | Lug B | At the Pico |
|---|---|---|---|
| green (top) | GND from pin 18, on to the red button | signal → pin 19 (GP14) | R3 10 kΩ from pin 19 to 3V3 · C3 100 nF pin 19 → pin 18 |
| red (bottom) | GND bridge from the green button | signal → pin 20 (GP15) | R4 10 kΩ from pin 20 to 3V3 · C4 100 nF pin 20 → pin 18 |

- C3 fits directly between the neighbouring pins 19 and 18. C4 spans pin 19: insulate its legs with heat shrink.
- Fit R3 and R4 lying flat. The display ledge runs above the top row and leaves about 6 mm above the pin tips. Join the free ends of R3 and R4 and connect them with a 3V3 wire from pin 36.
- Leave the wires to the front cover about 10 cm long and twist them, so the cover can be taken off and laid next to the enclosure.
- If a button has three or more lugs, find the common (C) and normally open (NO) contact with the continuity tester. The normally closed (NC) lug stays free; further lugs usually belong to an LED.

---

## Pull-ups and pull-downs

Only the two button pull-ups are mandatory. The circuit needs no pull-downs anywhere. A pull-up on the LIDAR receive line is optional.

| Location | Part | Needed | Reason |
|---|---|---|---|
| GP14 · green button (pin 19) | R3 10 kΩ to 3V3 | yes | button switches to GND; an external pull-up is more robust than the internal one alone |
| GP15 · red button (pin 20) | R4 10 kΩ to 3V3 | yes | same as R3 |
| GP1 · LIDAR RX (pin 2) | R7 10 kΩ to 3V3 | optional | defined idle level when the M8 plug is pulled |
| BNO PS0 / PS1 | wire bridge instead of a resistor | – | strap pins clearly at 3V3 / GND |
| BNO RST (GP18) | none | no | GP18 drives the line actively |
| BNO SDA (GP21) | none | no | the BNO drives the line |
| Display CS, DC, RST, BL | none | no | all driven by the Pico |
| GP26 · ADC0 | R5 / R6 voltage divider | yes | not a pull, a 9 V → 2.23 V divider |

Also enable the internal pull-ups for GP14 and GP15 in the firmware (`Pin.PULL_UP`).

First-series RP2350 chips (stepping A2) have erratum E9: inputs held low only weakly, or left open, can get stuck at about 2.2 V through leakage current ([Hackaday](https://hackaday.com/2024/09/20/raspberry-pi-rp2350-e9-erratum-redefined-as-input-mode-leakage-current)). Buttons with a pull-up that switch hard to GND are not affected. Stepping A4 (July 2025) fixes it ([Raspberry Pi](https://www.raspberrypi.com/news/rp2350-a4/)); the circuit works with both.

---

## Pins that must stay free

- **Pin 39 (VSYS)** sits right next to VBUS. F1 and the step-up go to pin 40, never to 39.
- **Pin 37 (3V3_EN)** sits between 3V3 (36) and GND (38). A solder bridge 37–38 switches off the 3.3 V supply.
- **Pin 30 (RUN)** sits next to GP26 (31). Bridged to GND it holds the Pico in reset.
- **Pin 35 (ADC_VREF)** next to 3V3: leave it free.
- No wire with 9 V goes to a Pico pin. The only link from the 9 V net to the Pico runs through R5 (100 kΩ).
- The usual pinout drawing shows the component side. With the Pico upside down the rows are mirrored: work by pin number, never by the position in that drawing.

---

## Soldering and test sequence

In enclosure v6 nothing sits above the header pins, so the Pico can be wired in place. Prepare the parts first, mount everything, then solder to the Pico pins.

> **Flash MicroPython before the Pico goes in.** Mounted upside down, the BOOTSEL button faces the floor and cannot be pressed any more. The very first MicroPython install needs BOOTSEL; every later update works over USB without it (`mpremote bootloader`, see [firmware README](../firmware/README.md#updating-micropython-later-without-bootsel)).

1. **Flash MicroPython and check the orientation:** Pico loose on the bench. Hold BOOTSEL, plug in USB, release; copy the MicroPython `.uf2` for the Pico 2 (RP2350) onto the `RP2350` drive ([firmware README](../firmware/README.md#before-the-first-run)). Check that `mpremote` reaches the REPL. Then measure against pin 38: pin 40 ≈ 5 V, pin 39 ≈ 4.7 V, pin 36 ≈ 3.3 V. Unplug.
2. **Prepare outside the enclosure:** BNO085 (measure PS0 / PS1, set the bridges, six wires about 5 cm). Display cable (colours checked). Buttons in the front cover with GND bridge and three wires about 10 cm. Shorten the M8 socket leads. Build the LIDAR supply board with C1, C2, D1, R5. Step-up: wires on all four pads (IN pair about 7 cm twisted, OUT pair about 4 cm twisted, FB1 in the OUT+ wire).
3. **Mount:** M8 socket, step-up (OUT left), BNO085 (2 × M2.5), Pico upside down on the standoffs (4 × M2 × 6), **only with MicroPython already on it** (step 1).
4. **Supply and step-up:** pin 40 → F1 → IN+, pin 38 → IN−. USB in, set 9.0 V at OUT+ / OUT− under load, seal the trimmer. Unplug.
5. **9 V side:** LIDAR supply board on Kapton over the Pico; OUT pair (with FB1) and M8 brown / black to it; R5 wire to pin 31; R6 and C5 between pins 31 and 33. If possible leave the test pads on the back of the Pico uncovered, above all TP6 (BOOTSEL, emergency route, see firmware README).
6. **Signals:** pins 1 / 2 via R1 / R2 to M8 white / blue, pin 3 to the LIDAR supply board GND. BNO085 to pins 24–28, VCC to 36. Display to pins 11–17 and 36. Buttons to pins 18–20 with R3 / R4 / C3 / C4, 3V3 from pin 36.
7. **Test without LIDAR:** unpowered, no continuity VBUS–GND, 3V3–GND or +9 V–GND. With USB: 3.3 V at pin 36, 9.0 V between M8 pins 1 and 4 (brown +, black −). Then run the hardware test script ([`firmware/README.md`](../firmware/README.md), once available): ADC0 ≈ 9 V, buttons, display, IMU.
8. **Close and mount:** display on the ledges, front cover on (3 × M3 × 10), unit onto the panel. Then plug in USB, and the M8 plug of the LIDAR only if step 7 showed no faults.

---

## Sources

- [Benewake TF02-Pro product manual](https://xcopter.com/download/TF02-Pro_A01_Product_Manual.pdf): wire colours, no reverse-polarity or over-voltage protection
- [Waveshare wiki: 2inch LCD Module](https://www.waveshare.com/wiki/2inch_LCD_Module): pinout, supply voltage equals logic level
- [Raspberry Pi Pico datasheet](https://datasheets.raspberrypi.com/pico/pico-datasheet.pdf): test points TP1–TP6 on the back, TP6 = BOOTSEL (the Pico 2 shares the board layout)
- [Hackaday: RP2350-E9 redefined as input leakage](https://hackaday.com/2024/09/20/raspberry-pi-rp2350-e9-erratum-redefined-as-input-mode-leakage-current)
- [Raspberry Pi: RP2350 A4 fixes erratum 9](https://www.raspberrypi.com/news/rp2350-a4/)
