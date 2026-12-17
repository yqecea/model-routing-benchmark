from __future__ import annotations

from typing import Mapping

from .orders import Order
from .settings import Settings


def reserve(s: Settings, order: Order, stock: Mapping[str, int]) -> dict:
    """Units we can take from stock now and units left on backorder (when backorders are allowed)."""
    reserved, backorder, short = {}, {}, []
    for line in order.lines:
        take = min(max(0, stock.get(line.sku, 0) - s.inventory.safety_stock), line.qty)
        if take:
            reserved[line.sku] = reserved.get(line.sku, 0) + take
        if take < line.qty:
            if s.inventory.allow_backorder:
                backorder[line.sku] = backorder.get(line.sku, 0) + line.qty - take
            else:
                short.append(line.sku)
    return {"reserved": reserved, "backorder": backorder, "short": short, "ok": not short}
