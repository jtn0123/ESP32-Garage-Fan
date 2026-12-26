"""The HTTP contract, exercised end to end against scripts/mock_device.py.

Every assertion here was first checked by hand against the real device on
2026-08-11; this turns that session into a regression suite. It runs against
the mock, so it pins the CONTRACT rather than the firmware -- an on-hardware
pass is still what proves the firmware honours it. Passing here is necessary
and not sufficient, which is the same caveat written at the top of the mock.
"""

from __future__ import annotations

import base64
from collections.abc import Iterator
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import time
from typing import Any
import urllib.error
from urllib.parse import parse_qs, urlencode, urlsplit, urlunsplit
import urllib.request

import pytest

ROOT = Path(__file__).resolve().parents[1]
MOCK = ROOT / "scripts" / "mock_device.py"
CONSOLE = ROOT / "web" / "dist" / "console.html"


def _pick_port() -> int:
    """A free port, for the mock fixture to try.

    This used to be a hardcoded 8099, and the fixture SKIPPED when something
    already held it -- so a stray dogfooding mock (or a parallel run) turned
    the whole HTTP contract suite green without executing a single request.
    A suite that silently does not run is worse than one that fails.
    """
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


# Set by the mock fixture once its server is really listening.
BASE = ""

# The knob table itself, so the reset-coverage test below compares against the
# mock's own definition rather than a second copy of the list that would drift.
sys.path.insert(0, str(ROOT / "scripts"))
from mock_state import SCEN_SPEC  # noqa: E402


def _free(port: int) -> bool:
    with socket.socket() as s:
        return s.connect_ex(("127.0.0.1", port)) != 0


