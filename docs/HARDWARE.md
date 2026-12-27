# Hardware & Wiring

Everything physical about this build, validated against the live rig on
2026-08-05 (fw 1.12.0). Enough detail to rebuild it from parts or extend it
without re-deriving anything. Protocol internals live in
[fan_protocol/PROTOCOL.md](fan_protocol/PROTOCOL.md).

## What's installed

| Part | Exact item | Notes |
|---|---|---|
| Fan | **iLiving ILG8SF12V-DC** 12" shutter exhaust fan | 12 V DC motor; ships with a wall controller; speeds 0–12 |
| Controller link | USB-A **connectors**, not USB | 5 V power + PWM on D+; see below |
| MCU | **Adafruit Feather ESP32-S2** (`featheresp32-s2`) | USB-C, onboard 1S LiPo charger |
| Display | Adafruit **2.13" tricolor eInk FeatherWing**, SSD1680, 250×122 | stacked on the Feather; has microSD + SRAM slots. Confirmed tricolor 2026-08-12: the glass shows the red plane |
| Climate sensor | **BME280** (I2C `0x77`, falls back `0x76`) | temp / RH / pressure |
| Air sensors | **SHT41** (I2C `0x44`) and **SGP41** (I2C `0x59`), on a STEMMA QT cable | temp / RH, and VOC / NOx; added 2026-08-13 |
| Fuel gauge | **LC709203F variant** at I2C `0x0B` | IC version reads `0x2AFF`, which the Adafruit library **rejects** — firmware uses a raw I2C driver (CRC-8/ATM over the full frame, repeated-start reads mandatory) |
| Battery | **2× 18650, 3200 mAh, in parallel = 6400 mAh (1S)** | gauge APA set to `0x55` for this capacity |
| Level shifter | **BSS138 4-channel** bidirectional breakout | mandatory — the fan line peaks ~4.3 V, not 3.3 V-safe |
| Cable tap | **USB-A screw-terminal breakouts** (male into the controller/fan ports) | no soldering on the fan's own cable |

## The link is not USB

The fan and its wall controller connect with USB-A plugs carrying a
**proprietary link**: the fan **sources 5 V on VBUS** (it powers the wall
controller), and speed is commanded as **PWM on the D+ pin** — period
**9934 µs (~100.7 Hz)**, 13-entry duty table, ~4.3 V peak. D− idles high and
carries nothing. Full decode, captures, and the measured table:
[fan_protocol/PROTOCOL.md](fan_protocol/PROTOCOL.md).

### ⚠️ Iron laws (each one learned the hard way)

1. **Never plug the fan's cable into a computer or hub.** The fan drives 5 V
   *out* on VBUS; a Mac hub logged 127 overcurrent events before we understood.
2. **Never two 5 V sources at once.** The fan's VBUS feeds the Feather's USB
   pin — unhook it before connecting USB-C to a computer, or the rails fight.
3. **The fan's 5 V alone cannot power the Feather** — it browns out in a
   0→1→0 boot loop. The battery is not optional; it buffers the weak rail and
   the fan's 5 V trickle-charges it (observed ~+66 mV/h, 29%→54% in a day).
4. **The PWM pin stays LEDC-owned forever.** Detaching parks the line at
   its last level, which the fan interprets as a speed. "Off" is a flat wave
   transmitted by LEDC, not a released pin.

## System diagram

```mermaid
flowchart LR
    subgraph FAN["iLiving ILG8SF12V-DC fan"]
        FV["VBUS: sources 5V"]
        FD["D+: PWM in"]
        FG["GND"]
    end
    subgraph TAP["USB-A screw breakout"]
        TV["+"]
        TD["D+"]
        TG["-"]
    end
    subgraph SH["BSS138 level shifter"]
        HV["HV ref"]
        HV1["HV1"]
        LV["LV ref"]
        LV1["LV1"]
    end
    subgraph FEATHER["Feather ESP32-S2 stack"]
        USBP["USB pin (5V in, charges battery)"]
        V3["3V"]
        A0["A0 / GPIO18 (LEDC PWM)"]
        GND["GND"]
        EPD["eInk FeatherWing (SPI)"]
        BME["BME280 + LC709203F (I2C)"]
        BATT["2x18650 6400mAh (JST)"]
    end
    FV --- TV
    FD --- TD
    FG --- TG
    TV -->|5V| HV
    TV -->|5V| USBP
    TD --- HV1
    TG --- GND
    V3 --> LV
    A0 --> LV1
    BATT --- FEATHER
```

