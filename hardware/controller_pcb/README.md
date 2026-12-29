# Garage fan controller • Rev D

**Prototype. Hold the board order until the display and fan checks below pass.**
Build the first sample without a battery. Leave J6 and J7 empty. The running
controller in this repository is a Feather S2. Neither Feather image can be
used on this ESP32-S3 board. There is no approved live S3 firmware yet.
The [Rev D power logger](commissioning/power_logger/README.md) is a
separate diagnostic for an empty, inhibited bench fixture.

**J1 is a powered fan connection. Never plug the fan cable into a computer.**
Use J2, the USB-C port, for service. Stop the fan and disconnect J1 before
flashing. Mark the loose fan plug with the printed warning tag.

[Print the two-page fit sheet](fab/fit_check.pdf) · [Circuit and firmware brief](../../docs/PCB_DESIGN_BRIEF.md) · [Schematic](fab/schematic.pdf) · [Front assembly](fab/assembly_top.pdf) · [Back assembly](fab/assembly_bottom.pdf)

Use a fresh [bench record](bench_record.md) for measurements on each unit.
The [simulation notes](studies/README.md) explain which loads and dimensions
to check first. All results there are predictions for the fixture.

![Rev D case, display, controls, cable tongues and warning](case/case_closed.png)

## Before ordering

