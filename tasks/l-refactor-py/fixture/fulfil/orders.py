from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Line:
    sku: str
    qty: int
    unit_price: str  # decimal string, as the shop sends it
    weight_kg: float = 0.5
    zone: str = "A"
    fragile: bool = False


@dataclass(frozen=True)
class Order:
    id: str
    lines: tuple[Line, ...]
    country: str = "DE"
    express: bool = False
    carrier: str = "dhl"
    code: str | None = None
    email: str = ""

    @property
    def item_count(self) -> int:
        return sum(l.qty for l in self.lines)
