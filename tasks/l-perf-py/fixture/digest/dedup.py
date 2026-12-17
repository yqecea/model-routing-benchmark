"""The edge queue delivers at least once, so the same event id can arrive twice, usually seconds apart.

The deduper remembers the ids of the last `window` accepted events. An id seen again inside that window is a
duplicate and dropped. Ids that have fallen out of the window are forgotten, so an event replayed after an
outage (hours later) counts again, which is what finance reconciles against.
"""
from collections import deque


class Deduper:
    def __init__(self, window: int):
        self._recent = deque(maxlen=window)

    def seen(self, event_id: str) -> bool:
        if event_id in self._recent:
            return True
        self._recent.append(event_id)
        return False
