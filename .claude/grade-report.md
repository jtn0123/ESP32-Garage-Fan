# Codebase Grade Report

**Project:** ESP32-Garage-Fan
**Audited:** 2026-12-21 (commit 85f73a2, VERSION 1.29.0)
**Stack:** C++ firmware (Arduino/PlatformIO on ESP32-S2), strict-TypeScript web console (Bun, esbuild), Python build scripts and mock device, Rust host CLI (`tools/fantape`), GitHub Actions

**Checks behind these grades.** Run on 2026-12-21 and passing: 167 pytest, all 22 native Unity environments, 319 vitest, 282 Playwright, the fantape cargo tests, both firmware builds, ruff, black, mypy, clang-format, clippy, the banned-function check and pip-audit. `bun audit` fails with 15 advisories (F2). cpplint last passed on 2026-12-14; the firmware source has not changed since.

**Not covered.** The physical fan was never contacted, so timing figures are calculated, not measured. The circuit board and case files in `hardware/` were left out. Most high and medium findings, including all of the Top 5, were read a second time against the source. The rest come from a single review with quoted evidence.

## Summary

| ID | Category | Grade | Items |
|----|----------|-------|-------|
| A | Architecture & Design | B+ | 7 |
| B | Backend Quality (firmware) | B | 10 |
| C | Frontend Quality (web console) | B | 8 |
| D | Testing & Reliability | B+ | 6 |
| E | Security | B | 8 |
| F | Dependencies & Tech Currency | B | 4 |
| G | Performance & Scalability | B− | 3 |
| H | Documentation & Onboarding | C+ | 10 |
| I | Developer Experience & Tooling | B | 6 |
| **Overall** | | **B** | **62** |

**Top 5 highest-leverage fixes:** ~~B1~~, ~~B2~~, ~~C1~~, ~~B3~~, ~~D1~~ ✓ all done 2026-12-21 (grades above are from before these fixes)

The August report gave B+ overall. The lower letter mostly reflects a deeper audit of a larger project, not a slide in the code. Documentation is the exception: it has fallen behind the firmware.

## In plain English

**Overall (B):** Read the letters like school grades: A is excellent, B is solid, C works but has real problems, D is poor, and F is broken or risky. This is a well-built, heavily tested project that is safe to keep running. Its weak spots are unusual moments, such as updates, network outages and loose cables, plus instructions that no longer match the fan.

**What each grade means here:**

- **A, Architecture (B+):** The project is divided into sensible parts, with a few places that break its own rules.
- **B, Firmware (B):** The fan's own software is careful day to day, but handles some updates, outages and loose sensors badly.
- **C, Web page (B):** The control page is well made, but it stays silent when a command fails and is hard to use from a keyboard.
- **D, Testing (B+):** Most mistakes are caught automatically. A few important rules are only ever proven on the real fan.
- **E, Security (B):** Strangers on the internet are kept out. Things already on your home network can do more than they should.
- **F, Outside software (B):** The borrowed parts are mostly current, but the exact versions can change without anyone choosing to change them.
- **G, Speed (B−):** Usually quick, but an open web page or a switched-off home server can probably make the fan's controller pause for seconds.
- **H, Instructions (C+):** The hardware guide is excellent in places, but the front page and setup template contain wrong information.
- **I, Working on it (B):** The online checks are excellent. The tools on your own computer do not match them.

**The top 5 fixes, in plain words:**

1. **~~B1~~ ✓ done 2026-12-21:** Installing an official update turns off the power meter, the only way the fan's controller can tell whether the fan is obeying.
2. **~~B2~~ ✓ done 2026-12-21:** If you change the speed while the home message server is down, the fan can jump back to the old speed later.
3. **~~C1~~ ✓ done 2026-12-21:** If you tap a speed and it does not work, the page tells you nothing.
4. **~~B3~~ ✓ done 2026-12-21:** If the temperature sensor drops out for ten seconds, it stays ignored until someone restarts the controller.
5. **~~D1~~ ✓ done 2026-12-21:** The rule for when a remote command turns off automatic mode has broken before, and still has no test.

**Words used in this report:**

