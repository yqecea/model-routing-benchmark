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
