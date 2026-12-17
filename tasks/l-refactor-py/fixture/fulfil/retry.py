from __future__ import annotations

from typing import Mapping

from .legacy_config import cfg_get


def schedule(cfg: Mapping) -> list[float]:
    """Delays in seconds between webhook delivery attempts."""
    attempts = cfg_get(cfg, "retry.max_attempts", 3, int)
    delay = cfg_get(cfg, "retry.initial_delay", 1.0, float)
    factor = cfg_get(cfg, "retry.backoff", 2.0, float)
    cap = cfg_get(cfg, "retry.max_delay", 60.0, float)
    out = []
    for _ in range(max(0, attempts - 1)):
        out.append(round(min(delay, cap), 3))
        delay *= factor
    return out
