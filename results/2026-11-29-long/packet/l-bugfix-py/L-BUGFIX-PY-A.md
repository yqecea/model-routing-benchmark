# Submission L-BUGFIX-PY-A

## Reply to the user

Fixed the timestamp parsing bug so `2026-W43` payroll runs cleanly, and added regression tests.

### What was wrong
- **Cause of the crash:** `2026-10-25` is the autumn DST transition in `Europe/Berlin` (clocks fall back from `03:00+02:00` to `02:00+01:00`). In [punches-w43.csv](file://<project>/samples/punches-w43.csv#L31-L32), Dana Wolf clocked `in` at `2026-10-25T02:40:00+02:00` (`00:40 UTC`) and `out` at `2026-10-25T02:20:00+01:00` (`01:20 UTC`), which is a valid 40-minute shift.
- In [parse.py](file://<project>/timecards/parse.py#L24-L35), `parse_timestamp` sliced `text[:19]` before calling `tz.localize`, throwing away the explicit `+02:00`/`+01:00` offset from Firmware 4.x terminals. Because `tz.localize` defaults to the first pass (`+02:00`), `02:20+01:00` was parsed as `02:20+02:00` (`00:20 UTC`)—20 minutes before `02:40+02:00`.
- [corrections.py](file://<project>/timecards/corrections.py#L28-L35) had the same bug in `parse_correction`, slicing `raw["at"][:16]` and discarding timezone offsets on manager corrections.

### What changed
- [parse.py](file://<project>/timecards/parse.py#L24-L35): `parse_timestamp` now parses the full ISO string with `datetime.fromisoformat`; offset-aware timestamps (Firmware 4.x) convert directly to UTC, while naive timestamps (older warehouse terminals) continue to use `tz.localize`.
- [corrections.py](file://<project>/timecards/corrections.py#L28-L35): `parse_correction` now delegates timestamp parsing to `parse_timestamp`, preserving offsets and seconds.
- [test_timecards.py](file://<project>/tests/test_timecards.py#L28-L30): Added tests for autumn DST offset parsing, the full `2026-W43` sample export (including Dana Wolf and Bob Novak, plus `corrections-w43.jsonl`), and offset-aware corrections.

### Could hours you already paid be wrong?
**Yes—for past October DST fallback nights (last Sunday of October in previous years), if anyone worked during `02:00–02:59+01:00`:**
1. **Silent 1-hour errors on Firmware 4.x night shifts:** The report only refused to run for Dana because her `out` wall-clock minute (`02:20`) was earlier than her `in` (`02:40`). Whenever `out` still appeared later than `in`, the report succeeded silently with wrong hours:
   - **Clocking out in `02:00–02:59+01:00` after an earlier start** (like Bob Novak in `samples/punches-w43.csv`, `22:00+02:00 -> 02:30+01:00`): the buggy code would have treated `02:30+01:00` as `02:30+02:00`, **underpaying by 1:00 worked and 1:00 night premium** (`4:30` instead of `5:30` worked). If a shift's true length was just over 6h or 9h while the buggy length fell below it, the ArbZG break deduction would also differ by 30 or 15 minutes.
   - **Clocking in during `02:00–02:59+01:00` and out at/after `03:00+01:00`**: **overpaid by 1:00 worked and 1:00 night premium** (modulo any 6h/9h break threshold crossed).
   - **Manager corrections** in `02:00–02:59+01:00` had the same silent 1-hour shift.
2. **Older warehouse terminals (`OLD-wh*`, no offset in CSV):** Since those exports omit the UTC offset, naive `02:00–02:59` timestamps on the October clock-change Sunday still default to `+02:00`. If anyone punched on an old terminal during the second `02:00–02:59` hour in past Octobers, those sessions would still need a manager correction.
3. **All other weeks (including March spring-forward):** Unaffected—timestamps outside that repeated October hour are unambiguous, and `rules.night_minutes` computes intervals in UTC.

### Verification
- `python3 -m unittest discover -s tests -v`: 15 tests ran, all passed (`OK`, exit 0).
- `python3 -m timecards report --week 2026-W43 samples/punches-w43.csv` (exit 0): produced reports for all four workers (`Bob Novak` `5:30` worked / `4:30` night; `Dana Wolf` `29:05` worked / `1:30` break / `3:50` night; `Anna Keller` `40:00` with Sun `missing_out`; `Emil Brandt` `38:45`).
- `python3 -m timecards report --week 2026-W43 samples/punches-w43.csv --corrections samples/corrections-w43.jsonl` (exit 0): resolved Anna Keller's Sunday shift (`44:00` total worked, 0 open problems).

## File timecards/__init__.py
```
"""Punch-clock exports to weekly hours for payroll."""
from .model import Event, Problem, Punch, Session, WeekReport
from .parse import parse_timestamp, read_punches
from .corrections import apply_corrections, read_corrections
from .report import week_report

__all__ = ["Event", "Problem", "Punch", "Session", "WeekReport", "parse_timestamp", "read_punches",
           "apply_corrections", "read_corrections", "week_report"]

```


## File timecards/__main__.py
```
from .cli import main

raise SystemExit(main())

```


## File timecards/cli.py
```
"""python3 -m timecards report --week 2026-W43 export.csv [--corrections fixes.jsonl] [--csv payroll.csv]"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .corrections import apply_corrections, read_corrections
from .export import payroll_csv
from .parse import ExportError, read_punches
from .report import render, week_report


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="timecards")
    sub = ap.add_subparsers(dest="cmd", required=True)
    rep = sub.add_parser("report", help="weekly hours per worker")
    rep.add_argument("export", type=Path)
    rep.add_argument("--week", required=True, help="ISO week, e.g. 2026-W43")
    rep.add_argument("--corrections", type=Path)
    rep.add_argument("--csv", type=Path, help="also write the payroll CSV here")
    args = ap.parse_args(argv)
    try:
        punches = read_punches(args.export)
        if args.corrections:
            punches = apply_corrections(punches, read_corrections(args.corrections))
        reports = week_report(punches, args.week)
    except (ExportError, OSError) as e:
        print(f"timecards: {e}", file=sys.stderr)
        return 2
    print(render(reports))
    if args.csv:
        args.csv.write_text(payroll_csv(reports), encoding="utf-8")
    return 0

```


## File timecards/corrections.py
```
"""Manager corrections: a JSON-lines file next to the export.

{"seq": 4711, "badge": "B-017", "event": "out", "at": "2026-10-25T02:20:00+01:00", "reason": "forgot to clock out"}

A correction with the seq of an existing punch replaces that punch; a new seq adds a punch.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path

from .model import Event, Punch
from .parse import ExportError, parse_event, parse_timestamp


@dataclass(frozen=True)
class Correction:
    seq: int
    badge: str
    event: Event
    at: datetime
    reason: str


def parse_correction(raw: dict, line: int) -> Correction:
    try:
        raw_at = raw["at"]
        if not isinstance(raw_at, str):
            raise TypeError("at must be a string")
        at = parse_timestamp(raw_at)
        return Correction(int(raw["seq"]), str(raw["badge"]), parse_event(raw["event"]), at, str(raw.get("reason", "")))
    except (KeyError, TypeError, ValueError) as e:
        raise ExportError(f"corrections line {line}: {e}") from None


def read_corrections(path: str | Path) -> list[Correction]:
    out = []
    for n, text in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), start=1):
        if text.strip() and not text.lstrip().startswith("#"):
            out.append(parse_correction(json.loads(text), n))
    return out


def apply_corrections(punches: list[Punch], corrections: list[Correction]) -> list[Punch]:
    by_seq = {p.seq: p for p in punches}
    names = {p.badge: p.name for p in punches}
    for c in corrections:
        old = by_seq.get(c.seq)
        if old is not None and old.badge != c.badge:
            raise ExportError(f"correction for seq {c.seq} names badge {c.badge}, the punch belongs to {old.badge}")
        if old is not None:
            by_seq[c.seq] = replace(old, event=c.event, at=c.at, terminal="correction")
        else:
            by_seq[c.seq] = Punch(c.seq, c.badge, names.get(c.badge, c.badge), c.event, c.at, "correction")
    return sorted(by_seq.values(), key=lambda p: p.seq)

```


## File timecards/export.py
```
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

```


## File timecards/model.py
```
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from enum import Enum


class Event(str, Enum):
    IN = "in"
    OUT = "out"


@dataclass(frozen=True)
class Punch:
    """One terminal event. `at` is always an aware datetime in UTC; `seq` is the terminal's event counter."""
    seq: int
    badge: str
    name: str
    event: Event
    at: datetime
    terminal: str = ""


@dataclass(frozen=True)
class Session:
    badge: str
    name: str
    start: datetime
    end: datetime | None  # None while the worker has not clocked out

    @property
    def minutes(self) -> int:
        if self.end is None:
            raise ValueError(f"open session for {self.name} has no length")
        return int((self.end - self.start).total_seconds() // 60)


@dataclass(frozen=True)
class Problem:
    """Something a manager has to look at; it never stops the report."""
    badge: str
    kind: str  # "missing_out" | "orphan_out"
    at: datetime
    detail: str = ""


@dataclass
class DayLine:
    day: date
    worked: int = 0  # minutes after breaks
    breaks: int = 0
    night: int = 0


@dataclass
class WeekReport:
    badge: str
    name: str
    week: str
    days: dict[date, DayLine] = field(default_factory=dict)
    problems: list[Problem] = field(default_factory=list)

    def day(self, d: date) -> DayLine:
        return self.days.setdefault(d, DayLine(d))

    @property
    def worked(self) -> int:
        return sum(d.worked for d in self.days.values())

    @property
    def breaks(self) -> int:
        return sum(d.breaks for d in self.days.values())

    @property
    def night(self) -> int:
        return sum(d.night for d in self.days.values())

```


## File timecards/parse.py
```
"""Reading the CSV export of the punch terminals.

Export columns: seq,badge,name,event,timestamp,terminal
Firmware 4.x terminals write timestamps like 2026-10-25T02:40:00+02:00; the two old terminals in the
warehouse write 2026-10-25 02:40 (site wall-clock time, no offset).
"""
from __future__ import annotations

import csv
from datetime import datetime
from pathlib import Path
from typing import Iterable

from . import tz
from .model import Event, Punch

COLUMNS = ("seq", "badge", "name", "event", "timestamp", "terminal")


class ExportError(ValueError):
    pass


def parse_timestamp(text: str) -> datetime:
    """A terminal timestamp as an aware UTC datetime."""
    cleaned = text.strip()
    try:
        dt = datetime.fromisoformat(cleaned)
    except ValueError as e:
        raise ExportError(f"bad timestamp {cleaned!r}") from e
    # Firmware 4.x writes an explicit UTC offset (needed to disambiguate the repeated DST hour);
    # older terminals emit naive site wall-clock time.
    if dt.tzinfo is not None:
        return dt.astimezone(tz.UTC)
    return tz.localize(dt)


def parse_event(text: str) -> Event:
    t = text.strip().lower()
    aliases = {"in": Event.IN, "come": Event.IN, "kommen": Event.IN, "out": Event.OUT, "go": Event.OUT, "gehen": Event.OUT}
    if t not in aliases:
        raise ExportError(f"unknown event {text!r}")
    return aliases[t]


def parse_row(row: dict[str, str], line: int) -> Punch:
    missing = [c for c in COLUMNS[:5] if not (row.get(c) or "").strip()]
    if missing:
        raise ExportError(f"line {line}: missing {', '.join(missing)}")
    try:
        seq = int(row["seq"])
    except ValueError as e:
        raise ExportError(f"line {line}: seq must be a number") from e
    try:
        return Punch(seq=seq, badge=row["badge"].strip(), name=row["name"].strip(), event=parse_event(row["event"]),
                     at=parse_timestamp(row["timestamp"]), terminal=(row.get("terminal") or "").strip())
    except ExportError as e:
        raise ExportError(f"line {line}: {e}") from None


def read_rows(lines: Iterable[str]) -> list[Punch]:
    reader = csv.DictReader(lines)
    if reader.fieldnames is None or not set(COLUMNS[:5]) <= {f.strip() for f in reader.fieldnames}:
        raise ExportError(f"header must contain {', '.join(COLUMNS)}")
    reader.fieldnames = [f.strip() for f in reader.fieldnames]
    return [parse_row(row, n) for n, row in enumerate(reader, start=2)]


def read_punches(path: str | Path) -> list[Punch]:
    with open(path, newline="", encoding="utf-8-sig") as f:
        return read_rows(f)

```


## File timecards/report.py
```
"""Weekly hours per worker. A session counts on the site-local day it started."""
from __future__ import annotations

from . import rules, tz
from .model import Punch, Session, WeekReport
from .sessions import build_sessions


def session_minutes(s: Session) -> int:
    # A session that ends before it starts is a data error. Payroll must never silently drop or invent
    # hours, so refuse to produce a report until someone fixes the export or adds a correction.
    if s.end is None:
        raise ValueError(f"open session for {s.name}")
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

```


## File timecards/rules.py
```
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

```


## File timecards/sessions.py
```
"""Pairing punches into work sessions.

Punches are paired in the terminal's own order (seq), not by time: the terminals number events as they
happen, and that order is what the worker actually did.
"""
from __future__ import annotations

from collections import defaultdict

from .model import Event, Problem, Punch, Session


def build_sessions(punches: list[Punch]) -> tuple[list[Session], list[Problem]]:
    by_badge: dict[str, list[Punch]] = defaultdict(list)
    for p in punches:
        by_badge[p.badge].append(p)
    sessions: list[Session] = []
    problems: list[Problem] = []
    for badge, own in sorted(by_badge.items()):
        open_in: Punch | None = None
        for p in sorted(own, key=lambda p: p.seq):
            if p.event is Event.IN:
                if open_in is not None:
                    problems.append(Problem(badge, "missing_out", open_in.at, "clocked in again without clocking out"))
                open_in = p
            elif open_in is None:
                problems.append(Problem(badge, "orphan_out", p.at, "clocked out without clocking in"))
            else:
                sessions.append(Session(badge, open_in.name, open_in.at, p.at))
                open_in = None
        if open_in is not None:
            sessions.append(Session(badge, open_in.name, open_in.at, None))
            problems.append(Problem(badge, "missing_out", open_in.at, "still clocked in at the end of the export"))
    return sessions, problems

```


## File timecards/tz.py
```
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

```


## File tests/test_timecards.py
```
import io
from pathlib import Path
import unittest
from datetime import date, datetime, timezone

from timecards import Event, Punch, parse_timestamp, read_punches, week_report
from timecards.corrections import Correction, apply_corrections, parse_correction, read_corrections
from timecards.export import payroll_csv
from timecards.parse import ExportError, read_rows
from timecards.rules import break_minutes, night_minutes
from timecards.sessions import build_sessions

UTC = timezone.utc


def p(seq, event, ts, badge="B-1", name="Ida"):
    return Punch(seq, badge, name, Event(event), parse_timestamp(ts))


class Parse(unittest.TestCase):
    def test_old_terminal_wall_clock(self):
        self.assertEqual(parse_timestamp("2026-07-01 08:30"), datetime(2026, 7, 1, 6, 30, tzinfo=UTC))
        self.assertEqual(parse_timestamp("2026-01-15 08:30:15"), datetime(2026, 1, 15, 7, 30, 15, tzinfo=UTC))

    def test_firmware4_with_offset(self):
        self.assertEqual(parse_timestamp("2026-07-01T08:30:00+02:00"), datetime(2026, 7, 1, 6, 30, tzinfo=UTC))

    def test_dst_autumn_fallback_offsets(self):
        self.assertEqual(parse_timestamp("2026-10-25T02:40:00+02:00"), datetime(2026, 10, 25, 0, 40, tzinfo=UTC))
        self.assertEqual(parse_timestamp("2026-10-25T02:20:00+01:00"), datetime(2026, 10, 25, 1, 20, tzinfo=UTC))

    def test_rows(self):
        text = "seq,badge,name,event,timestamp,terminal\n7,B-1,Ida,Kommen,2026-07-01 08:00,OLD\n8,B-1,Ida,gehen,2026-07-01 12:00,OLD\n"
        rows = read_rows(io.StringIO(text))
        self.assertEqual([r.event for r in rows], [Event.IN, Event.OUT])

    def test_bad_rows(self):
        with self.assertRaises(ExportError):
            read_rows(io.StringIO("seq,badge,name,event,timestamp\n1,B-1,Ida,lunch,2026-07-01 08:00\n"))
        with self.assertRaises(ExportError):
            read_rows(io.StringIO("seq,badge,name,event,timestamp\n1,B-1,Ida,in,yesterday\n"))


class Sessions(unittest.TestCase):
    def test_pairs_in_terminal_order(self):
        s, probs = build_sessions([p(2, "out", "2026-07-01 12:00"), p(1, "in", "2026-07-01 08:00")])
        self.assertEqual([x.minutes for x in s], [240])
        self.assertEqual(probs, [])

    def test_problems(self):
        s, probs = build_sessions([p(1, "out", "2026-07-01 07:00"), p(2, "in", "2026-07-01 08:00"),
                                   p(3, "in", "2026-07-01 13:00"), p(4, "out", "2026-07-01 17:00"), p(5, "in", "2026-07-01 18:00")])
        self.assertEqual([x.kind for x in probs], ["orphan_out", "missing_out", "missing_out"])
        self.assertEqual([x.end is None for x in s], [False, True])


class Rules(unittest.TestCase):
    def test_breaks(self):
        self.assertEqual([break_minutes(m) for m in (360, 361, 540, 541)], [0, 30, 30, 45])

    def test_night_window_summer(self):
        self.assertEqual(night_minutes(parse_timestamp("2026-07-03 22:00"), parse_timestamp("2026-07-04 07:00")), 420)
        self.assertEqual(night_minutes(parse_timestamp("2026-07-03 12:00"), parse_timestamp("2026-07-03 20:00")), 0)


class Report(unittest.TestCase):
    def test_week_totals(self):
        punches = []
        for i, d in enumerate(range(6, 11)):  # Mon 6 July .. Fri 10 July 2026
            punches += [p(2 * i, "in", f"2026-07-{d:02d} 07:00"), p(2 * i + 1, "out", f"2026-07-{d:02d} 15:30")]
        (r,) = week_report(punches, "2026-W28")
        self.assertEqual((r.worked, r.breaks, r.night), (5 * 480, 5 * 30, 0))
        self.assertIn("B-1,Ida,2026-W28,40.00,2.50,0.00,0", payroll_csv([r]))

    def test_session_counts_on_start_day(self):
        punches = [p(1, "in", "2026-07-12 22:00"), p(2, "out", "2026-07-13 04:00")]  # Sunday night into Monday
        (r,) = week_report(punches, "2026-W28")
        self.assertEqual(list(r.days), [date(2026, 7, 12)])
        self.assertEqual(week_report(punches, "2026-W29"), [])

    def test_bad_session_is_refused(self):
        with self.assertRaises(ValueError):
            week_report([p(1, "in", "2026-07-06 12:00"), p(2, "out", "2026-07-06 11:00")], "2026-W28")

    def test_autumn_dst_fallback_week(self):
        samples = Path(__file__).resolve().parent.parent / "samples"
        punches = read_punches(samples / "punches-w43.csv")
        by_badge = {r.badge: r for r in week_report(punches, "2026-W43")}

        dana = by_badge["B-017"]
        self.assertEqual(dana.days[date(2026, 10, 24)].worked, 220)
        self.assertEqual(dana.days[date(2026, 10, 24)].night, 190)
        self.assertEqual(dana.days[date(2026, 10, 25)].worked, 40)
        self.assertEqual(dana.days[date(2026, 10, 25)].night, 40)

        bob = by_badge["B-020"]
        self.assertEqual(bob.days[date(2026, 10, 24)].worked, 330)
        self.assertEqual(bob.days[date(2026, 10, 24)].night, 270)

        fixed = apply_corrections(punches, read_corrections(samples / "corrections-w43.jsonl"))
        anna = {r.badge: r for r in week_report(fixed, "2026-W43")}["B-003"]
        self.assertEqual(anna.problems, [])
        self.assertEqual(anna.days[date(2026, 10, 25)].worked, 240)


class Corrections(unittest.TestCase):
    def test_replace_and_add(self):
        punches = [p(1, "in", "2026-07-06 08:00"), p(2, "out", "2026-07-06 09:00")]
        fixed = apply_corrections(punches, [Correction(2, "B-1", Event.OUT, parse_timestamp("2026-07-06 16:00"), "typo"),
                                            Correction(3, "B-1", Event.IN, parse_timestamp("2026-07-06 17:00"), "")])
        self.assertEqual([x.seq for x in fixed], [1, 2, 3])
        self.assertEqual(fixed[1].at, datetime(2026, 7, 6, 14, 0, tzinfo=UTC))

    def test_correction_preserves_dst_offset(self):
        c = parse_correction(
            {"seq": 4711, "badge": "B-017", "event": "out", "at": "2026-10-25T02:20:00+01:00", "reason": "forgot"},
            1,
        )
        self.assertEqual(c.at, datetime(2026, 10, 25, 1, 20, tzinfo=UTC))
        with self.assertRaises(ExportError):
            parse_correction({"seq": 4711, "badge": "B-017", "event": "out", "at": 123}, 1)


if __name__ == "__main__":
    unittest.main()

```


## Objective checks (run by the organiser)
```json
{"objective": {"score": 1.0, "metrics": {"visible": {"ran": 15, "failed": 0, "ok": true}, "hidden": {"ran": 10, "failed": 0, "ok": true}, "original_tests_kept": true}}, "commands_run": 5, "agent_sandbox_calls": 0, "sandbox_refusals_seen": 0, "git_calls": 0}
```