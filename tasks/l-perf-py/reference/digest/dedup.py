"""The edge queue delivers at least once, so the same event id can arrive twice, usually seconds apart.

The deduper remembers the ids of the last `window` accepted events. An id seen again inside that window is a
duplicate and dropped. Ids that have fallen out of the window are forgotten, so an event replayed after an
outage (hours later) counts again, which is what finance reconciles against.
"""
from collections import deque


class Deduper:
    def __init__(self, window: int):
        self._order = deque(maxlen=window)  # same window semantics as before; the set mirrors it for O(1) lookups
        self._ids = set()

    def seen(self, event_id: str) -> bool:
        if event_id in self._ids:
            return True
        if self._order.maxlen and len(self._order) == self._order.maxlen:
            self._ids.discard(self._order[0])
        self._order.append(event_id)
        if self._order.maxlen:
            self._ids.add(event_id)
        return False