def _start_mock(port: int) -> subprocess.Popen[bytes] | None:
    """The mock, listening on this port, or None if it lost the port to someone else."""
    proc = subprocess.Popen(
        [sys.executable, str(MOCK)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        env={**os.environ, "MOCK_PORT": str(port)},
    )
    for _ in range(100):
        time.sleep(0.1)
        if proc.poll() is not None:
            _, raw = proc.communicate()
            err = (raw or b"").decode(errors="replace")
            assert "Address already in use" in err, f"mock device did not start:\n{err[-2000:]}"
            return None
        if not _free(port):
            return proc
    proc.kill()
    proc.communicate()
    pytest.fail("mock device did not start in 10 seconds")


@pytest.fixture(scope="module")
def mock() -> Iterator[subprocess.Popen[bytes]]:
    if not CONSOLE.exists():
        pytest.skip("web/dist/console.html not built")
    global BASE
    # A free port can be taken before the mock binds it: by another xdist worker, or
    # by any outgoing connection. That mock exits at once, so try another port.
    for _ in range(5):
        port = _pick_port()
        proc = _start_mock(port)
        if proc is not None:
            break
    else:
        pytest.fail("mock device did not start")
    BASE = f"http://127.0.0.1:{port}"
    yield proc
    proc.terminate()
    # communicate(), not wait() then read(): nothing drains the stderr pipe
    # while the tests run, so a chatty mock could fill the OS buffer, block on
    # write and hang the suite. kill() on timeout keeps a stubborn mock from
    # holding the port for every later run.
    try:
        _, raw = proc.communicate(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()
        _, raw = proc.communicate()
    err = (raw or b"").decode(errors="replace")
    # A traceback here means a request crashed a handler, which is a defect
    # even when the response looked fine.
    assert "Traceback" not in err, f"mock raised during the suite:\n{err[-2000:]}"


def req(path: str, method: str = "GET", origin: str | None = None) -> tuple[int, bytes]:
    parts = urlsplit(path)
    query = parse_qs(parts.query, keep_blank_values=True)
    token = query.pop("token", [""])[0]
    headers = {"X-Fan-Token": token} if token else {}
    data = None
    if method == "POST" and parts.path == "/api/provision":
        data = urlencode(query, doseq=True).encode()
        headers["Content-Type"] = "application/x-www-form-urlencoded"
        query = {}
    path = urlunsplit(("", "", parts.path, urlencode(query, doseq=True), ""))
    r = urllib.request.Request(BASE + path, method=method, headers=headers, data=data)
    if origin:
        r.add_header("Origin", origin)
    try:
        with urllib.request.urlopen(r, timeout=5) as f:
            return f.status, f.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def get_json(path: str) -> Any:
    """Any on purpose: this is the wire, and the wire is untyped. Every caller
    asserts the shape it needs, which is the honest place for that check."""
    status, body = req(path)
    assert status == 200, f"{path} -> {status}"
    return json.loads(body)


def scen(**kw: object) -> None:
    q = "&".join(f"{k}={str(v).lower() if isinstance(v, bool) else v}" for k, v in kw.items())
    status, _ = req(f"/_scen?{q}")
    assert status == 200, f"scenario {q} rejected"


# ------------------------------------------------------------------- writes


def test_health_ready_and_read_only(mock: subprocess.Popen[bytes]) -> None:
    status, body = req("/health")
    assert status == 200
    assert json.loads(body) == {
        "status": "up",
        "mqtt": True,
        "confirmed": True,
        "auto": True,
        "inside_fresh": True,
        "outside_fresh": True,
        "power_ok": True,
        "power_monitored": True,
        "actuator_ok": True,
    }
    assert req("/health", "POST")[0] == 404


@pytest.mark.parametrize("fault", ["mqtt", "confirmed", "inside_fresh", "outside_fresh"])
def test_health_reports_control_dependencies(mock: subprocess.Popen[bytes], fault: str) -> None:
    try:
        scen(**{fault: False})
        status, body = req("/health")
        assert status == 503
        health = json.loads(body)
        assert health["status"] == "down"
        assert health[fault] is False
    finally:
        scen(**{fault: True})


def test_health_manual_mode_does_not_require_weather(mock: subprocess.Popen[bytes]) -> None:
    try:
        req("/api/config?auto=0", "POST")
        scen(inside_fresh=False, outside_fresh=False, card=False)
        assert req("/health")[0] == 200
        scen(mqtt=False)
        assert req("/health")[0] == 503
    finally:
        req("/api/config?auto=1", "POST")
        scen(inside_fresh=True, outside_fresh=True, card=True, mqtt=True)


def test_health_does_not_answer_when_controller_is_down(mock: subprocess.Popen[bytes]) -> None:
    try:
        scen(down=True)
        with pytest.raises((OSError, urllib.error.URLError)):
            req("/health")
    finally:
        scen(down=False)


@pytest.mark.parametrize(
    "profile,code", [("bad", 503), ("cycling", 503), ("silent", 503), ("none", 200)]
)
def test_health_checks_an_optional_power_meter(
    mock: subprocess.Popen[bytes], profile: str, code: int
) -> None:
    try:
        scen(plug=profile)
        status, body = req("/health")
        assert status == code
        health = json.loads(body)
        assert health["power_ok"] is (code == 200)
        # Without a meter "ok" means nobody is looking, and this is what says so.
        assert health["power_monitored"] is (profile != "none")
    finally:
        scen(plug="ok")


@pytest.mark.parametrize("path", ["/api/set?speed=0", "/api/config?auto=0", "/api/raw?high_pct=0"])
def test_mutating_routes_refuse_GET(mock: subprocess.Popen[bytes], path: str) -> None:
    """They answered GET until 1.14.23, so any page could fire them with <img>."""
    status, _ = req(path)
    assert status == 404, f"GET {path} should not reach a mutating handler"


@pytest.mark.parametrize("path", ["/api/set?speed=0", "/api/config?auto=0"])
def test_mutating_routes_refuse_a_foreign_origin(mock: subprocess.Popen[bytes], path: str) -> None:
    """POST-only is not enough: a cross-origin form POSTs without a preflight."""
    status, body = req(path, "POST", origin="http://evil.example")
    assert status == 403
    assert b"cross-origin" in body


def test_lookalike_origins_are_refused(mock: subprocess.Popen[bytes]) -> None:
    for origin in (
        "http://127.0.0.1.evil.example",
        "http://localhost.evil.example",
        "null",
        "https://127.0.0.1:8099",
    ):
        status, _ = req("/api/set?speed=1", "POST", origin=origin)
        assert status == 403, f"{origin} should not be accepted as self"


def test_the_console_origin_is_accepted(mock: subprocess.Popen[bytes]) -> None:
    status, _ = req("/api/set?speed=4", "POST", origin=BASE)
    assert status == 200
    assert get_json("/api/state")["speed"] == 4


def test_a_non_browser_caller_with_no_origin_is_accepted(mock: subprocess.Popen[bytes]) -> None:
    """curl and deploy.sh send no Origin; rejecting them buys nothing."""
    status, _ = req("/api/set?speed=6", "POST")
    assert status == 200
    assert get_json("/api/state")["speed"] == 6


def test_out_of_range_speed_is_refused(mock: subprocess.Popen[bytes]) -> None:
    for bad in ("13", "-1", "abc", ""):
        status, _ = req(f"/api/set?speed={bad}", "POST")
        assert status == 400, f"speed={bad!r} should be refused"


def test_a_cycling_fan_is_reported_distinctly_from_a_disagreement(
    mock: subprocess.Popen[bytes],
) -> None:
    """The cycling profile's wire shape (net/plug_cycle.h via PlugState).

    `cycling` and `flips` ride beside the verdict so the console can say "the
    fan is switching itself on and off" instead of "the meter does not match",
    which is what the 2026-08-20 night looked like through the verdict alone.
    """
    try:
        scen(plug="cycling")
        plug = get_json("/api/state")["plug"]
        assert plug["cycling"] is True
        assert plug["flips"] >= 4  # onset needs four confirmed flips
        assert plug["verdict"] == -1
        # The history carries the per-bucket count so the chart can tint it.
        h = get_json("/api/history?days=1")
        assert len(h["flips"]) == len(h["ts"])
        assert any((f or 0) > 0 for f in h["flips"][-24:])
        assert all(f is None or f >= 0 for f in h["flips"])
        # And the range that makes it legible: one snapshot per five minutes
        # is what drew nine hours of cycling as jitter.
        assert len(h["w_min"]) == len(h["w_max"]) == len(h["ts"])
        assert any(
            lo is not None and hi is not None and hi - lo > 10
            for lo, hi in zip(h["w_min"][-24:], h["w_max"][-24:])
        ), "a cycling bucket must record a wide draw range"
    finally:
        scen(plug="ok")
    plug = get_json("/api/state")["plug"]
    assert plug["cycling"] is False
    assert plug["flips"] == 0
    assert all(not (f or 0) for f in get_json("/api/history?days=1")["flips"])


def test_the_state_says_what_the_speed_should_draw(mock: subprocess.Popen[bytes]) -> None:
    """`45.1 W` means nothing on its own.

    expect_w and implied_spd ride WITH the reading so the console (and a
    person reading /api/state over curl at 3 a.m.) can see "measured 45, the
    commanded speed draws 30, that looks like speed 12" without a lookup
    table in their head. The 2026-08-20 tape carried only the commanded
    number and the raw watts, which is why nine hours of it read as noise.
    """
    req("/api/set?speed=9", "POST")
    plug = get_json("/api/state")["plug"]
    assert plug["expect_w"] == pytest.approx(plug["w"], abs=0.6)
    assert plug["implied_spd"] == 9


def test_the_raw_meter_trace_is_served_and_guarded(mock: subprocess.Popen[bytes]) -> None:
    """/api/plugtrace: the shape an episode has, which no log line can hold.

    Token-guarded like the rest of web_debug.cpp, and parallel arrays of the
    same length -- a trace whose columns disagree would pair one poll's watts
    with another's speed.
    """
    status, _ = req("/api/plugtrace")
    assert status == 403, "the trace must be token-guarded like its neighbours"
    tr = get_json("/api/plugtrace?token=example-update-token")
    assert tr["poll_s"] == 15
    assert tr["n"] == len(tr["w"]) == len(tr["spd"]) == len(tr["cls"])
    assert all(c in (-1, 0, 1) for c in tr["cls"])
    try:
        scen(plug="cycling")
        cyc = get_json("/api/plugtrace?token=example-update-token")
        # Alternating stopped/running is the signature the 5-minute row cannot
        # show: the samples must actually swing, not sit at one level.
        assert min(cyc["w"]) < 10 < max(cyc["w"])
        assert 1 in cyc["cls"] and -1 in cyc["cls"]
    finally:
        scen(plug="ok")


# ------------------------------------------------------------------ history


@pytest.mark.parametrize("days", ["1", "7", "30", "60"])
def test_history_returns_one_shape_for_every_range(
    mock: subprocess.Popen[bytes], days: str
) -> None:
    """The 7/30-day path used to omit ts and four of the seven series."""
    scen(card=True, synced=True)
    h = get_json(f"/api/history?days={days}")
    assert h["source"] in ("sd", "ring")
    series = ["ts", "temp_c", "rh", "hpa", "out_f", "batt_v", "spd", "chg"]
    for name in series:
        assert name in h, f"days={days} response is missing {name}"
    lengths = {len(h[name]) for name in series}
    assert (
        len(lengths) == 1
    ), f"days={days} series lengths disagree: { {n: len(h[n]) for n in series} }"


def test_history_timestamps_are_real_and_ascending(mock: subprocess.Popen[bytes]) -> None:
    h = get_json("/api/history?days=1")
    ts = h["ts"]
    # Before indexing: all() over an empty list is true, so an empty series
    # would slip past the ordering check and fail with an IndexError below,
    # hiding which part of the contract actually broke.
    assert ts, "the 24 h range must return at least one row"
    assert all(b > a for a, b in zip(ts, ts[1:])), "timestamps must increase"
    assert ts[0] > 1_600_000_000, "timestamps must be real epochs, not indices"


@pytest.mark.parametrize("days", ["0", "2", "90", "abc", ""])
def test_history_rejects_undocumented_ranges(mock: subprocess.Popen[bytes], days: str) -> None:
    """A malformed question gets an error, not the ring wearing the label."""
    status, _ = req(f"/api/history?days={days}")
    assert status == 400


def test_history_without_days_is_refused(mock: subprocess.Popen[bytes]) -> None:
    status, _ = req("/api/history")
    assert status == 400


def test_a_range_the_card_cannot_answer_is_503_not_substituted_data(
    mock: subprocess.Popen[bytes],
) -> None:
    """Serving 24 h of RAM under a 30-day request is the failure this prevents."""
    scen(card=False)
    try:
        for days in ("7", "30", "60"):
            status, body = req(f"/api/history?days={days}")
            assert status == 503, f"days={days} with no card should be 503, got {status}"
            assert b"error" in body
    finally:
        scen(card=True)


def test_resetting_the_rows_knob_does_not_break_history(mock: subprocess.Popen[bytes]) -> None:
    """rows=none is the documented reset; it crashed every later history and
    boots request with int(None) until 2026-08-20 (found dogfooding the
    knobs). A reset knob must behave exactly like an untouched one."""
    scen(rows=3)
    scen(rows="none")
    try:
        h = get_json("/api/history?days=1")
        assert len(h["ts"]) > 3, "reset card still answering like a 3-row one"
        get_json("/api/boots?days=1")
    finally:
        scen(rows=60 * 288)


def test_an_outage_is_visible_as_a_gap_in_the_timestamps(mock: subprocess.Popen[bytes]) -> None:
    scen(card=True, gap_at=50)
    try:
        h = get_json("/api/history?days=1")
        ts, step = h["ts"], h["interval_s"]
        gaps = [b - a for a, b in zip(ts, ts[1:]) if b - a > step * 1.5]
        assert gaps, "a dark stretch must remain visible in the timestamps"
    finally:
        scen(gap_at="none")


# ----------------------------------------------------------------- download


def test_download_csv_has_the_full_column_set(mock: subprocess.Popen[bytes]) -> None:
    # The firmware's kCsvHeader, verbatim. This pinned the pre-1.14.47 set of
    # eight for weeks without anyone noticing, because the whole module was
    # being SKIPPED whenever port 8099 was busy -- which is why the port is
    # now chosen dynamically.
    status, body = req("/download.csv?days=30")
    assert status == 200
    header = body.decode().splitlines()[0]
    assert header == (
        "epoch,temp_c,rh,hpa,outside_f,speed,batt_v,chg,watts,voc_raw,nox_raw,voc,nox,flips,w_min,w_max"
    )


def test_download_csv_spans_the_same_range_the_charts_offer(mock: subprocess.Popen[bytes]) -> None:
    """60 days is a chart range, so it must also be an export range."""
    status, _ = req("/download.csv?days=60")
    assert status == 200


@pytest.mark.parametrize("days", ["0", "61", "abc"])
def test_download_csv_rejects_a_bad_range(mock: subprocess.Popen[bytes], days: str) -> None:
    """It used to clamp silently and label the file with the wrong span."""
    status, _ = req(f"/download.csv?days={days}")
    assert status == 400


# --------------------------------------------------------------------- misc


def test_state_carries_everything_the_console_and_deploy_need(
    mock: subprocess.Popen[bytes],
) -> None:
    s = get_json("/api/state")
    for field in (
        "fw",
        "confirmed",
        "last_reset",
        "sd_total_mb",
        "sd_free_mb",
        "drops",
        "boots",
        "uptime_s",
        "mqtt",
        "speed",
        "auto",
    ):
        assert field in s, f"/api/state is missing {field}"


def test_uptime_and_boots_allow_frame_ordering(mock: subprocess.Popen[bytes]) -> None:
    """The console orders frames by (boots, uptime_s); both must be present."""
    a = get_json("/api/state")
    req("/api/set?speed=2", "POST")
    b = get_json("/api/state")
    assert (b["boots"], b["uptime_s"]) >= (a["boots"], a["uptime_s"])


def test_token_guarded_routes_refuse_without_one(mock: subprocess.Popen[bytes]) -> None:
    for path in ("/api/restart", "/api/sdformat", "/api/sdpurge", "/update", "/api/provision"):
        status, _ = req(path, "POST")
        assert status == 403, f"{path} must not act without a token"


def test_provisioning_applies_only_what_it_was_given(mock: subprocess.Popen[bytes]) -> None:
    """The credentials form: changed fields only, validated before applied,
    and the device info afterwards reports what was stored -- never a password."""
    before = get_json("/api/device")
    status, body = req("/api/provision?mqtt_port=99999&token=example-update-token", "POST")
    assert status == 400 and b"mqtt_port" in body
    status, body = req("/api/provision?ssid=&token=example-update-token", "POST")
    assert status == 400, "an empty SSID must be refused, not stored"
    status, body = req(
        "/api/provision?ssid=new-net&pass=s3cret&mqtt_user=fan2&token=example-update-token",
        "POST",
    )
    assert status == 200, body
    after = get_json("/api/device")
    assert after["ssid"] == "new-net" and after["mqtt_user"] == "fan2"
    assert after["broker"] == before["broker"], "untouched fields must stay"
    assert "s3cret" not in json.dumps(after), "a password must never come back down"
    # put it back for the neighbours
    req(
        f"/api/provision?ssid={before['ssid']}&mqtt_user={before['mqtt_user']}&token=example-update-token",
        "POST",
    )


def test_core_dump_reads_require_a_token(mock: subprocess.Popen[bytes]) -> None:
    """A read that hands over the credential guarding every write.

    A core dump is a snapshot of RAM at the fault, and RAM holds g_token, the
    WiFi PSK and the MQTT password. Serving it unauthenticated turns a read into
    full control of the board, so these are the one pair of GETs that are gated.
    Origin checks are no help: they stop a browser on another site from FORGING
    a request, not a client that simply asks.
    """
    for path in ("/api/crash", "/api/crash.bin"):
        status, _ = req(path)
        assert status == 403, f"{path} must not serve a RAM image without a token"


def test_unknown_routes_are_404_json(mock: subprocess.Popen[bytes]) -> None:
    status, body = req("/api/nope")
    assert status == 404
    assert json.loads(body)["error"] == "404"


def test_the_console_page_is_served(mock: subprocess.Popen[bytes]) -> None:
    status, body = req("/")
    assert status == 200
    assert body.lstrip().startswith(b"<!doctype html>")


def test_display_frame_has_two_planes_of_the_right_size(mock: subprocess.Popen[bytes]) -> None:
    """The e-ink mirror's wire shape.

    The console blits these bytes straight to a canvas, so a wrong stride or a
    short plane does not error -- it renders a skewed or truncated picture that
    still looks like a display. Sizes are worth pinning.
    """
    d = get_json("/api/display")
    assert d["ready"] is True
    assert (d["w"], d["h"]) == (250, 122), "the 2.13in FeatherWing is 250x122"
    assert d["stride"] == (d["w"] + 7) // 8 == 32
    expected = d["stride"] * d["h"]
    for plane in ("black", "red"):
        raw = base64.b64decode(d[plane])
        assert len(raw) == expected, f"{plane} plane is {len(raw)} bytes, expected {expected}"
    assert isinstance(d["tricolor"], bool)
    assert d["age_s"] >= -1


def test_display_refresh_is_post_only(mock: subprocess.Popen[bytes]) -> None:
    """Repainting parks the device for seconds; a GET must not be able to."""
    status, _ = req("/api/display/refresh", "POST")
    assert status == 200
    status, _ = req("/api/display/refresh")
    assert status in (404, 405), "a GET must not trigger a panel repaint"


def test_every_scenario_knob_is_in_the_playwright_reset(mock: subprocess.Popen[bytes]) -> None:
    """The e2e reset must restore EVERY knob, not the ones someone remembered.

    web/e2e/harness.ts resets the mock between tests from its own SCEN_DEFAULTS
    literal, and a knob missing from that literal is never restored -- so the
    last spec to flip it decides what every later spec in that worker sees.
    `plug` was missing exactly that way: the two plug-disagreement specs left
    the meter at 43.5 W, and "the DRAW cell shows the measured watts" expected
    20.3 and failed whenever the ordering put it second. It passed for as long
    as the order held, which is the worst way for a test to pass.

    Pinned here rather than in the TypeScript because this side owns the knobs:
    adding one to mock_state.SCEN_SPEC should fail until the reset knows it.
    """
    harness = ROOT / "web" / "e2e" / "harness.ts"
    literal = re.search(
        r"export const SCEN_DEFAULTS = \{(.*?)\n\} as const;", harness.read_text(), re.S
    )
    assert literal, "SCEN_DEFAULTS is no longer a plain object literal in harness.ts"
    reset_keys = set(re.findall(r"^\s*(\w+):", literal.group(1), re.M))
    assert reset_keys == set(SCEN_SPEC), (
        "harness.ts SCEN_DEFAULTS and mock_state.SCEN_SPEC disagree; "
        f"missing from the reset: {sorted(set(SCEN_SPEC) - reset_keys)}, "
        f"unknown to the mock: {sorted(reset_keys - set(SCEN_SPEC))}"
    )


def test_an_accepted_update_reboots_onto_the_knobbed_version(mock: subprocess.Popen[bytes]) -> None:
    """The one-click install watches boots/fw/confirmed after /update; the mock
    must move them the way the board does, and only for the right token."""
    before = get_json("/api/state")
    scen(ota_fw="9.9.9")
    try:
        r = urllib.request.Request(
            BASE + "/update",
            method="POST",
            data=b"fake-image",
            headers={"X-Fan-Token": "example-update-token"},
        )
        with urllib.request.urlopen(r, timeout=5) as f:
            assert f.status == 200
        after = get_json("/api/state")
        assert after["boots"] == before["boots"] + 1
        assert after["fw"] == "9.9.9" and after["confirmed"] is True
        assert after["slot"] != before["slot"]
    finally:
        scen(ota_fw="none", fw=before["fw"])  # put the board back for the neighbours
    assert get_json("/api/state")["fw"] == before["fw"], "the fw knob must restore it"


@pytest.mark.parametrize("bad", ["onf=nan", "onf=2junk", "auto=2", "gasvoc=199", "ckwh=inf"])
def test_invalid_config_does_not_apply_earlier_fields(
    mock: subprocess.Popen[bytes], bad: str
) -> None:
    before = get_json("/api/state")
    assert req(f"/api/config?min=12&{bad}", "POST")[0] == 400
    assert get_json("/api/state")["auto_min"] == before["auto_min"]


def test_legacy_query_token_cannot_provision(mock: subprocess.Popen[bytes]) -> None:
    # Bypass req's transport adapter to send the actual legacy URL.
    r = urllib.request.Request(
        BASE + "/api/provision?ssid=changed&token=example-update-token", method="POST"
    )
    with pytest.raises(urllib.error.HTTPError) as error:
        urllib.request.urlopen(r, timeout=5)
    assert error.value.code == 403


def fetch(path: str) -> tuple[int, str]:
    try:
        with urllib.request.urlopen(BASE + path, timeout=5) as f:
            return f.status, f.read().decode()
    except urllib.error.HTTPError as err:
        return err.code, err.read().decode()


def test_everything_the_archive_lists_can_be_downloaded(mock: subprocess.Popen[bytes]) -> None:
    have = get_json("/api/archive")
    assert sorted(have) == ["first_day", "logs", "months"]
    paths = [f"/minute.csv?day={have['first_day']}", "/events.log"]
    paths += [f"/month.csv?month={m}" for m in have["months"]]
    paths += [f"/events.log?part={name}" for name in have["logs"]]
    for path in paths:
        code, body = fetch(path)
        assert code == 200 and body, path


@pytest.mark.parametrize(
    "path,code",
    [
        ("/minute.csv", 400),
        ("/minute.csv?day=2026-12-21", 400),
        ("/minute.csv?day=20200101", 404),
        ("/month.csv?month=20261", 400),
        ("/month.csv?month=200001", 404),
        ("/events.log?part=../secret", 400),
        ("/events.log?part=20200101", 404),
    ],
)
def test_a_file_that_is_not_there_is_an_error_not_an_empty_file(
    mock: subprocess.Popen[bytes], path: str, code: int
) -> None:
    got, body = fetch(path)
    assert got == code and json.loads(body)["error"]


def test_the_archive_needs_the_card(mock: subprocess.Popen[bytes]) -> None:
    scen(card="false")
    try:
        for path in ("/api/archive", "/minute.csv?day=20261221", "/events.log"):
            assert fetch(path)[0] == 503, path
    finally:
        scen(card="true")