- **Admin token:** a password the fan requires for risky actions such as updates.
- **Advisory:** a public notice that a piece of software has a known security problem.
- **API:** the set of web addresses other programs use to read or control the fan.
- **Arduino:** a popular toolkit for programming small devices.
- **aria / role attributes:** hidden labels that tell screen readers what is on a page.
- **Auto mode:** the fan choosing its own speed from the temperatures.
- **Backoff:** waiting longer after each failed attempt instead of retrying at once.
- **Biome:** a tool that checks and tidies web page code.
- **Black:** a tool that formats Python code.
- **BME280:** a sensor chip, used here only for air pressure.
- **Bootloader:** the small built-in program that lets new software be loaded by cable.
- **Broker:** the home message server that passes notes between devices.
- **Bun:** the tool that installs parts for, builds and tests the web page.
- **Canvas:** a drawing area on a web page, used here for charts.
- **Cargo / Clippy:** the build tool and mistake checker for Rust code.
- **Checksum:** a fingerprint of a file, used to spot damage.
- **CI:** automatic checks that run online whenever code changes.
- **clang-format:** a tool that formats C++ code.
- **CodeQL:** GitHub's automatic security scanner for code.
- **Commit:** one saved change in the project's history.
- **Core dump:** a snapshot of the device's memory saved after a crash.
- **Coverage:** a measure of how much code the tests actually run.
- **cpplint:** a style checker for C++ code.
- **Crash breadcrumb:** a short note of what the device was doing just before a crash.
- **CSP (Content Security Policy):** a rule telling the browser what a page may load.
- **CSS:** the code that controls how a web page looks.
- **CSV:** a simple table saved as plain text.
- **Dependabot:** a GitHub robot that suggests updates to outside software.
- **Dependency:** outside software the project relies on.
- **DNS rebinding:** a trick where a hostile website poses as a device on your home network.
- **.env file:** a private file holding passwords and settings for a build.
- **EPD:** the e-paper screen, and the outside software that drives it.
- **ESP32-S2:** the small computer chip that controls the fan.
- **esptool:** a program that loads software onto the chip by cable.
- **Fantape:** this project's own tool for diagnosing fan behaviour from its logs.
- **Firmware:** the software that runs on the fan's controller.
- **Float:** a compact number format that loses small details when values get large.
- **Gitleaks:** a scanner that looks for passwords saved by accident.
- **HA (Home Assistant):** the smart-home hub software in the house.
- **Header file:** a C++ file shared by other files; a "pure" one can be tested without the device.
- **Heap:** the pool of working memory a program borrows from.
- **Hook:** a check that runs automatically before a change is saved.
- **Host header:** the part of a web request naming which site it was meant for.
- **HTML:** the code that makes up a web page.
- **HTTP:** the unencrypted way web pages and devices exchange data.
- **JSON:** a common text format for sending structured data.
- **LEDC / RMT:** two chip features that can generate the fan's control signal; LEDC is the one used.
- **Linter:** a tool that spots likely mistakes and style problems in code.
- **Lock file:** a list of the exact versions of outside software to use.
- **Makefile / make:** a set of short commands for common project jobs.
- **Mock device:** a pretend fan used for testing the web page.
- **MQTT:** the message system home devices use to talk to each other.
- **mypy:** a tool that checks Python code for type mistakes.
- **NVS:** the chip's permanent storage for settings.
- **Origin check:** refusing commands that come from other websites.
- **OTA (over the air):** updating the device over WiFi instead of by cable.
- **Pages (GitHub Pages):** the website where the project's updates are published.
- **pip / pip-audit:** the installer for Python software, and its security checker.
- **PlatformIO:** the tool that builds the firmware.
- **Playwright:** a tool that tests the web page in a real browser.
- **PubSubClient:** the outside software the fan uses to speak MQTT.
- **Pull request:** a proposed change waiting to be accepted.
- **PWM / duty:** a fast on-off signal, and the share of time it is on, which sets fan speed.
- **pytest:** the tool that runs the Python tests.
- **README:** the front-page guide to the project.
- **Retained message:** a message the broker remembers and repeats to devices that reconnect.
- **Rollback:** going back to the previous version if an update fails.
- **Route:** one web address the fan answers.
- **ruff:** a mistake checker for Python code.
- **Rust:** the programming language used for the fantape tool.
- **SD card:** the memory card holding the fan's history.
- **SGP41:** the air-quality sensor.
- **SHA-pinned:** fixed to one exact version that cannot be swapped.
- **shellcheck:** a mistake checker for command scripts.
- **SHT41:** the temperature and humidity sensor.
- **SSE:** a live feed that pushes updates to the web page.
- **SSID:** the name of a WiFi network.
- **State machine:** code that moves through set steps in order.
- **TypeScript:** the programming language used for the web page.
- **undici / vite / source-map-js:** outside software used only while testing the web page.
- **Unity:** the tool that runs the firmware logic tests on a computer.
- **USB:** the cable connection used to load software directly.
- **vitest:** the tool that runs the web page's small tests.
- **Watchdog:** a timer that restarts the device if it freezes.
- **Wh / kWh:** units of electrical energy, as on a power bill.
- **YAML:** a text format for settings files.

---

## A — Architecture & Design — B+

Each part of the firmware owns its own data behind a small interface, and `fan/control.h` knows nothing about the network. The names in the fan's JSON come from one source (`web/src/types.ts` to `scripts/gen_wire_keys.py`), and a test pins them. The grade stops short of A because two decision rules are still buried in network code (see D1 and D2), and the project breaks a few of its own stated rules.

#### A1 — Give the measured watt table one owner and delete the rough estimate
- **Where:** `firmware/arduino/src/fan/control.cpp:267-272`, `firmware/arduino/src/net/plug.cpp:32-33`, `firmware/arduino/src/fan_controller_main.cpp:236-242`, `firmware/arduino/src/net/web_history.cpp:467`, `scripts/mock_state.py:138-141`
- **Layman's term:** When the power meter is unreachable, energy and cost totals can be counted at over double the truth.
- **What's wrong:** `fan::watts()` returns `5 + 100 × (speed/12)³`, which is 105 W at speed 12. The project's own measured table says 44.2 W. The energy total uses the estimate whenever the meter has not answered for 60 seconds, and `/api/stats` always uses it. The mock holds a third, outdated copy.
- **Fix:** Move the 13 values to `fan/power_table.h` and use them in both places. Delete the formula, correct the comment at `fan_controller_main.cpp:236-238`, update the mock, and pin the mock copy in `tests/test_web_contract.py`. Leave `kHighUs` alone.
- **Effort:** S
- **Grade lift:** B+ → A− together with D1 and D2

#### A2 — Send every restart through the one approved function
- **Where:** `firmware/arduino/src/system/reboot.h:2-27`; direct calls at `net/web_ota.cpp:145`, `net/web_maint.cpp:172` and `:303`, `net/web_provision.cpp:65`, `net/wifi_link.cpp:115`
- **Layman's term:** A rule says every restart must record its reason one way, but most restarts skip it.
- **What's wrong:** `reboot.h` calls itself "the only sanctioned way to restart this board", yet 5 of 8 restart sites call `esp_restart()` directly. The update path logs its reason but never saves it to the SD card, so the line is lost.
- **Fix:** Add a tag and an optional delay to `sysreboot::restart`, replace the five calls, and add `esp_restart` to `scripts/check_banned_functions.py` with `reboot.h` as the only exception.
- **Effort:** S
- **Grade lift:** B+ → B+ (firmer)

#### A3 — Enforce the 500-line limit
- **Where:** `scripts/mock_device.py` (628 lines), `tests/test_http_contract.py` (606), `CLAUDE.md:31-34`, `.github/workflows/ci.yml`
- **Layman's term:** The project set itself a file size limit, but nothing checks it and two files are over.
- **What's wrong:** Nothing enforces the rule. `CLAUDE.md` also calls the main file "~160 lines"; it is 294.
- **Fix:** Add a small line-count script to CI and the pre-commit hook, split the two files, and correct `CLAUDE.md`.
- **Effort:** S
- **Grade lift:** B+ → B+

#### A4 — Break two circular links between modules
- **Where:** `net/plug.cpp:16,127` with `net/mqtt_link.cpp:15,139`; `system/eventlog.cpp:14,75` with `storage/sdcard.cpp:19`; `net/web_maint.cpp:339`
- **Layman's term:** A few parts reach directly into each other instead of going through the agreed go-between.
- **What's wrong:** These pairs include each other, although the main file is meant to be the glue. `web_maint.cpp` also opens `/events.log` itself instead of asking the SD card module.
- **Fix:** Register callbacks from the main file, as `fan::set_notify` already does. Add `sdcard::stream_events()` for the log download.
- **Effort:** S
- **Grade lift:** B+ → B+

