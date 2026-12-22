#!/usr/bin/env python3
"""A stand-in for the fan's HTTP API, for dogfooding the console offline.

    python3 scripts/mock_device.py      # then open http://127.0.0.1:8099

Serves web/dist/console.html plus the /api surface, so the console can be
driven through states the real device rarely reaches -- an unmounted card, a
99%-full card, an outage in the middle of the history, a dead controller --
without touching the fan in the garage.

It implements the SPEC, not the firmware. If the console misbehaves against
this, either the console is wrong or the spec is; a divergence between this and
the real device is exactly what an on-hardware pass has to catch, so passing
here is necessary and not sufficient.

Scenario knobs are flipped at runtime:

    curl "http://127.0.0.1:8099/_scen?card=false"     # card unmounted -> 503
    curl "http://127.0.0.1:8099/_scen?gap_at=100"     # an outage mid-history
    curl "http://127.0.0.1:8099/_scen?flat_rh=true"   # dead-flat humidity
    curl "http://127.0.0.1:8099/_scen?rows=3"         # nearly-empty card
    curl "http://127.0.0.1:8099/_die"                 # controller goes away
"""

from __future__ import annotations

import base64
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import time
from urllib.parse import parse_qs, urlparse

# Serve the console straight out of the build tree, so dogfooding always
# exercises the bundle that would actually ship.
CONSOLE = Path(__file__).resolve().parents[1] / "web" / "dist" / "console.html"
# Overridable so the Playwright suite and tests/test_http_contract.py can run at
# the same time without fighting over one port.
PORT = int(os.environ.get("MOCK_PORT", "8099"))
# NOSONAR: plain HTTP is the point. This mocks an ESP32 that has no TLS stack
# (see net/weather.h for the measured reason), it binds to loopback only, and
# the console's own Origin check is one of the behaviours under test -- these
# strings ARE the allowed origins. Same decision already recorded in
# scripts/deploy.sh for the same rule.
SELF_ORIGINS = {f"http://127.0.0.1:{PORT}", f"http://localhost:{PORT}"}

# The SELF_ORIGINS block above is config, not code, hence the late import.
import sys as _sys  # noqa: E402

# Path bootstrap: this file is run as a script (pytest spawns it by path,
# Playwright's harness too) AND loaded via importlib by tests/test_qr_v1.py,
# so the sibling modules are found relative to THIS file, not the cwd.
_sys.path.insert(0, str(Path(__file__).resolve().parent))

from mock_archive import (  # noqa: E402
    CSV_HEADER,
    CSV_ROW,
    Reply,
    archive,
    events,
    minute,
    month,
)
from mock_data import boots, console_bytes, history  # noqa: E402
from mock_panel import (  # noqa: E402
    DISP_H,
    DISP_STRIDE,
    DISP_W,
    display_frame,
    qr_v1_encode,  # noqa: F401  (re-exported for tests/test_qr_v1.py)
)
from mock_state import (  # noqa: E402
    BOOT,
    DEVICE,
    PLUG_BASELINE,
    SCEN,
    SCEN_SPEC,
    STATE,
    STATS,
    coerce_scen,
)

