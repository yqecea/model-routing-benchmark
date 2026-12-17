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
    text = text.strip().replace(" ", "T", 1)
    try:
        at = datetime.fromisoformat(text)
    except ValueError as e:
        raise ExportError(f"bad timestamp {text!r}") from e
    # Firmware 4.x states the offset, which is the only way to tell the two passes of the repeated autumn
    # hour apart. Old terminals send bare wall-clock time, which can only be localized.
    return at.astimezone(tz.UTC) if at.tzinfo else tz.localize(at)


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