#### A5 — Delete the unused `scripts/security_audit.py`
- **Where:** `scripts/security_audit.py`, `scripts/security_audit_staged.py`, `.githooks/pre-commit:9`
- **Layman's term:** There are two different versions of one safety check, and only one is ever used.
- **What's wrong:** The hook and CI run only the staged version. The other has drifted into a different list of password patterns.
- **Fix:** `git rm scripts/security_audit.py`. If a whole-project scan is wanted, add an `--all` option to the staged version.
- **Effort:** S
- **Grade lift:** B+ → B+

#### A6 — Remove settings left over from the old temperature-sensor project
- **Where:** `scripts/gen_device_header.py:95-100,166,301-344,369-386`, `tests/test_gen_device_header_sample_interval.py`
- **Layman's term:** Settings from the old project are still accepted, and changing them does nothing at all.
- **What's wrong:** The generator writes 22 values that no firmware file reads, such as `ROOM_NAME`, `WAKE_INTERVAL_SEC` and `WIFI_STATIC_IP`. About ten tests still check them.
- **Fix:** Delete the unused outputs and their tests. Add a test that every generated name is used in `firmware/arduino/src`.
- **Effort:** M
- **Grade lift:** B+ → B+

#### A7 — Pass one sample record to the SD card instead of 16 separate values
- **Where:** `firmware/arduino/src/storage/sdcard.h:60-62`, `storage/sd_rows.cpp:50-55`, `storage/csv_row.h:22-60`, `fan_controller_main.cpp:103-105`
- **Layman's term:** One reading is described in four separate places, so adding a new measurement is easy to get wrong.
- **What's wrong:** `log_sample` takes 16 values in order, many of the same type, so a swap would still compile. The CSV writer cannot be tested alongside the tested reader.
- **Fix:** Pass `history::Sample`, move the row writer into `csv_row.h`, and add a write-then-read test.
- **Effort:** M
- **Grade lift:** B+ → B+

## B — Backend Quality (firmware) — B

Everyday handling is careful. Both temperature inputs fail safe when stale (`sensors/climate.cpp`, `fan/auto_logic.h`), slow web clients cannot freeze the device (`net/http_tx.cpp:23-49`), and settings are fully checked before any are applied (`net/web_controls.cpp`). The B comes from the edges: updates, reconnects, sensor dropouts and WiFi changes each have a real gap.

#### ~~B1~~ ✓ done 2026-12-21 — Keep the power meter working after a one-click update
- **Where:** `firmware/arduino/src/net/plug.cpp:313`, `net/creds.cpp:16-40`, `net/web_health.cpp:20`, `scripts/gen_device_header.py:223-224`, `.github/workflows/release.yml:77-82`
- **Layman's term:** Installing an official update silently switches off the only check that the fan is obeying.
- **What's wrong:** The Home Assistant address and token exist only as build-time values, and official releases are built without them. WiFi and MQTT settings survive an update because they are in NVS; these do not. Afterwards there are no "fan disagrees" alerts, and `/health` still reports `power_ok: true`. The published v1.29.0 image contains no meter request text at all.
- **Fix:** Store `ha_url` and `ha_token` in NVS with the other credentials, moving existing data over once. Read them in `plug.cpp`, add them to the settings form and mock with the token write-only, and show "meter not configured" on the page and in `/health`. Add a test for an update built with empty values. If you choose the MQTT route in E2, do that instead.
- **Effort:** M
- **Grade lift:** B → B+

#### ~~B2~~ ✓ done 2026-12-21 — Stop an old remembered command from overriding the current speed
- **Where:** `firmware/arduino/src/net/mqtt_link.cpp:53-55,69-71,126-142`
- **Layman's term:** Change the fan while the message server is down, and it may jump back afterwards.
- **What's wrong:** While disconnected, `echo_set()` returns without updating the broker. On reconnect the broker repeats its old retained command and the firmware applies it. For example, the broker remembers 10, you set 0 during the outage, and the fan returns to 10. In manual mode nothing corrects it.
- **Fix:** On reconnect, publish the current speed as the retained command (setting `g_echoed_speed` first) before subscribing. Test it together with D1.
- **Effort:** S
- **Grade lift:** B → B+

#### ~~B3~~ ✓ done 2026-12-21 — Keep looking for a sensor that stopped answering
- **Where:** `firmware/arduino/src/sensors/air.cpp:75-84,108-120`, `sensors/climate.cpp:51-57`
- **Layman's term:** If the temperature sensor drops out for ten seconds, it is ignored until someone restarts the controller.
- **What's wrong:** Ten failed readings set `g_sht_ok = false`, and only startup can set it true again. After 10 minutes auto mode has no indoor temperature and holds its last speed, possibly full speed, indefinitely. The SGP41 has the same problem. The log also promises a BME280 fallback that no longer exists.
- **Fix:** Retry each missing sensor about once a minute, and on success reset its counters and averages. Correct the log message. Put the decision in a pure header with a test.
- **Effort:** S
- **Grade lift:** B → B+

#### B4 — Wait longer between attempts to reach a missing broker
- **Where:** `firmware/arduino/src/net/mqtt_link.cpp:103,114,123-125`, `net/plug.cpp:192-194,319-336`
- **Layman's term:** When the home server is off, the fan spends most of its time waiting for it.
- **What's wrong:** The 3-second retry timer starts before a connection attempt that can itself block for 3 seconds, so attempts run back to back. The web page would then get a turn only about once every 3 seconds. This comes from reading the code and library defaults, not from a timed outage.
- **Fix:** Start the timer after the attempt, double the delay on each failure up to 60 seconds, and set shorter timeouts. Do the same in `plug.cpp`. This also lifts G.
- **Effort:** S
- **Grade lift:** B → B+

