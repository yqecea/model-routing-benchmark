from __future__ import annotations

from decimal import Decimal
from typing import Mapping

from .orders import Line, Order
from .pricing import line_total, money
from .settings import ConfigError, Settings


def refund_amount(s: Settings, order: Order, returned: Mapping[str, int], days: int, shipping_paid: Decimal) -> dict:
    r = s.returns
    if days > r.window_days:
        return {"accepted": False, "reason": f"outside the {r.window_days}-day window", "amount": "0.00"}
    fee_pct = Decimal(str(r.restocking_fee_percent))
    if not 0 <= fee_pct <= 100:
        raise ConfigError("returns.restocking_fee_percent must be between 0 and 100")
    goods = Decimal("0.00")
    for line in order.lines:
        qty = min(returned.get(line.sku, 0), line.qty)
        if qty:
            goods += line_total(s, Line(line.sku, qty, line.unit_price))
    amount = goods - money(s, goods * fee_pct / 100)
    if r.refund_shipping and all(returned.get(l.sku, 0) >= l.qty for l in order.lines):
        amount += shipping_paid
    return {"accepted": True, "reason": "", "amount": str(money(s, amount))}
