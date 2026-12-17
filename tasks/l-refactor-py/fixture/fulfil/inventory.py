from __future__ import annotations

from typing import Mapping

from .legacy_config import as_bool, cfg_get
from .orders import Order


def reserve(cfg: Mapping, order: Order, stock: Mapping[str, int]) -> dict:
    """Units we can take from stock now and units left on backorder (when backorders are allowed)."""
    safety = cfg_get(cfg, "inventory.safety_stock", 0, int)
    allow_backorder = cfg_get(cfg, "inventory.allow_backorder", False, as_bool)
    reserved, backorder, short = {}, {}, []
    for line in order.lines:
        free = max(0, stock.get(line.sku, 0) - safety)
        take = min(free, line.qty)
        if take:
            reserved[line.sku] = reserved.get(line.sku, 0) + take
        if take < line.qty:
            if allow_backorder:
                backorder[line.sku] = backorder.get(line.sku, 0) + line.qty - take
            else:
                short.append(line.sku)
    return {"reserved": reserved, "backorder": backorder, "short": short, "ok": not short}
