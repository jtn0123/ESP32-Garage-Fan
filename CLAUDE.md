# ESP32-Garage-Fan

ESP32-S2 Feather replacement for the iLiving ILG8SF12V-DC shutter fan's wall
controller. The deployed Feather uses active-high PWM (solid LOW is off).
The analyzer rehearsal follows the opposite stock controller polarity. See
`docs/HARDWARE.md`. Never connect the fan cable to a computer. It supplies
5 V on a USB-A connector and carries a proprietary fan signal on D+.

## CRITICAL: repository boundary

This repo was derived (with full history) from `jtn0123/ESP32-Temp-Sensor`.
It is a SEPARATE project now.

- **NEVER open pull requests, issues, or comments against
  `jtn0123/ESP32-Temp-Sensor`** or any other repository. All PRs, issues,
  branches, and pushes target `jtn0123/ESP32-Garage-Fan` only.
- If a git remote for ESP32-Temp-Sensor is present locally, it exists only for
  occasional cross-repo feature comparison. Do not push to it, do not open PRs
  against it, do not comment on it.
- The two repos are intentionally similar and will diverge (different device
  UI/UX). Feature pooling between them happens as explicit, human-requested
  compare-and-port tasks — never automatically.

## What matters here

- Active firmware: `firmware/arduino`, envs `feather_esp32s2_fan_controller`
  (the product) and `feather_esp32s2_fan_rehearsal` (logic-analyzer validation).
  Both are in `default_envs`, so a bare `pio run` (and CI) builds them.
- Firmware layout: `src/{config.h,fan,sensors,storage,net,ui,system}/`, one
  concern per module, each owning its statics behind a narrow API (see
  `ota_rollback` for the original pattern). `fan_controller_main.cpp` is a
  ~160-line orchestrator — boot order, loop cadences, and the cross-module
  glue (the fan notify hook, the 5-minute sample fan-out). Do not grow
  globals or handlers back into it; new state belongs in the module that
  owns the concern, and no source file should exceed 500 lines.
- `tests/test_web_contract.py` pins every firmware JSON writer to the
  interfaces in `web/src/types.ts`, wherever the functions live. If you
  rename or add a wire field, change both sides or pytest fails.
- The web console is TypeScript under `web/`. Never hand-edit
  `web/dist/console.html` or `src/generated_page.h`: both are build output.
- Console tests come in two layers. `web/tests/` is jsdom units (`bun run test`).
  `web/e2e/` drives a real browser against `scripts/mock_device.py`, which
  serves `web/dist/console.html` verbatim — so it exercises the bytes that ship
  (`bun run test:e2e`; `bun run check` runs everything). Add a case there for
  any new control: the unit tests stub the API and never click anything, so
  button-to-request wiring is covered nowhere else. Scenario knobs (`/_scen`)
  drive the states hardware rarely reaches; specs that flip them live in
  `e2e/scenarios.spec.ts` and get their own mock process, because the knobs are
  global and would otherwise break whatever runs beside them.
- `tools/fantape` is a host-side Rust CLI that reads `/events.log` and
  `/api/plugtrace` off the device and prints the diagnosis in `docs/HARDWARE.md`
  ("is the fan doing what it was told, and if not, which side is at fault").
  Zero dependencies on purpose; `cargo test` needs no device. It is not on the
  chip and not in the console, so it cannot break either.
- `VERSION` at the repo root is the only firmware version. Do not hardcode one
  in C++ again.
- The whole repo is the fan now. The inherited ESP32-Temp-Sensor room-node
  subsystems — e-ink display firmware, UI-spec codegen, web simulator, device
  manager, icon pipeline, CAD, ESPHome, Rust stub — were deleted in the
  fan-only cleanup. Do not resurrect any of it without an explicit request;
  port from upstream only when explicitly asked.
- Protocol ground truth: `docs/fan_protocol/PROTOCOL.md` + raw `.sr` captures.
  The duty table is measured, not derived — do not "clean it up". There is no
  tach or feedback line: D− was measured idling high, so anything needing RPM
  or stall detection needs new hardware first.
- OTA: POST firmware.bin to `/update` with `X-Fan-Token` (A/B slots; ota_rollback
  confirms an image only after it reaches the MQTT broker).
- WiFi/MQTT credentials come from a gitignored `.env` at repo root via
  `scripts/gen_device_header.py` → `src/generated_config.h`. Fresh clones and
  worktrees without `.env` build with empty credentials — copy `.env` first.
- Bench hardware notes: the fan's 5 V export cannot power the Feather (browns
  out) — deployed board runs on LiPo or USB wall power. ESP32-S2 CDC drops
  serial prints unless a DTR-asserting terminal is attached; a "silent" board
  is usually fine — check mDNS (`garage-fan.local`) or `/api/state` instead.
