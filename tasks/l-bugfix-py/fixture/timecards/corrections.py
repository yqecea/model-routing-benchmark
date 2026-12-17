"""Manager corrections: a JSON-lines file next to the export.

{"seq": 4711, "badge": "B-017", "event": "out", "at": "2026-10-25T02:20:00+01:00", "reason": "forgot to clock out"}

A correction with the seq of an existing punch replaces that punch; a new seq adds a punch.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path

from . import tz
from .model import Event, Punch
from .parse import ExportError, parse_event


@dataclass(frozen=True)
class Correction:
    seq: int
    badge: str
    event: Event
    at: datetime
    reason: str


def parse_correction(raw: dict, line: int) -> Correction:
    try:
        at = tz.localize(datetime.strptime(raw["at"][:16], "%Y-%m-%dT%H:%M"))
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