## Wire-by-wire

Common ground everywhere: fan `−` ↔ breakout `−` ↔ shifter GND (both sides) ↔
Feather GND.

### Feather → shifter (LV, 3.3 V side)

| Feather pin | Shifter pin | Purpose |
|---|---|---|
| `3V` | `LV` | 3.3 V reference for the low side |
| `GND` | `GND` | common ground |
| `A0` (GPIO 18) | `LV1` | **the fan PWM**, driven by the LEDC peripheral |
| `A1` (GPIO 17) | `LV2` | spare; idles HIGH to mimic the real link's idle D− |

### Fan cable → breakout → shifter (HV, ~5 V side)

| Fan wire (breakout terminal) | Goes to | Purpose |
|---|---|---|
| `+` (VBUS — **fan sources 5 V**) | shifter `HV` **and** Feather `USB` pin | HV reference + charges the battery |
| `D+` | shifter `HV1` | the only signal wire |
| `D−` | shifter `HV2` (optional) | unused by the fan; held high via LV2 |
| `−` | common GND | |

### On-stack peripherals (no external wiring)

| Signal | GPIO | Device |
|---|---|---|
| EPD CS | 9 | eInk FeatherWing (SSD1680; busy/reset not wired — library uses timed waits) |
| EPD DC | 10 | eInk FeatherWing |
| SD CS | 5 | FeatherWing microSD slot |
| SRAM CS | 6 | FeatherWing SRAM |
| I2C SDA/SCL | default | BME280 (`0x77`/`0x76`), LC709203F (`0x0B`), SHT41 (`0x44`), SGP41 (`0x59`) |

Text version of the signal path:

```
Fan cable        USB-A breakout      BSS138 shifter          Feather ESP32-S2
=========        ==============      ==============          ================
 VBUS 5V  ────────  +  ──┬─────────── HV (ref)
                         └─────────────────────────────────── USB pin (charge in)
 D+  ─────────────  D+ ────────────── HV1 ◄──► LV1 ────────── A0 / GPIO18 (LEDC)
 D-  ─────────────  D- ────────────── HV2 ◄──► LV2 ────────── A1 / GPIO17 (idle HIGH)
 GND ─────────────  -  ──┬─────────── GND (both sides)
                         └─────────────────────────────────── GND
                                      LV (ref) ◄───────────── 3V
                                                              JST ── 2x18650 (1S, 6400 mAh)
```

## The polarity gotcha (read before changing the duty table)

The wall controller's output measures **active-low** (fan power = LOW
fraction, off = flat HIGH) — that's what PROTOCOL.md documents. But driven
through this rig, **the fan follows the HIGH fraction**: our first deploy
used the controller's polarity verbatim and "off" ran the fan at full blast.
The firmware's `kHighUs[13]` table is therefore the **mirror** of the
captured table, and **off = solid LOW**. Verified across all 13 settings on
the live fan. If a future rig behaves differently, `POST /api/raw?high_pct=N`
transmits an arbitrary HIGH-width for empirical recalibration without
reflashing.

## Power architecture

- The fan's 5 V export → Feather `USB` pin → onboard charger → battery.
  The battery carries all load spikes (WiFi TX) the weak rail can't.
- Deployed configuration: **fan 5 V + battery**. The board runs
  `WiFi.setSleep(false)` for a responsive UI, which kills a lone battery in
  about a day — don't deploy battery-only.
