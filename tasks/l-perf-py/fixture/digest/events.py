"""One edge log line -> Event. A line that does not parse is malformed: counted by the caller, never fatal."""
import json
from dataclasses import dataclass
from datetime import datetime

TS_FORMAT = "%Y-%m-%dT%H:%M:%S.%fZ"
METHODS = frozenset({"GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"})


@dataclass
class Event:
    id: str
    ts: datetime  # UTC, naive
    user: str
    ip: str
    method: str
    path: str
    status: int
    ms: float
    ua: str


def _is_number(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def parse_line(line: str) -> Event | None:
    try:
        raw = json.loads(line)
    except ValueError:
        return None
    if not isinstance(raw, dict):
        return None
    try:
        ev = Event(
            id=raw["id"],
            ts=datetime.strptime(raw["ts"], TS_FORMAT),
            user=raw["user"],
            ip=raw.get("ip") or "",
            method=raw.get("method", "GET"),
            path=raw["path"],
            status=raw["status"],
            ms=raw["ms"],
            ua=raw.get("ua") or "",
        )
    except (KeyError, TypeError, ValueError):
        return None
    if not (isinstance(ev.id, str) and ev.id and isinstance(ev.user, str) and ev.user):
        return None
    if not (isinstance(ev.ip, str) and isinstance(ev.ua, str) and isinstance(ev.path, str) and ev.path.startswith("/")):
        return None
    if ev.method not in METHODS:
        return None
    if not (isinstance(ev.status, int) and not isinstance(ev.status, bool) and 100 <= ev.status <= 599):
        return None
    if not _is_number(ev.ms) or ev.ms < 0:
        return None
    ev.ms = float(ev.ms)
    return ev
