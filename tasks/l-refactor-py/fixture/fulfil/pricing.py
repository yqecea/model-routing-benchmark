from __future__ import annotations

from decimal import ROUND_HALF_EVEN, ROUND_HALF_UP, Decimal
from typing import Mapping

from .legacy_config import ConfigError, cfg_get
from .orders import Line, Order

CENT = Decimal("0.01")
ROUNDING = {"half_up": ROUND_HALF_UP, "half_even": ROUND_HALF_EVEN}


def currency(cfg: Mapping) -> str:
    return cfg_get(cfg, "pricing.currency", "EUR")


def money(cfg: Mapping, value: Decimal) -> Decimal:
    mode = cfg_get(cfg, "pricing.rounding", "half_up")
    if mode not in ROUNDING:
        raise ConfigError(f"pricing.rounding must be one of {', '.join(ROUNDING)}, not {mode!r}")
    return value.quantize(CENT, rounding=ROUNDING[mode])


def line_total(cfg: Mapping, line: Line) -> Decimal:
    return money(cfg, Decimal(line.unit_price) * line.qty)


def subtotal(cfg: Mapping, order: Order) -> Decimal:
    return sum((line_total(cfg, l) for l in order.lines), Decimal("0.00"))