1. **Check the actual display.** Use the [Adafruit #4814](https://www.adafruit.com/product/4814)
   with its four factory bridges and both double-row sockets underneath.
   Print the [fit sheet](fab/fit_check.pdf) on US Letter at Actual Size. Check
   its 50 and 20 mm rulers. Screen up, card on the left, align all four ears
   (55.88 × 35.433 mm centres). The two controller headers enter only the
   **inner** rows, 20.32 mm apart. Confirm the holes, socket depth and contact
   position on this particular Wing. The [board drawing](https://github.com/adafruit/Adafruit-E-Paper-Display-Breakout-PCBs/blob/master/Adafruit%202.13in%20Tri-Color%20eInk%20FeatherWing.brd)
   establishes the centres. It cannot establish the contact spring depth.
2. **Mock up the stack.** Use the actual headers, a 15.0 ± 0.1 mm spacer and
   two Ø9 × 22 mm gauges. Include 0.2 mm under each can for lift. Allow
   up to 5.2 mm housing width and 3.8–4.5 mm projection below the Wing.
   With 14.224 mm pin tips above the controller, nominal insertion into the
   housing is 3.024–3.724 mm. The tips stop 0.776 mm below the display PCB.
   Check contact engagement, no bottoming, no bow, clearance at the card
   socket and free card removal. Check all contacts that carry signals.
   These are nominal dimensions. The [Samtec drawing](https://suddendocs.samtec.com/prints/hmtsw-xxx-xx-xxx-x-xxxx-xx-xx-mkt.pdf)
   allows ±0.008 inch on the exposed post. Check all 28 **seated tip
   heights**. Over the full spacer and socket ranges the common window
   is **14.10–14.30 mm**, including measurement uncertainty. Use the
   [matched-part check](studies/README.md#display-headers) for a measured set.
   The maximum can including lift clears the deepest socket by 1.30 mm
   nominally and 1.20 mm with a 14.9 mm spacer. Reject a loose or stressed
   fit. Measure the glass **with
   adhesive**, up to 2.1 mm above the display PCB. If anything differs,
   change [the stack](tools/stack.py), regenerate all models and repeat.
3. **Qualify the source.** Verify the fan cable ends in the expected USB-A
   plug with the right polarity. On a protected breakout, measure the 5 V
   rail under load at cold start, off, speed 1 and speed 12. Scope fast dips
   and reconnection. The design target is 4.75–5.25 V at J1 with capacity
   for the limiter, local loads and input transients. Confirm at least 4.50 V
   at the filtered U5 rail under load on the prototype. **A lower reading
   does not rule the board out.** Below 4.75 V plan on the optional battery,
   since a battery-free board may not recharge after a cold start. The fan
   gate stays available down to 4.15 V, and firmware limits can follow the
   measured supply. Review the [margins](studies/README.md#weak-fan-supply)
   and test the fan at every speed, because the command HIGH follows this
   rail and a battery cannot raise it. Stop if J1 falls below 4.2 V or rises
   above 5.25 V under load.
4. **Make one low-cost trial print.** Try the actual plug shoulders, the SD
   card, opposed screws, both light rods and the two button lengths before
   committing to nylon. Leave the actual cell out of every fit trial.

## Fabrication and assembly

Use these three files from the **same** build after the checks above.

| File | Expected contents |
| --- | --- |
| [Gerbers and drills](fab/fan_controller_gerbers.zip) | 69 × 61.5 mm, four copper layers, both masks, paste and legend, rounded profile, separate plated and non-plated drills |
| [Assembly BOM](fab/bom_jlcpcb.csv) | 49 catalog numbers. C20, C21, J4, J5, J6 and J7 excluded |
| [Placement list](fab/cpl_jlcpcb.csv) | 117 top-side placements, including the J1 through-hole socket |

Use 1.6 mm FR-4 and ENIG. Keep the stack order F.Cu / continuous In1 GND /
In2 3V3 / B.Cu. Give the factory the 0.20 mm traces and 0.25 mm nominal
pair gap and confirm the actual USB differential impedance with their stack.
Request a **90 Ω differential proof** for both USB orientations. The
[straight-section calculation](studies/README.md#service-usb) flags the
7628 stack and leaves little margin on 3313. If width or spacing needs
to change, update the layout source and checks and regenerate the order
package before approval. Preserve the antenna
keepout and soldermask webs. No drill intersects a top paste opening. Review
the stencil, exposed pads and wetting under U2, U3, U9 and the fine-pitch U10.
Ask for inspection of hidden joints. Confirm the J1 pins, shield holes,
J2 plated slots, J6 **finished** Ø0.75 holes and J7 insulated wire sizes.

For [JLCPCB Standard assembly](https://jlcpcb.com/help/article/common-pcba-after-sales-issues-and-faq),
request a panel proof meeting the 70 × 70 mm minimum. Propose routed rails
at left and right and at least 9 mm above. Use breakaway tabs away from the
antenna, copper, protruding J1 and all three cable openings. Keep the bottom
edge free. Do not run a score through the antenna or near the edge copper.
If a bottom rail is required, agree on overhang clearance or omit J1 from
both assembly files and hand-fit C46407. Remove the rails and finish the
edges flush. The wall gap is only 0.5 mm.

Require the actual placement proof before assembly. Check stock and every
substitution. Compare with [top](fab/board_top.png) and [bottom](fab/board_bottom.png).
Some component references are on the reverse under their matching footprints.

- U1 must be **ESP32-S3-MINI-1-N4R2**, antenna flush with the right edge.
  The placement datum is the pad array, offset from the module centre.
  Check every pad, the copper keepout and the two header rows. Review
  [mounting and radio clearance](#mounting-and-radio-clearance) before choosing a back.
- Check pin 1 on U1–U15, especially U6, U9, U10, U14 and U15. U11 must be
  **TPS22917L** with active-low enable. Check Q1–Q3, D1/D2 bands and D3/D5
  orientation. Verify the LED common anode and colour order. J1, J2 and
  J3 open towards the cable edge.
- Verify U15 is the [INA219BIDCNR](https://jlcpcb.com/partdetail/TexasInstruments-INA219BIDCNR/C962069)
  at 270° in the placement file. With J1 at the bottom of the front view,
  pin 1 sits at lower left. Verify the separate sense tracks from the two
  R38 pads to R53/R54, both 10 Ω, and the local 100 nF C33. See the
  [input monitor](../../docs/PCB_DESIGN_BRIEF.md#cable-power-monitor).
- For L1 (C5120871), confirm two **1.70 × 3.70 mm** lands with a **1.00 mm**
  gap on the copper and stencil proof. The [two Cenker drawings](../../docs/PCB_DESIGN_BRIEF.md#evidence-and-physical-acceptance)
  agree on the 2.70 mm spacing but differ in land width. Use the A6 pattern.
- Confirm the pulse-rated [Vishay CRCW-HP e3](https://www.vishay.com/docs/20043/crcwhpe3.pdf)
  parts below. Keep the **HP** suffix when checking stock or substitutions.
  The standard parts lack the pulse ratings used here.
- Verify both 22 Ω USB series resistors, the 0.1% USB divider (R43 267 kΩ,
  R44 100 kΩ), the fan-loss divider (**R47 220 kΩ 1%**, R48 100 kΩ 0.1%),
  the 909 kΩ R14 strap and Nexperia 74LVC1G74DC in VSSOP-8 at U14.
  R43 and R47 are different values. Do not swap or merge them. The DP package is wider. Correct the source and regenerate both
  order files if the placement proof is wrong.

| Reference | Part and order code | Position |
| --- | --- | --- |
| R34 | CRCW08051R00FKEAHP · [C313850](https://jlcpcb.com/partdetail/C313850) | 1 Ω, 0805, in series with C1 |
| R38 | CRCW12061R00FKEAHP · [C844653](https://jlcpcb.com/partdetail/C844653) | 1 Ω, 1206, fan input |
| R39 | CRCW12062R20FKEAHP · [C1854860](https://jlcpcb.com/partdetail/C1854860) | 2.2 Ω, 1206, USB-C input |

![Controller, viewed before fitting the Wing](fab/board_angle.png)

## Parts to fit on the bench

| Item | Specification |
| --- | --- |
| C20 and C21 | Two measured, matched **1 F 3.0 V** EDLCs. Same type, capacitance ratio ≤ 1.10, DC ESR ≤ 0.4 Ω each, 3.5 mm lead pitch, sleeved size ≤ Ø9 × 22 mm. See the [VEC3R0105QG drawing](https://cms.nacsemi.com/content/AuthDatasheets/VINATech/VEC_3R0_105_QG_0813_data_sheet_%5B%C3%87%C2%A5%C3%81%C3%98%5D_Ver.9.3%28R0%2C210201%29.pdf). Respect the 65 °C rated limit at 3 V. No 2.7 V substitutes. |
| J4 and J5 | Straight, single 16- and 12-pin strips, 2.54 mm pitch, 0.64 mm square. For lead-free assembly request [Samtec HMTSW](https://suddendocs.samtec.com/catalog_english/mtsw.pdf), lead style 09, single row S, gold contact L, **0.460 inch exposed post** over a 2.54 mm insulator. Samtec lists MTSW for lead wave only. Confirm the custom drawing before purchase. Short stock breakaway headers will not reach. |
| Display stack | Six M2.5 female-to-female **15 mm** through-threaded standoffs, 5 mm across flats. Four take the Wing and two support the button strip. Use insulating nylon at both antenna-side ears, including both screws at each ear. |
| Front screws | Six M2.5 × **12 mm** overall, 90° countersunk, head ≤ 4.7 mm. Trial-fit through the Wing's 2.5 mm drills without forcing threads into the PCB. |
| Rear screws | Six M2.5 × **10 mm** pan heads for the standard base, **12 mm** for either deep base. Head ≤ Ø5 × 2.1 mm. Use a slim driver in the deep pockets. |
| Window and lights | 54 × 29.2 × 0.5 mm clear polycarbonate or PET. Two polished Ø3 mm acrylic rods, length 21.45 mm maximum, fitted flush. |
| Mounting | Six Ø10 × 3 mm disc magnets and two more for the sensor holder. Compatible epoxy, small ties, thread tap for the holder. Verify actual dimensions and holding force. |
| Sensors | Adafruit [SHT41](https://www.adafruit.com/product/5776) and [SGP41](https://www.adafruit.com/product/6455), four M2 × 8 nylon screws with heads ≤ Ø4 mm, STEMMA QT cable and short link. |

Install the pins in a jig, preserving the plated mating tips. Cut only the
solder tails, targeting 1.05 mm exposed below the board, maximum 1.2 mm.
Check every other protruding joint against the magnets and shield. Form each
discharged can's leads without loading its seal. Lay the body flat towards
the right, inside its outline. **Square pad is positive. Round pad is
negative.** Inspect both polarities before applying power.

J6 and J7 are underside fittings for a later, gated build. Leave them empty
on the standard board. The [bare STEP](fab/fan_controller.step) includes
the two cans and headers, so it represents the bench build after those four
hand operations. The [display STEP](fab/fan_controller_with_display.step)
adds the Wing. The [battery STEP](fab/fan_controller_battery.step) also
adds J6. J7 consists of wire pads. No battery is supplied by these files.

## First power and service

1. Inspect the unpowered board, including C20/C21 and the S3 antenna end.
   Check each rail against ground and adjacent contacts for shorts. At SW5
   and SW6 measure from **EN and BOOT** to ground. Each should close only
   on its own press. The opposite contacts are ground. Check J3 orientation
   and test all six buttons before covering the board.
2. Leave J1, J3, J6, J7 and the Wing disconnected. Connect a protected,
   current-limited 5 V bench source through a proper Type-C source adapter
   at J2. It must advertise 1.5 A or 3 A and be capable of the advertised
   current. Monitor the current limit and the input at plug-in. Remove
   power if it cycles or overshoots. A default-current port or Type-A
   adapter will not cold-start this circuit. Test both plug orientations.
3. Scope both sides of R39, U11 output, U2 input, TP3, TP13, TP10 and TP2.
   Check cold start, current limiting and shutdown. Wait for stable rails
   and a verified controller state. The capacitors can take tens of seconds
   to charge. TP14 must stay high while the reservoir can charge a cell.
   Check both capacitors separately throughout the ramp, retention and
   discharge. Neither may go negative or exceed 3 V.
4. Power down and [discharge](#discharge-before-handling) before fitting
   anything. Attach the [temporary test leads](#access-with-the-display-fitted)
   before lowering the display. Repeat with the display and sensors.
   Prove J2 data and VBUS sensing on both orientations,
   including a self-powered board and a sleeping or disconnected host.
   Check both sources together, each alone and the unplug transitions.
   There must be no back-power, fan command or unintended charge request.
5. Before connecting a real fan, use a protected breakout at J1 and scope
   TP5 relative to TP1. The inactive state is **low**. Force reset, held
   buttons, watchdog expiry, flashing, loss and return of fan power and a
   supply brownout with the controller still alive. Watch TP9 as well.
   When J1 falls through the U13 trip, 3.80–4.15 V, TP9 must go high and
   TP5 low. A shallower brownout may leave the fan armed.
   Neither restoring the supply nor keeping GPIO7 high may rearm it.
   Require a fresh, intentional arm edge. Include power interruptions
   shorter than a firmware sample. Complete the
   [commissioning tests](../../docs/PCB_DESIGN_BRIEF.md) before installation.

| Probe | Signal | Probe | Signal |
| --- | --- | --- | --- |
| TP1 | Ground | TP8 | RXD0 |
| TP2 | 3V3 | TP9 | IO18, latch feedback, high when disarmed |
| TP3 | V_RES, C20 positive | TP10 | BB_EN |
| TP4 | FAN_VBUS, after R38 | TP11 | VBAT, after Q1 |
| TP5 | FAN_DP, command | TP12 | V_MID, C20 negative and C21 positive |
| TP6 | FAN_DM | TP13 | V_SYS |
| TP7 | TXD0 | TP14 | CHG_OFF, high inhibits U9 |

### Access with the display fitted

The Wing covers **TP4–TP9**. Run the fan tests on an open fixture outside
the case, using the 15 mm standoffs. With the board discharged, attach
short insulated leads at TP4, TP5 and TP9. Add TP6–TP8 only if needed.
Use insulated supports and strain relief. Do not lever a probe under the
display or use a test pad to support the weight of a cable.

The [fit check](tools/verify_fit.py) allows 1 mm across each lead, routed
3–4 mm above the controller. With the ports towards you, take TP4–TP6 out
to the left. Jog TP6 1.6 mm towards the ports to miss TP5. Run TP7–TP9
towards the exposed test row, shifting TP9 1.5 mm left to clear the
standoff. The tightest modeled lead clearance is 0.30 mm. Dry-fit the
actual insulated wires, check for shorts and check that the Wing seats
freely. Disconnect, discharge and remove the temporary leads before closing
the shell or measuring radio performance.

The eight pads on the straight row remain accessible with the lid off.
From left to right they are **TP12, TP1, TP2, TP3, TP10, TP11, TP13, TP14**.
Keep the row clear for the two-resistor fixture.

### Discharge before handling

Stop the fan. Disconnect the fan, USB and every other source. On the
battery-free unit lay the back flat, remove the six front screws and
lift the front parts straight off. Leave the rear screws, controller and
Wing seated. Treat the board as energized until both readings below pass.
Keep any simulator disconnect accessible outside the fixture. Never bury
a connected pack under this board for a trial.

Use an insulated fixture to connect **two separate 100 Ω resistors
at the same time**, rated at least ¼ W each at the operating temperature.

| Capacitor | Red meter lead | Black meter lead | Resistor goes across |
| --- | --- | --- | --- |
| C20 | TP3 | TP12 | TP3 and TP12 |
| C21 | TP12 | TP1 | TP12 and TP1 |

Use isolated measurements. A grounded scope clip on TP12 can short C21.
Check polarity and wait for **each** reading to fall within 0–0.10 V.
Remove the fixture, wait for rebound and check both again before soldering,
plugging in a pack or moving the board. Reconnect both resistors if needed.
Stop and investigate any negative reading. Never short the cans or bleed
only the series stack. A low total reading can hide a reversed cell.
See the [Eaton supercapacitor guide](https://www.eaton.com/us/en-us/products/electronic-components/topics/supercapacitor-applications-guide.html).

## Printing and putting the case together

The shell **screws together**. Six standoffs take screws from opposite
sides. The lip locates the lid with 0.30 mm nominal clearance per side.
The seam is intentional. Never pull a gap closed by bending a board.

![Standard kit](case/print_parts.png)

| Print | Quantity | Process |
| --- | --- | --- |
| [Standard back](case/case_base.stl) | 1 | PA12, clean out all pockets |
| [Lid](case/case_lid.stl) | 1 | PA12, check the vents and button guides |
| [Faceplate](case/case_faceplate.stl) | 1 | Two-colour FDM, letters up |
| [Operating cap](case/case_button.stl) | 4 | PA12, AUTO/MAN, −, + and OFF |
| [Short cap](case/case_button_short.stl) | 2 | PA12, RESET and BOOT |
| [Warning tag](case/fan_cable_tag.stl) | 1 | Two-colour FDM, letters up |
| [Remote sensor holder](case/sensor_holder.stl) | 1 | PA12 |

STLs are in mm and sit on the bed. Print at 100%. For the faceplate and
tag use PETG or ASA, black to 1.2 mm then white for the 0.8 mm lettering
(switch before layer 7 at a uniform 0.2 mm). Preview the small strokes and
confirm **FAN ONLY / NOT USB** is legible on both parts. The standard body
measures 74.6 × 67.1 mm, or 78.1 mm along the cable tongues, and 30.65 mm
deep up to the flat face. Allow another 0.8 mm at the letters and 1.4 mm
at the main caps. All three lid vents must stay clear.

1. Dry-fit the pane on the ledge. It must be supported on every side, with
   adhesive kept out of the viewing area. Verify clearance over the actual
   glass and its flex. Check the card slot with a real card and finger.
   Check both rods in their guides with the plate in place. Trim and polish
   them flush. Bond only in the guides, leaving the LED ends clean.
2. Bond six discs in the back behind the 1.2 mm skin. Keep the magnets
   captive and the coating intact. The pockets are 3.0 mm deep. Check the
   actual discs and adhesive together with a straightedge. Keep the bond
   in the side clearance if the discs take the full depth. Reject a proud
   or loose disc, especially under the deep-back bed. Allow full cure
   away from the electronics. Check the rear screw pockets and the gap
   under every solder joint. Keep metal out of the antenna area.
3. Seat the controller component-side up, connectors towards the tongues.
   Secure the six standoffs through the back and board. Slide the Wing
   straight down onto the inner rows, display up and card slot left. It
   must sit freely on all four standoffs. Keep the other two posts clear.
4. Insert four full-length and two short caps through the lid from inside,
   flanges towards the switches. RESET is left of BOOT. Bring the halves
   together squarely. Fit the plate and six countersunk screws through the
   front. The four corner screws also pass through the Wing. Start all
   screws by hand, then snug evenly. The model uses a Ø2.45 mm shaft gauge,
   with at least 5.15 mm between opposing tips. Check head contact, thread
   engagement and free travel on the real pieces. No screws may bottom out.
5. Verify each cap returns independently when pressed at either edge and
   in adjacent pairs. Check the light pipes, vents, display, SD extraction
   and every cable with the case closed. The modeled plug shoulders are
   16.5 × 9.5 mm at J1, 7 × 5 mm at J3 and 13.4 × 7.6 mm at J2. Check
   corners and latch travel. Secure the fan and sensor leads at the two
   tongues. Tie the warning tag near the loose fan plug.
6. Check retention on the actual steel with the cables attached. Measure
   Wi-Fi performance there during display refresh and fan startup. Add
   independent retention if the unit could fall or the cables pull it off.

[Open assembly](case/case_open.png) · [Cable end](case/case_cable_end.png) · [Rear](case/case_back.png) · [Complete STEP](case/assembly.step)

### Mounting and radio clearance

The modeled antenna is **8.50 mm from steel** with the standard back.
For a second **battery-free** trial on steel use the
[wide deep back](case/case_base_battery.stl) with six 12 mm rear screws
and the same front parts. Leave J6 and J7 empty and omit the shield, pack
and probes. This moves the steel to **23.00 mm**. The nearest disc moves
from 15.56 to 24.02 mm. Recheck cable pull and retention at the extra depth.

[Espressif recommends 15 mm of clearance around the antenna](https://docs.espressif.com/projects/esp-hardware-design-guidelines/en/latest/esp32s3/pcb-layout-design.html).
The [simulated antenna patterns](studies/README.md#steel-mount) change
with orientation. A deeper back gives no dependable link advantage in that model.
Neither assembly meets the clearance guidance in every direction. The Wing PCB is about
14.27 mm away and the controller substrate continues under the antenna.
Compare range, throughput and reconnects off steel and on the actual wall
with the display and fan active. If unreliable, change the installation or
revise the antenna placement before building more units.

### Remote sensors

Mount the 46.6 × 53.4 × 14.5 mm [holder](case/sensor_holder.png) upright
away from heat. Epoxy two more discs into the front pockets. Stand both
boards long-side vertical, power LED at lower left. Tap only **upper left
and lower right** on each pair of posts for M2 in the 1.6 mm pilots.
Use two M2 × 8 nylon screws per board and confirm the heads clear every
land. Leave the LED corners open. Connect J3 and use a short (about 50 mm)
QT jumper between the sensors. Feed the relief ties through the slots below
the boards and seat them in the rear grooves. Check both faces have airflow.

### Optional deep backs • inert fit tests only

Use the same face, lid, six posts and front screws. Replace the back and
all six rear screws (12 mm). Add the [insulating shield](case/case_battery_shield.stl).
Depth to the flat face is 45.15 mm. The two backs have different rounded
stops. Pick the one that matches the complete envelope including
protection circuit, seams, folds, wrapping and insulation.

| Back and closed STEP | Inert block W × H × T | Left and top offsets from **inside walls** | Gap above block | Gap above probes |
| --- | --- | --- | --- | --- |
| [Wide](case/case_base_battery.stl) · [assembly](case/assembly_battery.step) | 44.5 × 38 × 6.5 | 10.73 and 1.50 | 4.60 | 1.10 |
| [Long](case/case_base_battery_long.stl) · [assembly](case/assembly_battery_long.step) | 35 × 51.5 × 6 | 20.00 and 0.70 | 5.10 | 1.60 |

All values are mm. Use 0.5 mm tape and the
[second page of the gauge sheet](fab/fit_check.pdf). With the cable end
towards you the corresponding **PCB** coordinates are (10.23, 1.00) and
(19.50, 0.20). Two insulated probe gauges, each 4.2 × 6.5 × 3.5 including
adhesive, centre at (35.5, 30.25) and (41.2, 30.25) from the PCB corner.
The STEP assemblies include the block and probes for fit only.

Route a dummy loom from the probes to the right of the battery leads. Use
the shield opening between PCB X 26 and 44.5, starting at Y 35.5. The
power gauge exits the block at the cable end, centred through its thickness
between X 30 and 36. It reserves 4.5 mm beyond the block to turn back
towards J6, with 0.6 mm clear above the block. Try the actual lead exit
and strain relief on the inert block. The gauge checks free space only.
Check the actual plug, wire bundle, shunt insulation and bend radii. Seat
the shield on all four shoulders, smooth side towards the block, pegs up.
Verify the notch faces the harness and no post or wire can press on the
pouch. Fit the board with no force or pinching. Leave clearance for print
variation, handling and the cell manufacturer's maximum expansion. A
smaller cell still needs positive retention. If the selected parts do not
fit, revise the bed and repeat the gauge test.

For **fixture tests** J6 is an underside JST S2B-PH-K, pin 1 positive and
pin 2 ground. Verify polarity with a meter. Connect only when unpowered and
both capacitors are discharged. J7 consists of three through-hole solder
pads. Feed the wires from below, check the square pad is pin 1 and strain
relieve them at the shield. Fit two separately insulated
[NTCLE203E3103FB0 probes](https://www.vishay.com/docs/29048/ntcle203.pdf)
in thermal contact with the cell surface. TS uses pins 1–2 with a 120 kΩ
1% resistor in parallel in the insulated harness. The independent ADC
probe uses 3–2 directly. Pin 2 is common ground. No dummy thermistor,
fixed substitute or jumper across the charger is allowed. Use a battery
simulator until the [fault and thermal tests](../../docs/PCB_DESIGN_BRIEF.md)
and the exact pack have passed review.

[Wide parts](case/case_battery_parts.png) · [Long parts](case/case_battery_long_parts.png) · [Deep cable end](case/case_battery_cable_end.png)

## Regenerating and verifying

Use KiCad 10.0.7 with its matching symbol, footprint and 3D libraries and
bundled Python on macOS. The scripts default to the Homebrew application.
Set `KICAD_APP` to the app's `Contents` directory for another location.
Use `uv` for the pinned Python 3.12 [dependencies](tools/requirements.txt)
or set `CAD_PYTHON` to an equivalent interpreter. The environment builds
Pillow from a [specific upstream fix](https://github.com/python-pillow/Pillow/commit/f1d7ae17507a9131ee5f7599dd045a6ef4d40e08)
for [CVE-2026-137940](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9).
The first run needs a C compiler, JPEG and zlib headers. On macOS, use
the Xcode Command Line Tools and Homebrew's `jpeg-turbo`. The image
checks only decode generated PNG files. From this directory run

```sh
./build.sh
./route.sh
./fab.sh --with-case
./tests/run.sh
```

- `build.sh` makes an inspection copy under `build/placement`. It leaves the
  tracked routed board alone. `route.sh` regenerates the schematic and
  placement and applies the [reviewed routing session](routing/rev_d.ses).
  The generator uses stable object IDs and widens supply traces in the
  order listed in [layout.py](tools/layout.py). Replaying this session
  with the pinned tools should reproduce the board byte for byte.
  Check the diff before accepting any changed design. For a new placement
  use `FREEROUTING_JAR=/path/to/freerouting-1.9.0.jar ./route.sh --autoroute`
  with Java 24. Review and save the new `build/fan_controller.ses` only
  after checking routing, planes, current paths, clearances and USB timing.
  A new autoroute may require hand work.
- After component geometry changes, rebuild `3d/` with
  `uv run --no-project --python 3.12 --with-requirements tools/requirements.txt python tools/gen_3d.py`.
  [Stack limits](tools/stack.py) feed the header, display, case and tests.
  Change [the circuit](tools/design.py) and [placement](tools/layout.py) at
  the source. Hand edits to generated schematics and boards can be lost.
- `fab.sh` alone checks and builds the order package. `case.sh` alone builds
  the cases against the current routed board. The combined invocation
  stages and checks both before replacing files. Failures retain their
  diagnostics in `build/`. Use `tests/run.sh --logic-only` during edits. The
  full run checks the complete inventories of both manifests against the
  source and exports. Keep old order and print files outside `fab/` and
  `case/`. The release stops if it finds an unexpected export there.
- The checker reconstructs the nets from the actual zipped copper, masks,
  paste and drills. The 13 filenames must agree with the exported layer,
  polarity and plating declarations. Every plated hole and slot needs at
  least 0.10 mm of copper all the way around it on each of the four layers.
  The checker matches every mask and stencil flash on both faces
  to KiCad pad outlines, including the unnumbered thermal windows. It checks
  each BOM value, footprint, catalogue code and reference against the design
  and each placement against its corrected centre, angle and side.
  It reopens the print meshes, board and assembled solids and checks fit
  against maximum-size component, plug and fastener gauges. Board and
  case STEP files share the top-left PCB datum with **Y negative** towards
  the cable end and Z zero at the top component seat. Print meshes use a
  local bed datum. After that vertical shift, the checker compares each STL
  with the corresponding STEP surface in both directions. Vertices, edge
  midpoints and triangle centres must match within 0.02 mm. This is a
  digital export check. It does not predict printer accuracy. The holder
  STEP check also probes the two magnet floors and openings, the screw
  holes and surrounding posts, and the slots, recesses and bridges for
  both cable ties.
  Treat the models as mechanical envelopes. They omit details such as
  individual switch springs, flexible wires and solder fillets.
- With ngspice installed, run `uv run --no-project --python 3.12 --with-requirements tools/requirements.txt python tests/power.py`.
  It cross-checks the cable fit against simulated measurements and saves
  transient results and worst-case circuits under `build/power`.
  Run `python3 tests/release_failures.py` in the CAD environment to replay
  the saved route in a private copy and require an exact board match.
  The same test injects incorrect assembly rows, missing and shifted
  stencil and mask openings, extra rear paste, thin copper rings, incorrect
  layer and drill labels, damaged sensor mounts, bad ERC/DRC results,
  missing models, a rotated U14, a wrong Gerber revision, a stale ZIP,
  a load on a sense track, mirrored and shifted prints, export errors
  and a partial publication failure.
  These tests never flash the Feather.
