"""Working-time rules (ArbZG section 4 breaks, night premium window)."""
from __future__ import annotations

from datetime import datetime, timedelta

from . import tz

# (worked more than N minutes, deduct M minutes), longest first
BREAK_RULES = ((9 * 60, 45), (6 * 60, 30))
NIGHT_FROM, NIGHT_TO = 23, 6  # site wall-clock hours


def break_minutes(worked: int) -> int:
    return next((m for limit, m in BREAK_RULES if worked > limit), 0)


def night_minutes(start: datetime, end: datetime) -> int:
    """Minutes of [start, end) that fall between 23:00 and 06:00 site time."""
    total = 0
    d = tz.local_day(start) - timedelta(days=1)
    while d <= tz.local_day(end):
        lo, hi = tz.at_local(d, NIGHT_FROM), tz.at_local(d + timedelta(days=1), NIGHT_TO)
        overlap = (min(end, hi) - max(start, lo)).total_seconds()
        if overlap > 0:
            total += int(overlap // 60)
        d += timedelta(days=1)
    return total
