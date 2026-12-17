"""Lines in, report out. Order matters: parse, drop duplicates, then enrich and aggregate what is left."""
from collections import Counter, defaultdict
from typing import Iterable

from .agents import device_class
from .aggregate import Aggregator
from .config import Config
from .dedup import Deduper
from .events import parse_line
from .geo import region_for
from .report import render
from .routes import normalize
from .sessions import summarize


def build_report(lines: Iterable[str], config: Config | None = None) -> str:
    cfg = config or Config()
    dedup = Deduper(cfg.dedup_window)
    agg = Aggregator(cfg.slow_ms)
    counts = Counter(events=0, duplicates=0, malformed=0)
    by_user = defaultdict(list)
    for seq, line in enumerate(lines):
        if not line.strip():
            continue
        ev = parse_line(line)
        if ev is None:
            counts["malformed"] += 1
            continue
        if dedup.seen(ev.id):
            counts["duplicates"] += 1
            continue
        counts["events"] += 1
        agg.add(ev, normalize(ev.path), region_for(ev.ip), device_class(ev.ua))
        by_user[ev.user].append((ev.ts, seq, ev))
    return render(agg, summarize(by_user, cfg.session_gap_s), counts, cfg)
