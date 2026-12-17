from __future__ import annotations

from decimal import Decimal
from typing import Mapping

from .legacy_config import as_bool, cfg_get
from .pricing import money


def vat_rate(cfg: Mapping, country: str) -> Decimal:
    rates = cfg_get(cfg, "tax.rates", {})
    rate = rates.get(country.upper(), cfg_get(cfg, "tax.default_rate", 0.19, float))
    return Decimal(str(float(rate)))


def prices_include_vat(cfg: Mapping) -> bool:
    return cfg_get(cfg, "tax.prices_include_vat", False, as_bool)


def vat_for(cfg: Mapping, amount: Decimal, country: str) -> Decimal:
    """VAT due on `amount`. With gross prices the VAT is the part already inside the amount."""
    rate = vat_rate(cfg, country)
    if prices_include_vat(cfg):
        return money(cfg, amount - amount / (1 + rate))
    return money(cfg, amount * rate)
