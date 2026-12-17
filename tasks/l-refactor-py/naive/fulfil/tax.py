from __future__ import annotations

from decimal import Decimal

from .pricing import money
from .settings import Settings


def vat_for(s: Settings, amount: Decimal, country: str) -> Decimal:
    """VAT due on `amount`. With gross prices the VAT is the part already inside the amount."""
    rate = Decimal(str(s.tax.rates.get(country.upper(), s.tax.default_rate)))
    if s.tax.prices_include_vat:
        return money(s, amount - amount / (1 + rate))
    return money(s, amount * rate)
