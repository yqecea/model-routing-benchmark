from __future__ import annotations

from decimal import Decimal

from .orders import Order
from .pricing import money
from .settings import Settings


def discount(s: Settings, order: Order, subtotal: Decimal) -> Decimal:
    """Best of the bulk discount and the order's code, capped at discounts.max_amount."""
    d = s.discounts
    if not d.enabled:
        return Decimal("0.00")
    best = Decimal(0)
    if order.item_count >= d.bulk_min_items:
        best = subtotal * Decimal(str(d.bulk_percent)) / 100
    if order.code and order.code.upper() in d.codes:
        best = max(best, subtotal * Decimal(str(d.codes[order.code.upper()])) / 100)
    return money(s, min(best, Decimal(str(d.max_amount))))
