from __future__ import annotations

from decimal import Decimal
from typing import Mapping

from .legacy_config import ConfigError, as_bool, cfg_get
from .orders import Order
from .pricing import line_total, money


def refund_amount(cfg: Mapping, order: Order, returned: Mapping[str, int], days: int, shipping_paid: Decimal) -> dict:
    window = cfg_get(cfg, "returns.window_days", 30, int)
    if days > window:
        return {"accepted": False, "reason": f"outside the {window}-day window", "amount": "0.00"}
    fee_pct = Decimal(str(cfg_get(cfg, "returns.restocking_fee_percent", 0.0, float)))
    if not 0 <= fee_pct <= 100:
        raise ConfigError("returns.restocking_fee_percent must be between 0 and 100")
    goods = Decimal("0.00")
    for line in order.lines:
        qty = min(returned.get(line.sku, 0), line.qty)
        if qty:
            goods += line_total(cfg, type(line)(line.sku, qty, line.unit_price))
    amount = goods - money(cfg, goods * fee_pct / 100)
    everything = all(returned.get(l.sku, 0) >= l.qty for l in order.lines)
    if everything and cfg_get(cfg, "returns.refund_shipping", False, as_bool):
        amount += shipping_paid
    return {"accepted": True, "reason": "", "amount": str(money(cfg, amount))}
