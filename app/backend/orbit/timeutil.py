"""All datetimes are stored naive, in the organisation's time zone
(default Asia/Karachi). This keeps Excel output and the UI in local time
and avoids the server's own zone (UTC on cloud hosts) leaking in."""
from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

_tz_name = "Asia/Karachi"
_offset = timedelta(0)  # test hook: shift "now" without touching the clock


def set_timezone(name: str) -> None:
    global _tz_name
    ZoneInfo(name)  # validate
    _tz_name = name


def tz() -> ZoneInfo:
    return ZoneInfo(_tz_name)


def now() -> datetime:
    return (datetime.now(tz()) + _offset).replace(tzinfo=None, microsecond=0)


def set_offset(delta: timedelta) -> None:
    global _offset
    _offset = delta


def to_local(dt: datetime | None) -> datetime | None:
    """Aware datetime -> naive local. Naive input is assumed local already."""
    if dt is None:
        return None
    if dt.tzinfo is not None:
        dt = dt.astimezone(tz()).replace(tzinfo=None)
    return dt.replace(microsecond=0)


def iso(dt: datetime | None) -> str | None:
    return dt.isoformat(timespec="minutes") if dt else None
