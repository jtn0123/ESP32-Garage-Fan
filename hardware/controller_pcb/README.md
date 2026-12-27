# Garage fan controller PCB (rev B)

One board that replaces the Feather, the level shifter and the loose wiring.
The why and the circuit description are in
[docs/PCB_DESIGN_BRIEF.md](../../docs/PCB_DESIGN_BRIEF.md). This file covers
ordering, assembly, the optional battery, the printed case and how to
regenerate the design.

**Status: designed and rule-checked, never built.** The schematic check and
the board check pass, and nothing has been tested on hardware. The case has
never been printed either. Read "Before you order" first.

Rev B (2026-12-25) adds a battery you can fit or leave out, with a charger the
firmware controls, and raises the current limit from 130 to 150 mA. Rev A was
never built.

![The board with the display fitted](fab/board_with_display.png)

![The board alone](fab/board_angle.png)

![The board in its printed case](case/case_closed.png)

## What is in here

| Path | What it is |
| --- | --- |
| `fab/fan_controller_gerbers.zip` | Board files to upload to JLCPCB (4 layers) |
| `fab/bom_jlcpcb.csv`, `fab/cpl_jlcpcb.csv` | Parts list and placement file for JLCPCB assembly |
| `fab/schematic.pdf`, `fab/assembly_top.pdf` | Schematic and a top-side drawing with part names |
| `fab/fan_controller.step`, `fab/fan_controller_with_display.step` | 3D models for the case design: the board alone, and with the display wing on its standoffs |
| `fab/board_top.png`, `fab/board_bottom.png`, `fab/board_angle.png`, `fab/board_with_display.png` | Pictures of the same. The battery socket J6 is drawn in place in the first three |
| `fab/erc_report.txt`, `fab/drc_report.txt` | Check results for this exact export |
| `fan_controller.kicad_pro` / `.kicad_sch` / `.kicad_pcb` | The KiCad 10 project. Open it to look; do not edit it by hand |
| `tools/design.py` | The circuit: every part, its JLCPCB number and what each pin connects to |
| `tools/layout.py` | Where every part sits, the board outline and the silkscreen text |
| `tools/silk.py` | Finds a free spot beside each part for its printed name |
| `case/case_base.stl`, `case_lid.stl`, `case_button.stl`, `case_button_short.stl` | The printed case: upload these to the print service (the button four times, the short one twice). The `.step` files are the same shapes for CAD |
| `case/case_faceplate.stl` | The thin front with the button names raised on it, for a filament printer: one change from black to white |
| `case/case_base_battery.stl`, `case/case_battery_shield.stl` | Only with a battery: a deeper base used instead of `case_base.stl`, and the plate that goes over the battery |
| `case/sensor_holder.stl` | The printed holder for the two sensor boards on their cable (one needed) |
| `case/*.png` | Pictures of the case and the sensor holder |
| `tools/gen_case.py`, `tools/lettering.py`, `tools/gen_sensor_holder.py`, `case.sh` | The scripts that draw the case, the letters on its faceplate and the sensor holder, and the one that also checks the case against the board and renders the pictures |
| `3d/`, `tools/gen_3d.py` | 3D shapes for the parts KiCad has none for (module, buttons, USB-C socket, battery charger, lights, supercapacitors, display wing), and the script that draws them |

The KiCad files are generated from the two Python files, so a change goes
into `design.py` or `layout.py` and the rest is rebuilt (last section).

## What is printed on the board

Every part carries its schematic name (R5, C12, U3 and so on), matching
`fab/schematic.pdf` and `fab/assembly_top.pdf`. The parts you touch also say
what they are for:

| Printed | What it is |
| --- | --- |
| AUTO, SPEED −, SPEED +, OFF | The four control buttons (SW1–SW4) |
| SW5 RESET, SW6 BOOT | Service buttons |
| J1 FAN ONLY / NOT USB | Fan socket |
| J2 USB-C, J3 SENSORS, DISPLAY | Service port, sensor socket, the display's pin rows (J4, J5) |
| FAN, AIR | The two lights (D3, D5) |
| J6 BAT, + and − | Battery socket, soldered on the underside. The underside repeats + and −, and spells out the battery type |
| GND, 3V3, VRES, EN, VBAT | Test pads, each named straight above: ground, 3.3 V, reservoir voltage, converter enable, battery voltage |
| FAN 5V, PWM, D- | Test pads: the fan's 5 V and its two signal lines |
| TX, RX, IO18 | Test pads: serial port and the spare pin |

