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
