"""The mock's share of the card: the files net/web_archive.cpp hands out.

Refusals mirror the firmware word for word, because the console shows them to
the person who asked for a day the card does not have.
"""

from __future__ import annotations

import re
import time

from mock_state import SCEN

# storage/minute_row.h::kHeader and storage/csv_row.h::kCsvHeader.
# tests/test_web_contract.py pins both to the firmware.
MINUTE_HEADER = (
    "epoch,seconds,temp_c,temp_c_min,temp_c_max,rh,rh_min,rh_max,voc,voc_min,voc_max,"
    "nox,nox_min,nox_max,watts,watts_min,watts_max,voc_raw,nox_raw,outside_f,speed,why\n"
)
CSV_HEADER = (
    "epoch,temp_c,rh,hpa,outside_f,speed,batt_v,chg,"
    "watts,voc_raw,nox_raw,voc,nox,flips,w_min,w_max\n"
)
CSV_ROW = "1786425931,24.00,40.0,999.9,73.2,9,4.20,1,20.3,30125,17004,93,1,0,20.1,20.6\n"

DAY_S = 86400
# How long this card has kept one-minute rows, today included.
MINUTE_DAYS = 9

Reply = tuple[int, "dict[str, str] | str"]


def _day(ago: int) -> str:
    return time.strftime("%Y%m%d", time.localtime(time.time() - ago * DAY_S))


def _month(ago_days: int) -> str:
    return time.strftime("%Y%m", time.gmtime(time.time() - ago_days * DAY_S))


def _card() -> bool:
    return bool(SCEN["card"])


def archive() -> tuple[int, dict[str, object]]:
    if not _card():
        return 503, {"error": "sd card not mounted"}
    # In no particular order, as a FAT directory comes.
    logs = ["old", f"{_day(30)}-2", _day(30), _day(12)]
    months = sorted({_month(d) for d in range(0, 150, 10)})
    return 200, {"first_day": _day(MINUTE_DAYS - 1), "months": months, "logs": logs}


def minute(day: str) -> Reply:
    if not re.fullmatch(r"[0-9]{8}", day):
        return 400, {"error": "day must be YYYYMMDD"}
    if not _card():
        return 503, {"error": "sd card not mounted"}
    if day not in {_day(i) for i in range(MINUTE_DAYS)}:
        return 404, {"error": "no one-minute readings for that day"}
    row = (
        "1786425900,60,24.00,23.98,24.03,40.0,39.9,40.1,93,91,95,1,1,1,"
        "20.3,20.1,20.6,30125,17004,73.2,9,vent\n"
    )
    return 200, MINUTE_HEADER + row


def month(name: str) -> Reply:
    if not re.fullmatch(r"[0-9]{6}", name):
        return 400, {"error": "month must be YYYYMM"}
    if not _card():
        return 503, {"error": "sd card not mounted"}
    if name not in {_month(d) for d in range(0, 150, 10)}:
        return 404, {"error": "no readings for that month"}
    return 200, CSV_HEADER + CSV_ROW


def events(part: str | None) -> Reply:
    if part is not None and part != "old" and not re.fullmatch(r"[0-9]{8}(-[1-9][0-9]?)?", part):
        return 400, {"error": "no such log"}
    if not _card():
        return 503, {"error": "sd card not mounted"}
    if part is not None and part not in ("old", _day(12), _day(30), f"{_day(30)}-2"):
        return 404, {"error": "no such log"}
    now = int(time.time())
    return 200, "".join(f"{now - i * 30} {9000 - i * 30} health rssi=-63\n" for i in range(30))
