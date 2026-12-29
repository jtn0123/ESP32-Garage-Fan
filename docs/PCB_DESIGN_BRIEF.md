# Garage fan controller • Rev D engineering brief

**Unbuilt ESP32-S3 prototype.** The first board is battery-free. Leave J6
and J7 empty. The optional battery assembly needs a separate qualification
on a current-limited fixture. The controller and analyzer builds in this
repository both target the Feather ESP32-S2. Neither has been qualified
for the S3. The [Rev D logger](../hardware/controller_pcb/commissioning/power_logger/README.md)
is a separate S3 build for the battery-free test fixture.

Use the [build guide](../hardware/controller_pcb/README.md) for ordering,
the fit sheet, power-up, discharge and assembly. Use this document to
review the circuit, write the board port and decide when to proceed.
The [schematic](../hardware/controller_pcb/fab/schematic.pdf) and
[net assignments](../hardware/controller_pcb/tools/design.py) cover this
revision. Do not mix the earlier Rev A, B or C parts, procedures and case files
with Rev D.

## Requirements and field evidence

Run from the fan's cable, with optional short-term backup. Retain the
2.13-inch e-paper display, card, SHT41 and SGP41. Add an onboard pressure
sensor, four controls, two status lights and a compact printed enclosure.
Provide local firmware recovery. A fitted pack needs controlled charging
with a lower stop voltage, fault shutdown and no automatic top-off.
Start with one working device and an economical assembled panel.

The [existing Feather](HARDWARE.md) boot-looped on fan power alone. With a
battery it ran Wi-Fi and the reported state of charge rose from 29% to 54%
over a day. Those observations suggest a transient current problem. They
do not establish a continuous current rating. In the August 2026 incident,
a battery-backed controller could already be sending a command when fan
power returned. Charging coincided with about 200 mA from the fan. Neither
observation proves causation. Measure the actual rail and protocol before
ordering, then repeat on the assembled hardware. Treat 200 mA as an observed
condition to investigate, never a guaranteed budget.

Rev D separates three decisions. J1 power must be present for the fan gate.
J2 must see an adequate Type-C advertisement to supply the reservoir.
The charger needs an independent, supervised authorization even when
the reservoir and MCU are up. Any one of these can be unavailable while
the others are working.

## Fan and USB connections

**Never plug the powered fan cable into a computer.** J1 uses a USB-A
connector for the proprietary fan link. Pin 1 supplies power to the
controller. Pin 2 idles high through R18. Pin 3 receives the fan command
through R17 (470 Ω). Pin 4 and the shell are ground. U8 clamps the lines at
the fan connector. D1 isolates the fan branch. R1 bleeds its filtered rail.
Check leakage and shutdown at the highest allowed ambient.

