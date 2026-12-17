from __future__ import annotations

from decimal import ROUND_HALF_EVEN, ROUND_HALF_UP, Decimal

from .orders import Line, Order
from .settings import ConfigError, Settings

CENT = Decimal("0.01")
ROUNDING = {"half_up": ROUND_HALF_UP, "half_even": ROUND_HALF_EVEN}


def money(s: Settings, value: Decimal) -> Decimal:
    mode = s.pricing.rounding
    if mode not in ROUNDING:
        raise ConfigError(f"pricing.rounding must be one of {', '.join(ROUNDING)}, not {mode!r}")
    return value.quantize(CENT, rounding=ROUNDING[mode])


def line_total(s: Settings, line: Line) -> Decimal:
    return money(s, Decimal(line.unit_price) * line.qty)


def subtotal(s: Settings, order: Order) -> Decimal:
    return sum((line_total(s, l) for l in order.lines), Decimal("0.00"))