The part numbers are 0.8 mm tall with a 0.15 mm stroke. That is small, because
the board is dense, and JLCPCB may print them slightly soft. The words that keep you
out of trouble (the battery's + and −, FAN ONLY, NOT USB) are 1.0 mm tall.

## Before you order

Things only you can check, most important first.

1. **The fan's cable ends in a USB-A plug.** The board has a USB-A socket for
   it. If the cable ends in anything else, stop.
2. **Measure the display wing.** Hole positions and header rows come from
   Adafruit's published board file for product 4814, not from your wing. Check
   the four holes (55.88 mm × 35.43 mm apart) and that the wing has sockets on
   its underside. The board carries pins, so the wing must have sockets.
   **Before printing the case, also measure how far the display's glass stands
   above the wing's own circuit board**, tape included. I drew 1.05 mm without having
   seen one. Up to 1.9 mm fits; more than that and the lid would press on the
   glass, so raise `GLASS_TOP` in `tools/gen_case.py` first.
3. **Measure the fan's 5 V while it works.** This is the one number the power design
   rests on that nobody has measured. On the rig in use today, put a multimeter
   across + and − on the fan-side breakout, with the controller connected and
   running. Read it with the fan off, at speed 1 and at speed 12. The rig draws
   about 110 mA, close to what this board will. The answer decides whether you need
   the battery, not whether to order: the rig already proves that this supply plus a
   battery runs a controller, and its battery history puts the supply at about 4.2 V
   or more.
   - 4.75 V or more at every speed: comfortable without a battery.
   - 4.4 to 4.75 V: should work without one, with little to spare.
   - Under 4.4 V: the board needs the battery, and the firmware that charges it. Before
     ordering, also change R6 to 680 kΩ, so the board starts from about 0.2 V less: in
     `fab/bom_jlcpcb.csv`, on R6's line, write `680k` and `C25822`.

   A battery needs about 4.6 V from the fan to reach its planned 4.00 V. Below that it
   fills only to about 0.5 V under your reading, so expect roughly half the running time.

   With the probes there, **also read the signal wire**, D+ against −:
   - Fan off, on the meter's millivolt range: under about 40 mV (0.04 V) is good. More
     means that the fan pulls the line up, and R17 may have to be smaller than 470 Ω
     (easy to swap by hand).
   - Speed 12: about nine tenths of the 5 V reading, or more, is good. Less means the fan
     loads the line, and this board would run it a little faster than the rig at
     the same speed setting, which firmware can correct.

   Hold the probes so they cannot touch each other, and leave the wiring as it is.
4. **Check every part in JLCPCB's placement preview.** JLCPCB draws parts from its
   own library, with its own idea of "not turned" and "centre".
   `tools/gen_fab.py` corrects for that part by part, and on paper every part
   lands on its pads. That comparison used the library drawings as I found them on
   2026-12-26, so the preview is the real check:
   - Each chip's pin-1 dot sits on the board's pin-1 mark for U1–U9. **U6, the
     barometer, is square and looks right at any angle: its dot goes top left.**
     Look hardest at U9: 2 mm square, ten pins.
   - Q1 and Q2 have their three legs on their three pads, and the stripe on
     D1, D2 and D4 matches the silkscreen.
   - The two lights, D3 and D5, have a mark on one side: it goes on the left,
     toward the white dot. Turned round, they stay dark or show the wrong colour.
   - U1's antenna end is level with the board's right edge, and all its pads are
     covered. J2 and J3 open toward the bottom edge, with their legs on their pads.
   - **L1**, the coil beside U3, is the one part JLCPCB had no library drawing for, so
     nothing has checked it yet. Its two ends must cover its two pads.

   If one is wrong, turn or move it in their viewer. Do not order with any part
   off its pads.
5. **The barometer is about $12** of the parts cost. If it is out of stock, untick U6: the firmware already
   runs without a barometer.
6. **Stock moves.** Every part was in stock on 2026-12-26. The scarcest are the
   fan socket (566) and the start-up comparator U4 (670). Rev A's comparator,
   a TLV3012B, had fallen to 2, which is why rev B uses a TLV3011B with a
   transistor. JLCPCB's order page flags anything out of stock.

## Ordering at JLCPCB

- Upload `fab/fan_controller_gerbers.zip`. It should detect 4 layers and
  69 × 61.5 mm. Leave thickness at 1.6 mm and the default layer stackup.
- Surface finish: choose **ENIG** (gold). It is flatter than the default solder
  coating, which matters for U9's 0.4 mm pins and for U6. It costs a little more.
- Turn on PCB assembly, top side. Upload `fab/bom_jlcpcb.csv` and
  `fab/cpl_jlcpcb.csv`.
- Turn on **Confirm Parts Placement**, so that they send you their picture to
  approve before anything is soldered.
- Choose **Standard** assembly. JLCPCB lists the processor module (U1) and the barometer
  (U6) as "Standard Only".
- Standard needs edge rails and a board of at least 70 × 70 mm, and this one is
  69 × 61.5. Let JLCPCB add the rails and put this in the order remark: **"Rails on the
  left, right and top edges only, the top one at least 9 mm wide, joined by mouse bites
  (stamp holes), not V-cut. No mouse bites along U1's edge. No rail on the bottom
  edge: J1 overhangs it."** A scored line would run along the processor module's edge. The
  rails arrive attached and snap off. File the stubs flush: the case leaves 0.5 mm round
  the board. If they insist on a
  bottom rail, untick J1 and solder it yourself (LCSC C46407).
- Things they may query, all intended: C20, C21, J4, J5 and J6 are left empty; J1
  overhangs the edge; there are small open holes in the pads under U2, U3 and U9.
- JLCPCB makes 5 bare boards minimum and will assemble 2 of them.
- Parts cost about $25 per board. 16 of the 37 part types are outside
  JLCPCB's stocked "basic" set and carry a loading fee each. That fee is the
  largest part of the bill, so expect roughly $120–150 for two assembled
  boards before shipping and duty. That figure is my estimate, and their quote
  page is the real number.
- The battery parts are all small ones on the top side and cost about $2.70 of
  that. They stay on the board whether or not you fit a battery.
- J1, the fan socket, is a through-hole part and adds a hand-soldering charge.
  Untick it and solder it yourself (LCSC C46407) if you want to save that.

## Parts you buy and solder yourself

| Part | What to buy | Notes |
| --- | --- | --- |
| C20, C21 | Two **3.0 V** supercapacitors, 1 F, 8 mm diameter, 3.5 mm lead spacing, up to 22 mm long, low resistance (0.4 Ω DC or less each; for example VINATech VEC3R0105QG, 8 × 13 mm; check diameter and lead spacing on the listing). Two of the same, from one order. 2.7 V ones work too, but on USB-C the weaker of an unequal pair can go slightly over its rating | Bend the leads 90° and lay each one flat inside its outline, touching the board: the wing's card socket ends about 1 mm above. **The lead marked − goes to the round pad, + to the square pad**, which has a + printed beside it. Backwards destroys them, and a meter will not show it at first: look at both before soldering |
| J4, J5 | 0.1 inch male pin header, 16 pins and 12 pins | Pins point up from the top of the board. Solder them with the wing plugged on so the rows stay square. The wing has double rows of sockets: the pins go in the inner row on each side |
| Standoffs | Six M2.5 × 11 mm, 5 mm hex, **threaded all the way through** (the Raspberry Pi HAT size) | A screw goes in from each end, so a hole that stops halfway will not do. Four hold the wing, two sit by the buttons. Measure the gap with the wing seated on the pins before buying. Use nylon for the two at the display's right-hand corners, beside the antenna |
| Light rods | Clear acrylic rod, 3 mm diameter, two pieces cut to 16.2 mm: **never longer**, up to 1 mm shorter is fine | Carry the two lights to the front of the case. Sand the cut ends flat, then polish them |
| Window pane | Clear polycarbonate or PET sheet, 0.5 mm thick, cut to 53.4 × 28.6 mm (up to 0.5 mm less is fine, more is not) | Keeps dust off the display. Scissors cut it |
| Cable ties | Two, up to 4 mm wide | Hold the fan and sensor cables to the case |
| Glue, tape and a drill bit | **Clear epoxy** for the magnets and the light rods, a little clear tape, and a 3.2 mm (or 1/8 inch) drill bit | The bit is for cleaning out the rod holes and tight screw holes, by hand |
| Case screws | Six M2.5 × 10 mm pan head and six M2.5 × 10 mm flat head (countersunk, 90°), all black | Pan heads go in from the back, flat heads from the front, where black ones blend into the faceplate. **Of these, two pan heads and two flat heads must be nylon**, for the two right-hand holes of the display (beside the antenna); the other four of each can be steel |
| Battery parts | A 1-cell pack, a JST S2B-PH-K socket (LCSC C173752), 0.5 mm foam tape, and six M2.5 × 12 mm pan-head screws (two of them nylon) in place of the 10 mm ones | Only if you want a battery; see "The battery" |
| Sensor cable | The 4-pin JST-SH (STEMMA QT / Qwiic) cable and link the two sensor boards use today | It plugs straight into J3 |
| Tools | Small Phillips (PH1) screwdriver, 2 mm drill bit for the sensor holder, fine saw and sandpaper for the rods, flush cutters, insulating (Kapton or electrical) tape | The driver's shaft must be under 5 mm thick for the battery base |
| Magnets | Six discs for the case, 10 mm diameter × 3 mm thick, neodymium, grade N52 (N42 or N35 also work, with less grip) | They hold the case to steel; see "The case". Sold in packs of 20 to 60. Metric 10 × 3, not the 3/8 × 1/8 inch size, which is too thick for the pockets |
| Sensor holder hardware | Two more of the same magnets, four M2.5 × 8 mm pan-head screws and two cable ties 2.5 mm wide | Only if you print the sensor holder; see "The sensor holder" |

A larger supercapacitor works too, up to 3.3 F each. It rides through longer
dips and takes longer to start: about 13 seconds with 1 F parts, about 45
with 3.3 F.

## First power-up

Do this on USB-C first, not on the fan, and with no battery connected.

1. Fit the supercapacitors and headers. Leave the wing and the sensor cable off, so that
   a wrong 3.3 V could not reach them. With nothing plugged in, measure from each end
   of D2 to GND. The striped end must not stay under about 10 Ω. The other end reads about
   390 Ω, also while you press on the USB-C socket. A reading near 0 is a short: do not
   power it.
2. Plug the service port into a computer, or a small charger marked 1 A or less. A bigger
   one can overheat D2 if something is shorted. Nothing happens for about
   13 seconds while the reservoir fills. That is the design.
3. With a multimeter, black lead on test pad **GND**: pad **VRES** climbs to about
   4.5 to 4.9 V, pad **EN** goes high as VRES passes 3.8 to 4.1 V, and pad **3V3** then
   reads 3.2 to 3.4 V. Outside that, unplug. Three more readings, each for a
   fault that would otherwise stay hidden:
   - From empty, VRES must take **at least 7 seconds** to pass 3.8 V (25 seconds with 3.3 F
     parts). Faster means the current limit
     is not working (R2 or U2): do not connect the fan.
   - Pad **FAN 5V** must read under 0.5 V. More means that D1 is letting USB power through to the
     fan's socket.
   - Leave it powered for a day (three with 3.3 F parts), then measure the joint between
     the two supercapacitors (C20's round pad): half of VRES, within 0.3 V. If not, one of
     them is bad or backwards. Sooner than that, a good pair can still be uneven.
4. **Stop here until the firmware has been moved to this board** (see the brief). A blank
   board holds the fan off. Today's firmware with only its pin numbers changed is not
   enough. When it is ready: plug the board into a computer, wait until 3V3 reads
   3.3 V, hold BOOT, tap RESET and flash, then tap RESET again.
5. Only then **unplug USB-C** and connect the fan. **The fan's cable goes in the socket marked
   FAN ONLY and never into a computer.** On the fan alone, the unstriped end of D2 must read
   under 0.8 V (about 0.4 V is normal). More means that the fan's 5 V reaches the USB-C socket.
6. Pull the plug before fitting the wing or the sensor cable.

If 3V3 stays at 0, find where it stops:

| Reading | Look at |
| --- | --- |
| VRES stays at 0 | No supply: D1 or D2, then U2 |
| VRES stops below 3.8 V | A short, a supercapacitor the wrong way round, or a supply under about 4.4 V |
| VRES above 4.2 V, EN at 0 | The striped end of D4 should read within 0.3 V of VRES. If it does, U4 or Q2; if not, D4 or U9 |
| EN high, 3V3 at 0 | U3, L1 or a short on 3.3 V. Unplug the wing and the sensors and try again |

VBAT may read anything from 0 to 4.2 V with no battery fitted. That is not a fault.

**Before soldering on a board that has been powered**, unplug the fan, USB-C and any
battery, and hold a 100 Ω resistor between C20's **+** lead and C21's **−** lead until VRES reads
below 0.5 V: about two minutes with 1 F parts, six or more with 3.3 F. Do not use the test
pads for this: 3V3 lies between VRES and GND, and a slip would put 4.6 V on it. Left alone,
the supercapacitors take well over 8 hours to run down. Do not short them with a screwdriver.

**After soldering, do not wash or wipe the board with alcohol.** A wipe spreads flux in a thin
film that conducts a little when damp, and the barometer (U6) must not get wet. Flux left
where it is does no harm. Use solder with its own no-clean flux, and no extra.

**To restart the board completely**, without a battery, unplug it until pad 3V3 reads 0: about 30
seconds, a minute if the processor hangs, three or more with 3.3 F parts. A shorter unplug
does nothing, because the reservoir carries it. With a battery, use RESET.

If the board starts, runs a few seconds and restarts in a loop while on the
fan, the board is drawing more than the limiter passes. A battery carries it
over that; so does Wi-Fi power saving in firmware. The limit is set by R2
(180 kΩ gives 150 mA). Rev A had a jumper to raise it to about 170 mA. It is
gone because that comes close to the 200 mA that coincided with the fan
cycling in August.

## The battery

Optional. **Leave J6 and the pack off and the board works the same**, except
that it switches off when the fan's plug does.

**What it adds.** The controller, its web console and its logging stay up while
the fan has no power. The Feather's battery history suggests about 110 mA
average draw on the old hardware, and I expect a little less here. That makes a
700 mAh pack last roughly 5 to 6 hours, a 1000 mAh pack 7 to 9, and a 3000 mAh
pack about a day. Those
are estimates from another board, not measurements of this one.

**Charging is under firmware control.** U9 is a BQ25186 charger on the I2C bus.
The planned settings, all changeable in software:

| Setting | Planned | Range |
| --- | --- | --- |
| Charge rate | 50 mA | 5 mA to 1 A, though the 150 mA limiter caps what is really available |
| Stop charging at | 4.00 V, about 80–85 % full | 3.5 to 4.65 V in 0.01 V steps |
| Start again at | 3.80 V | 0.1 or 0.2 V below the stop |
| Charging on or off | On | A separate wire turns it off in hardware too |

When it reaches the stop voltage the charger disconnects the battery and the
board runs from the fan. It does not hold the battery at a voltage, because
that "float" is what wears a lithium cell. The battery then rests until it has
drifted down to 3.80 V.

Three things do not depend on the firmware:

- Charging is off until the firmware turns it on (R26). The one exception is losing
  the 3.3 V while the reservoir is full, as with a short on the sensor cable. The charger
  may then charge at whatever rate was last set.
- A temperature sensor on the board (TH1) stops charging near freezing and
  when hot. It measures the board, not the pack beneath it.
- The charger cuts the battery off at 3.0 V. The pack's own protection board
  is the second line.

**The firmware for this is not written, so do not fit a battery yet.** It would run
the board but never charge.

**Test the charger before the first battery.** With no battery, on USB-C and with 3V3 up, hold
RESET down, hold a 10 kΩ resistor between pads VBAT and GND and measure across it. It must
read under 0.2 V. More means a bad solder joint at U9, and that board could overcharge a
battery with nothing but the pack's own protection to stop it: never fit one to it. This
does not find every bad joint. If U9's input pin is open the reading is good all the same,
and only the firmware can tell, by asking the charger whether it sees its input. That check has to
exist before a battery goes in.

**Pack age.** Write the date on the pack. Look at it once a year and replace it after
about three: a pouch cell kept nearly full in a warm garage swells in the end. The board
has no fuse of its own, so the pack's built-in protection is the only thing that
stops a short. Never fit a pack without it.

**Which pack.** One cell, 3.7 V nominal, 4.2 V full, with a built-in protection
board and a 2-pin JST-PH plug (2.0 mm). Measure yours, the folded end with its
little circuit board included. Either of these fits the deep base:

| Way round | At most | For example |
| --- | --- | --- |
| Across the case | 44.5 × 38 × 6.5 mm | Most 700 mAh packs: 603040 (about 40 × 30 × 6 mm) |
| Standing, wires toward the cable end | 51.5 × 35 × 6 mm | Most 1000 to 1200 mAh packs: 603450 (50 to 51.5 × 34 × 6 mm; some run to 52, so measure). Also a 503048 (about 750 mAh) |

6 mm or thinner leaves about 1 mm for swelling. Packs of the same capacity come
in other shapes: 7.4 and 8 mm thick ones do not fit. A 3000 mAh pack works
electrically but does not fit this case.

**Check the polarity of every new pack with a meter.** Sellers wire these plugs
both ways round. The wire that lands on the pin marked **+** must be positive.
It is the same way round as the Feather's battery socket. Q1 blocks a
backwards pack while the board is unpowered, but not once the charger is
running, so:

1. Unplug the fan and USB-C, and drain the reservoir with a 100 Ω resistor (see "First
   power-up") until pad VRES reads below 1 V.
2. Measure the pack's plug, then plug it in.
3. Measure pad **VBAT** against **GND**. It should read the pack's voltage. If it
   reads about 0, unplug the pack: it is backwards or flat.
4. Unplug the pack again. From now on **connect the fan first, wait 15 seconds, then plug in
   the pack**. Plugged into a dead board, the contacts can bounce and leave the processor
   stuck; RESET clears that.

**Taking the fan out of use for a month or more? Unplug the pack.** Even when switched off, the
board draws about 0.02 mA. That runs a flat pack down past the point where it can be used again.

**Fitting it.** Solder the socket on the underside, with its mouth facing the
middle of the board. Its joints on the top side are 1.2 mm from the pads of RST and BOOT:
use a fine tip, and look for solder bridges before powering up. With a meter, neither
button's pads may read near 0 Ω to GND unless you press it. Case steps are in "With a battery" below.

**Good to know.**

- On battery alone the board starts only if the pack is above about 3.84 V
  (3.7 to 3.95 V across part tolerances).
  Below that it waits for the fan or USB-C. Once running, it keeps going down
  to 3.0 V, then stays off until power returns, so it cannot restart in a loop.
- With a battery the controller is already running when the fan's plug is
  switched back on. The original wall controller never did that, and the
  August cycling began that way. The firmware has to hold the fan line off
  for a moment first.

## Dimensions for the case

Millimetres from the board's top-left corner, looking at the component side
with the fan socket at the bottom left. x runs right, y runs down. The STEP
file has the same geometry in 3D.

| Feature | Position | Notes |
| --- | --- | --- |
| Board | 69.0 × 61.5, 1.6 thick, 2.0 corner radius | |
| Mounting holes, 2.7 mm for M2.5 | (4.54, 3.66) (60.42, 3.66) (4.54, 39.09) (60.42, 39.09) | These four also carry the wing's standoffs |
| | (20.5, 57.0) (66.3, 57.0) | Board only, under the button strip |
| Display wing outline | x 2.0–62.96, y 1.12–41.63 | Sits about 11 mm above the board |
| microSD card in the wing | left edge, y 14.4–28.5, about 10 mm above the board | The card sticks out about 1.5 mm past the board's left edge. The case has a slot for it |
| Display picture area | x 5.7–54.3, y 9.5–33.2 | 48.55 × 23.7, from the panel maker's drawing. The window is 0.75 larger all round. Measure yours before printing |
| AUTO, −, +, OFF buttons | (20.5, 47.1) (29.0, 47.1) (37.5, 47.1) (46.0, 47.1) | 5.1 mm square, 1.5 mm tall, 8.5 mm apart. The case needs plungers down to them |
| RESET, BOOT buttons | (29.0, 56.0) (37.5, 56.0) | Same switch as the four above; the case gives them shorter caps |
| Fan light, air quality light | (53.5, 47.1) (53.5, 52.1) | The case brings each to the front through a clear rod |
| Fan socket (USB-A) | centred at x 8.8 on the bottom edge | 14.4 wide, 7.0 tall, sticks out 1.0 past the edge. Cable leaves downward |
| Sensor socket (JST-SH) | centred at x 45.5 on the bottom edge | Cable leaves downward |
| Service USB-C | centred at x 57.8 on the bottom edge | 9 wide, 3.3 tall |
| Antenna | right edge, y 0–43 | No metal, screws or wiring beside or over this strip |
| Barometer | (65.6, 47.7) | Give it a vent to outside air, away from the warm centre of the board (the case has three slots beside it) |

The battery socket hangs 5 mm below the board at x 30–36, y 45.5–53. Without a
battery it is not fitted, and the ordinary base has no room for it.

Heights above the board's top face: supercapacitors 8, fan socket 7, wing's
underside about 11, display glass about 13.7 (an assumption: measure it, see "Before you order"). Allow 3 mm under the board for the
through-hole pin ends. The wing's microSD socket hangs about 1.9 mm below the
wing, which leaves roughly 1 mm above supercapacitor C21.

The 3D shapes in `3d/` are plain blocks at datasheet sizes. The supercapacitors are drawn 20
mm long; a 1 F part is shorter, and the outline on the board takes up to 22 mm. The wing's
shape is from Adafruit's board file, not a measured wing.

## The lights

Two small lights that can each show several colours. What they show is up to the
firmware, which **is not written yet**; until then both stay dark. The plan:

| Light | Where | Meaning |
| --- | --- | --- |
| Fan (D3) | Right of OFF, level with the buttons, named FAN | Green: fan told to run. Blue: auto. Amber: warning. Red: fault. A quick blink: a button press was seen |
| Air quality (D5) | Just under the fan light, named AIR | Green: good. Amber: poor. Red: bad |

Green means the fan was told to run, not that it is turning: the fan reports
nothing back.

## The case

![Inside the base, with the magnets](case/case_base_inside.png)

Two printed shells, a thin faceplate and six loose button caps (four long, two
short), 74.6 × 67.1 × 25.4 mm (35.9 mm deep with the battery base), plus two tongues
that stick out 10 and 11 mm at the cable end. It hangs on steel by six magnets sealed
inside the back. Indoor use only: a clear pane keeps dust off the display, but
nothing is sealed against water.

| Picture | Shows |
| --- | --- |
| `case/case_closed.png` | Front: display window; AUTO, −, +, OFF buttons; RST and BOOT below them, sunk into the front and not named on it; the two lights in a column to the right of OFF, named FAN and AIR. The clear pane is left out of the picture |
| `case/case_open.png` | Lid off |
| `case/case_cable_end.png` | Bottom edge: fan socket, sensor socket, USB-C, and the two tongues for cable ties |
| `case/case_back.png` | Back: flat, with six screw pockets |
| `case/print_parts.png` | Every printed part laid out except the two for a battery: base, lid, faceplate, six button caps (four long, two short), sensor holder |
| `case/case_battery_parts.png`, `case/case_battery_cable_end.png` | The battery version pulled apart, and closed |

Of the two sunk buttons, RST is the left one, under −, and BOOT the right one, under +; there is no
room beside them for letters a filament printer can make.
RST restarts the controller the moment it is pressed, like pulling the plug.
BOOT does nothing by itself; hold it and tap RST to put the board in flashing
mode. Both caps sit 1 mm below the front so a hand reaching for − does not
restart the controller. Press them with a pen tip.

**Printing.** Upload `case_base.stl`, `case_lid.stl`, `case_button.stl` (quantity 4) and
`case_button_short.stl` (quantity 2) to JLC3DP or any print service, in millimetres. Nylon
by MJF (JLC3DP calls it PA12-HP), dyed black if offered, is the safe choice: no supports,
and it tolerates screws and flexing. The thinnest parts are 1.0 mm, JLC3DP's smallest
allowed wall for that nylon: the lip where the two halves meet, the wall behind the card
slot and the sleeves round the light rods. (A few edges beside the cable openings taper
thinner; that is only cosmetic.) Fits allow for its stated ±0.3 mm on one part; two parts
off in opposite directions can still bind, so try them first. If both halves come out large
the lid can be snug: sand the outside of the base's thin lip until it drops on.

Order the caps on their own, in the undyed grey or white: black caps in a black
front are hard to find in a dim garage.

A home filament printer can make it too, lid face-down and base back-down with
supports under the two tongues. The narrow ledge for the window pane may sag a
little; scrape it flat. A cheap print like that is a good first step: try the
plugs and buttons in it before paying for nylon.

**The faceplate.** `case_faceplate.stl` is for a filament printer with an
ordinary 0.4 mm nozzle. It is flat, 1.2 mm thick, with letters 0.8 mm tall.
Print it in **PETG or ASA**, not PLA: its lower left corner has no screw near it,
and PLA would curl there in a hot garage.

1. Lay it flat side down, letters up. No supports.
2. Set every layer to 0.2 mm, the first one included.
3. Load black. In the slicer, add a filament change at the start of layer 7, the
   first one above 1.2 mm (Bambu Studio, OrcaSlicer and PrusaSlicer: drag the
   layer slider there and press the + beside it).
4. Change to white when the printer stops. Only letters are left to print.

For other layer heights, change at the first layer above 1.2 mm. The strokes are
0.9 mm wide, two passes of the nozzle. Any two colours work, and new wording is
a reprint of this one part.

No filament printer? Many print services do two-colour filament (FDM) prints; send
them the same file and the steps above. Or order it in black nylon and rub white
paint or a paint pen over the raised letters.

**Putting it together.**

1. Glue the six magnets into the round pockets in the base (epoxy, any way up; superglue
   holds too, but lets go sooner on nylon) and let the glue set. The glue is what holds them down; the
   board above only stops a loose one from getting out. Then stick a piece of insulating
   tape over each magnet: they are bare metal, about 2 mm below the board.
2. Lay the board in the base. From the back, put the six 10 mm screws up
   through the base and the board into the six standoffs. The board is loose until the first
   screw bites: stand the base on its edge and hold that standoff with a finger. The one at the lower right
   sits close to the wall: turn a flat side of it to the wall. A hole that printed
   tight opens up with the 3.2 mm drill, by hand.
3. Plug the wing onto its pins. It rests on four of the standoffs.
4. Lay the window pane in its recess in the lid and put the faceplate over it.
   No glue: the faceplate holds the pane by its edges. If it rattles, put a
   sliver of clear tape under one edge. **Now tape the faceplate down at its edges.** The
   rods line up with it, and it has to stay put until the glue is hard.

   Then the two light rods, **from inside the lid**. Try each one dry first: with its far
   end level with the front of the faceplate, its near end must sit just inside the sleeve
   and not stick out of it. A rod that is too long would press on the light and could
   crack it off the board. Now push each one up its dark
   sleeve until about 5 mm still sticks out, put a thin smear of clear epoxy round the
   side of that last bit, and push it home with something blunt and flat until its far
   end is level with the front of the faceplate. Judge that by eye or with a fingertip, not
   by pushing until the rod meets the table: the raised letters hold the faceplate 0.8 mm
   up, so the rod would stick out. Wipe off what the sleeve scrapes away.
   The glue must hold the rod to the sleeve only. **None on the faceplate**, or it can
   never come off again. **Leave the lid lying still until the epoxy is hard**, or the
   rods slide.
   Keep both ends of the rod clean; superglue can fog them. If a hole
   printed tight, run the 3.2 mm drill through it by hand. The sleeves keep each
   light out of the other's rod, so print the lid in black or another dark colour.
5. **Plug the sensor cable into the board now** and lay it out through its notch. Its
   socket sits 3 mm inside the wall, out of reach of fingers once the case is closed.
   Leave the tape on the faceplate and lay the lid face-down across two
   books or a folded cloth, so the button caps can hang through the front. On a bare
   table they get pushed up and press the switches. Drop the caps in, wide end up:
   the two short ones go in RST and BOOT. Lower the base and board onto it, hold the
   two together and turn it over.
6. Six 10 mm flat-head screws from the front, through the faceplate. Four pass
   through the wing's corner holes. Before tightening, look through the window: the
   display must sit centred, with nothing of the lid resting on its glass. Then snug,
   not tight: the heads wedge into 1 mm of printed plastic, and the front four clamp
   the display's circuit board.
   Take the tape off once the screws hold the faceplate.
7. Try every button, the display and the lights.
8. With the cables plugged in, put a cable tie round the fan's plug and the tongue
   under it, behind its wider end, and another round the sensor wires and theirs. Snug
   only: do not bend the plug down or crush the wires.

The memory card goes in last, through the slot in the left wall, and comes
out the same way (a fingernail on its ridge). Take it out before lifting the
lid: its end sits inside the wall, so the lid will not come off (or go on)
over it.

**With a battery.** Print `case_base_battery.stl` instead of `case_base.stl`,
plus `case_battery_shield.stl`. The lid and buttons are the same.

![The battery base, the battery and its shield, pulled apart](case/case_battery_parts.png)

1. Glue the magnets in as above. They end level with the flat bed.
2. Stick the pack to the bed with thin foam tape (0.5 mm), wires toward the
   cable end, and tuck the spare wire into the space beyond the bed, **flat and away
   from the solder points under the board**: they are sharp enough to cut its skin.
   A pack lying across starts 10 mm from the left wall. A long pack stands
   20 mm from it, its wired end under the socket.
3. Lay the shield on the shoulders of the four corner posts, pegs up, with its
   notch toward the cable end. It keeps the solder points under the board off
   the pack. Do not leave it out.
4. Bring the wires up through the notch and plug them into J6 while you hold the board
   above the base, then lower it on. With a long pack the wires cannot pass under
   the socket: lead them round its side, in the space between the shield and the case's
   cable end. No wire may be trapped under a post or a peg.
5. Use 12 mm screws from the back, not 10 mm. The screw heads sit 11 mm deep,
   so the screwdriver's shaft must be under 5 mm thick.

Take a pack out if it ever looks puffy. Do not press the shield down on it.

**Mounting.** Put it on any flat steel: the fan's frame, a steel door frame,
a tool cabinet, or a steel plate screwed or stuck to the wall where there is
no steel. Display upright, cables hanging down; all three leave the bottom
edge.

- The magnets sit behind 1.2 mm of plastic, so each holds less than its
  advertised pull. Six N52 discs should hold the unit (about 100 g) with a
  wide margin on bare or painted steel a millimetre or more thick. That is
  an estimate, not a measurement. It grips less on thin sheet metal, and a
  hard tug on a cable will slide the case, though not pull on the board.
- Steel right behind the antenna weakens Wi-Fi. The antenna is the
  right-hand edge as you face the display, and ends up about 8 mm from the
  metal. Either let the right-hand 15 mm of the case hang past the edge of
  the steel, or check the signal reading in the web console after mounting
  and move it if it dropped.
- If you hear the button caps buzz when the fan runs, move the case off the fan's own
  frame to something that does not shake.
- The magnets are placed at least 10 mm from the antenna and from the power
  converter's coil, and none is under a solder joint.

**What was and was not checked.** `./case.sh` intersects every case part with the 3D model
of the assembled board and reports no overlap; the tightest gaps are 1.2 mm over the display
glass and 2.1 mm beside it, 0.5 mm around the board edge, 1.0 mm between the lid and the
USB-C socket. The magnet pockets' rims are cut lower where the display's pin tails hang over
them. The battery version is checked the same way with the largest pack of each shape: 0.6
mm from the pack to the shield, 2.2 mm from the shield to the nearest solder pin, and 0.5 mm
from the long pack to the socket above its end. That proves the drawing agrees with itself,
not that a print fits: the wing's shape is from Adafruit's file, the connectors are drawn
from their footprints, the cable openings are sized for ordinary moulded plugs (16.5 × 9.5
mm for the fan plug, 13.4 × 7.6 mm for USB-C, with corners rounded by 1.5 and 1.2 mm), and
printed parts come out up to 0.3 mm off. Things to try on the first print: that the fan's
own plug fits its opening, that the buttons click without sticking, and that the display
sits centred in the window. A file or a drill fixes small misses.

## The sensor holder

![The sensor holder with both boards fitted](case/sensor_holder.png)

`case/sensor_holder.stl` is a separate small print, 46.6 × 53.4 × 14.5 mm,
that holds the SHT41 and SGP41 boards on steel with two more of the same
magnets. The boards stay on their cable, away from the controller, so they
read room air and not the controller's warmth. It has never been printed.

- The boards stand side by side with their cable sockets at top and bottom,
  8 mm off the steel on posts, with an opening behind each one. Hang it with
  the side walls upright so air can rise through it.
- The screw holes go right through, so blow any loose powder out of them first.
- Glue a magnet into each round pocket, any way up. The pull is taken by the
  plastic behind the magnet, not the glue.
- Each board is held by M2.5 × 8 mm screws that cut their own thread in the
  posts. Two screws in opposite corners are enough; the other two posts just
  support the board. If a hole printed tight, run a 2 mm drill through it by hand
  instead of forcing the screw, which could split the post. If it printed
  large and the screw will not bite, a drop of glue in the hole fixes it.
- The cable from the controller plugs into the bottom of one board. A short
  link cable (50 mm is the neatest) loops from the top of that board to the
  top of the other. Either board can be on either side.
- Below each board are two slots for a small cable tie (2.5 mm wide) to take
  the pull off the plug. The groove between them on the back keeps the tie
  from lifting the holder off the steel.

**What was and was not checked.** Board size (1.0 × 0.7 inch) and hole
positions (0.8 × 0.5 inch apart) are from Adafruit's drawings for products
5776 (SHT41) and 6455 (SGP41). Check yours are those boards, or measure
them, before printing. The hole size is not on the drawings; it scales to about
2.5 mm, and I have assumed an M2.5 screw passes. The script confirms the
shape is one sound solid that clears the boards, screw heads and magnets.
Not known: how well the screws bite in printed nylon, and whether a big cold
steel surface 8 mm behind the temperature sensor drags its reading. Compare
readings on and off the steel once; if they differ, hang the holder on a
smaller piece of steel or off the edge of it.

## Check results

- Schematic check (ERC): 0 errors, 0 warnings.
- Board check (DRC): 0 errors, 0 unconnected, 0 mismatches against the
  schematic. 7 warnings remain, all "silkscreen clipped by board edge": the
  drawn outlines of the two sockets and the module hang over the edge because
  the parts do. Nothing is lost.
- 107 parts; 85 fitted by the factory, 4 by you, plus the battery socket if you
  want it. The rest are test pads and mounting holes.

- Wiring rebuilt from the order files alone (Gerbers, drill file, parts list, placement
  file and JLCPCB's own part drawings) and compared with the schematic: all 95 nets
  match, no short, no break (2026-12-26).
- JLCPCB's published limits for copper, holes, slots, solder mask and board edge:
  all met. Some printed names sit closer to pads than their 0.15 mm, so the edge of a
  letter may be trimmed.

What the checks do not prove: that the power stage starts on your fan, that
the charger behaves as its datasheet says, that
the fan accepts the new driver's signal level (its chip, U5, is specified for 4.5 V and up,
so with a lower fan supply it works outside its datasheet), that the antenna performs, or
that every part arrives turned the right way. The pads
of every chip, socket, diode, light and button were laid over JLCPCB's own library
drawing for that part number, at the position and angle in the placement file, and
agree within a quarter of a millimetre. The one exception is the coil L1, which has no
library drawing. The footprints are KiCad's stock ones, except the
charger's (U9) and the two lights' (D3, D5), drawn from the land patterns in
their datasheets, the fan socket's (J1), which is KiCad's with the two shell
holes moved to where the ordered part has its tabs, and the battery socket's (J6),
which is KiCad's with 0.8 mm holes in place of 0.75, for easier fitting by hand, and the
supercapacitors' (C20, C21), drawn for a part lying flat.

## Regenerating

Needs KiCad 10 (its command-line tool and its Python) and Java for the
autorouter.

```sh
./build.sh      # design.py + layout.py -> schematic, checks, placed board
FREEROUTING_JAR=/path/to/freerouting-1.9.0.jar ./route.sh   # route, pour, check
./fab.sh        # export everything in fab/
./case.sh       # redraw the case and sensor holder in case/, check the case against the board, render both
```

`case.sh` needs `uv`, which fetches CadQuery and ReportLab by itself. The case's sizes are
the named numbers at the top of `tools/gen_case.py`.

Two things need no reroute:

```sh
# redraw the 3D shapes in 3d/ (needs uv; it fetches CadQuery by itself)
uv run --no-project --python 3.12 --with cadquery python tools/gen_3d.py
# redo the printed labels, the 3D shapes and the wing outline drawing on the
# routed board, using the Python inside the KiCad app
K=/opt/homebrew/Caskroom/kicad/10.0.7/KiCad/KiCad.app/Contents
"$K/Frameworks/Python.framework/Versions/Current/bin/python3" tools/gen_pcb.py dress
```

- `route.sh` ends by widening the supply tracks wherever there is room, up to
  1.2 mm (`widen()` in `tools/gen_pcb.py`), which halves their resistance. On a
  board that is already routed, `tools/gen_pcb.py widen` does the same.
- Use Freerouting **1.9.0**. Newer releases ignore the pass limit and never
  finish on this board. It opens a window for about 20 seconds while it works.
- The router gives the same result for the same input, so if it leaves
  something unconnected, change a cost in `dsn()` in `tools/gen_pcb.py` a little
  and run it again. After any reroute, read the
  last lines `route.sh` prints: it must say 0 unconnected, and `fab.sh` refuses
  to export while the board check has errors.
- Signals stay on the top and bottom layers. Layer 2 is an unbroken ground
  plane and layer 3 an unbroken 3.3 V plane.
- Freerouting's polishing pass is switched off because it never
  ends on this board.
- One track (the module's EN, the RESET net, beside J6) was moved about 1 mm by hand after routing, to
  leave the battery socket's ground pin its full copper. If a reroute reports
  "starved thermal" at J6, do the same.
- The two sensor wires (SDA, SCL) were moved to the bottom layer where they pass J2, by hand
  after routing. The socket's metal shell lies flat on the board there. A keep-out in
  `gen_pcb.py` now stops the router from using that spot.
- The connections laid by hand (the converter's power loop, its ground and its
  voltage-sensing pair, the charger's power pins, the USB-C data links) are in `preroute()` in `tools/gen_pcb.py`.
