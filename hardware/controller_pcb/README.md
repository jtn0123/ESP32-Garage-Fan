# Garage fan controller PCB (rev A)

One board that replaces the Feather, the level shifter and the loose wiring.
The why and the circuit description are in
[docs/PCB_DESIGN_BRIEF.md](../../docs/PCB_DESIGN_BRIEF.md). This file covers
ordering, assembly, the printed case and how to regenerate the design.

**Status: designed and rule-checked, never built.** The schematic check and
the board check pass, and nothing has been tested on hardware. The case has
never been printed either. Read "Before you order" first.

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
| `fab/board_top.png`, `fab/board_angle.png`, `fab/board_with_display.png` | Pictures of the same |
| `fab/erc_report.txt`, `fab/drc_report.txt` | Check results for this exact export |
| `fan_controller.kicad_pro` / `.kicad_sch` / `.kicad_pcb` | The KiCad 10 project. Open it to look; do not edit it by hand |
| `tools/design.py` | The circuit: every part, its JLCPCB number and what each pin connects to |
| `tools/layout.py` | Where every part sits, the board outline and the silkscreen text |
| `tools/silk.py` | Finds a free spot beside each part for its printed name |
| `case/case_base.stl`, `case_lid.stl`, `case_button.stl` | The printed case: upload these to the print service (the button six times). The `.step` files are the same shapes for CAD |
| `case/sensor_holder.stl` | The printed holder for the two sensor boards on their cable (one needed) |
| `case/*.png` | Pictures of the case and the sensor holder |
| `tools/gen_case.py`, `tools/gen_sensor_holder.py`, `case.sh` | The scripts that draw the case and the sensor holder, and the one that also checks the case against the board and renders the pictures |
| `3d/`, `tools/gen_3d.py` | 3D shapes for the parts KiCad has none for (module, buttons, USB-C socket, supercapacitors, display wing), and the script that draws them |

The KiCad files are generated from the two Python files, so a change goes
into `design.py` or `layout.py` and the rest is rebuilt (last section).

## What is printed on the board

Every part carries its schematic name (R5, C12, U3 and so on), matching
`fab/schematic.pdf` and `fab/assembly_top.pdf`. The parts you touch also say
what they are for:

| Printed | What it is |
| --- | --- |
| AUTO/MAN, SPEED −, SPEED +, OFF | The four control buttons (SW1–SW4) |
| SW5 RESET, SW6 BOOT | Service buttons |
| J1 FAN ONLY / NOT USB | Fan socket |
| J2 USB-C, J3 SENSORS, DISPLAY | Service port, sensor socket, the display's pin rows (J4, J5) |
| LED | Status LED (D3) |
| JP1 +mA | Solder jumper that raises the current limit |
| G, 3V, VR, EN | Test pads: ground, 3.3 V, reservoir voltage, converter enable |
| FAN 5V, PWM, D- | Test pads: the fan's 5 V and its two signal lines |
| TX, RX, IO17 | Test pads: serial port and the spare pin |

The lettering is 0.8 mm tall with a 0.15 mm stroke. That is small, because
the board is dense, and JLCPCB may print it slightly soft.

## Before you order

Things only you can check, most important first.

1. **The fan's cable ends in a USB-A plug.** The board has a USB-A socket for
   it. If the cable ends in anything else, stop.
2. **Measure the display wing.** Hole positions and header rows come from
   Adafruit's published board file for product 4814, not from your wing. Check
   the four holes (55.88 mm × 35.43 mm apart) and that the wing has sockets on
   its underside. The board carries pins, so the wing must have sockets.
3. **Check part orientation in JLCPCB's placement preview.** JLCPCB and KiCad
   measure rotation differently. `tools/gen_fab.py` applies the usual
   corrections for the small chips, but the preview is the real check. Each
   chip's pin-1 dot must sit on the board's pin-1 mark for U1–U8, and the
   stripe on D1, D2 and D3 must match the silkscreen. Rotate any that are
   wrong in their viewer.
