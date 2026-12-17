"""Per-user sessions: a user's events in time order; a pause longer than session_gap_s starts a new session."""
import statistics
from dataclasses import dataclass


@dataclass
class SessionStats:
    sessions: int
    users: int
    mean_events: float
    median_duration_s: float
    longest_s: float
    bounce_rate: float  # share of sessions with a single event


def summarize(by_user: dict, gap_s: float) -> SessionStats:
    """by_user maps user -> [(ts, seq, event), ...] in arrival order; seq breaks ties between equal timestamps."""
    durations, sizes = [], []
    for user in by_user:
        evs = sorted(by_user[user], key=lambda t: (t[0], t[1]))
        start = prev = evs[0][0]
        n = 1
        for ts, _, _ in evs[1:]:
            if (ts - prev).total_seconds() > gap_s:
                durations.append((prev - start).total_seconds())
                sizes.append(n)
                start, n = ts, 0
            n += 1
            prev = ts
        durations.append((prev - start).total_seconds())
        sizes.append(n)
    if not sizes:
        return SessionStats(0, 0, 0.0, 0.0, 0.0, 0.0)
    return SessionStats(
        sessions=len(sizes),
        users=len(by_user),
        mean_events=sum(sizes) / len(sizes),
        median_duration_s=statistics.median(durations),
        longest_s=max(durations),
        bounce_rate=sizes.count(1) / len(sizes),
    )
