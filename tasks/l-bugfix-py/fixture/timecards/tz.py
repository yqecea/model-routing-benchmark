"""Site time. Every datetime inside the package is aware and in UTC; local time exists only at the edges."""
from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

SITE = ZoneInfo("Europe/Berlin")
UTC = timezone.utc


def localize(wall: datetime) -> datetime:
    """Site wall-clock time (naive) to UTC. In the repeated autumn hour this picks the first pass."""
    if wall.tzinfo is not None:
        raise ValueError(f"expected a naive wall-clock time, got {wall.isoformat()}")
    return wall.replace(tzinfo=SITE).astimezone(UTC)


def local(at: datetime) -> datetime:
    return at.astimezone(SITE)


def local_day(at: datetime) -> date:
    return local(at).date()


def at_local(d: date, hour: int) -> datetime:
    return localize(datetime.combine(d, time(hour)))


def parse_week(week: str) -> tuple[date, date]:
    """'2026-W43' -> (Monday, Sunday) of that ISO week."""
    try:
        year, num = week.split("-W")
        monday = date.fromisocalendar(int(year), int(num), 1)
    except ValueError as e:
        raise ValueError(f"week must look like 2026-W43, got {week!r}") from e
    return monday, monday + timedelta(days=6)


def iso_week(d: date) -> str:
    y, w, _ = d.isocalendar()
    return f"{y}-W{w:02d}"
