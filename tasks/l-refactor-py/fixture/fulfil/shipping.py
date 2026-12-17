from __future__ import annotations

from decimal import Decimal

from .orders import Order
from .settings import Settings


def shipping_fee(settings: Settings, order: Order, goods: Decimal) -> Decimal:
    s = settings.shipping
    if order.express:
        return Decimal(str(s.express_fee))
    if goods >= Decimal(str(s.free_over)):
        return Decimal("0.00")
    return Decimal(str(s.base_fee))