U5 is a [SN74LV1T08](https://www.ti.com/lit/ds/symlink/sn74lv1t08.pdf).
R40 and R16 hold both inputs low during reset. The command is high only
when **both** the latched enable and GPIO17 PWM are high. U5 takes its supply
from the fan side of D1, after the 1 Ω R38. Its operating range extends
down to 1.6 V. The fan's acceptable logic levels are still unknown.
The design target is 4.75–5.25 V at J1 and at least 4.50 V at TP4 under load.
Use a meter for that check. The fixture reads TP4 through GPIO1 and refuses
to arm outside 4.35–5.40 V. With 1% dividers and ±50 mV at the ADC this never
rejects a source inside the target, but the actual TP4 can be 4.21–5.56 V.
U5 is rated to 5.5 V. For a supply below the target follow
[source qualification](../hardware/controller_pcb/README.md#before-ordering).
Scope D+ at the cable. Check the fan input thresholds, loading,
off level, edge quality and the actual speed table. Verify the unpowered
fan connector remains cold on USB or backup power.

U13 monitors raw J1 power through its own divider, R47 (220 kΩ, 1%) and
R48 (100 kΩ, 0.1%). Its falling output clears U14 asynchronously. The
calculated trip interval is 3.80–4.15 V from −10 to 60 °C, including
reference, comparator and divider allowances. It detects a lost supply, not
a weak one. In the model the board stops running at 4.18 V or above, so the
fan gate stays available wherever the board does. See the
[weak supply study](../hardware/controller_pcb/studies/README.md#weak-fan-supply).
The 267 kΩ value used at R43 would trip at 4.38–4.73 V and block the fan on a
sagging supply, even with a battery fitted. The cost of the lower trip is
that a dip that stays above about 4.15 V no longer disarms the fan in
hardware. U5 then drives D+ HIGH at the sagged voltage, as the present
controller's pull-up already does.
R49 limits current when the open-drain comparator overrides a high GPIO7.
R50 and R51 pull both control lines low at reset. U14 is a
[74LVC1G74DC](https://assets.nexperia.com/documents/data-sheet/74LVC1G74.pdf)
powered from 3V3. D and /SD are held high. A falling J1 voltage or a low
GPIO7 forces Q low. Restoring voltage or raising GPIO7 releases reset and
**cannot alone set Q**. The next rising edge on GPIO6 sets Q only with
reset released. U14's complementary output feeds GPIO18 and TP9 through
1 kΩ R52. Keep GPIO18 input-only with a pull-up. Its power-on glitch
is isolated from the gate. Scope the minimum detectable pulse width and
the actual thresholds, including residual cable voltage and hot leakage.

The [field polarity test](HARDWARE.md#the-polarity-gotcha-read-before-changing-the-duty-table)
established steady **LOW for off** and steady HIGH for full speed. The
[stock controller captures](fan_protocol/PROTOCOL.md) give a period near
9.934 ms and opposite idle polarity. Preserve the deployed HIGH duty table
as the starting point. Prove the new interface on a fixture before attaching
a fan. A GPIO readback cannot verify U5, R17 or the actual cable level.

J2 provides service data and a second power option.

- U10 is a [FUSB303B](https://www.onsemi.com/pdf/datasheet/fusb303b-d.pdf).
  PORT is sampled low through 909 kΩ, EN_N is low and ADDR floats. In
  standalone sink mode it supplies the CC terminations. Either orientation
  works with the symmetric CC inputs. OUT1 is pulled high for unattached or
  default-current operation. It sinks for 1.5 A and 3 A advertisements.
- The **active-low** [TPS22917L](https://www.ti.com/lit/ds/symlink/tps22917.pdf)
  at U11 is controlled by OUT1. CT has 1 nF to VIN. QOD stays open.
  R39 is 2.2 Ω, C26 and C30 total 4.8 µF nominal and R35 bleeds the local
  rail. D2 feeds VIN_OR. The controller can use data with its own power
  even when this path is off. A default-current source alone cannot power
  a cold start. Test source downgrades, dead-battery attach and detach,
  current and wake/suspend behavior. No higher-voltage PD request is made.
- U12 senses **connector VBUS** through R43/R44 (267 kΩ and 100 kΩ,
  0.1%). Its 3V3-referenced output is high for valid VBUS. The threshold
  model spans 4.38–4.73 V from −10 to 60 °C with comparator and divider
  allowances. Follow
  the [Espressif self-powered device guidance](https://docs.espressif.com/projects/esp-usb/en/latest/esp32s3/usb_device.html).
  Disable USB pull-up/attachment when VBUS is invalid. Verify the ROM
  download path and the USB Serial/JTAG default state before relying on
  software control. USB_VALID alone proves neither advertised current nor
  actual flow through U11.
- U7 clamps D+/D− independently of VBUS. R36/R37 are 22 Ω at the module.
  The routes stay on F.Cu over In1 GND. Measured from each pair of contacts
  through the resistors to U1, A-side D−/D+ are 48.990/49.139 mm, B-side
  45.700/45.652 mm. Use the fab's stack calculation and eye or transfer
  tests in both orientations. Verify ESD, return paths, leakage and actual
  impedance. The [S3 hardware checklist](https://docs.espressif.com/projects/esp-hardware-design-guidelines/en/latest/esp32s3/schematic-checklist.html)
  covers the chip-side connection.

## Supplies and energy storage

D1 and D2 OR the two branches into VIN_OR. C2 is local to U2. C1 is 22 µF
with 1 Ω R34 in series to ground for damping. U2 is a
[TPS2553](https://www.ti.com/lit/ds/symlink/tps2553.pdf) with 180 kΩ R2.
Its predicted current window including resistor tolerance is
127.69 / 149.94 / 175.99 mA (minimum / nominal / maximum). **This applies
only to U2.** R1 alone adds about 5 mA at 5 V on the fan branch. The gate,
bleeders, dividers, input capacitors and cable transients also draw current.
A steady-state reading from a USB meter cannot resolve the peaks.

The reservoir uses two measured 1 F, 3 V EDLCs in series with 47 kΩ
balancers. C20 runs from V_RES to V_MID and C21 from V_MID to ground.
Capacitance ratio must be ≤1.10 and measured DC ESR ≤0.40 Ω each. The
nominal stack is 0.5 F. In the screening calculations the high can reaches
2.820 V on a matched cold start and 2.722 V at steady state with 3 µA
leakage imbalance and opposing 1% resistors. Check the actual leakage,
aging, residual charge, heat and individual voltages. The 3 V part's
rated temperature limit is 65 °C. Never replace it with a 2.7 V unit.
Use the [individual discharge procedure](../hardware/controller_pcb/README.md#discharge-before-handling)
for every service operation.

**U9 is the only path from V_RES to V_SYS.** The old parallel D4 path has
been removed. Do not bridge IN to SYS. With an open IN connection a
separate feed into SYS could push current into the battery through the
power path even with charging disabled. Test the open-input fault and all
source transitions with a bidirectional battery simulator. Q1 provides
reverse insertion protection only on a fully unpowered, discharged board.
It cannot make hot connection or a reversed live plug acceptable.

U4 ([TLV3011B](https://www.ti.com/lit/ds/symlink/tlv3011b.pdf)) and Q2
qualify V_SYS for U3. R5/R6/R7/R8 give nominal enable near 3.84 V rising
and 2.58 V falling. The charger and a protected pack can drop out first.
Leave R6 at 620 kΩ. U3 ([TPS63020](https://www.ti.com/lit/ds/symlink/tps63020.pdf))
targets 3.28 V with R9/R10. R33 discharges the 3V3 rail. Verify cold ramp,
hot replug, slow collapse, battery-only cold start and EN reset under load.
Below the rising threshold a partly discharged pack may carry a running
board and still be unable to restart it by itself.

## Cable power monitor

The [INA219BIDCNR](https://www.ti.com/lit/ds/symlink/ina219.pdf) at U15
uses the existing pulse-rated 1 Ω R38 as its shunt. This adds no series
resistor to the supply path. Each resistor pad has its own pickup.
R53 and R54 are [10 Ω 0402 parts](https://jlcpcb.com/partdetail/25820-0402WGF100JTCE/C25077)
in the measurement leads only, to limit fast input transients. Pin 1
senses FAN_IN, pin 2 senses FAN_VBUS near TP4. C33 bypasses VS to ground.
Verify these leads on the bare PCB. Any shared load trace changes the
effective shunt. Measure the assembled resistance at the pickup points.

A0 and A1 are grounded. Reserve **0x40** on SDA GPIO38 and SCL GPIO39,
including anything connected at J3. Check rise times with the full cable
and all pull-ups. The fixture talks to U9 first. The
[reader](../hardware/controller_pcb/commissioning/power_monitor.h) then
triggers one 12-bit shunt and bus pair at a time (0x199B, 16 V bus,
±320 mV shunt). The signed shunt word gives 10 µV per count. The bus
word gives 4 mV per count after a three-bit shift. Reading both directly
avoids a dependency on the calibration register. Reject late, incomplete,
clipped, overflowed or reset conversions.

Add the shunt voltage to the bus reading for the J1-side pad estimate.
Multiply by the current through R38 for power entering this branch. This
includes reservoir charging and R38 loss. It excludes R47/R48, R18,
U8 and the IN+ pickup on the raw side. Check the connector voltage and
actual current separately. Correct for shunt tolerance, PCB loss, input
bias and offset. Compare U15 with the separate GPIO1 divider under
steady load. Do not use the data to infer wall watts, 3V3 transients
or battery current. U15 is powered on 3V3. Its input pins can see J1
before VS rises. Check off-state leakage and back-power on hardware.

Use the [bench procedure](../hardware/controller_pcb/commissioning/power_logger/README.md)
to capture UART samples and rerun the load model with measured source
droop. U15 is independent of the U13 comparator and U14 latch. Its
sequential conversions can miss brief interruptions. Retain independent
scope triggers for startup, surges, dips and fan safety tests.

## ESP32-S3 port

U1 is the ESP32-S3-MINI-1-N4R2 (4 MB flash, 2 MB PSRAM). Keep the antenna
end clear through all copper layers and free of nearby magnetic and metal
fasteners. The module ends flush with the PCB. FR4 remains below its
antenna, the Wing PCB is about 14.27 mm away and a steel mounting surface
is only 8.50 mm away with the standard base. These fall short of
[Espressif's placement and clearance guidance](https://docs.espressif.com/projects/esp-hardware-design-guidelines/en/latest/esp32s3/pcb-layout-design.html).
Compare the standard base and an [empty deep back on steel](../hardware/controller_pcb/README.md#mounting-and-radio-clearance).
Only the latter provides 23.00 mm to the wall. Qualify the complete radio
installation, including the housing, display, cables and actual mounting.

Choose the flash layout, recovery path and two update slots at
the first wired flash. Use a separate target. The existing Feather code
holds GPIO17 high as a spare, and the
[compile-time guard](../firmware/arduino/src/feather_target.h) blocks that
image and the analyzer replay on the S3.

| Connection | GPIO | Initial state and notes |
| --- | --- | --- |
| Fan hold, clock, PWM | 7, 6, 17 | Low first, throughout reset and until qualified |
| Arm feedback | 18 | TP9, pulled-up input. High means disarmed |
| Charge request | 16 | Low inhibits charging, high requests it via Q3 |
| Fan rail, reservoir, battery | 1, 2, 10 | ADC1, each divided by two. The battery divider is 1 MΩ per leg |
| Pack temperature | 5 | ADC1 with R42 10 kΩ to 3V3 and C29 100 nF |
| USB VBUS valid, D−, D+ | 4, 19, 20 | Active high sense, native device pair |
| I²C SDA, SCL | 38, 39 | Set explicitly. R12/R13 are 4.7 kΩ |
| SPI MOSI, SCK, MISO | 11, 12, 13 | J4 pins 12, 11 and 13 respectively |
| Display DC, CS | 33, 34 | J5 pins 7, 8. Set CS high before SPI |
| SRAM CS, SD CS | 48, 35 | J5 pins 9, 10. Both high before SPI |
| Wing D11, D12 | 47, 21 | Reserved on J5 pins 6, 5. Leave high impedance |
| AUTO/MAN, −, +, OFF | 36, 37, 40, 41 | Active low. Pull up, debounce, require release |
| Fan LED red, green, blue | 42, 14, 15 | Common anode, drive low to light |
| Air LED red, green | 9, 8 | Common anode. Blue disconnected |
| SW5, SW6 | EN, 0 | Hardware RESET and BOOT |
| UART0 TX, RX | 43, 44 | Test pads only |

J4 pin 1 is EN, pin 2 is 3V3 and pin 4 is ground. Keep all four factory
bridges H (SD), I (SRAM), J (display select) and K (DC) on the
[Wing](https://learn.adafruit.com/adafruit-2-13-eink-display-breakouts-and-featherwings/pinouts).
Display busy and dedicated reset are unwired. Use bounded refresh times.
J3 is ground, 3V3, SDA, SCL in order. Verify both existing sensor boards
and U6 BME280 (0x77). Check the combined pull-ups, rise time on the actual
cable, recovery from a stuck bus and operation with either sensor absent.
Use SHT41 for room temperature. Heat inside the case biases U6.

### Run and recovery rules

- Force GPIO16, GPIO7, GPIO6 and GPIO17 low before bus setup, networking, data
  restoration or display work. On the new target remove the spare-pin
  write. Configure LEDC at zero duty and hold it there for off. Check the
  command at TP5 with an independent instrument before enabling the gate.
  Stop and signal a fault on attach, write, feedback or watchdog failure.
- The [fixture logic](../hardware/controller_pcb/commissioning/rev_d.h)
  requires a good supply for at least three seconds, a released button and
  a **new** press. A fault, OFF request, USB service session, stale sample,
  missed service deadline or interrupted fan rail drops arm first, clears
  the speed and requires a new qualification. Reject retained network
  requests after restart. Never let e-paper or storage work delay OFF.
  The oldest reading must be younger than 250 ms and service must finish
  less than 500 ms after the previous accepted poll. Include GPIO waits
  and feedback in both deadlines. Bound every driver call and test an
  independent watchdog. A stalled driver can prevent a software reset.
- Before arming require TP9 high and the output off. Raise GPIO7, wait
  50 µs, recheck, pulse GPIO6 high once for 10 µs, return it low and wait
  another 50 µs. Require TP9 to have fallen and TP5 to remain low at zero
  duty. Only now allow PWM. These are starting fixture timings. Check that
  signal settling and setup/hold margins are adequate on the physical unit.
- Monitor TP9 and the fan rail throughout operation. If either becomes
  invalid, lower GPIO7 first, then GPIO6 and PWM. U13 can clear the gate
  between samples even when the MCU is asleep. Verify by interrupting J1
  while the S3 stays powered. Vary depth, length, load, duty and phase,
  including a held-high GPIO7 and a stopped clock. TP9 must stay high
  after a detected loss until a fresh arm sequence. Reject any repeated
  command on power return. No comparator responds to arbitrarily short
  dips. Establish the minimum captured outage on the assembled circuit.
  The fixture's `power_interrupted()` requires an independently latched
  J1 event. While disarmed TP9 is already high. The R19/R20/C16 ADC
  filter has a nominal 5 ms time constant and can miss a much shorter
  interruption. Neither signal proves uninterrupted power during qualification.
- Calibrate ADC gain, reference and loading. Check settled readings against
  the pads across temperature. A charged C24 can imitate a battery. A
  charged reservoir can imitate an external source. Require separate
  confirmation of pack presence, source capability and fault history.
- Bring up Wi-Fi only after the reservoir has margin under load. Start
  evaluation near 4.2 V, at reduced CPU speed with radio power saving.
  Measure actual available power. Pause writes and updates if power falls
  outside the proven window. Avoid simultaneous flash, SD and display
  peaks. Prove recovery from power loss in each operation. Use the
  [battery-free load studies](../hardware/controller_pcb/studies/README.md)
  to choose test waveforms. Check U4 turn-on and the first rise of 3V3
  separately. Never defer the initial charger inhibit or first U9 write
  while waiting for a radio power budget.
- Use the FAN light for commanded state and faults. No tachometer confirms
  rotation. Use the AIR light for the existing air-quality bands and leave
  it dark while warming up or missing. Confirm dimming, immediate button
  feedback and consistency with local, web and MQTT commands. Report
  measured battery voltage and presence separately. There is no fuel gauge.

## Optional pack commissioning

The [BQ25186](https://www.ti.com/lit/ds/symlink/bq25186.pdf) at 0x6A is
always fitted. Start with no cell. A later build can use a protected
single-cell 4.2 V Li-ion pack only after its supplier limits, protection,
polarity, thermal response, insulation and mechanical envelope have been
established. Do fault tests with a battery simulator and independent
current measurements. A 4.00 V target leaves voltage headroom. It cannot
replace independent pack protection or a verified charger shutdown.

**The hardware inhibit is active without 3V3.** R41 holds the gate of Q3
low. R26 from V_RES and R46 to ground bias CHG_OFF high when IN is
available. GPIO16 high turns Q3 on and pulls /CE low. Stopping means
**GPIO16 low first**. Never wait for I²C recovery to assert the inhibit.
Scope TP14, IN, SYS, VBAT and actual pack current. A disabled charger can
still draw from the pack to supplement a weak source.

### Two independent temperature readings

Use two [Vishay NTCLE203E3103FB0](https://www.vishay.com/docs/29048/ntcle203.pdf)
10 kΩ ±1%, B3977 ±0.75% probes, both in thermal contact with the insulated
pack surface. J7.1 goes to TS/MR, J7.2 is common ground, J7.3 goes to GPIO5.
Fit 120 kΩ ±1% across **only the TS probe** in the insulated harness.
Apply strain relief and allow for adhesive and insulation. Leave the
independent ADC probe unshunted. Check its ratiometric conversion using
the measured 3V3 and R42. Reject disconnected, shorted, detached,
unsettled or inconsistent readings.

The [calculation](../hardware/controller_pcb/tests/board_contract.py)
uses both a simple beta fit and a
[3977 K material curve](https://www.vishay.com/docs/29049/ntcle100.pdf).
For 36.5–39.5 µA TS bias and the configured limits, the approximate trip
envelopes are 1.7–7.4 °C cold and 38.2–44.1 °C hot. These are sensitivity
estimates. Verify the completed TS branch exceeds 23.56 kΩ at 0 °C and
is below 4.43 kΩ at 45 °C, including measurement uncertainty. Check the
actual entry and recovery temperatures, lag and cell-to-probe gradients.
The independent software window is **15–35 °C**. Narrow it if required
by the selected cell. Prove the hardware inhibits current even with a
stalled MCU. Never infer pack temperature from the room or controller.

### Charger transaction order

These hex bytes implement the attended
[commissioning state machine](../hardware/controller_pcb/commissioning/rev_d.h).
The host test supplies the clock, bus, independent supervision and simulated
measurements. It cannot operate hardware. A board adapter must supply
bounded I²C transactions, calibrated sampling, a persistent single-use
operator permit and an independently tested watchdog that forces GPIO16
low within one second.

1. At every boot, including the empty board, drive GPIO16 low and make
   **0x0A ← 0x40** the first charger write. TI's SYS_REG heading gives a
   reset value of 0x42 while the bit table shows bit 1 clear. Capture the
   actual power-on state on an isolated fixture. Account for a possible
   plug-in reset before software can reach U9.
2. Preserve STAT1 (0x01), FLAG0 (0x02) and STAT0 (0x00) in that order.
   Some bits clear on read. Latch a safety timer fault even if a later read
   is clean. On the empty board expect an open TS and no usable battery.
   Reject an active fault, a failed transaction or inconsistent state. A
   report of constant-current or constant-voltage charging while /CE is
   high is a fault, including after CHG_DIS is cleared in step 5.
   On the empty fixture require good input power and no active input
   limit or thermal regulation. Reject thermal, overvoltage, overcurrent
   and safety timer flags. Preserve any earlier input limiting during
   the ramp in the log. Physically verify the empty connectors.
3. Keep /CE high. Stage the following bytes and read every setting back.
   Reject mismatches. Never automatically rewrite a lost limit while
   charging.

| Register | Hex value | Intent |
| --- | --- | --- |
| 0x0A SYS_REG | 40 | First write. SYS 4.5 V, normal path, VDPPM active, plug watchdog disarmed |
| 0x04 ICHG_CTRL | A0 | 50 mA configured with charging disabled |
| 0x09 SHIP_RST | 00 | No push-button or long-press action on the probe |
| 0x03 VBAT_CTRL | 32 | 4.00 V target |
| 0x05 CHARGECTRL0 | 20 | 10% termination, tracking VINDPM, thermal regulation on |
| 0x06 CHARGECTRL1 | 56 | 1 A battery overcurrent setting and 3.0 V falling UVLO. Confirm both against protection limits |
| 0x08 TMR_ILIM | 4D | 500 mA charger input limit. U2 still limits the upstream source |
| 0x0B TS_CONTROL | E0 | Nominal 5 °C cold and 45 °C hot, cool and warm behavior enabled |
| 0x07 IC_CTRL | AB | TS automatic, 3.0 V precharge boundary, 0.2 V recharge delta, 12 h timer with no doubling, register-reset watchdog disabled |

4. Require explicit pack approval, confirmed external input and headroom,
   stable rails, both probes valid, no service operation, supervision
   proved, V_RES 4.40–5.25 V, settled VBAT ≥3.40 and <4.00 V, STAT0 VIN
   good, TS normal, no limit loop or fault and fresh measurements. Reject
   charge samples aged 250 ms or more. Recheck after preflight, consume
   the independent authorization once, then check again before enabling.
   A reset must not restore a spent permit.
5. Only then write **0x04 ← 0x20**, which clears CHG_DIS. Verify settings,
   status and sample freshness again. Set GPIO16 high **last**. Cut
   it immediately if the sample expired during that operation. Check
   early enough to complete each poll in less than 500 ms since the last
   completed one. While GPIO16 is high the adapter must bound every read,
   including retries, by the time left to the earliest of sample expiry,
   service deadline and 12-hour limit. Check the clock again after every
   transfer. A stalled CPU or a driver that ignores its timeout still
   requires independent watchdog inhibition. A charger reset may restore
   a 4.2 V target.
6. On loss of any prerequisite, time limit, bus error, readback mismatch,
   source loss or fault, drive GPIO16 low immediately, then attempt
   0x04 ← 0xA0. Read it and the remaining settings back even on a normal
   stop. Before recording a manual stop, completion or voltage cutoff,
   take a fresh status snapshot with the gate low. Latch a fault on
   any failed inhibit, mismatch or continued charging indication.
   Preserve the first fault snapshot on subsequent stops. At 4.00 V
   drive GPIO16 low **before any further bus access**, then check for
   remaining charger faults with the gate off. Above 4.05 V latch a
   fault. During normal polling cut the gate on the first fault or on
   CHG_STAT = 11, which can also mean host-disabled. No
   automatic rearm, trickle maintenance or retry. A 700 mAh refill at
   50 mA would take at least 14 hours. A 12-hour timeout requires
   investigation even if the pack is still low.

   The fixture records an ADC stop as `VoltageLimit` unless a fault is
   observed. A /CE transition can clear the safety timer indication
   ([TI §6.3.8.7 and table 6-11](https://www.ti.com/lit/ds/symlink/bq25186.pdf#page=30)).
   U9 /INT is unconnected. A clean status read after inhibition cannot
   exclude a simultaneous timeout. Preserve the current and /CE traces.
   Both `VoltageLimit` and `Finished` block another start. Neither is
   proof that a cell reached a full charge.
7. On backup alone shed loads before 3.4 V, inhibit charging and writes
   and verify the shutdown path independently. In SHIP_RST, 0x20 requests
   shutdown and 0x40 requests ship mode. Confirm IN has actually fallen
   below 1.09 V and measure SYS collapse and residual battery current
   before relying on either. The reservoir can hold IN up. No autonomous
   ship, shutdown or reboot policy is implemented here.

## Evidence and physical acceptance

The [release process](../hardware/controller_pcb/README.md#regenerating-and-verifying)
checks exported copper, hole sizes and positions, solder mask, paste, assembly
locations and electrical connectivity. The Rev D order contains 117 placements
across 49 catalogue numbers. An independent comparison with the
[EasyEDA component library](https://easyeda.com/) covered 423 pad centres
on 116 placements, including all eight U14 and all eight U15 pads. The largest centre
difference was 0.234 mm at U6. The two library rows differ symmetrically.
The actual controller pads match [Bosch figure 21](https://www.bosch-sensortec.com/media/boschsensortec/downloads/datasheets/bst-bme280-ds002.pdf#page=43)
with 0.50 × 0.35 mm lands at 0.65 mm pitch, 1.025 mm either side of
the package centre. Keep the package centred. Check pin 1, mask registration,
land overlap and orientation on the assembler proof. Review the duplicate
connector grounds, stacked USB contacts and switch terminal groups by function.

The [TI DCN drawing](https://www.ti.com/lit/ds/symlink/ina219.pdf#page=37)
specifies eight 0.45 × 1.10 mm lands at 0.65 mm pitch with 2.60 mm
between rows. The [local footprint](../hardware/controller_pcb/fanctl.pretty/SOT-23-8_TI_DCN.kicad_mod)
uses those dimensions. The largest centre difference to the
[part library](https://jlcpcb.com/partdetail/TexasInstruments-INA219BIDCNR/C962069)
was 0.074 mm after the placement correction.

L1 had no usable library pad set. The [Cenker A6 series drawing](https://datasheet.lcsc.com/datasheet/pdf/3cb2191996ac7fbbfc9ea7fec95a0606.pdf#page=2)
includes CKCS4020-1.5uH/N. Its CKCS4020 row specifies a 1.00 mm gap
between two 1.70 × 3.70 mm lands. The [older sheet attached to C5120871](https://datasheet.lcsc.com/datasheet/pdf/aef54652dd45bb3b7212064007ae4354.pdf?productCode=C5120871#page=2)
shows 1.30 mm wide lands with a 1.40 mm gap. Both use 2.70 mm centres.
Rev D uses A6 for C5120871. The
[order tests](../hardware/controller_pcb/tests/order_files.py) compare
the L1, U6 and U15 copper, mask and stencil dimensions and offsets against
these drawings relative to the actual placement centres.

The release checks on the saved route found no ERC or DRC violations,
unconnected pads, footprint errors or excluded checks. The plotted order
has 118 nets, 455 logical pins, 312 plated holes or slots and eight
non-plated holes. The narrowest copper ring measured around a plated
opening across the four layers was 0.149 mm. The order check requires
at least 0.100 mm, including at both ends of each slot. It also checks
the layer, polarity and hole plating labels inside the order ZIP.
The checker matches 488 front mask, 55 rear mask and
428 front paste flashes, including stacked J2 contacts and 12 unnumbered
stencil windows at U2, U3 and U9. The back stencil is empty.
Minimum measured spacings are 0.150 mm between mask
openings, 0.150 mm between paste apertures and 0.301 mm from copper to
the nominal outline. Confirm the edge process and tolerances on the panel.

All ten print meshes passed the solid checks. The eight PA12 meshes
also passed a sampled thin-wall check. The reimported standard assembly
contained 288 solids and each deep assembly contained 295, including the
inert gauge and probe envelopes. All matched their tested positions and
dimensions. The [fit sheet](../hardware/controller_pcb/fab/fit_check.pdf)
is the next check on the **actual** display, screw threads, plugs and prints.

The [ngspice study](../hardware/controller_pcb/tests/power.py) screens 486
cold insertions, 243 J1 insertions with U15 powered, 972 brief faults
and 243 delayed USB enables at 4.75,
5.00 and 5.25 V. It also covers 36 service discharges. The largest
predicted U2 input was 4.96 V. At the connectors,
the models reached 6.00 V on a J1 fault and 5.74 V on J2 insertion. Ideal
source insertion peaks were 4.09 A for J1 and 2.20 A for J2, ahead of the
current limiter. The corresponding R38 and R39 peak powers reached 16.77
and 10.64 W, with up to 267 and 64 µJ respectively over the 155 µs
insertion windows. R34 peaked at 12.47 W during a fault and absorbed up
to 99 µJ during insertion. The longest USB switch ramp test deposited up
to 515 µJ in R39 over 7 ms, with peak power below 0.21 W.

U15 input pins reached 6.00 V to ground and 4.095 V differential across
the tested transients. Both fall within the data sheet's absolute limits
in this model. The differential spike is well beyond the **0.320 V
measurement range**. The decks include input bias and the sense resistors.
They do not establish survivability under ESD or capture real cable ringing.
Verify the pulses with a differential probe.

Use the specified [CRCW-HP e3 parts](https://www.vishay.com/docs/20043/crcwhpe3.pdf#page=5).
For a conservative screen, compare each peak as if sustained for the
whole interval. The test limits of 20 W for 155 µs and 1 W for 7 ms
are below the continuous pulse curves for both sizes. Check pulse voltage,
repetition, average power, film temperature and source foldback on the
assembled board. The full 0.75 W rating of the 1206 size depends on a
thermal resistance of at most 110 K/W. Verify the pad and heat paths with
the assembler before relying on that rating.

The simulation uses cable R/L, capacitance ranges and a linearized switch
ramp. It omits source control loops, bounce, real switching dynamics, ESD
and thermal behavior. On the old single-resistor discharge, 12 of 18
cases reversed a can before the stack reached 0.50 V. Individual bleeds
gave zero reversals in the 18 corresponding cases to 0.10 V per can.

Proceed only after recording the following results on the intended parts.

| Stage | Required evidence |
| --- | --- |
| Before order | Measured Wing stack, no interference or bow, contact engagement and free SD travel. Loaded fan rail and real plug verified. Assembler approves stack, routed panel, stencil, part identities, rotations and exposed-pad inspection |
| No pack, protected fixture | Cold and warm startup, short and open faults, independent rail readings, no dead-port backfeed and source-current measurements. Check C20 and C21 individually. Confirm no reboot loop through Wi-Fi transmit, refresh, SD writes and updates |
| Service and radio | Both cable orientations and current advertisements, default-current rejection, data transfer, reconnect and recovery. Sensor bus faults and watchdog reset. Steel mounting, vents, light leakage, switch return, cable retention, USB and antenna performance |
| Fan release | TP5 low on cold and warm reset, programming, stuck key, failed PWM, watchdog expiry, brownout and power return at all tested phases. Only explicit rearm allows drive. Confirm stop and all speeds with a supervised real fan last |
| Simulator only | No charge on boot, bad polarity check, no pack, missing NTC, broken harness, denied permit, open U9 input, stuck I²C, register reset, stall, overtemperature, cold, source loss and 12 h timeout. Verify current, termination, no unintended restart, no bypass and shutdown current |
| Protected cell | Exact supplier limits, protection circuit and probe calibration accepted. Inert fit and wire routing verified at maximum tolerances. Record thermal and electrical data on a supervised prototype before considering unattended operation |

A passing design check cannot establish a physical result in this table.
Do not order the production panel, install a unit or connect a live pack on
the strength of the CAD or simulations alone.
