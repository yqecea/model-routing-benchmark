"""Payroll CSV: one row per worker and week, hours as decimals with two places."""
from __future__ import annotations

import csv
import io

from .model import WeekReport

HEADER = ("badge", "name", "week", "worked_hours", "break_hours", "night_hours", "open_problems")


def as_hours(minutes: int) -> str:
    return f"{minutes / 60:.2f}"


def payroll_csv(reports: list[WeekReport]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(HEADER)
    for r in reports:
        w.writerow((r.badge, r.name, r.week, as_hours(r.worked), as_hours(r.breaks), as_hours(r.night), len(r.problems)))
    return buf.getvalue()
