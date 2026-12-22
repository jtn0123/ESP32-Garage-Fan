// The wire contract between fan_controller_main.cpp and this page.
//
// Every field here is written by a hand-rolled snprintf on the firmware side.
// There is no schema keeping the two in step, so this file IS the contract:
// if you rename a field in state_json(), rename it here and the compiler will
// find every reader. Before this existed, a renamed field showed up as a
// silent "-" in the UI with no error anywhere.
//
// `| null` is used where the firmware literally emits the JSON token `null`
// (a missing sensor, no outdoor feed, no battery). Optional `?` is used where
// the firmware omits the key entirely.
//
// /api/history used to be the example of that second case: its 7- and 30-day
// responses carried temperature, humidity and pressure only. They now carry
// the same seven series and a real per-row timestamp as the 24 h range, and
// tests/test_web_contract.py::test_history_branches_agree keeps both firmware
// branches emitting the identical set.

/** fan/auto_logic.h::fan_limit_name -- the low limit or the start gate. */
export type AutoLimit = 'floor' | 'start';

/** fan/gas_boost.h::cause -- exhaust, or bad air in general. */
export type GasCause = 'nox' | 'voc';

/** GET /api/state -- also the payload pushed over SSE on port 8081. */
export interface DeviceState {
  actuator_fault?: boolean; // driver rejected a PWM command; no RPM feedback
  speed: number; // 0..12; -1 raw duty, -2 output unknown after a boot driver failure
  auto: boolean;
  auto_max: number; // speed auto holds above the engage threshold
  auto_min: number; // speed auto rests at once equalised (0 = off)
  on_f: number; // engage differential, degrees F
  off_f: number; // release differential, degrees F
  /**
   * The absolute limits on auto mode, each behind its own switch; the values
   * persist while switched off. Low limit: at or below floor_f the fan rests
   * whatever the differential says. Start gate: auto engages only once the
   * garage reaches start_f. Degrees F.
   */
  floor_on: boolean;
  floor_f: number;
  start_on: boolean;
  start_f: number;
  /**
   * Winter mode (fan/control.h::set_winter): auto with both limits on, from
   * one button. Stays true while the fan is held by hand, when `auto` is false.
   */
  winter: boolean;
  /**
   * Which limit is overriding the differential right now (the latest 30 s
   * auto tick), or null when the differential is deciding -- or auto is off.
   */
  limit: AutoLimit | null;
  outside_f: number | null; // null when the weather poll is missing or stale
  fw: string; // FW_VERSION -- the update check compares exactly this
  slot: string; // "app0" | "app1"
  confirmed: boolean;
  unhealthy_boots: number;
  sensor: boolean; // BME280 answered at boot
  last_reset: string;
  boots: number;
  prev_death: string;
  sd_q: boolean; // card quarantined after a mount crashed a boot
  sd_total_mb: number; // 0 when no card is mounted
  sd_used_mb: number;
  /**
   * Free space, MB. Surfaced because the deployed card sat at 210 MB free of
   * 28887 -- 99.3% full with data this firmware never wrote -- and nothing
   * reported it, so nothing could notice.
   */
  sd_free_mb: number;
  batt: BatteryState | null;
  rssi: number;
  drops: number; // WiFi disconnects since boot -- the flight recorder's counter
  mqtt: boolean;
  uptime_s: number;
  ip: string;
  /**
   * The Tapo watt meter on the fan's supply, polled out of Home Assistant by
   * the firmware (net/plug) -- the fan link's only feedback. Null when no
   * meter is set up, or it has not answered for two minutes; plug_on says which.
   */
  plug: PlugState | null;
  /** A Home Assistant address and token are stored, so the meter is polled. */
  plug_on: boolean;
  /** Gas boost: in auto mode bad air (either index) forces a minimum speed. */
  gas_on: boolean;
  /** The floor speed enforced while either latch holds (1-12). */
  gas_spd: number;
  /** VOC index that latches the boost (release is 100 below). */
  gas_voc: number;
  /** NOx index that latches it: car exhaust. Releases back at normal (1-2). */
  gas_nox: number;
  /** Which trigger is holding the floor right now, or null when neither is. */
  gas_by: GasCause | null;
  /**
   * False for the first 45 minutes or so after a restart, while the sensor's
   * NOx index climbs and falls by itself; the exhaust trigger waits for it.
   * Null when there is no gas sensor answering, so neither trigger can act.
   */
  nox_ready: boolean | null;
  /** Fan watt-hours since local midnight (measured watts when available). */
  wh_today: number;
  /** Electricity price, $/kWh — display math for the cost readouts. */
  cost_kwh: number;
}

