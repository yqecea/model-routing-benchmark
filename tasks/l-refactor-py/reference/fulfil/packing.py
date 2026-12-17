from __future__ import annotations

from .orders import Order
from .settings import Settings


def pack(s: Settings, order: Order) -> list[dict]:
    """Greedy: fill the largest box first, respecting packing.max_weight_kg; fragile items alone if asked."""
    sizes = sorted(s.packing.box_sizes)
    max_weight = s.packing.max_weight_kg
    units = [(l.sku, l.weight_kg, l.fragile) for l in order.lines for _ in range(l.qty)]
    boxes: list[dict] = []
    if s.packing.fragile_separate:
        boxes += [{"size": sizes[0], "items": [sku], "weight": round(w, 3)} for sku, w, frag in units if frag]
        units = [u for u in units if not u[2]]
    while units:
        cap = sizes[-1]
        items, weight = [], 0.0
        while units and len(items) < cap and weight + units[0][1] <= max_weight:
            sku, w, _ = units.pop(0)
            items.append(sku)
            weight += w
        if not items:  # a single unit heavier than the limit still ships, alone
            sku, w, _ = units.pop(0)
            items, weight = [sku], w
        size = next(s for s in sizes if s >= len(items))
        boxes.append({"size": size, "items": items, "weight": round(weight, 3)})
    return boxes
