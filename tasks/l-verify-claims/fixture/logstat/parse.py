"""One log line looks like: 2026-03-01T10:00:00Z ERROR payment failed: card declined"""
from dataclasses import dataclass
from datetime import datetime, timezone

LEVELS = ("DEBUG", "INFO", "WARN", "ERROR")


@dataclass(frozen=True)
class Entry:
    ts: datetime
    level: str
    message: str


def parse_ts(text: str) -> datetime:
    """UTC timestamps, with or without a trailing Z."""
    return datetime.strptime(text.removesuffix("Z"), "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)


def parse_line(line: str):
    """Return an Entry, or None when the line is not a log record."""
    parts = line.strip().split(" ", 2)
    if len(parts) < 3:
        return None
    ts_text, level, message = parts
    level = level.upper()
    if level not in LEVELS:
        return None
    try:
        ts = parse_ts(ts_text)
    except ValueError:
        return None
    return Entry(ts, level, message)