4. **The barometer is $9, not the $5 I first quoted,** and JLCPCB had 11 in
   stock on 2026-11-17. If it is out of stock, untick U6: the firmware already
   runs without a barometer.
5. **Stock moves.** Every part was in stock on 2026-11-17. JLCPCB's order page
   flags anything that is not.

## Ordering at JLCPCB

- Upload `fab/fan_controller_gerbers.zip`. It should detect 4 layers and
  69 × 61.5 mm. Leave thickness at 1.6 mm and the default layer stackup.
- Turn on PCB assembly, top side. Upload `fab/bom_jlcpcb.csv` and
  `fab/cpl_jlcpcb.csv`.
- JLCPCB makes 5 bare boards minimum and will assemble 2 of them.
- Parts cost about $20 per board. 14 of the 31 part types are outside
  JLCPCB's stocked "basic" set and carry a loading fee each. That fee is the
  largest part of the bill, so expect roughly $110–140 for two assembled
  boards before shipping and duty. That figure is my estimate, and their quote
  page is the real number.
- J1, the fan socket, is a through-hole part and adds a hand-soldering charge.
  Untick it and solder it yourself (LCSC C46407) if you want to save that.

## Parts you buy and solder yourself

| Part | What to buy | Notes |
| --- | --- | --- |
| C20, C21 | Two 2.7 V supercapacitors, 1 F, 8 mm diameter, 3.5 mm lead spacing, up to 22 mm long, low resistance (for example Eaton HV0810-2R7105-R; check diameter and lead spacing on the listing) | Bend the leads 90° and lay each one flat inside its outline. **The lead marked − goes to the round pad, + to the square pad.** Backwards destroys them |
| J4, J5 | 0.1 inch male pin header, 16 pins and 12 pins | Pins point up from the top of the board. Solder them with the wing plugged on so the rows stay square |
| Standoffs | Six M2.5 × 11 mm, threaded hole in both ends, 5 mm hex (the Raspberry Pi HAT size) | Four hold the wing, two sit by the buttons. Measure the gap with the wing seated on the pins before buying. Use nylon for the two on the antenna side (right-hand edge) |
| Case screws | Six M2.5 × 10 mm and six M2.5 × 8 mm, pan head | Long ones go in from the back, short ones from the front. Use nylon screws in the two right-hand wing positions as well |
| Magnets | Six discs for the case, 10 mm diameter × 3 mm thick, neodymium, grade N52 (N42 or N35 also work, with less grip) | They hold the case to steel; see "The case". Sold in packs of 20 to 60. Metric 10 × 3, not the 3/8 × 1/8 inch size, which is too thick for the pockets |
| Sensor holder hardware | Two more of the same magnets and four more M2.5 × 8 mm pan-head screws | Only if you print the sensor holder; see "The sensor holder" |

A larger supercapacitor works too, up to 3.3 F each. It rides through longer
dips and takes longer to start: about 15 seconds with 1 F parts, about 50
with 3.3 F.

## First power-up

Do this on USB-C first, not on the fan.

1. Fit the supercapacitors and headers. Leave the wing off.
2. Plug a USB-C charger into the service port. Nothing happens for about
   15 seconds while the reservoir fills. That is the design.
3. With a multimeter, black lead on test pad **G**: pad **VR** climbs to about
   4.6 V, pad **EN** goes high as VR passes 3.9 V, and pad **3V** then reads
   3.3 V.
4. If 3V reads right, plug the board into a computer, hold BOOT, tap RESET and
   flash. The firmware does not run on this board yet (see the brief).
5. Only then connect the fan. **The fan's cable goes in the socket marked FAN
   ONLY and never into a computer.**