#### B5 — Go back to the old WiFi details if new ones do not work
- **Where:** `firmware/arduino/src/net/web_provision.cpp:48-65`, `net/creds.cpp:108-143`, `net/wifi_link.cpp:109-116`
- **Layman's term:** One typo in the WiFi password cuts the fan off until someone connects a cable.
- **What's wrong:** New details overwrite the old ones and the device restarts without testing them. There is no fallback and no setup network. Reflashing alone does not help, because stored values win over built-in ones.
- **Fix:** Keep the previous details under a second NVS key. If the new ones have not connected within about 3 minutes, restore the old ones, log it and restart. Test the decision in a pure function.
- **Effort:** M
- **Grade lift:** B → B+

#### B6 — Check location and server names on the device, not only in the browser
- **Where:** `firmware/arduino/src/net/creds.cpp:123-133`, `net/web.cpp:160-168`
- **Layman's term:** A mistyped location can quietly stop automatic mode, and a stray character can break the settings page.
- **What's wrong:** Only length is checked, so `lat=abc` is saved and every weather request then fails. Control characters are not escaped, which makes `/api/device` invalid JSON.
- **Fix:** Check coordinate ranges, reject control characters, and escape them in `json_str()`. Add cases to `tests/firmware_host`.
- **Effort:** S
- **Grade lift:** B → B

#### B7 — Reject impossible watt readings
- **Where:** `firmware/arduino/src/net/plug.cpp:219-225,323-331`, `net/web.cpp:115-119`
- **Layman's term:** One garbled reading from the home hub could stop the live page updating for a while.
- **What's wrong:** A value such as `inf` passes the check and is written into the JSON, which browsers then refuse. The weather reading has a sensible range check; this one does not.
- **Fix:** Accept only finite values from 0 to 2000 W and volts from 0 to 300.
- **Effort:** S
- **Grade lift:** B → B

#### B8 — Report missing temperature statistics as missing
- **Where:** `firmware/arduino/src/net/web_history.cpp:467-468`, `web/src/types.ts`
- **Layman's term:** Just after a restart, the statistics can claim the garage was at zero degrees.
- **What's wrong:** With no samples, the minimum, maximum and average are sent as `0`, which looks like a real temperature.
- **Fix:** Send `null`, update the `Stats` type, page and mock, and pin it in the contract test.
- **Effort:** S
- **Grade lift:** B → B

#### B9 — Stop the lifetime energy counter from stalling
- **Where:** `firmware/arduino/src/system/odometer.cpp:18,68,82`
- **Layman's term:** After months of use, the lifetime energy counter stops going up at lower speeds.
- **What's wrong:** The total is a 32-bit float with a tiny amount added each second. I simulated it: at speed 1 the additions vanish by about 33 kWh, and at speed 6 by about 66 kWh.
- **Fix:** Keep whole watt-hours in an integer and the remainder separately. Convert the stored value once. Test a small addition on top of 100 kWh.
- **Effort:** S
- **Grade lift:** B → B

#### B10 — Stop routine notes from pushing out useful crash breadcrumbs
- **Where:** `firmware/arduino/src/fan_controller_main.cpp:230,233,245`, `system/crumb_ring.h:37,87-98`
- **Layman's term:** The crash notebook fills with routine notes, so it rarely shows what led to a crash.
- **What's wrong:** Three notes are added on every pass of the main loop, and there are only 16 slots. A useful one, such as an SD card write, is gone within about six passes.
- **Fix:** Update a recent matching note instead of adding a new one, and test that `sd_purge` survives 1,000 loops.
- **Effort:** S
- **Grade lift:** B → B

## C — Frontend Quality (web console) — B

The page is tidy, strictly typed TypeScript with no framework, no unsafe HTML insertion and every file under 500 lines. It handles stale and offline data honestly (`web/src/app.ts:247-292`). It stays at B because failed commands are hidden from the user, and several controls do not work from a keyboard or screen reader.

#### ~~C1~~ ✓ done 2026-12-21 — Tell the user when a command fails
- **Where:** `web/src/app.ts:89-98`, `web/src/api.ts:17-23`
- **Layman's term:** If you tap a speed and the fan never gets it, the page says nothing.
- **What's wrong:** Every speed, mode and settings change goes through `command()`, whose error handler is empty. The device's own explanation, such as "PWM command failed", is also thrown away.
- **Fix:** Read the error text in `api.ts`, show it in a status line such as "could not set speed: …", and clear it on the next success. Add browser tests that fail `/api/set` and `/api/config` (see D3).
- **Effort:** S
- **Grade lift:** B → B+

#### C2 — Report an update that fails partway
- **Where:** `web/src/updater.ts:72,90,94`, `web/src/settings.ts:320-333`
- **Layman's term:** If WiFi drops during an update, the page says "uploading" forever.
- **What's wrong:** A failed download or upload throws an error nothing catches, so the message never changes.
- **Fix:** Catch errors around the download and both uploads, return a plain failure sentence, and add a `.catch` in `settings.ts`. Test a rejected upload.
- **Effort:** S
- **Grade lift:** B → B+ with C1

#### C3 — Keep keyboard position on the settings page
- **Where:** `web/src/settings.ts:222-224`, `web/src/app.ts:54-68`
- **Layman's term:** Using a keyboard on the settings page, you lose your place after every button press.
- **What's wrong:** Every state update rebuilds the whole settings page, at least every 15 seconds. The button you were on is deleted, so a second Enter does nothing.
- **Fix:** Give buttons stable names and restore focus after a rebuild. Add a browser test that presses Enter twice.
- **Effort:** M
- **Grade lift:** B → B+

#### C4 — Make every control work without a mouse, and announce warnings
- **Where:** `web/src/body.html:44,49,54-107`, `web/src/status_bits.ts:119-137`, `web/src/app.ts:384-387`
- **Layman's term:** Some parts only work with a mouse or finger, and screen readers never announce the fan warning.
- **What's wrong:** The signal viewer and the status explanations are clickable text, not buttons. Charts have no names, and the warning that the fan is not obeying is not announced.
- **Fix:** Use real buttons, name each canvas, add `role="alert"` to `#plugwarn`, mark selected buttons with `aria-pressed`, and show a visible focus outline everywhere.
- **Effort:** M
- **Grade lift:** B → B+

#### C5 — Restart the live feed after an outage
- **Where:** `web/src/api.ts:152-157`, `web/src/app.ts:418`
- **Layman's term:** After a router hiccup, the page updates slowly until you reload it.
- **What's wrong:** After five errors the live feed closes for good, leaving only a 15-second refresh.
- **Fix:** Reopen the feed after the next successful refresh, and test it with a fake feed.
- **Effort:** S
- **Grade lift:** B → B