export interface PlugState {
  w: number; // measured draw, watts
  v: number | null; // mains voltage; null if HA has no voltage entity
  age_s: number; // seconds since the reading
  /**
   * Does the measured draw agree with the commanded speed?
   * 1 agree, -1 sustained disagreement (the "commanded 0 W but the meter says
   * 40 W" failure that ran the fan for a day, 2026-08-13), 0 cannot say
   * (stale reading, speed changed too recently).
   */
  verdict: -1 | 0 | 1;
  /**
   * The cycling profile (net/plug_cycle.h): the fan is switching itself on
   * and off while ONE speed is held -- four or more confirmed run/stop flips
   * inside ten minutes. Distinct from verdict -1, which is "steadily wrong":
   * on 2026-08-20 the fan cycled all night at a held speed 10 and the verdict
   * only flapped.
   */
  cycling: boolean;
  /** Confirmed run/stop flips inside the last ten minutes; 0 when steady. */
  flips: number;
  /**
   * What the commanded speed SHOULD draw, from the measured baseline table.
   * null while a raw duty is being driven (there is no table entry for it).
   * "45.1 W" means nothing on its own; beside 30.2 it means everything.
   */
  expect_w: number | null;
  /**
   * The speed the measured draw implies, -1 with no reading. The number the
   * 2026-08-20 tape never carried: the fan pulled the speed-12 level all
   * night while every line reported the commanded 10.
   */
  implied_spd: number;
}

export interface BatteryState {
  v: number;
  pct: number | null; // null on the raw-register LC709203F path
  chg: boolean;
  eta_h: number | null; // null while charging or flat
  mvh: number | null; // null until an hour of samples exists
}

/**
 * GET /api/device -- facts that never change while the board is up.
 * Fetched once per page load, deliberately kept out of /api/state so the 15 s
 * poll and every SSE frame stay small.
 */
export interface DeviceInfo {
  id: string;
  host: string;
  repo: string; // "owner/name" on GitHub -- drives the update check
  broker: string; // "host:port", from the NVS-backed creds store
  ssid: string;
  mqtt_user: string; // never the password -- the provisioning form pre-fills from these
  lat: string; // weather coordinates as stored ("" = weather poller off)
  lon: string;
  ha_url: string; // Home Assistant, for the watt meter ("" = no meter). Never the token
  topic_set: string;
  period_us: number; // PWM frame, measured: 9934
  sample_s: number;
  high_us: number[]; // index 0..12, the measured duty table
}

/** GET /api/stats */
export interface Stats {
  run_today_s: number;
  run_total_s: number;
  energy_wh: number;
  /** Watt-hours since local midnight — the day slice of energy_wh. */
  wh_today: number;
  watts_now: number;
  t_min_f: number;
  t_max_f: number;
  t_avg_f: number;
  samples: number; // 0 means the ring is empty; the t_* fields are then 0
}

