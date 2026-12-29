# Rev D performance studies

These **simulation results** guide the first measurements. The order
stays on hold pending [physical qualification](../README.md#before-ordering).
Use the [bench record](../bench_record.md). Leave J6 and J7 empty. These
scripts do not operate a fan, flash an MCU or enable a charger.

## Display headers

The nominal model passes, but the full tolerance range need not. The
[Samtec HMTSW drawing, revision AT](https://suddendocs.samtec.com/prints/hmtsw-xxx-xx-xxx-x-xxxx-xx-xx-mkt.pdf)
specifies ±0.008 inch on exposed post C. With the reference 2.54 mm body
held fixed, the specified 0.460 inch post puts tips at 14.021–14.427 mm.
At opposite spacer extremes that can leave **2.721 mm insertion** into a
shallow socket or **0.473 mm clearance** to the Wing. The body dimension
is a reference, so measure seated height directly.

Use all 28 pins. For the measured PCB separation G, socket projection D
and seated tip height H, apply the [design margins](../tools/stack.py)
to the extreme measurements, including measurement uncertainty.

- Shortest H ≥ largest G − smallest D + 2.80 mm.
- Tallest H ≤ smallest G − 0.60 mm.

Over the full 14.9–15.1 and 3.8–4.5 mm ranges this means **14.10–14.30 mm**.
Match parts or seek a tighter assembled height from the supplier. Only trim
the solder tails. Confirm alignment, no bow, free fit and actual contact
on the purchased display. Housing depth alone cannot establish spring wipe.

## Power and scheduling

The [existing Feather browned out on the fan supply alone](../../../docs/HARDWARE.md#the-link-is-not-usb).
A modeled J1 voltage already assumes the cable can deliver it under load.
Check this first. For example, 176 mA through U2 plus the assumed 6.04 mA
branch load leaves a drop budget of only 0.25 V from a 5.00 V source
to the 4.75 V minimum. That is about 1.37 Ω for the entire source and
cable if the loss is resistive. It excludes inrush and current foldback.

Test the first 3V3 rise separately from steady operation. Inhibit outputs
and perform the first charger write immediately as specified in the
[commissioning sequence](../../../docs/PCB_DESIGN_BRIEF.md#run-and-recovery-rules).
Only defer discretionary loads. Never let a wait, refresh or write block OFF.

For a trial, let the reservoir charge under light load. Then separate radio
transmit and display or storage bursts. Check whether radio power saving
actually provides a quiet interval without unacceptable command latency.
Keep the deployed Feather configuration separate from this S3 experiment.

### What the data can tell us

The existing Feather has a battery and an AC wall meter. Its archive has
39,781 five-minute records, of which 1,306 lack a wall reading. Three
isolated zeros have no observed duration. Two groups of consecutive zeros
span **7,801 s** and **52,801 s** between first and last observation. A run
command was recorded on both sides of both groups. The aggregate
[fixture](field_observations.json) contains no addresses, dates or raw
telemetry. Gaps and unavailable readings stay separate from a measured zero.

We tried a specific failure scenario. Suppose J1 actually disappears
for either interval just after the 4.20 V dwell. Across 324 starting
conditions an inhibited board reaches the 3.708 V model boundary in
**2.54–5.14 s**. Continuing radio retries under the spaced profile reduces
this to **0.40–1.81 s**. The calculation stops there. It cannot tell when
an MCU will reset. Both measured intervals far exceed this modeled reserve.
Test cold recovery as well as brief dips. The host interlock test replays
both durations with and without a controller reset and requires a new
request before enabling the output.

A wall-meter zero does not prove continuous loss at J1. Battery voltage
and whole-fan watts cannot give the new board's voltage or current. We use
the recorded **timing** only. The [Rev D logger](../commissioning/power_logger/README.md)
provides the missing measurement on a prototype. Its trace importer can fit
the source and cable together, then rerun the ten schedules with that source
and a measured R38 across 108 remaining combinations each. A second trace
can check the fit without retraining it. The results flag extrapolation.

The C++ host test recovers a known 5 V, 0.5 Ω example. A separate
[ngspice test](../tests/power.py) changes the load on a simulated 5 V
source with 0.75 Ω of cable resistance and a 1.009 Ω shunt. It models the
sense inputs and ADC filter, samples the two voltages at different times
and rounds them to discrete readings. It holds TP3 fixed to isolate the
input circuit. The importer must recover the cable resistance within
0.03 Ω, predict a second load sequence within 5 mV and reject a 40 mV
change in source voltage. These are test tolerances for this simulation.
No physical Rev D trace has been collected.

### Repeated bursts

Each row runs the same 324 combinations for up to 120 s. A *clear* case
stays inside both input boundaries below. Counts describe this grid only.
The test starts either at nominal U4 turn-on or after TP3 remains at least
4.20 V for 100 ms under an assumed 61 mA load. This is a trial start
condition. TP3 can fall below 4.20 V during normal modeled operation.
A cycle lasts 100 ms except for the final row.

| Schedule | Start | Total 3V3 loads in mA × ms | Mean mA | Clear |
| --- | --- | --- | ---: | ---: |
| immediate | U4 enable | 451 × 10, 111 × 90 | 145 | 0 |
| early_split | U4 enable | 371 × 10, 191 × 10, 111 × 80 | 145 | 0 |
| overlap | Charged | 451 × 10, 111 × 90 | 145 | 108 |
| split | Charged | 371 × 10, 191 × 10, 111 × 80 | 145 | 210 |
| quiet_overlap | Charged | 451 × 10, 111 × 30, 61 × 60 | 115 | 162 |
| paced | Charged | 371 × 10, 191 × 10, 111 × 20, 61 × 60 | 115 | **324** |
| idle80 | Charged | 371 × 10, 191 × 10, 111 × 20, 81 × 60 | 127 | 270 |
| long_tx | Charged | 371 × 20, 191 × 10, 111 × 20, 61 × 50 | 146 | 162 |
| combined | Charged | 371 × 20, 191 × 10, 111 × 20, 81 × 50 | 156 | 162 |
| spaced (200 ms) | Charged | 371 × 20, 191 × 10, 111 × 20, 81 × 150 | 118.5 | **324** |

The [ESP32-S3-MINI-1 data sheet](https://www.espressif.com/sites/default/files/documentation/esp32-s3-mini-1_mini-1u_datasheet_en.pdf#page=28)
gives 355 mA transmit and 95 mA receive peaks for the modes used as anchors.
Every profile includes a full 1 mA for the
[INA219B supply](https://www.ti.com/lit/ds/symlink/ina219.pdf#page=5).
Adding 15 mA for the rest of the board, 80 mA for extra work, quiet
currents and **all durations** are hypotheses. Replace them with measured
total 3V3 demand, including real retransmits, sensors, display and storage.

At 115 mA mean, separating the two peaks kept all cases inside the model
limits. The lowest TP3 was 3.886 V and peak U9 demand was 412 mA.
With the stressed 4.75 V source, doubling the transmit interval reached a
boundary after 3.01 s. Raising the quiet load instead reached one after
11.51 s. Including the small bypass capacitors shifted that crossing by
a pulse to 11.61 s. One case in the large sweep ran over 82 s before a
limit. Log long enough to see drift and check temperature separately.

**Try 200 ms spacing on the bench** for optional work when both the radio
burst and idle draw increase. That gives half as many bursts and more
recovery time. Verify command latency. Keep OFF, supervision, the first U9
write and charge inhibit independent of any work scheduling.

### Model boundaries

- Loaded J1 at 4.75, 5.00 or 5.25 V, R38 at 1.01 Ω, 6.04 mA local draw
  (including 40 µA for U15 IN−),
  fixed D1 loss of 0.25, 0.35 or 0.45 V. Use the
  [TPS2553](https://www.ti.com/lit/ds/symlink/tps2553.pdf) limits of
  127.69, 149.94 or 175.99 mA with R2 tolerance. Higher loss can prevent
  qualification entirely. Check the real cable and diode over temperature.
- C20 and C21 together give 0.45, 0.50 or 0.65 F, series ESR 0.44 or
  0.80 Ω, with 1 mA assumed leakage and bias. The screen combines the cans.
  Measure each can separately for balance, voltage, ESR and leakage.
- Two bundles use U2 resistance 0.15/0.10 Ω, U9 resistance 0.47/0.33 Ω,
  SYS ceiling 4.41/4.50 V, U9 input limit 445/475 mA, and assumed
  [TPS63020](https://www.ti.com/lit/ds/symlink/tps63020.pdf) efficiency
  80/90% feeding 3.278 V. The [BQ25186](https://www.ti.com/lit/ds/symlink/bq25186.pdf#page=6)
  limit figures are specified at 5 V. Applying them throughout is an
  approximation. With the BAT node discharged, use the tracking VINDPM
  floor of 3.60 V plus 3% as a conservative TP3 boundary (3.708 V).
  A charged BAT capacitor can raise the tracking threshold. Stop on
  either boundary. No assertion about reset or actual current clipping follows.
- The large sweep solves the constant-power load and source limit at
  each 10 ms step, with a predictor and corrector for capacitor charge.
  It checks voltage and current at the beginning and corrected end of
  each step, before switching loads. This catches a brief dip at the end
  of a burst even when voltage recovers as soon as the load drops.
  The ngspice comparison uses 1 ms integration in Python and ≤250 µs
  steps in separate circuit decks. Both share the same assumptions and
  starting voltages. Only the second circuit variant includes the local
  input and SYS bypass network. Neither simulates switching or firmware.

### Weak fan supply

The present controller charged its battery to 4.2 V from the fan, so that
supply held at least about 4.25 V at the time. The voltage itself has not
been recorded. Vary the loaded J1 voltage over the 108 combinations of the
other parts and find where a battery-free board stops working.

| Level | Loaded J1 |
| --- | ---: |
| Recharges to the 4.20 V ready level after a cold start | 4.52–4.73 V |
| Keeps running the paced radio bursts for 60 s | 4.18–4.61 V |
| Carries a steady 115 mA without bursts | 4.09–4.38 V |
| Fan gate trip with 220 kΩ at R47 | 3.80–4.15 V |
| Fan gate trip with 267 kΩ, for comparison | 4.38–4.73 V |

Every combination stops on its bursts at a higher voltage than U13 can trip.
At 267 kΩ the fan would be blocked first in most of them. Below roughly
4.7 V use the battery to carry the controller. The gate looks only at J1, so
the lower trip is also what lets the fan run on a battery-backed board.
These results assume a steady J1 voltage. They exclude a current-limited
source, the added load of charging a pack and the fan's own input threshold.
Fit the real source with the [logger](../commissioning/power_logger/README.md).

### First rise and loss of power

The burst screen assumes the board already started correctly. Calculate
that separately. With the [TLV3011B limits](https://www.ti.com/lit/ds/symlink/tlv3011b.pdf#page=8),
±1% resistors, the full 9 mV offset and 8 mV hysteresis allowance in
each direction and C8, the stressed source model enables around
**3.68–4.00 V**. The low end already crosses the conservative boundary.
At nominal turn-on, charging the fitted 76.7 µF bank with only the 1 mA
monitor allowance crosses it for 1 and 1.5 ms ramps. At 2 ms the modeled
minimum is 3.730 V before other loads.
These ramps are load requests. The real converter controls its own start.
Check TP3, TP13, TP10 and TP2 together before changing R6 or adding loads.

R19/R20 and C16 give about 5 ms of filtering. With nominal capacitance
and 10 pF assumed at U13, opening the source for 200 µs gives 4.15 V at
J1 while the ADC divider still implies 4.98 V. The latch may hold through
that. After 500 µs every case from 5 V is below 3.41 V and must disarm. The passive fixture model
assumes D1 isolates the reservoir, no external load, and 3V3 remains up.
It sweeps source removal and voltage dips, component values and 2–30 pF
stray capacitance. It does not model comparator propagation or latch timing.
Verify with an independent trigger. While disarmed, TP9 is already high.

## Service USB

The [Espressif USB target](https://docs.espressif.com/projects/esp-hardware-design-guidelines/en/latest/esp32s3/pcb-layout-design.html)
is 90 Ω differential ±10%. Ask the shop for a controlled-impedance
calculation with the actual etch and finished copper. Do not approve a
generic four-layer stack. The checked-in layout has 0.20 mm traces and
a 0.25 mm nominal gap. Three Gerber sections verify the parallel run, nearby
copper and continuous In1 ground.

| [JLC04161H stack](https://jlcpcb.com/impedance) | Dielectric to In1 | Estimated Ω at 0.20 mm |
| --- | ---: | ---: |
| 7628 | 0.2104 mm | 106.3 |
| 3313 | 0.0994 mm | 81.7 |
| 1080 | 0.0764 mm | 72.2 |
| 1080A | 0.1604 mm | 102.2 |

A **trial** 0.17 mm trace on 3313 with 0.28 mm gap gives 89.6 Ω in the
same model. Temporary copies at 0.17 and 0.18 mm passed refill and
KiCad DRC. No order file was changed. Resolve width with the supplier,
then regenerate and recheck the full route if required.

The 2D quasi-static solve uses opposite voltages, rectangular 35 µm copper,
0.25 mm clearance to ideal side grounds and JLCPCB's dielectric and mask
parameters. It repeats in vacuum to compute differential impedance from
the two capacitances. It checks an exact isolated strip pair and repeats
on a finer mesh. It cannot predict etched taper, pads, connectors, ESD,
loss or full-link signaling. Check transfers in both orientations.

## Steel mount

The deeper back moves the wall farther from the antenna. It does not
consistently improve the simulated pattern. Test off steel, on steel and
with the **empty** deep back at the same range and channel. Rotate each
unit. Measure packet loss, command latency, throughput and reconnects
during refresh and fan startup. Check retention and cable pull too.

The 3D [Meep near-to-far calculation](https://meep.readthedocs.io/en/latest/Python_Tutorials/Near_to_Far_Field_Spectra/)
uses the STEP envelopes, ideal conducting obstacles, a simplified dielectric
strip and a perfect infinite wall represented by image currents. Horizontal
X and Y dipoles probe the antenna envelope at 8.52 or 23.02 mm centre
height. Sample the wall normal and four rings of 24 directions on channels
1, 6 and 11. These are discrete directions with unequal solid angles.
Compare the deep and standard backs at equal total radiated power and
separately at equal drive current. Both signs occur. The detailed pattern
changes with grid and source position. The real antenna feed, matching,
plastic, cables, steel loss and room reflections are absent. Do not read
these results as RSSI, range or a choice of production enclosure.

## Reproduce

Run from `hardware/controller_pcb`. Standard-library tests run with
`./tests/run.sh`. Additional simulations are optional and write to `build/`.

```sh
python3 studies/header_fit.py
# Example only. Substitute measured bounds, including instrument error.
python3 studies/header_fit.py --tips 14.12 14.28 --gap 14.9 15.1 --depth 3.8 4.5
python3 studies/reservoir.py
python3 studies/field_history.py  # replays the published aggregate
# With ngspice on PATH
python3 studies/startup.py
python3 studies/interruption.py
python3 studies/load_spice.py
# With the CAD dependencies and SciPy
uv run --no-project --python 3.12 --with-requirements tools/requirements.txt --with scipy python studies/usb.py
uv run --no-project --python 3.12 --with-requirements tools/requirements.txt python studies/radio_geometry.py
```

Use a separate [Meep environment](https://meep.readthedocs.io/en/latest/Installation/)
for the compute-intensive field runs. These commands use the serial
conda-forge build of PyMeep 1.36.0 and Python 3.12. The first command
below runs a coarse control and assembly set. Repeat at higher resolution,
with `--shift -4`, `--shift 4`, `--post 320` or `--pml 60` to test sensitivity.

```sh
python studies/radio.py --resolution 4 --output build/grid4.csv
python studies/radio.py --resolution 6 --output build/grid6.csv
python studies/radio_report.py build/grid4.csv build/grid6.csv > build/patterns.csv
```