- Bench configuration: **USB-C from computer + battery, fan VBUS
  disconnected** (iron law #2).

## Reading the tape (`/events.log`)

The flight recorder keeps 24 lines in RAM and drains to the card, so every
line has to earn its slot. These are the ones that describe the fan itself;
the rule throughout is **more data per line, never more lines**.

| Line | Cadence | Says |
|---|---|---|
| `fan duty 3439/4096 high_us=8344 pad=84%/6` | every speed change | The duty asked for **and the pad read back one period later** — its own proof the waveform left the chip. At speed 10 a healthy pad is ~84 % with 6 edges per 30 ms; `0%/0` or `100%/0` means the chip stopped driving the line |
| `plug window sp10/~12 pad=84% w=4.3/12.7/45.3 on=8 off=28 new=12 miss=0 cyc=5` | 5 min | Commanded speed / **the speed the draw implies**, the pad, the draw as **min/mean/max** (not one snapshot), polls classed running vs stopped, how many polls carried a *new* meter value (`new` — this measures the METER: a low count means we are oversampling a slow sensor), polls with no reading, confirmed run/stop flips |
| `auto in=81.0 out=71.6 d=+9.4 latch=on dwell=12/30 tgt=10 gas=off` | 5 min, auto only | The whole decision: both temperatures in F, the differential the hysteresis actually compares, the latch, **how much of the 15-minute minimum run has been served**, the target speed, the gas floor |
| `fan pad MISMATCH want=84% got=0% edges=0 high_us=8344` | only when wrong | The chip is not driving what it thinks it is. This one is the difference between "our fault" and "the fan's fault" |
| `plug DISAGREE speed=10 expect=30.2W measured=45.3W(~sp12)` | on the edge | Unchanged except for the tail: the draw now names the speed it looks like |
| `gas boost ON by=nox voc=112 nox=6 floor=6` | on both edges | The gas boost took over, which trigger did it (`nox` exhaust, `voc` bad air), both indices, and the speed it holds |
| `plug CYCLING …` / `plug trace …` / `still cycling …` / `cycling ended …` | per episode | See below |

At 512 KB (about ten days) the file is moved to `/logs/YYYYMMDD.log`, named for
the day it filled up, and a new one started. `GET /api/archive` lists them and
`GET /events.log?part=YYYYMMDD` fetches one; before 1.32.0 only the previous
file was kept, as `/events.old` (`?part=old`).

Two things deliberately do **not** go on the tape:

- **Raw meter samples** — `GET /api/plugtrace` with `X-Fan-Token: …` streams the last 15
  minutes of 15 s polls as `{poll_s, w[], spd[], cls[]}`. A fan can cycle
  faster than one line per five minutes, so the *shape* of an episode cannot
  live in lines; it costs nothing until asked for.
- **A periodic pad all-clear** — the pad is on every duty line and every
  window line already; a "still fine" line every five minutes would spend the
  recorder to say nothing.

And in the history rows (so the charts can show it): `flips`, `w_min`, `w_max`
per 5-minute bucket. The power row shades the min-max band and tints cycling
buckets red — the single `watts` snapshot per bucket is exactly what drew nine
hours of cycling as jitter on 2026-08-20.

### One-minute rows (`/minute.csv?day=YYYYMMDD`)

The five-minute rows are single instants. The card also keeps one row per
minute, one file per local day (`/minute/YYYYMM/YYYYMMDD.csv`, about 150 KB),
built from every one-second reading in it:

- `temp_c`, `rh`, `voc`, `nox` and `watts` each come as average, `_min` and
  `_max`. An empty field means there was no reading, which includes the gas
  sensor's warm-up. The meter is polled every 15 s, so `watts` holds at most
  four different values a minute.
- `seconds` is how many readings the row was built from. About 60 is normal;
  fewer means the loop was busy, serving a download or repainting the panel.
- `speed` and `why` are as of the last second. `why` is one word:

| `why` | The fan is at this speed because |
|---|---|
| `vent` | the garage is warmer than the yard by enough |
| `rest` | it is not |
| `floor` / `start` | the low limit / the start point holds it at rest |
| `nox` / `voc` | the gas boost is running it: exhaust / bad air |
| `hold` | a temperature is missing, so auto keeps the last speed |
| `hand` | somebody set it |
| `raw` / `fault` | a raw duty was sent / the output refused the last command |

Numbers destined for a log line go through `system/fixed_fmt.h`, which clamps
them and formats from integers. That is not fussiness: `%.1f` of a corrupt
reading can be three hundred characters, the recorder truncates at 80 and it
truncates the *tail* — where the counts are. Because the fields are bounded
integers, `-Wformat-truncation` checks "this line fits" at every build.

## When the fan cycles on and off by itself

Seen 2026-08-20: nine hours with the firmware holding speed 10 (zero speed
changes on the tape, across two reboots) while the plug meter read ~4 W most
of the time with bursts at ~45 W -- the *speed-12* level, not speed 10's
30 W. The fan was stopping and restarting every minute or two and ignoring
the duty entirely; the only witness was the meter. It began the moment the
plug was switched back on after being off for two hours, with the Feather
already driving a speed-10 waveform into the unpowered fan.

What the firmware does now (1.21.0, `net/plug_cycle.h`):

- Classes every 15 s meter poll as RUN (>= 65 % of the speed's baseline) or
  STOP (<= 35 %); four confirmed flips inside ten minutes at one held speed
  is **CYCLING**. The tape gets one `plug CYCLING ...` line, a `fan cycling
  pad ...` read-back of the control pad (high % and edges -- a live pad at
  speed 10 is ~84 % / 6 edges per 30 ms; a dead one is 0 or 100 / 0), five
  minutes of per-poll `plug trace` lines, a half-hourly heartbeat, and one
  `cycling ended` line with the totals. The DISAGREE/agree flapping is muted
  while an episode lasts.
- `/api/state` carries `plug.cycling`, `plug.flips`, `plug.expect_w` (what the
  commanded speed *should* draw) and `plug.implied_spd`; the console banner
  and the PLUG status bit say CYCLING; the e-ink banner reads FAN CYCLING;
  the retained MQTT alert is `{"kind":"plug_cycling",...}`.
- Every 5-minute history row records `flips` (CSV column 14), and the power
  chart tints those buckets red, so a bad night is a red block and not the
  jitter the watts snapshot drew on 08-20.

What to try, in order, with the tape open (`/events.log`):

1. Read the `cycling pad` line. Pad dead (0/100 %, no edges) = the chip
   stopped driving the line: reboot the controller. Pad alive = the fan side.
2. Set the fan **OFF** in the console (the line goes solid LOW), power-cycle
   the fan at the plug, wait for the fan's own controller to come up, then set
   the speed. A fan that is powered up while the line already carries a duty
   is the one sequence the original wall controller (powered BY the fan) can
   never produce, and it is the sequence the 08-20 episode started with.
3. If it returns: reseat the USB-A cable at the fan port, check the shifter's
   HV supply and ground, and measure the duty on the pad (`/api/pinprobe`).

Blind spot: the meter reports an average, so a fan cycling faster than the
meter's window (a few seconds on, a few off) reads as a steady mid-band draw
and the profile cannot see it. That case still shows as a plain DISAGREE.

## Reproducing the decode (if a new fan/firmware revision appears)

1. Power the wall controller from a bench 5 V USB source into its **fan 1**
   port (the controller runs its full UI with no fan attached).
2. Male USB-A screw breakout in **fan 2**; logic analyzer (24 MHz fx2lafw,
   sigrok/PulseView) GND→`−`, CH1→`D+`, CH2→`D−`, CH3→`+`; 1 MHz sampling.
3. Step the controller 0→12, capture ~1 s per setting
   (`docs/fan_protocol/captures/`, decoded by `analyze.py`).
4. **Rehearse before fan contact**: transmit the table from the ESP32 into
   the analyzer (`feather_esp32s2_fan_rehearsal` env) and diff against the
   captures. Our rehearsal matched all 12 widths with 0 µs error.
5. Only then wire the fan, and expect to re-check polarity (see gotcha).

## Bench/decode shopping list (~$53 total, 2026-08-02)

- Zovfam USB-A screw-terminal breakout (4-pack, male + female)
- HiLetgo 24 MHz 8-ch logic analyzer (fx2lafw-compatible, PulseView/sigrok)
- Goupchn test hook clips
- BSS138 4-channel level shifter breakouts
- ELEGOO dupont jumper set

## Firmware/service quick reference

| Thing | Value |
|---|---|
| Build env | `feather_esp32s2_fan_controller` (PlatformIO, Arduino core) |
| PWM engine | ESP32 LEDC: `ledcAttach(18, 100, 12)` + `ledcWrite` — hardware-looped, keeps transmitting through flash writes. Replaced RMT 2026-08-13: `rmtWriteLooping` reported success while `/api/pinprobe` showed the pad stuck LOW; the waveform never left the chip |
| Web UI / API | `http://garage-fan.local/` (port 80), SSE live-push on port 8081 |
| MQTT | broker `10.27.27.27:1883` (Home Assistant box) — `garage/fan/set·state·availability`, `garage/climate` |
| OTA | `POST /update` with `X-Fan-Token: …` → inactive A/B slot (2×1408 K + TinyUF2 factory); image confirms on first broker connect, 3 broker-less boots auto-roll back |
| Serial gotcha | ESP32-S2 USB-CDC drops output with no DTR listener — a "silent" board is usually fine; check `garage-fan.local`/ARP instead |
| Credentials | WiFi/MQTT come from a gitignored `.env` at repo root → `generated_config.h` (a fresh clone builds with empty creds — fill `.env` first) |