If the board starts, runs a few seconds and restarts in a loop while on the
fan, the fan cannot supply the 130 mA the board is set to draw. Bridge solder
jumper **JP1** to raise the limit to about 170 mA. If the fan's own 5 V sags
instead (the fan misbehaves when the controller is plugged in), leave JP1 open
and enable Wi-Fi power saving in firmware.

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
| Display active area | x 6.1–53.9, y 9.9–32.8 | From Adafruit's file; measure before cutting the window |
| AUTO, −, +, OFF buttons | (20.5, 47.1) (29.0, 47.1) (37.5, 47.1) (46.0, 47.1) | 5.1 mm square, 1.5 mm tall, 8.5 mm apart. The case needs plungers down to them |
| RESET, BOOT buttons | (28.5, 56.0) (37.0, 56.0) | Same switch as the four above; the case gives them the same caps |
| Status LED | (43.0, 51.8) | |
| Fan socket (USB-A) | centred at x 8.8 on the bottom edge | 14.4 wide, 7.0 tall, sticks out 1.0 past the edge. Cable leaves downward |
| Sensor socket (JST-SH) | centred at x 46.5 on the bottom edge | Cable leaves downward |
| Service USB-C | centred at x 57.8 on the bottom edge | 9 wide, 3.3 tall |
| Antenna | right edge, y 1.5–43 | No metal, screws or wiring beside or over this strip |
| Barometer | (65.6, 47.7) | Give it a vent to outside air, away from the warm centre of the board (the case has three slots beside it) |

Heights above the board's top face: supercapacitors 8, fan socket 7, wing's
underside about 11, display face about 14. Allow 3 mm under the board for the
through-hole pin ends. The wing's microSD socket hangs about 1.9 mm below the
wing, which leaves roughly 1 mm above supercapacitor C21.

The 3D shapes in `3d/` are plain blocks at datasheet sizes. The supercapacitors
are drawn 20 mm long, the longest that suits the outline; a 1 F part is
shorter. The wing's shape is from Adafruit's board file, not a measured wing.

## The case

![Inside the base, with the magnets](case/case_base_inside.png)

Two printed shells and six loose button caps, 74.6 × 67.1 × 23.7 mm. It
hangs on steel by six magnets sealed inside the back. Indoor use only: the
display window is open and nothing is sealed against water.

| Picture | Shows |
| --- | --- |
| `case/case_closed.png` | Front: display window; AUTO, −, +, OFF buttons; RST and BOOT buttons below them; a hole over the status LED |
| `case/case_open.png` | Lid off |
| `case/case_cable_end.png` | Bottom edge: fan socket, sensor socket, USB-C |
| `case/case_back.png` | Back: flat, with six screw pockets |
| `case/print_parts.png` | Every printed part laid out: base, lid, six button caps, sensor holder |

RST restarts the controller the moment it is pressed, like pulling the plug.
BOOT does nothing by itself; hold it and tap RST to put the board in flashing
mode.

**Printing.** Upload `case_base.stl`, `case_lid.stl` and `case_button.stl`
(quantity 6, or 7 for a spare) to JLC3DP or any print service, in millimetres.
Nylon by MJF (JLC3DP calls it PA12-HP), dyed black if offered, is the safe
choice: no supports, and it tolerates screws and flexing. No wall is thinner
than 1.0 mm, which is JLC3DP's stated minimum for that nylon, and the moving
fits allow for its stated ±0.3 mm. The lettering is cut 0.5 mm deep; the
small RST and BOOT letters (2.6 mm tall) may come out soft. A home filament
printer can make it too, lid face-down and base back-down.

**Putting it together.**

1. Glue the six magnets into the round pockets in the base (superglue or
   epoxy, any way up). They are sealed in once the board is on.
2. Lay the board in the base. From the back, put the six 10 mm screws up
   through the base and the board into the six standoffs.
3. Plug the wing onto its pins. It rests on four of the standoffs.
4. Turn the lid face-down, drop a button cap into each of the six holes
   (wide end up), lower the base and board onto it, hold the two together
   and turn it over.
5. Six 8 mm screws from the front. Four pass through the wing's corner holes.
   Snug, not tight: the front four clamp the display's circuit board.

The memory card goes in last, through the slot in the left wall, and comes
out the same way (a fingernail on its ridge). Take it out before lifting the
lid: its end sits inside the wall, so the lid will not come off (or go on)
over it.

