from __future__ import annotations

from .orders import Order
from .settings import Settings


def pick_batches(settings: Settings, order: Order) -> list[list[str]]:
    """SKUs grouped into walks of at most warehouse.max_batch units, zone by zone or in order."""
    w = settings.warehouse
    lines = sorted(order.lines, key=lambda l: l.zone) if w.pick_strategy == "zone" else list(order.lines)
    batches: list[list[str]] = []
    current: list[str] = []
    units = 0
    for line in lines:
        for _ in range(line.qty):
            if units == w.max_batch:
                batches.append(current)
                current, units = [], 0
            current.append(line.sku)
            units += 1
    if current:
        batches.append(current)
    return batches
