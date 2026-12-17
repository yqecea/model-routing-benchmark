from __future__ import annotations

from decimal import Decimal
from typing import Mapping

from .legacy_config import as_bool, cfg_get
from .orders import Order
from .pricing import money


def discount(cfg: Mapping, order: Order, subtotal: Decimal) -> Decimal:
    """Best of the bulk discount and the order's code, capped at discounts.max_amount."""
    if not cfg_get(cfg, "discounts.enabled", True, as_bool):
        return Decimal("0.00")
    best = Decimal(0)
    if order.item_count >= cfg_get(cfg, "discounts.bulk_min_items", 10, int):
        best = subtotal * Decimal(str(cfg_get(cfg, "discounts.bulk_percent", 5.0, float))) / 100
    codes = cfg_get(cfg, "discounts.codes", {})
    if order.code and order.code.upper() in codes:
        best = max(best, subtotal * Decimal(str(float(codes[order.code.upper()]))) / 100)
    cap = Decimal(str(cfg_get(cfg, "discounts.max_amount", 100.0, float)))
    return money(cfg, min(best, cap))
