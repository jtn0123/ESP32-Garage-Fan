# Rev D prototype bench record

Copy this page for each prototype. Every empty box means **untested**.
Record the measured range, instrument or trace, and result. Stop at the
first failed gate and identify the change before repeating the test.
Use the [assembly guide](README.md) and [circuit brief](../../docs/PCB_DESIGN_BRIEF.md)
for procedures and the [actual-size gauges](fab/fit_check.pdf) for fit.

| Unit | Date and operator | Commit and board marking | Fixture and software build |
| --- | --- | --- | --- |
| | | | |

## Before ordering

- [ ] Both manifests verified. Gerbers, drill files, BOM and placement list belong to the same release.
- [ ] Gauge rulers measure 50 and 20 mm. Actual #4814, headers, can sleeves and glass measured on the fit sheet. All four display screws seat freely, both inner rows engage and the card slides out.
- [ ] Record the minimum and maximum seated tips across J4 and J5, gap at each ear, and socket depths, with uncertainty. Run the [vertical fit check](studies/README.md#display-headers). Verify all 28 contacts, including the shortest and tallest, without forcing the display or tightening it into place.
- [ ] Protected fan breakout measured separately. Record plug, polarity and current capability. Never put the fan lead in a computer.

| Fan source at the proposed J1 end | Cold start | Off | Speed 1 | Speed 12 |
| --- | --- | --- | --- | --- |
| Minimum and maximum V under load, target 4.75–5.25 | | | | |
| Current, dip duration and scope trace | | | | |

- [ ] Supplier confirms exact parts, substitutions, four-layer stack, impedance, rails and tab removal, hole treatment, stencil and placement. Check U1 offset, U14 pin 1, USB overhangs and exposed pads. Retain proof with the build record.
- [ ] File the J2 differential impedance calculation with the actual stack code, finished widths, gap, mask and In1 dielectric thickness. Hold for a revised layout if the shop cannot meet the target.
- [ ] L1 is C5120871. Confirm the A6 pattern on copper and stencil, two 1.70 × 3.70 mm lands with a 1.00 mm gap.

## First board with J6 and J7 empty

Start on the protected Type-C fixture without the fan, display or sensors.
Disconnect all sources and [discharge each capacitor](README.md#discharge-before-handling)
before changing the setup. Record each extreme against TP1 except the
individual can voltages. Use isolated differential measurements there.

| Reading | Cold start | Worst load | Supply removed and restored |
| --- | --- | --- | --- |
| J2 current, U2 input and TP3 reservoir | | | |
| C20 between TP3 and TP12, 0–3 V | | | |
| C21 between TP12 and TP1, 0–3 V | | | |
| TP13 system, TP10 enable, TP2 regulated supply | | | |
| TP14 charger inhibit, high whenever charging is possible | | | |
| Inactive-port voltage and reverse current | | | |

- [ ] Both USB orientations, default-current rejection, 1.5 A and 3 A advertisements, downgrade, detach, data, recovery and suspend tested. Capture inrush and check the actual resistor pulses and temperature.
- [ ] Discharge both cans. [Attach insulated leads](README.md#access-with-the-display-fitted) to TP4, TP5 and TP9 before fitting the Wing. Check wire clearance at the standoff, probe isolation and access to TP12, TP1 and TP3 with the Wing installed.
- [ ] On the current-limited J1 fixture, with J2, J6 and J7 empty, capture the first rise of TP10 together with TP3, TP13 and TP2. Record the minimum TP3 during the 3V3 ramp, ramp time, inrush and any retries or charger flags. Repeat from empty and partially charged reservoirs.
- [ ] With the outputs inhibited, repeat with sensors, Wing and storage for at least two minutes per profile. Compare overlapping and separated bursts. Measure total 3V3 current, longest radio burst, quiet current, lowest TP3, drift and response to OFF. Verify recovery during refresh, interrupted writes and updates. Record trace references, resets and bus recovery.
- [ ] Low-cost print checked with all cables attached. Record base, material, standoff and screw measurements. Verify six free buttons, rods, pane, card access, sensor fasteners, cable tags, flush magnets and retention.

## Cable power measurements

Use the [dedicated S3 logger](commissioning/power_logger/README.md) on
the J1 fixture. Leave J2, J3, J6 and J7 empty. Keep the actual fan off
the fixture. Retain the unedited captures locally.

- [ ] Check separate R38 pickups, polarity and solder joints. Record the four-wire resistance, zero-current offset, instruments, uncertainty and temperature.
- [ ] Verify a failed ADC read leaves blank data with code 8. Save a separate independent capture for validation. Retain the original boot status, timestamps and all failed rows in each file.
- [ ] Confirm U15 at 0x40 and U9 at 0x6A. Verify charger inhibit, disarmed latch and inactive output. Capture UART boot flags. Check logger timing, error rows and missing samples.
- [ ] Record simultaneous scope peaks before boot and through a reconnect. Independently verify current and both R38 voltages at steady loads, plus calibrated TP3. Compare the filtered GPIO1 reading with U15 on steady loads. Account for the raw input branches. Document clipping and any power cycling.
- [ ] Keep one source and cable fixed for each fit. Check residuals, simulated current coverage, minimum J1, TP4 and TP3 against a second run. Retain the full uncertainty sweep if the fit fails or requires extrapolation.
- [ ] On a separate instrumented load trial, compare 100 and 200 ms spacing of optional bursts. Measure actual 3V3 current and OFF latency. Check inhibited recovery after both short and sustained losses. Never replay a stored run request.

| Source and cable | R38 Ω and offset µV | Reference and logger error | CSV and model report | Independent result |
| --- | --- | --- | --- | --- |
| | | | | |

## Before connecting a fan

Use a dummy load and independent scope channels. Keep the S3 powered
through a brief loss of the simulated fan supply. Record the shortest
captured interruption and test all PWM phases. Include simulated cable
removal at 50, 100, 200 and 500 µs as well as longer intervals. Sweep
depth with the fixture source. U13 trips between 3.80 and 4.15 V at J1.
The latch may hold through a cable removal of 200 µs or less. It must clear
by 500 µs. Repeat with only pin 1 open and D− still connected. J1 must still
fall below 3.80 V and disarm. Never short the input. Record J1 with
an independent trigger even while TP9 is already high. Verify that the
fixture rejects a loss during qualification or the arm pulse and requires
a release and new press after three fresh seconds.

| Condition | J1 and TP4 | TP5 command | TP9 disarmed feedback | Trace and result |
| --- | --- | --- | --- | --- |
| Cold boot, reset, held keys and watchdog | | | | |
| Service, programming and failed PWM setup | | | | |
| Power loss and recovery with GPIO7 held high | | | | |
| New arm edge, permitted PWM and OFF | | | | |

- [ ] TP5 stays low until deliberate arming. TP9 stays high after detected loss until a new arm edge. No retained command starts the fan. Test the real fan under supervision only after these checks pass.
- [ ] Disconnect and discharge. Remove temporary leads before fitting the enclosure. Repeat radio tests at fixed range and orientation, through refresh and supervised fan startup. Keep range, channel and access point fixed. Check face-on and oblique orientations, latency and packet loss. Test retention with cables at each depth. Record the chosen installation.

| Battery-free assembly | Throughput and signal | Disconnects and recovery | Retention |
| --- | --- | --- | --- |
| Off steel | | | |
| Standard back on steel | | | |
| Empty deep back on steel, 12 mm rear screws | | | |

## Optional deep assembly

Keep the first board battery-free. Use an **inert block** for fit and a
**source/sink battery simulator** for electrical tests. Leave the live cell
disconnected until the specific pack, protection and thermal limits have
been qualified.

- [ ] Record base, complete pack envelope and clearances on the fit sheet. Check the cable-end exit, fold back to J6, independent J7 bundle, probe insulation, shunt, shield and strain relief. Keep the simulator disconnect outside the fixture.
- [ ] Record TP14, IN, TP13, TP11 and simulator current on startup, inhibit, open U9 input, power transfer, loss of 3V3 and shutdown. Confirm there is no uncontrolled charge current.
- [ ] Record both probe curves, cold and hot trips, disconnection faults and polarity. Verify current limit, voltage cutoff, timer, watchdog, stalled bus, lost settings and single-use permission through reset.
- [ ] Capture GPIO16, TP14, I²C and actual simulator current together. At 4.00 V verify that GPIO16 falls before the next transfer. Force a stall at each read, verify the remaining timeout and test independent watchdog inhibition with the processor stopped.
- [ ] Record the status after a manual stop, voltage cutoff and charger completion. Check that a continued charging indication or failed readback latches a fault. Confirm zero charging current independently.

**Open issues, trace locations and retest results**

____________________________________________________________________________