/** GET /api/sensors -- `ok:false` when the BME280 is missing or the ring is empty. */
export type Sensors =
  | { ok: false }
  | {
      ok: true;
      temp_c: number;
      rh: number;
      /**
       * Barometric pressure from the BME280, which now serves ONLY as the
       * barometer (its thermometer self-heated +5degC whenever the fan
       * rested; the off-board SHT41 is the sole temp/RH source). Null when
       * the barometer is absent or wedged -- pressure is best-effort.
       */
      hpa: number | null;
      /** SGP41 raw ticks, meaningful from the first second; -1 = no sensor. */
      voc_raw: number;
      nox_raw: number;
      /** Sensirion gas indices 1..500; 0 = still warming up, -1 = no sensor. */
      voc: number;
      nox: number;
    };

/**
 * GET /api/boots?days=N -- when the controller restarted, and how the
 * previous life ended.
 *
 * The climate log records samples and therefore cannot record its own
 * absence: a reboot costs 12-16 minutes of rows (mount, SNTP, first sample)
 * and the chart drew an honest gap with no way to say WHY. These marks are
 * what turn that hole into "restarted here (brownout)".
 */
export interface BootMark {
  /** Epoch of the boot itself, reconstructed as sync time minus uptime. */
  ts: number;
  /** The device's lifetime boot counter at that boot. */
  n: number;
  /** How the PREVIOUS life ended: "brownout", "panic", "sw_reset", ... */
  cause: string;
  /** Firmware version that came up at this boot. Absent on rows written
   *  before 1.26.0 -- the chart then falls back to the cause alone. */
  fw?: string;
}

export interface Boots {
  boots: BootMark[];
}

/**
 * The body every endpoint sends with a refusal, 4xx or 5xx. api.ts carries
 * `error` on the ApiFailure it throws, so the page can say why.
 */
export interface ApiError {
  error: string;
}

/**
 * GET /api/history?days=1|7|30|60
 *
 * `days` is REQUIRED and must be exactly 1, 7, 30 or 60; anything else is a 400
 * ApiError. (It used to default to 1, which served RAM-ring data to typo'd
 * queries as if it were the card's -- 2026-08-10.)
 *
 * Every range now returns the SAME shape, all seven series plus a real
 * per-row `ts`. Previously the 7/30-day responses came out of a code path that
 * emitted temperature, humidity and pressure only, with no timestamp at all --
 * so switching the range dropped four of the seven lines and left the chart
 * spacing whatever rows existed evenly across the whole requested window.
 *
 * A range the device cannot answer (card unmounted, clock unsynced) is now a
 * 503 ApiError rather than ring data wearing the requested range's label.
 */
export interface History {
  /**
   * Nominal sample spacing, for gap detection only. `ts` is the authority on
   * where each row actually sits; this used to be days*86400/rows, which
   * inflated by requested_span/actual_span whenever the card held less than
   * the window asked for.
   */
  interval_s: number;
  /** Which store answered: the SD card, or the in-RAM ring (no card yet). */
  source: 'sd' | 'ring';
  /** Epoch seconds per row, oldest first. 0 entries mean SNTP had not synced. */
  ts: number[];
  temp_c: (number | null)[];
  rh: (number | null)[];
  hpa: (number | null)[];
  out_f: (number | null)[]; // -999 sentinel is normalised to null on ingest
  spd: number[];
  batt_v: (number | null)[];
  chg: number[]; // 1 charging, 0 not, -1 no battery
  /** Fan draw measured at the plug; null before the meter existed (pre-1.14.47 rows). */
  watts: (number | null)[];
  /** SGP41 raw ticks -- meaningful from the first sample; null = no sensor / old row. */
  voc_raw: (number | null)[];
  nox_raw: (number | null)[];
  /** Sensirion gas indices 1..500. 0 = the algorithm was still warming up. */
  voc: (number | null)[];
  nox: (number | null)[];
  /**
   * Run/stop flips the plug meter confirmed inside each 5-minute bucket
   * (net/plug_cycle.h). The watts column is one snapshot per bucket and
   * aliases a fan cycling every minute into jitter; this is the count that
   * says it happened. null = no meter, or a row from before 1.21.0.
   */
  flips: (number | null)[];
  /**
   * The lowest and highest draw the meter saw inside each bucket. `watts` is
   * one instant of five minutes; these two are the range, which is what makes
   * a cycling fan legible on the chart instead of a jittery line.
   * null = no meter, or a row from before 1.22.0.
   */
  w_min: (number | null)[];
  w_max: (number | null)[];
}

