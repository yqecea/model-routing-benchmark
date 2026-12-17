"""Weekly hours per worker. A session counts on the site-local day it started."""
from __future__ import annotations

from . import rules, tz
from .model import Punch, Session, WeekReport
from .sessions import build_sessions


def _autumn_change_night(at) -> bool:
    d = tz.local_day(at)
    return d.month == 10 and d.weekday() == 6 and d.day > 24


def session_minutes(s: Session) -> int:
    # A session that ends before it starts is a data error. Payroll must never silently drop or invent
    # hours, so refuse to produce a report until someone fixes the export or adds a correction.
    if s.end is None:
        raise ValueError(f"open session for {s.name}")
    if s.end < s.start and _autumn_change_night(s.start):
        # The terminals log the repeated hour of the October clock change twice; a clock-out that seems to
        # come before the clock-in is really one hour later.
        return s.minutes + 60
    if s.end < s.start:
        raise ValueError(f"session ends before it starts: {s.name} ({s.badge}) "
                         f"{tz.local(s.start):%Y-%m-%d %H:%M} -> {tz.local(s.end):%Y-%m-%d %H:%M}")
    return s.minutes


def week_report(punches: list[Punch], week: str) -> list[WeekReport]:
    monday, sunday = tz.parse_week(week)
    sessions, problems = build_sessions(punches)
    reports: dict[str, WeekReport] = {}

    def report_for(badge: str, name: str) -> WeekReport:
        return reports.setdefault(badge, WeekReport(badge, name, week))

    for s in sessions:
        day = tz.local_day(s.start)
        if not monday <= day <= sunday or s.end is None:
            continue
        minutes = session_minutes(s)
        line = report_for(s.badge, s.name).day(day)
        brk = rules.break_minutes(minutes)
        line.worked += minutes - brk
        line.breaks += brk
        line.night += rules.night_minutes(s.start, s.end)
    names = {p.badge: p.name for p in punches}
    for p in problems:
        if monday <= tz.local_day(p.at) <= sunday:
            report_for(p.badge, names.get(p.badge, p.badge)).problems.append(p)
    return sorted(reports.values(), key=lambda r: r.name)


def hours(minutes: int) -> str:
    return f"{minutes // 60}:{minutes % 60:02d}"


def render(reports: list[WeekReport]) -> str:
    out = []
    for r in reports:
        out.append(f"{r.name} ({r.badge})  {r.week}")
        for d in sorted(r.days):
            line = r.days[d]
            out.append(f"  {d:%a %d.%m}  worked {hours(line.worked):>6}  break {hours(line.breaks):>5}  night {hours(line.night):>5}")
        out.append(f"  total      worked {hours(r.worked):>6}  break {hours(r.breaks):>5}  night {hours(r.night):>5}")
        for p in r.problems:
            out.append(f"  ! {p.kind} at {tz.local(p.at):%a %H:%M}: {p.detail}")
    return "\n".join(out)
