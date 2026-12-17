"""Report settings. A JSON file may override any field; an unknown key is an error, not silently ignored."""
import json
from dataclasses import dataclass, fields, replace


@dataclass(frozen=True)
class Config:
    session_gap_s: int = 1800      # a longer pause than this starts a new session
    dedup_window: int = 20000      # how many recently accepted event ids the deduper remembers
    top_routes: int = 10
    top_regions: int = 12
    slow_ms: float = 1000.0        # requests at or above this count as slow


def load_config(path=None) -> Config:
    if not path:
        return Config()
    with open(path, encoding="utf-8") as f:
        overrides = json.load(f)
    known = {f.name for f in fields(Config)}
    unknown = sorted(set(overrides) - known)
    if unknown:
        raise ValueError(f"unknown config keys: {', '.join(unknown)}")
    return replace(Config(), **overrides)