#### C6 — Put visible labels on the connection form
- **Where:** `web/src/provision.ts:88-125,127-176`
- **Layman's term:** The WiFi settings form shows filled-in boxes without saying what each one is.
- **What's wrong:** The only labels are placeholders, which disappear once the boxes are filled. Latitude and longitude look the same. Save has no busy state or time limit.
- **Fix:** Add real labels, disable Save while sending, and add a 10-second time limit.
- **Effort:** S
- **Grade lift:** B → B

#### C7 — Show maintenance results as sentences
- **Where:** `web/src/ota.ts:40-50,119-122`, `web/src/api.ts:93-98,112-117`
- **Layman's term:** Restarting or erasing the card pops up raw computer text instead of a clear result.
- **What's wrong:** Replies are shown as raw JSON without checking for success, so a partial erase looks like a full one.
- **Fix:** Check the reply, turn it into a sentence, and show it on the page instead of in a pop-up.
- **Effort:** S
- **Grade lift:** B → B

#### C8 — Fix a missing colour and faint labels
- **Where:** `web/src/settings.css:123`, `web/src/scope.css:23,26`, `web/src/console.ts:89`
- **Layman's term:** A few small labels are too faint to read easily, and one border never appears.
- **What's wrong:** `--line` is not defined anywhere. The grey the project already replaced for poor contrast is still used in three places.
- **Fix:** Use `var(--bd)` for the border and `var(--dim)` for the text.
- **Effort:** S
- **Grade lift:** B → B

## D — Testing & Reliability — B+

This is stronger testing than most device projects have: 22 native Unity environments, real firmware web handlers run on a computer with simulated failures (`tests/firmware_host/handlers.cpp`), and 282 Playwright browser tests. All 18 checks are required before a merge. It is not an A because several decisions inside network code have no test, including one that has already failed in use.

#### ~~D1~~ ✓ done 2026-12-21 — [BE] Test the rule that decides when a remote command turns off auto mode
- **Where:** `firmware/arduino/src/net/mqtt_link.cpp:30-57,69-83`
- **Layman's term:** The rule for remote commands turning off automatic mode has broken before, and nothing checks it.
- **What's wrong:** The rule separates a person's command from an echo or a repeated old message. The file's own comments describe the August failure, where auto mode took one step and then switched itself off. No test runs this file.
- **Fix:** Move the decision into a pure `net/mqtt_command.h` and test own echo, repeated old message, human command, bad values and timer wraparound. Include the B2 case.
- **Effort:** M
- **Grade lift:** B+ → A− with D2

#### D2 — [BE] Test the power check and the weather and meter readers
- **Where:** `firmware/arduino/src/net/plug.cpp:215-309`, `net/weather.cpp:78-96`
- **Layman's term:** The code that reads outdoor temperature and judges whether the fan is obeying is never tested.
- **What's wrong:** The "fan disagrees" verdict and both reply readers are in network files no test compiles. A comment records an earlier bug that read 74.8 as 4.8.
- **Fix:** Move the verdict to `net/plug_verdict.h` and the readers to `net/http_parse.h`. Test one and two bad readings, recovery, stale data, unavailable values and cut-off replies.
- **Effort:** M
- **Grade lift:** B+ → A− with D1

#### D3 — [both] Make the mock device refuse commands the way the real one does
- **Where:** `scripts/mock_device.py:333-339`, `web/e2e/actuator.spec.ts`
- **Layman's term:** The practice fan always says yes, so nobody tests what happens when the real one refuses.
- **What's wrong:** The real device returns an error when the signal fails, and a manual speed turns auto off. The mock does neither, so C1's silent failure passes every browser test.
- **Fix:** Return 503 when `actuator_fault` is on, clear `auto` on success, and add a browser test that expects a visible message.
- **Effort:** S
- **Grade lift:** B+ → B+

#### D4 — [BE] Test the firmware upload steps
- **Where:** `firmware/arduino/src/net/web_ota.cpp:40-148`, `tests/test_firmware_handlers.py:31-34`
- **Layman's term:** The code that accepts new software is only ever tried on the real fan.
- **What's wrong:** The upload is a state machine with three shared flags, and no test compiles it. The release job also does not check that the image fits its slot.
- **Fix:** Add a pretend `Update.h` and test a bad token, success, write failure, rejection, and an aborted upload followed by a good one. Add a size check to `release.yml`.
- **Effort:** M
- **Grade lift:** B+ → B+

#### D5 — [both] Check that setting limits match everywhere
- **Where:** `firmware/arduino/src/net/web_controls.cpp:38-52`, `scripts/mock_device.py:367-381`, `web/src/settings_auto.ts:47-132`
- **Layman's term:** Each setting's allowed range is written three times by hand, and nothing compares them.
- **What's wrong:** The test compares setting names but not limits. If one copy changes, tests stay green while the real device refuses the value.
- **Fix:** Extend `tests/test_web_contract.py` to compare the limits in all three places.
- **Effort:** S
- **Grade lift:** B+ → B+

#### D6 — [both] Measure which firmware and page code is tested
- **Where:** `.github/workflows/ci.yml:313-331`, `web/vitest.config.ts`, `firmware/arduino/platformio.ini:102-118`
- **Layman's term:** Nobody can see which parts of the fan's code the tests never touch.
- **What's wrong:** Only the Python scripts are measured. By hand count, tests compile 779 of 6,465 firmware `.cpp` lines; the tested header files are extra.
- **Fix:** Turn on coverage reports for vitest and the native tests, and set today's numbers as the minimum.
- **Effort:** M
- **Grade lift:** B+ → B+

## E — Security — B

For a home-network device this is well above average. Changes require an exact origin check (`net/web_gate.h`), destructive actions need a token that is refused when empty or a known placeholder (`net/token_policy.h`), and CI actions are SHA-pinned. Open speed control on the home network is a recorded choice and is not marked down. The remaining gaps are browser tricks, a powerful smart-home token sent unprotected, and no security scanning of the firmware itself.

