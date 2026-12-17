"""Running totals for the report, fed one accepted event at a time."""
from collections import Counter, defaultdict


class Aggregator:
    def __init__(self, slow_ms: float):
        self.slow_ms = slow_ms
        self.route_ms = defaultdict(list)
        self.route_errors = Counter()
        self.statuses = Counter()
        self.methods = Counter()
        self.regions = Counter()
        self.devices = Counter()
        self.hours = Counter()
        self.slow = 0
        self.first_ts = None
        self.last_ts = None

    def add(self, ev, route: str, region: str, device: str) -> None:
        self.route_ms[route].append(ev.ms)
        if ev.status >= 500:
            self.route_errors[route] += 1
        self.statuses[f"{ev.status // 100}xx"] += 1
        self.methods[ev.method] += 1
        self.regions[region] += 1
        self.devices[device] += 1
        self.hours[ev.ts.hour] += 1
        if ev.ms >= self.slow_ms:
            self.slow += 1
        if self.first_ts is None or ev.ts < self.first_ts:
            self.first_ts = ev.ts
        if self.last_ts is None or ev.ts > self.last_ts:
            self.last_ts = ev.ts