**Mounting.** Put it on any flat steel: the fan's frame, a steel door frame,
a tool cabinet, or a steel plate screwed or stuck to the wall where there is
no steel. Display upright, cables hanging down; all three leave the bottom
edge.

- The magnets sit behind 1 mm of plastic, so each holds less than its
  advertised pull. Six N52 discs should hold the unit (about 100 g) with a
  wide margin on bare or painted steel a millimetre or more thick. That is
  an estimate, not a measurement. It grips less on thin sheet metal, and a
  hard tug on a cable will slide it.
- Steel right behind the antenna weakens Wi-Fi. The antenna is the
  right-hand edge as you face the display, and ends up about 8 mm from the
  metal. Either let the right-hand 15 mm of the case hang past the edge of
  the steel, or check the signal reading in the web console after mounting
  and move it if it dropped.
- The magnets are placed at least 10 mm from the antenna and from the power
  converter's coil, and clear of every solder joint.

**What was and was not checked.** `./case.sh` intersects every case part
with the 3D model of the assembled board and reports no overlap; the tightest
gaps are 0.4 mm over the display glass, 0.5 mm around the board edge and
0.5 mm between a magnet pocket's rim and a header pin's tail. That proves the
drawing agrees with itself, not that a print fits: the wing's shape is from
Adafruit's file, the connectors are drawn from their footprints, the cable
openings are sized for ordinary moulded plugs (16.5 × 9.5 mm for the fan
plug, 12.8 × 7 mm for USB-C), and printed parts come out up to 0.3 mm off.
Things to try on the first print: that the fan's own plug fits its opening,
that the buttons click without sticking, and that the display sits centred
in the window. A file or a drill fixes small misses.

## The sensor holder

![The sensor holder with both boards fitted](case/sensor_holder.png)

`case/sensor_holder.stl` is a separate small print, 46.6 × 53.4 × 14.5 mm,
that holds the SHT41 and SGP41 boards on steel with two more of the same
magnets. The boards stay on their cable, away from the controller, so they
read room air and not the controller's warmth. It has never been printed.

- The boards stand side by side with their cable sockets at top and bottom,
  8 mm off the steel on posts, with an opening behind each one. Hang it with
  the side walls upright so air can rise through it.
- Glue a magnet into each round pocket, any way up. The pull is taken by the
  plastic behind the magnet, not the glue.
- Each board is held by M2.5 × 8 mm screws that cut their own thread in the
  posts. Two screws in opposite corners are enough; the other two posts just
  support the board. If a screw will not bite because the hole printed
  large, a drop of glue in the hole fixes it.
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
- 86 parts; 65 fitted by the factory, 4 by you. The rest are test pads,
  mounting holes and the solder jumper.

What the checks do not prove: that the power stage starts on your fan, that
the fan accepts the new driver's signal level, that the antenna performs, or
that every footprint matches the part JLCPCB fits. The fan socket's footprint
was compared against the part's drawing (it fits, with its shell tabs 0.4 mm
off the hole centres). The others are KiCad's stock footprints for those
exact parts.

## Regenerating

Needs KiCad 10 (its command-line tool and its Python) and Java for the
autorouter.

```sh
./build.sh      # design.py + layout.py -> schematic, checks, placed board
FREEROUTING_JAR=/path/to/freerouting-1.9.0.jar ./route.sh   # route, pour, check
./fab.sh        # export everything in fab/
./case.sh       # redraw the case and sensor holder in case/, check the case against the board, render both
```

`case.sh` needs `uv`, which fetches CadQuery by itself. The case's sizes are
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

- Use Freerouting **1.9.0**. Newer releases ignore the pass limit and never
  finish on this board. It opens a window for about 20 seconds while it works.
- The router does not give the same result twice. After any reroute, read the
  last lines `route.sh` prints: it must say 0 unconnected, and `fab.sh` refuses
  to export while the board check has errors.
- Signals stay on the top and bottom layers. Layer 2 is an unbroken ground
  plane and layer 3 an unbroken 3.3 V plane.
- The few connections laid by hand (the converter's power loop, the USB-C data
  links) are in `preroute()` in `tools/gen_pcb.py`.