#### E1 — Refuse requests meant for another site, and block hidden framing
- **Where:** `firmware/arduino/src/net/web.cpp:181-207,243-259`, `net/web_gate.h:50-62`
- **Layman's term:** A hostile website opened at home could read your WiFi name, location and fan logs.
- **What's wrong:** The Host header is never checked, so DNS rebinding can read `/api/device`, which includes the SSID and coordinates. Nothing stops another page from loading the console in a hidden frame and tricking clicks.
- **Fix:** Accept only the device's own IP address and hostnames, using the list the origin check already has. Send `X-Frame-Options: DENY`. Add tests with a foreign host.
- **Effort:** S
- **Grade lift:** B → B+

#### E2 — Stop sending the smart-home token unprotected
- **Where:** `firmware/arduino/src/net/plug.cpp:36,198-201`
- **Layman's term:** A key to your smart-home hub crosses your WiFi unprotected every 15 seconds.
- **What's wrong:** The Home Assistant token is sent over plain HTTP. Anyone who can intercept home traffic gets whatever that token's user can do. This matters less if the token already belongs to a restricted user, which I could not check.
- **Fix:** Preferably have Home Assistant publish the readings over MQTT and drop the token from the fan. (B1 is done, but by storing the token on the fan, so this item is still open.) Otherwise use a dedicated non-admin user and replace the current token.
- **Effort:** M
- **Grade lift:** B → B+

#### E3 — Require the token for the raw signal test
- **Where:** `firmware/arduino/src/net/web_controls.cpp:119-140`, `scripts/mock_device.py:513-516`
- **Layman's term:** Any device on your network can run the fan motor at any untested power level.
- **What's wrong:** `POST /api/raw` sets any duty from 0 to 100% without a token, while the mock claims the real device requires one. The page never uses it.
- **Fix:** Add the token check, send the token from `scripts/calibrate_fan_power.py`, and test for a refusal.
- **Effort:** S
- **Grade lift:** B → B

#### E4 — Remove placeholder passwords from published firmware
- **Where:** `scripts/gen_device_header.py:154-156,183-193`, `config/device.sample.yaml:17-27`, `firmware/arduino/src/net/creds.cpp:94`
- **Layman's term:** Official firmware contains a made-up WiFi name and password that a blank board will try to use.
- **What's wrong:** Without private settings, the build uses the sample file. I confirmed `YOUR_SSID` and `YOUR_PASS` in the published v1.29.0 image. A blank board saves them as real, and would join any network using that name and password. Six places in the docs and comments say these builds are empty, including `README.md:157`.
- **Fix:** Stop reading credentials from the sample file, treat known placeholders as empty, and fail the release if the image contains `YOUR_SSID`.
- **Effort:** S
- **Grade lift:** B → B (also lifts H)

#### E5 — Record and slow down wrong-token attempts
- **Where:** `firmware/arduino/src/net/web_gate.h:18-28`, `net/token_policy.h:5-10`
- **Layman's term:** Someone on your network can guess the admin password as fast as they like, usually unrecorded.
- **What's wrong:** Wrong tokens have no delay or limit, and only the update route logs them. Tokens as short as 6 characters are allowed.
- **Fix:** Lock out for 30 seconds after 5 failures, log it, and require at least 16 characters for new tokens.
- **Effort:** S
- **Grade lift:** B → B

#### E6 — Stop loading fonts from Google
- **Where:** `web/build.mjs:65`
- **Layman's term:** Opening the fan's page can contact Google and let it supply part of the page's appearance.
- **What's wrong:** An outside style sheet loads on the page where the admin token is typed, and no CSP limits it.
- **Fix:** Use system fonts or build the fonts in, then add a CSP.
- **Effort:** S
- **Grade lift:** B → B

#### E7 — Scan the firmware for security mistakes and clear old alerts
- **Where:** `.github/workflows/codeql.yml:29-35`
- **Layman's term:** The security scanner checks the helper code but not the code running on the fan.
- **What's wrong:** CodeQL skips the C++. Twenty alerts are open, including three rated high, so a new one would be easy to miss.
- **Fix:** Add C++ to CodeQL with a manual `pio run` build. Fix or dismiss each open alert with a reason.
- **Effort:** M
- **Grade lift:** B → B+ with E1

#### E8 — Sign updates, or say plainly what the checksum does not protect against
- **Where:** `web/src/updater.ts:60-82`, `.github/workflows/release.yml:133-139`
- **Layman's term:** Someone who took over the download site could put their own software on the fan.
- **What's wrong:** The image and its checksum come from the same place, so an attacker could replace both. The check catches damaged downloads, not swapped ones.
- **Fix:** Sign images in the release job and verify them in the page, or document the limit as an accepted risk.
- **Effort:** M
- **Grade lift:** B → B

## F — Dependencies & Tech Currency — B

The project uses few outside parts: the shipped page and the fantape tool have none. Dependabot covers pip, cargo, Bun and GitHub Actions, and its updates do get merged. The grade is held at B because firmware libraries are not locked, the console's test tools have known security problems, and nothing watches the firmware platform. One to keep in mind: PubSubClient has had no release since May 2020, though its code was still being changed in June 2026.

#### F1 — Lock the exact firmware library versions
- **Where:** `firmware/arduino/platformio.ini:15-26`, `requirements-firmware.txt:1`, `.github/workflows/release.yml:45`
- **Layman's term:** The same source code can produce different fan software depending on the day it is built.
- **What's wrong:** Libraries use `^` ranges with no lock file. With `platformio.ini` unchanged, CI used Adafruit EPD 4.6.14 on 29 October and 4.6.17 on 17 December. A second copy of the graphics library, 2.0.1, also began downloading. The release job installs whatever PlatformIO is newest.
- **Fix:** Use exact versions for every library, including indirect ones, and for PlatformIO itself. Update them on purpose.
- **Effort:** S
- **Grade lift:** B → B+

#### F2 — Clear the 15 security notices in the console's test tools
- **Where:** `web/package.json:27-30`, `web/bun.lock`
- **Layman's term:** Tools used to test the page have known security holes, though none reach the fan itself.
- **What's wrong:** `bun audit` reports 1 critical, 6 high, 7 moderate and 1 low, in vite, undici and source-map-js. All are development-only. The project's own override holds undici at 8.11.2, inside the affected range (fixed in 8.12.2). CI never runs the audit.
- **Fix:** Raise the undici override to at least 8.12.2, vite to at least 7.3.8 and source-map-js to 1.2.2. Rerun all console tests, then add `bun audit` to `security.yml`.
- **Effort:** S
- **Grade lift:** B → B+ with F1

