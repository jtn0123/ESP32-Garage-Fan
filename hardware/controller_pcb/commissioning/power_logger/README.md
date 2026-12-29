# Rev D cable power logger

**Bench only.** This is a separate ESP32-S3 diagnostic for the unbuilt
Rev D controller. It runs without a fan, battery, display or external
sensors. The installed Feather S2 lacks this measurement circuit. Keep its
firmware and USB connections separate.

## What it can tell us

U15 measures the voltage after R38 and the difference across R38. The logger
uses those readings to estimate the incoming voltage, current and power.
A falling input voltage as current rises can show how much the source and
cable sag together. TP3 gives a separate view of the stored energy supply.

| Reading | Meaning |
| --- | --- |
| `bus_mv` | Millivolts at U15 IN−, near TP4 after R38 |
| `shunt_uv` | Signed microvolts across R38, positive towards the controller |
| `j1_uv` | Estimated microvolts on the J1 side of R38, bus plus shunt |
| `r38_ua` | Signed microamps through nominal 1 Ω R38, numerically equal to shunt µV |
| `feed_uw` | Estimated input microwatts for this branch, J1 volts × R38 amps |
| `tp3_mv` | Approximate reservoir millivolts, twice the GPIO2 ADC reading |
| `tp4_adc_mv` | Second reading of TP4 in millivolts, twice the GPIO1 ADC reading |

This excludes the raw input divider, D− pull-up, U8 and the positive sense
lead. It includes the drops and loads **after** the pickup, including
capacitor charging. A bench supply, smart plug and 3V3 probe each measure
a different quantity. U15 cannot measure battery current or J2 input power.

