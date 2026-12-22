"""Exercise real firmware handlers; fake only the Arduino platform boundary."""

from pathlib import Path
import shutil
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
HOST = ROOT / "tests/firmware_host"
SRC = ROOT / "firmware/arduino/src"


def build(out: Path, main: str, includes: list[Path], modules: list[str]) -> Path:
    compiler = shutil.which("c++")
    assert compiler, "A C++ compiler is required for production-handler regressions"
    command = [compiler, "-std=c++17", "-Wall", "-Wextra", "-Werror"]
    for directory in includes:
        command += ["-I", str(directory)]
    command += [str(HOST / main), *(str(SRC / m) for m in modules), "-o", str(out)]
    done = subprocess.run(command, capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    return out


@pytest.fixture(scope="module")
def firmware_handlers(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return build(
        tmp_path_factory.mktemp("firmware-handlers") / "handlers",
        "handlers.cpp",
        [HOST / "stubs", SRC],
        [
            "net/web_controls.cpp",
            "net/web_provision.cpp",
            "net/creds.cpp",
            "fan/control.cpp",
            "fan/gas_boost.cpp",
        ],
    )


@pytest.fixture(scope="module")
def firmware_io(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The modules that talk to the outside: a broker, two sensors on a cable
    and Home Assistant. SRC precedes the shared stubs so sensors/air.h and
    friends are the real ones."""
    return build(
        tmp_path_factory.mktemp("firmware-io") / "io",
        "io.cpp",
        [HOST / "io_stubs", SRC, HOST / "stubs"],
        [
            "net/mqtt_link.cpp",
            "net/plug.cpp",
            "net/creds.cpp",
            "fan/control.cpp",
            "fan/gas_boost.cpp",
            "sensors/air.cpp",
        ],
    )


@pytest.fixture(scope="module")
def firmware_card(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Everything that keeps files on the card, and hands them out."""
    # generated_wire.h is build output: a fresh clone does not have it yet.
    subprocess.run([sys.executable, str(ROOT / "scripts/gen_wire_keys.py")], check=True)
    return build(
        tmp_path_factory.mktemp("firmware-card") / "card",
        "card.cpp",
        [HOST / "card_stubs", SRC, HOST / "stubs"],
        ["storage/sdcard.cpp", "storage/minute_log.cpp", "net/web_archive.cpp"],
    )


@pytest.mark.parametrize(
    "case",
    [
        "credential-length",
        "credential-port",
        "credential-storage",
        "credential-success",
        "credential-migration",
        "meter-login",
        "meter-refused",
        "meter-storage",
        "numeric-speed",
        "numeric-config",
        "limit-config",
        "gas-config",
        "exhaust",
        "winter-manual",
        "winter-auto",
        "winter-by-hand",
        "winter-limit-off",
        "auto-starts-over",
        "winter-reboot",
        "winter-refused",
        "numeric-raw",
        "actuator-write",
        "actuator-attach",
        "query-auth",
        "public-token",
        "origin",
        "token-rotation",
        "token-storage",
        "token-bootstrap",
        "token-bootstrap-failure",
    ],
)
def test_production_handler(firmware_handlers: Path, case: str) -> None:
    subprocess.run([str(firmware_handlers), case], check=True, capture_output=True, text=True)


@pytest.mark.parametrize(
    "case",
    [
        "reconnect-keeps-speed",
        "boot-keeps-speed",
        "echo-keeps-auto",
        "overlapping-echoes",
        "command-takes-over",
        "climate-without-barometer",
        "thermometer-returns",
        "thermometer-late",
        "gas-sensor-returns",
        "exhaust-warmup",
        "one-second",
        "meter-survives-release",
        "meter-unset",
        "meter-alert",
        "meter-outage",
    ],
)
def test_production_io(firmware_io: Path, case: str) -> None:
    done = subprocess.run([str(firmware_io), case], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr


@pytest.mark.parametrize(
    "case",
    [
        "minute-rows",
        "minute-days",
        "minute-torn-row",
        "minute-no-clock",
        "minute-card-pulled",
        "minute-write-refused",
        "log-archive",
        "log-no-clock",
        "log-rename-refused",
        "list",
        "downloads",
        "bad-names",
        "no-card",
        "read-fails",
    ],
)
def test_production_card(firmware_card: Path, case: str) -> None:
    done = subprocess.run([str(firmware_card), case], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
