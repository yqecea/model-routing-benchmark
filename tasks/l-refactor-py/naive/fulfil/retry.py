from __future__ import annotations

from .settings import Settings


def schedule(s: Settings) -> list[float]:
    """Delays in seconds between webhook delivery attempts."""
    r = s.retry
    delay, out = r.initial_delay, []
    for _ in range(max(0, r.max_attempts - 1)):
        out.append(round(min(delay, r.max_delay), 3))
        delay *= r.backoff
    return out