#### F3 — Add a reminder for firmware platform updates
- **Where:** `firmware/arduino/platformio.ini:11,81`
- **Layman's term:** Nothing tells you when the fan's core building blocks have a newer version.
- **What's wrong:** The platform is pinned to 55.03.311 from July. 55.03.313 came out on 17 November and 61.04.00 on 19 November. Dependabot does not read PlatformIO files.
- **Fix:** Add a monthly job that compares the pin with the latest release and opens an issue. Try 55.03.313 first, on the real device.
- **Effort:** S
- **Grade lift:** B → B

#### F4 — Remove Python packages nothing uses
- **Where:** `requirements.txt`, `requirements-dev.txt`
- **Layman's term:** Two outside packages are installed every time, although nothing uses them.
- **What's wrong:** No tracked Python file imports `python-dotenv` or `pyserial`. `gen_device_header.py:44-49` explains why it stopped using the first.
- **Fix:** Remove both, plus `types-pyserial`, and confirm CI passes.
- **Effort:** S
- **Grade lift:** B → B

## G — Performance & Scalability — B−

Most of the design suits a small chip: web replies go out in short slices (`net/http_tx.cpp:23-49`), large buffers use the spare memory chip, and slow stages are timed. The grade is held down by two ways the single main loop can stop for seconds: the history scan below, and the broker retry in B4. The delays are calculated from file sizes and speeds, not measured.

#### G1 — Stop every open page from rescanning the SD card each minute
- **Where:** `web/src/app.ts:297-311,420`, `firmware/arduino/src/net/web_history.cpp:285-305`, `firmware/arduino/src/storage/sd_rows.cpp:131-190`
- **Layman's term:** Leaving the control page open probably makes the fan's controller freeze for a few seconds every minute.
- **What's wrong:** Each open page asks for history every 60 seconds, though new data arrives every 5 minutes. Each request reads the month's file from the start, twice. Late in a month that is about 1.4 MB, or an estimated 3 to 6 seconds in which the controller handles nothing else.
- **Fix:** Ask only when a new sample is due, and pause while the page is hidden. On the device, jump to the needed rows instead of reading from the start, read once, and log slow requests. Measure on the real fan before and after.
- **Effort:** M
- **Grade lift:** B− → B+ with B4

#### G2 — Free memory reserved for a rare cleanup job
- **Where:** `firmware/arduino/src/storage/sd_purge.cpp:85-93`, `storage/purge_logic.h:27-74`
- **Layman's term:** Scarce memory is set aside all the time for a cleanup that almost never runs.
- **What's wrong:** The cleanup queue permanently holds 6,168 bytes, on a chip whose own notes describe running out of heap.
- **Fix:** Allocate the queue when a cleanup starts and free it afterwards.
- **Effort:** S
- **Grade lift:** B− → B−

#### G3 — Redraw charts once per screen refresh
- **Where:** `web/src/scrub.ts:96-103`, `web/src/settings.ts:223`
- **Layman's term:** Dragging across the charts redraws them more often than the screen can show.
- **What's wrong:** Every movement to a new point redraws all charts at once. This would only be noticeable on a slow phone.
- **Fix:** Group redraws with `requestAnimationFrame`, and skip settings rebuilds when nothing changed (this helps C3 too).
- **Effort:** S
- **Grade lift:** B− → B−

## H — Documentation & Onboarding — C+

`docs/HARDWARE.md` has excellent wiring, safety and fault-finding sections, and the code comments explain why decisions were made. Accuracy is the problem. The README, setup template and protocol notes contain statements that are no longer true, some of which would mislead someone doing a repair. E4 covers the false "empty credentials" claim.

#### H1 — Rewrite the setup template for the fan
- **Where:** `.env.example:1-22`, `config/device.sample.yaml`
- **Layman's term:** The setup template describes a different gadget and leaves out settings the fan needs.
- **What's wrong:** It is titled "ESP32 Temperature Sensor" and offers a setting nothing uses. It omits `WEATHER_LAT`, `WEATHER_LON`, `HA_URL`, `HA_TOKEN` and `FAN_TZ`. Without the first two there is no outdoor temperature, so auto mode never acts.
- **Fix:** List every setting the build reads, with one line on what happens if it is missing. Remove or cut down the sample YAML. Test that the template stays complete.
- **Effort:** S
- **Grade lift:** C+ → B−

#### H2 — Fix the password-change checklist
- **Where:** `scripts/rotate_credentials.sh:45-48`, `firmware/arduino/src/net/creds.h:11-17`
- **Layman's term:** The password-change steps no longer update the fan, so following them can cut it off.
- **What's wrong:** Step 7 says to rebuild and redeploy. Stored settings now win over built-in ones, so the fan keeps the old password.
- **Fix:** Tell the reader to use the settings page, and to change the fan's WiFi password before the router's. The Home Assistant token can now be changed there too (B1).
- **Effort:** S
- **Grade lift:** C+ → B−

#### H3 — Correct the README
- **Where:** `README.md:28-60,105-106,150-151`
- **Layman's term:** The front page makes several claims that stopped being true versions ago.
- **What's wrong:** It says the controller never talks to the internet, but it fetches the weather. It says RMT drives the fan (it is LEDC), that restart needs no token (it does), and gives old page sizes. It also publishes home network addresses.
- **Fix:** Correct each statement, list which routes need a token, and replace the addresses with placeholders.
- **Effort:** S
- **Grade lift:** C+ → B−

#### H4 — Mark the old wiring plan as replaced
- **Where:** `docs/fan_protocol/PROTOCOL.md:55-64`, `docs/HARDWARE.md:135-140`
- **Layman's term:** An old plan still in the documents would run the fan at full speed when "off".
- **What's wrong:** The plan uses the reversed signal that `HARDWARE.md` says caused exactly that. It also powers the board from the fan, which does not work, and points to a missing document.
- **Fix:** Replace the section with a short "superseded" note linking to `HARDWARE.md`.
- **Effort:** S
- **Grade lift:** C+ → C+ (removes a safety contradiction)

#### H5 — Update the hardware parts list
- **Where:** `docs/HARDWARE.md:16,70,116,149,165`
- **Layman's term:** The parts list names the wrong temperature sensor and leaves out parts the fan depends on.
- **What's wrong:** It lists the BME280 for temperature. The firmware uses the SHT41, plus an SGP41 and a smart plug the document's parts table omits. The documents also disagree on how the board is powered.
- **Fix:** Correct the table and diagrams, and use one power description everywhere.
- **Effort:** S
- **Grade lift:** C+ → C+