/**
 * `POST /api/sdpurge` — deleting the card's contents without reformatting.
 *
 * Declared here so the wire-contract test holds this endpoint to the same rule
 * as the rest: the firmware and the console cannot drift apart silently.
 *
 * `complete` is not simply "ok". It means nothing foreign is left, no bound was
 * hit, AND the verification pass actually ran; `note` explains which of those
 * failed. `remaining`/`leftover` name what survived (in practice macOS's
 * `.Spotlight-V100`, which FAT will not remove and re-running cannot fix), and
 * `skipped_dirs` is the walk-queue bound, which is NOT the entry budget.
 */
export interface PurgeResult {
  ok: boolean;
  files: number;
  dirs: number;
  remaining: number;
  skipped_dirs: number;
  /** Entries whose path exceeded the walk's buffer; skipped rather than risked. */
  too_long: number;
  leftover: string;
  free_before_mb: number;
  free_mb: number;
  complete: boolean;
  /** The device reboots after a purge; see handle_sd_purge for why. */
  restarting: boolean;
  note: string;
}

/**
 * `GET /api/display` — the e-ink panel's last frame, for the console's mirror.
 *
 * Two 1-bit planes, base64'd, row-major, MSB first, a set bit meaning ink. This
 * is the firmware's own format, NOT the display driver's: Adafruit_EPD stores
 * its buffer column-major and rotated with per-driver inversion, so decoding
 * that here would make the mirror a re-derivation of a private implementation
 * detail — one that renders something plausible and wrong the first time the
 * driver changes.
 *
 * These are the same bytes that were clocked to the glass, so the picture in
 * the browser cannot drift from the picture on the wall. That is the whole
 * reason this is a framebuffer and not a JS re-implementation of the layout.
 */
export interface DisplayFrame {
  /** False until the panel has painted once; every other field is then empty. */
  ready: boolean;
  w: number;
  h: number;
  /** Bytes per row: (w + 7) / 8. */
  stride: number;
  /**
   * Whether the fitted panel can actually show the red plane.
   *
   * Both the mono and tricolor 2.13" FeatherWings are SSD1680 at 250×122, so
   * the firmware is identical and only the glass differs. Everything red is an
   * accent over information already legible in black, so a mono panel loses
   * decoration and no meaning — but the mirror renders red as grey when this is
   * false, because the point is to show what THIS device displays.
   */
  tricolor: boolean;
  /** Seconds since the last refresh; -1 when it has never painted. */
  age_s: number;
  /** base64 of the black plane. */
  black: string;
  /** base64 of the red plane. Drawn over black; a pixel may be in both. */
  red: string;
}
/** Read-only external monitor response; HTTP 503 whenever status is down. */
export interface Health {
  status: 'up' | 'down';
  mqtt: boolean;
  confirmed: boolean;
  auto: boolean;
  inside_fresh: boolean;
  outside_fresh: boolean;
  power_ok: boolean; // also true with no meter; see power_monitored
  power_monitored: boolean; // false: nothing is checking the fan obeys
  actuator_ok: boolean;
}

/**
 * GET /api/archive -- what the card holds beyond the charts' 60 days. The
 * lists come in the card's own order, not sorted.
 */
export interface Archive {
  /** YYYYMMDD of the oldest one-minute file (/minute.csv?day=), null if none. */
  first_day: string | null;
  /** YYYYMM of every five-minute file (/month.csv?month=). */
  months: string[];
  /** Finished event logs (/events.log?part=): YYYYMMDD, YYYYMMDD-N, or "old". */
  logs: string[];
}