The two dividers have nominal 5 ms filters. Check each against a meter. The
logger rejects [saturation](https://docs.espressif.com/projects/arduino-esp32/en/latest/api/adc.html)
at 3.1 V on either ADC and a zero reading on the powered reservoir. TP4 can
legitimately reach zero when the source disappears. The logger checks the
[ADC conversion](https://docs.espressif.com/projects/esp-idf/en/v5.5.1/esp32s3/api-reference/peripherals/adc_oneshot.html)
and [calibration](https://docs.espressif.com/projects/esp-idf/en/v5.5.1/esp32s3/api-reference/peripherals/adc_calibration.html)
results separately so a driver error cannot appear as loss of the source.
Record any disagreement with U15. During a fast change the filtered GPIO1
voltage can lag behind.

The [INA219B data sheet](https://www.ti.com/lit/ds/symlink/ina219.pdf)
specifies separate shunt and bus conversions. Each takes about 0.53 ms in
this mode. Rapid changes can skew their sum and product. ADC code sizes
are not accuracy claims. At 5 V the bus measurement alone has up to 25 mV
specified error at room temperature. Include the 1% shunt, the two 10 Ω
input drops, gain, temperature and board traces in the error budget.
At ±320 mV the useful current range ends near ±320 mA. Inrush can exceed
that range or precede CPU startup. Use an independent differential probe,
current measurement and scope trigger for fast events. A good sample cannot
establish uninterrupted power or qualify the fan latch.

## Run on the fixture

1. Complete [initial power checks](../../README.md#first-power-and-service).
   Build only this target from the repository root. The module has 4 MB
   flash. The dev kit definition supplies the S3 toolchain and generic pins.
   The project overrides the flash size and partitions.

   ```sh
   pio run -d hardware/controller_pcb/commissioning/power_logger -e rev_d_power_logger
   ```

2. Follow the board service procedure for programming through J2 with J1
   disconnected. Power down and [discharge both cans](../../README.md#discharge-before-handling)
   before changing connections. Leave J2, J3, J6 and J7 empty for the run.
   Supply J1 from the current-limited fixture. Keep the real fan disconnected.
   Never plug the fan lead into computer USB.
3. Capture UART0 TX at TP7 with an isolated 3.3 V receiver, referenced on
   the board side to TP1. Connect only the receiver input and its reference.
   Do not drive TP8, supply the controller from the receiver, or attach a
   second power source. Use 115200 baud, 8N1. Start capture before power-up.
   Save plain CSV without terminal timestamps. Keep a separate file per boot.
4. Verify GPIO16, 7, 6 and 17 low, TP9 high and the output inactive. The
   logger runs the [no-cell charger setup](../rev_d.h) before reading U15.
   Check TP14 independently. At boot require good charger input power and
   no active regulation limit. A failed setup, USB-valid indication or lost
   disarmed feedback latches a fixture error until restart. A disconnected
   J2 is still required even if the comparator reads low.
5. Compare TP4, both ends of R38, TP3 and reference current at several
   steady loads. Capture any start failures separately. A known zero-load
   shunt offset requires an independent reference. The board at idle still
   draws current. Save the calibrated shunt value, ambient temperature,
   source, cable and fixture settings in the [bench record](../../bench_record.md).

The logger starts a fresh pair about every 20 ms. `rev_d_seq` counts
attempts, `t_us` is the start time since boot and `elapsed_us` includes
the ADC read. Only status **0** has measurements. Codes 1–7 mean bus
failure, unexpected configuration, late sample, conversion incomplete,
overflow, outside range and fixture failure respectively. Code **8** means
an ADC read or calibration failed or a raw 12-bit channel clipped at 4095.
Gaps stay visible. Save all fault rows and the first line of charger flags.
No command or authorization depends on the monitor.

## Use a real trace

Run from the repository root with Python 3.11 or newer. Replace the path
with the local capture. No log is uploaded.

```sh
cd hardware/controller_pcb
python3 studies/monitor_trace.py /path/to/capture.csv
python3 studies/monitor_trace.py /path/to/capture.csv --fit-source
python3 studies/monitor_trace.py /path/to/capture.csv --fit-source --validate-on /path/to/repeat.csv
```

The first command reports sample extrema, failed or missed readings,
reverse current and excursions outside the design targets. Use
`--shunt-ohm` and `--zero-uv` for independently measured corrections.
The CSV retains the original nominal numbers for consistency checks.

Use the fit only for one unchanged source, cable and temperature. The
current variation must come from changes in demand. Changing the source
voltage during the run invalidates the fit. Leave the cable fixed and
look for the transition from reservoir charging to steady draw. If there
is too little variation, keep the original sensitivity sweep.

The importer requires a contiguous capture with no faults and readings
inside the electrical study window. It checks every five consecutive
samples for at most 2 mA and 10 mV of variation, advancing one row at a
time. It assigns each steady window to the nearest 10 mA band, rounding
ties up. At least four bands and a 50 mA span are required.
A median difference over 150 mV between the
two TP4 readings on any steady window blocks fitting. The importer fits
a line through band medians, rejects a rising voltage with load, an intercept outside 4.20–5.25 V or a residual
above 20 mV, and reruns the [load scenarios](../../studies/README.md#repeated-bursts)
with that source and shunt. These criteria screen the trace for obvious
problems. They are engineering choices, not component guarantees.
A source below the 4.75 V design target still gets a fit. Its predictions
report `input_outside_target`, `no_start` or `no_margin` where they apply.

For the strongest check, repeat on the same fixture. `--validate-on` uses
the original line to predict that second run. It rejects duplicate
measurement sequences even if timestamps change or one file ends earlier.
This check alone cannot establish that two captures are independent.
Preserve the original files from separate starts. An error over 20 mV on
a steady window or less than 50 mA of overlap also blocks validation.
Coverage is restricted to the range common to both captures.

Read `stressed_case` for the detailed low-efficiency, high-loss example.
The `conditional_sweep` section replaces the three assumed source voltages
with the measured line and retains all 108 combinations of other parts
and losses per schedule. Each case is counted once.

| Result | Meaning |
| --- | --- |
| `no_margin` | The modeled supply could not meet the start condition. |
| `input_limit`, `input_management` | The calculation stopped at a current or voltage boundary. |
| `extrapolated` | The load completed but went outside the observed current range. |
| `input_outside_target` | The model completed inside the observed range but predicted a low input rail. |
| `inside_screen` | The modeled load stayed inside the current range, rail targets and U9 limits. |

`load_in_fit_range` only covers the requested workload after the start
condition. It cannot validate startup, inrush or foldback. Even a good
fit is a sensitivity study. Check the TP3 minimum, available current,
source limiting, temperature drift and non-linear cable loss against
independent instruments. Use a separate 3V3 measurement to replace the
assumed radio, display and storage loads.