# What parse_qs hands every handler: each query key to its list of values.
Query = dict[str, list[str]]


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args: object) -> None:
        # Silence BaseHTTPRequestHandler's per-request stderr line. The console
        # polls every 15 s and redraws on every frame, so the default access
        # log buries the tracebacks this harness exists to surface.
        pass

    def _send(self, code: int, body: bytes | str, ctype: str = "application/json") -> None:
        raw = body if isinstance(body, bytes) else body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        # NOSONAR (pythonsecurity:S5131) -- marked at the SINK, which is where
        # the rule reports, not at the source line.
        #
        # Sonar's own flow for this names the source as CONSOLE.read_bytes() in
        # _page: the bytes of web/dist/console.html, this repo's committed
        # build artifact, served as the page. Serving a static file is the
        # whole job of that handler, so no sanitising step exists to add.
        #
        # This is the last remaining path. Query input can no longer reach a
        # response body at all: /_scen stopped echoing state, and every other
        # query-derived value lands in int(), float() or a true/false
        # comparison before it is stored.
        self.wfile.write(raw)  # NOSONAR

    def _json(self, code: int, obj: object) -> None:
        self._send(code, json.dumps(obj))

    # --- the guards the firmware now enforces -----------------------------
    def _origin_ok(self) -> bool:
        o = self.headers.get("Origin")
        return o is None or o in SELF_ORIGINS

    def _write_guard(self) -> bool:
        """POST-only + Origin, matching web.cpp. Returns True if refused."""
        if self.command != "POST":
            self._json(404, {"error": "404"})
            return True
        if not self._origin_ok():
            self._json(403, {"error": "cross-origin request refused"})
            return True
        return False

    def do_GET(self) -> None:
        self.route()

    def do_POST(self) -> None:
        self.route()

    # --- routing ----------------------------------------------------------
    # Split into small handlers rather than one long if-chain: the chain grew
    # to a cognitive complexity of 67, which is exactly the shape that hides a
    # missing guard.

    def route(self) -> None:
        STATE["uptime_s"] = int(time.time() - BOOT) + 1837
        u = urlparse(self.path)
        path, query = u.path, parse_qs(u.query, keep_blank_values=True)
        if (
            path in ("/api/config", "/api/provision")
            and self.command == "POST"
            and self.headers.get("Content-Type", "").startswith("application/x-www-form-urlencoded")
        ):
            size = int(self.headers.get("Content-Length", "0"))
            query.update(parse_qs(self.rfile.read(size).decode(), keep_blank_values=True))

        if path.startswith("/_"):
            return self._harness(path, query)
        if SCEN["down"] and (path.startswith("/api") or path == "/health"):
            self.close_connection = True  # the controller has gone away
            return
        handler = self.READS.get(path) or self.WRITES.get(path)
        if handler is None:
            return self._json(404, {"error": "404"})
        if path in self.WRITES and self._write_guard():
            return
        return handler(self, query)

    # --- harness ----------------------------------------------------------
    def _harness(self, path: str, query: Query) -> None:
        if path == "/_die":
            SCEN["down"] = True
            return self._json(200, {"ok": True})
        if path != "/_scen":
            return self._json(404, {"error": "404"})
        # Strictly whitelisted: only known keys, only known value shapes.
        applied = 0
        for key, values in query.items():
            if key not in SCEN_SPEC:
                return self._json(400, {"error": "unknown knob"})
            try:
                SCEN[key] = coerce_scen(key, values[0])
            except ValueError as exc:
                return self._json(400, {"error": str(exc)})
            if key == "fw" and SCEN["fw"]:
                STATE["fw"] = SCEN["fw"]  # the one knob that is state, not scenery
            applied += 1
        # Deliberately does NOT echo the knob state back.
        #
        # It used to, which made this endpoint reflect caller-controlled data
        # into its own response. The whitelist above meant no caller string
        # could actually survive the round trip -- every path lands in int(),
        # float() or a true/false comparison -- but the echo bought nothing:
        # the harness sets knobs and then observes the CONSOLE, not this
        # response. Removing it deletes the whole question instead of arguing
        # about whether the sanitising was thorough enough.
        return self._json(200, {"ok": True, "applied": applied})

    # --- reads ------------------------------------------------------------
    def _page(self, _query: Query) -> None:
        # Sonar's S5131 flow names this read as its source; the suppression and
        # the reasoning live at the sink in _send, where the rule reports.
        return self._send(200, console_bytes(), "text/html")

    def _health(self, _query: Query) -> None:
        if self.command != "GET":
            return self._json(404, {"error": "404"})
        automatic = bool(STATE["auto"])
        inside = bool(SCEN["inside_fresh"])
        outside = bool(SCEN["outside_fresh"])
        mqtt = bool(SCEN["mqtt"])
        confirmed = bool(SCEN["confirmed"])
        power_ok = SCEN["plug"] not in ("bad", "cycling", "silent")
        ready = (
            mqtt
            and confirmed
            and power_ok
            and not SCEN["actuator_fault"]
            and (not automatic or (inside and outside))
        )
        return self._json(
            200 if ready else 503,
            {
                "status": "up" if ready else "down",
                "mqtt": mqtt,
                "confirmed": confirmed,
                "auto": automatic,
                "inside_fresh": inside,
                "outside_fresh": outside,
                "power_ok": power_ok,
                "power_monitored": SCEN["plug"] != "none",
                "actuator_ok": not SCEN["actuator_fault"],
            },
        )

    def _state(self, _query: Query) -> None:
        STATE["actuator_fault"] = SCEN["actuator_fault"]
        # fan::limit() is null in manual mode: no thermostat, nothing overridden.
        STATE["limit"] = SCEN["limit"] if SCEN["limit"] != "none" and STATE["auto"] else None
        # The latches are auto's too, so manual mode reports neither.
        STATE["gas_by"] = SCEN["gas"] if SCEN["gas"] in ("voc", "nox") and STATE["auto"] else None
        STATE["nox_ready"] = None if SCEN["gas"] == "absent" else SCEN["gas"] != "warming"
        mode = SCEN["plug"]
        STATE["plug_on"] = mode != "none"
        if mode in ("none", "silent"):
            STATE["plug"] = None
        elif mode == "bad":
            # The failure this exists to catch: commanded off, meter says full.
            STATE["plug"] = {
                "w": 43.5, "v": 120.9, "age_s": 3, "verdict": -1, "cycling": False, "flips": 0,
                "expect_w": PLUG_BASELINE[min(max(0, int(STATE["speed"])), 12)],
                "implied_spd": 12,
            }  # fmt: skip
        elif mode == "cycling":
            # The 2026-08-20 night: one speed held, the meter alternating between
            # the fan stopped (~4 W) and flat out (~45 W). The reading flips
            # every 30 s of wall clock so a watching console sees it move.
            running = int(time.time() / 30) % 2 == 0
            STATE["plug"] = {
                "w": 45.1 if running else 4.3,
                "v": 120.9,
                "age_s": 3,
                "verdict": -1,
                "cycling": True,
                "flips": 5,
                "expect_w": PLUG_BASELINE[min(max(0, int(STATE["speed"])), 12)],
                "implied_spd": 12 if running else 0,
            }
        else:
            speed = min(max(0, int(STATE["speed"])), 12)
            STATE["plug"] = {
                "w": PLUG_BASELINE[speed],
                "v": 120.9,
                "age_s": 3,
                "verdict": 1,
                "cycling": False,
                "flips": 0,
                "expect_w": PLUG_BASELINE[speed],
                "implied_spd": speed,
            }
        return self._json(200, STATE)

    def _device(self, _query: Query) -> None:
        return self._json(200, DEVICE)

    def _stats(self, _query: Query) -> None:
        return self._json(200, STATS)

    def _sensors(self, _query: Query) -> None:
        return self._json(
            200,
            {
                "ok": True,
                "temp_c": 23.86,
                "rh": 38.9,
                "hpa": 999.9,
                # The off-board chain, warmed up: raws plus live indices.
                "voc_raw": 30125,
                "nox_raw": 15810,
                "voc": 93,
                "nox": 1,
                # The on-board sensor reads warm and dry next to the regulator.
            },
        )

    def _events(self, _query: Query) -> None:
        now = int(time.time())
        body = "\n".join(
            f"{now - i * 30} {1000 - i * 30} health rssi=-63 heap=46724 drops=0" for i in range(30)
        )
        return self._send(200, body, "text/plain")

    def _history(self, query: Query) -> None:
        days = query.get("days", [None])[0]
        if days not in ("1", "7", "30", "60"):
            return self._json(400, {"error": "days must be 1, 7, 30 or 60"})
        if days != "1" and not (SCEN["card"] and SCEN["synced"]):
            return self._json(503, {"error": "sd card not mounted"})
        return self._json(200, history(int(days)))

    def _boots(self, query: Query) -> None:
        days = query.get("days", [None])[0]
        if days not in ("1", "7", "30", "60"):
            return self._json(400, {"error": "days must be 1, 7, 30 or 60"})
        if not (SCEN["card"] and SCEN["synced"]):
            return self._json(503, {"error": "sd card not mounted"})
        return self._json(200, {"boots": boots(int(days))})

    def _csv(self, query: Query) -> None:
        # Range and columns both mirror web_history.cpp exactly. They had
        # drifted -- 8 columns and a 30-day cap against the firmware's 13 and
        # 60 -- so the mock was certifying an export the device never emits.
        if "days" in query:
            raw = query["days"][0]
            if not raw.isdigit() or not (1 <= int(raw) <= 60):
                return self._json(400, {"error": "days must be 1-60"})
        return self._send(200, CSV_HEADER + CSV_ROW, "text/csv")

    def _reply(self, reply: Reply, ctype: str) -> None:
        code, body = reply
        if isinstance(body, str):
            return self._send(code, body, ctype)
        return self._json(code, body)

    def _archive(self, _query: Query) -> None:
        return self._json(*archive())

    def _minute(self, query: Query) -> None:
        return self._reply(minute(query.get("day", [""])[0]), "text/csv")

    def _month(self, query: Query) -> None:
        return self._reply(month(query.get("month", [""])[0]), "text/csv")

    def _events_file(self, query: Query) -> None:
        return self._reply(events(query.get("part", [None])[0]), "text/plain")

    # --- writes -----------------------------------------------------------
    def _set(self, query: Query) -> None:
        raw = query.get("speed", [None])[0]
        if raw is None or not raw.isdigit() or not (0 <= int(raw) <= 12):
            return self._json(400, {"error": "0-12 only"})
        STATE["speed"] = int(raw)
        STATE["uptime_s"] += 1  # so the console's ordering guard sees progress
        return self._json(200, STATE)

    # Every argument handle_config() in net/web_controls.cpp accepts. A key missing here
    # is not a harmless omission: the mock answers 200 and echoes STATE back
    # unchanged, so the console looks like it applied a setting that went
    # nowhere. onf/offf were missing exactly that way, which is why the
    # differential steppers had never been exercised end to end by anything.
    # tests/test_web_contract.py::test_mock_accepts_every_config_arg keeps this
    # in step with the firmware.
    CONFIG_KEYS: dict[str, tuple[str, Callable[[str], object]]] = {
        "gason": ("gas_on", int),
        "gasspd": ("gas_spd", int),
        "gasvoc": ("gas_voc", int),
        "gasnox": ("gas_nox", int),
        "ckwh": ("cost_kwh", float),
        "auto": ("auto", int),
        "max": ("auto_max", int),
        "min": ("auto_min", int),
        "onf": ("on_f", float),
        "offf": ("off_f", float),
        "flooron": ("floor_on", int),
        "floorf": ("floor_f", float),
        "starton": ("start_on", int),
        "startf": ("start_f", float),
        "winter": ("winter", int),
    }

    # The ranges handle_config() enforces. Without these the mock happily
    # stored auto_max=99 and gas_voc=99999 and echoed them back, so the
    # console could be dogfooded into states the device would never produce.
    CONFIG_RANGE = {
        "auto": (0, 1),
        "gason": (0, 1),
        "max": (1, 12),
        "min": (0, 12),
        "gasspd": (1, 12),
        "gasvoc": (200, 500),
        "gasnox": (3, 100),
        "ckwh": (0.01, 2.0),
        "onf": (0.5, 20.0),
        "offf": (0.0, 20.0),
        "flooron": (0, 1),
        "floorf": (32.0, 100.0),
        "starton": (0, 1),
        "startf": (32.0, 120.0),
        "winter": (0, 1),
    }

    # The on/off arguments: 0/1 on the wire, booleans in the state.
    CONFIG_SWITCHES = ("auto", "gason", "flooron", "starton", "winter")

    # What fan::set_winter() remembers: the setup the button replaced.
    BEFORE_WINTER: dict[str, object] = {}

    def _winter(self, on: bool) -> None:
        """fan::set_winter(): on swaps in auto with both limits, off undoes it."""
        if on == STATE["winter"]:
            return
        if on:
            keep = ("auto", "floor_on", "start_on", "speed")
            self.BEFORE_WINTER.update({k: STATE[k] for k in keep})
            STATE.update(winter=True, auto=True, floor_on=True, start_on=True)
            return
        before = self.BEFORE_WINTER
        # Auto already off: the fan was taken over by hand since, so leave it.
        if STATE["auto"] and not before["auto"]:
            STATE.update(auto=False, speed=before["speed"])
        STATE.update(winter=False, floor_on=before["floor_on"], start_on=before["start_on"])

    def _config(self, query: Query) -> None:
        updates: dict[str, object] = {}
        for arg, (key, cast) in self.CONFIG_KEYS.items():
            if arg not in query:
                continue
            raw = query[arg][0]
            try:
                if not raw or raw != raw.strip():
                    raise ValueError("invalid numeric value")
                value = cast(raw)
            except ValueError:
                return self._json(400, {"error": f"bad {arg}"})
            span = self.CONFIG_RANGE.get(arg)
            if span is not None and isinstance(value, (int, float)):
                lo, hi = span
                if not (lo <= value <= hi):
                    return self._json(400, {"error": f"bad {arg}"})
            updates[key] = bool(value) if arg in self.CONFIG_SWITCHES else value
        if "winter" in updates:
            self._winter(bool(updates.pop("winter")))
        STATE.update(updates)
        # Winter mode promises both limits, so losing either one ends it.
        if not (STATE["floor_on"] and STATE["start_on"]):
            STATE["winter"] = False
        STATE["uptime_s"] += 1
        return self._json(200, STATE)

    def _display(self, _query: Query) -> None:
        if not SCEN["panel_ready"]:
            # Exactly what handle_display() answers before the first render.
            return self._json(
                200,
                {
                    "ready": False,
                    "w": 0,
                    "h": 0,
                    "stride": 0,
                    "tricolor": False,
                    "age_s": -1,
                    "black": "",
                    "red": "",
                },
            )
        black, red = display_frame()
        return self._json(
            200,
            {
                "ready": True,
                "w": DISP_W,
                "h": DISP_H,
                "stride": DISP_STRIDE,
                # The fitted glass showed red (2026-08-12), so the mock stands
                # in for the TRICOLOR part and the console renders the red
                # accents by default, matching the device.
                "tricolor": True,
                "age_s": 42,
                "black": base64.b64encode(bytes(black.buf)).decode(),
                "red": base64.b64encode(bytes(red.buf)).decode(),
            },
        )

    def _display_refresh(self, _query: Query) -> None:
        return self._json(200, {"ok": True})

    # Test-only credential; production builds default to disabled admin access.
    EXAMPLE_TOKEN = "example-update-token"

    def _token_ok(self, _query: Query) -> bool:
        return self.headers.get("X-Fan-Token", "") == self.EXAMPLE_TOKEN

    # Every argument handle_provision() in net/web_provision.cpp accepts, in
    # the same order. tests/test_web_contract.py pins the two lists together.
    PROVISION_KEYS = (
        "ssid",
        "pass",
        "mqtt_host",
        "mqtt_port",
        "mqtt_user",
        "mqtt_pass",
        "lat",
        "lon",
        "ha_url",
        "ha_token",
    )

    def _provision(self, query: Query) -> None:
        if not self._token_ok(query):
            return self._json(403, {"error": "bad token"})
        given = {k: query[k][0] for k in self.PROVISION_KEYS if k in query}
        if not given:
            return self._json(400, {"error": "no fields"})
        caps = {
            "ssid": 32,
            "pass": 64,
            "mqtt_host": 64,
            "mqtt_user": 64,
            "mqtt_pass": 64,
            "lat": 16,
            "lon": 16,
            "ha_url": 79,
            "ha_token": 256,
        }
        for k, v in given.items():
            if k == "mqtt_port":
                if not v.isdigit() or not (1 <= int(v) <= 65535):
                    return self._json(400, {"error": "bad mqtt_port"})
            elif len(v) > caps[k] or (k == "ssid" and not v):
                return self._json(400, {"error": f"bad {k}"})
            elif k == "ha_url" and v and not v.startswith("http://"):  # NOSONAR - see net/ha_url.h
                return self._json(400, {"error": f"bad {k}"})
        # Mirror what the device would come back reporting after its reboot;
        # secrets are stored nowhere and echoed nowhere, same as the firmware.
        host, _, port = DEVICE["broker"].rpartition(":")
        DEVICE["ssid"] = given.get("ssid", DEVICE["ssid"])
        DEVICE["broker"] = f"{given.get('mqtt_host', host)}:{given.get('mqtt_port', port)}"
        for k in ("mqtt_user", "lat", "lon", "ha_url"):
            if k in given:
                DEVICE[k] = given[k]
        return self._json(200, {"ok": True, "note": "rebooting with the new credentials"})

    def _update(self, query: Query) -> None:
        # Drain the multipart body either way: HTTP/1.1 keep-alive means an
        # unread body becomes the next request's first bytes.
        length = int(self.headers.get("Content-Length") or 0)
        if length:
            self.rfile.read(length)
        if not self._token_ok(query):
            return self._json(403, {"error": "bad token"})
        # The board "reboots": a new boot, the other slot, and -- when the
        # ota_fw knob names a version -- that version, confirmed. Without the
        # knob it comes back on the SAME fw, which is what a rollback looks like.
        STATE["boots"] = int(STATE["boots"]) + 1
        STATE["slot"] = "ota_1" if STATE.get("slot") == "ota_0" else "ota_0"
        if SCEN["ota_fw"]:
            STATE["fw"] = SCEN["ota_fw"]
            STATE["confirmed"] = True
        return self._json(200, {"ok": True, "note": "rebooting into new slot"})

    def _needs_token(self, _query: Query) -> None:
        # Token-guarded on the real device; the mock always refuses, which is
        # what the console's error path should be exercised against.
        return self._json(403, {"error": "bad token"})

    def _plugtrace(self, query: Query) -> None:
        """The raw meter polls, as net/web_debug serves them.

        Token-guarded like its neighbours in web_debug.cpp. Under the
        `cycling` scenario the samples alternate stopped/full the way the
        2026-08-20 night did, so a reader of this endpoint sees the shape the
        five-minute history row cannot hold.
        """
        if not self._token_ok(query):
            # A silent return would close the socket with no response at all,
            # which reads to a client as "the device died" rather than "you
            # need a token" -- the guard has to answer.
            return self._json(403, {"error": "bad token"})
        cycling = SCEN["plug"] == "cycling"
        speed = min(max(0, int(STATE["speed"])), 12)
        watts: list[float | None] = []
        cls: list[int] = []
        for i in range(60):
            if SCEN["plug"] in ("none", "silent"):
                watts.append(None)
                cls.append(0)
            elif cycling:
                running = i % 2 == 0
                watts.append(45.1 if running else 4.3)
                cls.append(1 if running else -1)
            else:
                watts.append(PLUG_BASELINE[speed])
                cls.append(1 if speed else -1)
        return self._json(
            200,
            {"poll_s": 15, "n": len(watts), "w": watts, "spd": [speed] * len(watts), "cls": cls},
        )

    READS = {
        "/health": _health,
        "/": _page,
        "/index.html": _page,
        "/api/state": _state,
        "/api/device": _device,
        "/api/stats": _stats,
        "/api/sensors": _sensors,
        "/api/events": _events,
        "/api/history": _history,
        "/api/boots": _boots,
        "/api/display": _display,
        "/download.csv": _csv,
        "/api/archive": _archive,
        "/minute.csv": _minute,
        "/month.csv": _month,
        "/events.log": _events_file,
        # Reads, but token-guarded: a core dump is a RAM snapshot and RAM holds
        # the token, the WiFi PSK and the MQTT password. See handle_crash().
        "/api/crash": _needs_token,
        "/api/crash.bin": _needs_token,
        # Diagnostic reads, token-guarded like the rest of web_debug.cpp.
        "/api/plugtrace": _plugtrace,
    }
    WRITES = {
        "/api/set": _set,
        "/api/config": _config,
        "/api/display/refresh": _display_refresh,
        "/api/provision": _provision,
        "/api/raw": _needs_token,
        "/api/restart": _needs_token,
        "/api/sdformat": _needs_token,
        "/api/sdpurge": _needs_token,
        "/update": _update,
    }