#### H6 — Publish release notes
- **Where:** `.github/workflows/release.yml:151-164`, `web/src/settings.ts:344-351`
- **Layman's term:** The page links to release notes, but every one of the recent releases is blank.
- **What's wrong:** The last four releases I checked have empty descriptions, so there is nothing to read before updating.
- **Fix:** Set `generate_release_notes: true` or keep a changelog. Fill in the recent releases from their commit messages.
- **Effort:** S
- **Grade lift:** C+ → C+

#### H7 — Fix comments that describe removed parts
- **Where:** `firmware/arduino/src/fan/control.h:2,8`, `net/weather.h:29-36`, `sensors/air.h:6-9`, `sensors/air.cpp:77`, `web/src/types.ts:167`
- **Layman's term:** Notes inside the code describe parts that were replaced months ago.
- **What's wrong:** Some mention RMT, a BME280 temperature fallback, or a second outdoor source. That last one is used as a safety argument for unprotected weather data.
- **Fix:** Search for each old term, correct it, and restate the weather risk without the second source.
- **Effort:** S
- **Grade lift:** C+ → C+

#### H8 — Refresh small outdated claims
- **Where:** `CLAUDE.md:30-31`, `tools/fantape/README.md:35-39,67`, `.github/PULL_REQUEST_TEMPLATE.md:11-18`
- **Layman's term:** A few helper documents quote old numbers or ask about things this project lacks.
- **What's wrong:** The fantape guide gives an old test count and omits the `--token` option. The pull request template is from the old project.
- **Fix:** Correct or remove the numbers, document `--token`, and list this project's real checks.
- **Effort:** S
- **Grade lift:** C+ → C+

#### H9 — Write a cable recovery guide
- **Where:** `docs/HARDWARE.md:256-266`, `README.md:128-134`
- **Layman's term:** If the fan stops responding over WiFi, no written steps explain how to revive it by cable.
- **What's wrong:** No document covers entering the bootloader, flashing a board that will not start, or clearing stored settings. A past update has already needed a cable repair.
- **Fix:** Write the steps, starting with unplugging the fan's power, and test them on the bench.
- **Effort:** M
- **Grade lift:** C+ → B−

#### H10 — Document every route and message
- **Where:** `firmware/arduino/src/net/web*.cpp`, `firmware/arduino/src/config.h:105-113`
- **Layman's term:** About half the fan's commands are not written down outside the code.
- **What's wrong:** 15 of 31 routes appear in no document, including the ones that change WiFi details and erase crash data. MQTT message formats are also missing.
- **Fix:** Create `docs/API.md` listing routes, token rules, limits and messages. Test that every route appears in it.
- **Effort:** M
- **Grade lift:** C+ → B−

## I — Developer Experience & Tooling — B

The online side is excellent: 18 required checks, limited permissions, and a release process that starts from one version number. `scripts/deploy.sh` confirms the fan came back healthy. The local side lags: no single command matches CI, tool versions differ, and one leftover script can wipe the board.

#### I1 — Add one `make check` that matches CI
- **Where:** `Makefile:48-67`, `requirements-dev.txt`, `README.md:129-133`
- **Layman's term:** No single command checks everything, so problems often appear only after uploading.
- **What's wrong:** `make test` says "all tests" but skips the browser, page and fantape tests. `make lint` skips mypy and clang-format, and needs cpplint, which no setup file installs. It is missing on this computer's Python too.
- **Fix:** Add cpplint to `requirements-dev.txt`, extend `lint` and `test`, and add `check` and `setup` commands.
- **Effort:** S
- **Grade lift:** B → B+ with I2

#### I2 — Use the same checker versions everywhere
- **Where:** `.github/workflows/ci.yml:364-386`, `requirements-dev.txt:4-8`
- **Layman's term:** Your computer and the online checks use different tool versions and can disagree.
- **What's wrong:** CI pins mypy 1.20.0 while the project file requires 2.4.1 or newer. CI installs whatever ruff and black are newest, so it can fail with no code change.
- **Fix:** Pin exact versions in `requirements-dev.txt` and have CI install from it.
- **Effort:** S
- **Grade lift:** B → B+ with I1

#### I3 — Delete the old flashing and monitor scripts
- **Where:** `scripts/flash.py:254-259,306-330`, `scripts/monitor.py`
- **Layman's term:** A leftover tool can wipe the controller and then fail to put anything back.
- **What's wrong:** `flash.py` only knows three build names that no longer exist. With `--recover` it erases the chip first and then fails, leaving the board blank.
- **Fix:** Delete both scripts. `make flash` and `make monitor` already do these jobs; H9 covers recovery.
- **Effort:** S
- **Grade lift:** B → B (removes a trap)

#### I4 — Show why a firmware test failed
- **Where:** `scripts/test-native.sh:10-15`
- **Layman's term:** When a firmware test fails, the report hides which one and why.
- **What's wrong:** Only the last two lines of output are kept, so the failing test and its values are lost.
- **Fix:** Print the full output on failure and the short version on success.
- **Effort:** S
- **Grade lift:** B → B

#### I5 — Make the pre-commit check easy to find
- **Where:** `.githooks/pre-commit`, `scripts/setup_git_hooks.sh`
- **Layman's term:** The check that stops passwords being saved is off unless you know a hidden step.
- **What's wrong:** No document mentions the setup script, and the hook does not check formatting.
- **Fix:** Turn it on in `make setup`, mention it in the README, and add quick formatting checks for changed files.
- **Effort:** S
- **Grade lift:** B → B

#### I6 — Add mistake checkers for the page and shell scripts
- **Where:** `web/package.json`, `.github/workflows/ci.yml:347`, `scripts/*.sh`
- **Layman's term:** The page's code and the command scripts lack the automatic checks other code gets.
- **What's wrong:** TypeScript is type-checked but has no linter, CSS has nothing, and scripts such as `deploy.sh` are not checked with shellcheck.
- **Fix:** Add Biome for TypeScript and CSS, including its check for forgotten async results, and add shellcheck to CI and `make lint`.
- **Effort:** M
- **Grade lift:** B → B+