class SSE(BaseHTTPRequestHandler):
    """The live-state stream, mirrored from net/sse.cpp: the device serves the
    console on 80 and SSE on 8081, the mock serves the console on PORT and SSE
    on PORT+1 (api.ts derives the offset from location.port). Same CORS rule
    as the firmware: echo an allowlisted Origin, never *, and drop a foreign
    one without streaming a byte. One state frame per second; a client that
    goes away is just a closed socket, not an error worth logging."""

    def log_message(self, *args: object) -> None:
        pass

    def do_GET(self) -> None:
        origin = self.headers.get("Origin")
        if origin is not None and origin not in SELF_ORIGINS:
            self.close_connection = True
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        if origin:
            self.send_header("Access-Control-Allow-Origin", origin)
        self.end_headers()
        try:
            while not SCEN["down"]:  # /_die silences the stream like the device dying
                self.wfile.write(b"data: " + json.dumps(STATE).encode() + b"\n\n")
                self.wfile.flush()
                time.sleep(1.0)
        except OSError:
            pass  # client closed the tab; EventSource cleanup, not a failure


if __name__ == "__main__":
    # Loopback only, and plain HTTP by design: the device this stands in for
    # serves plain HTTP and cannot do otherwise. NOSONAR (S5332), matching the
    # decision already documented in scripts/deploy.sh.
    import threading

    try:
        _sse_srv = ThreadingHTTPServer(("127.0.0.1", PORT + 1), SSE)  # NOSONAR
        threading.Thread(target=_sse_srv.serve_forever, daemon=True).start()
    except OSError:
        # A neighbour owns PORT+1. The console's poll covers state anyway, so
        # say so and keep serving rather than refusing to start.
        print(f"port {PORT + 1} busy; live SSE stream disabled", file=_sys.stderr)
    ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()  # NOSONAR
