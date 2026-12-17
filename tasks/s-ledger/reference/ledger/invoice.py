from dataclasses import dataclass
from datetime import date
from decimal import Decimal, ROUND_HALF_UP


CENT = Decimal("0.01")


@dataclass
class Line:
    description: str
    unit_price: float  # currency units, e.g. 19.99
    quantity: int
    tax_rate: float = 0.0  # 0.12 means 12 %


@dataclass
class Payment:
    amount: float
    on: date
    refund: bool = False


def _to_decimal(value: float) -> Decimal:
    return Decimal(str(value))


def _line_total(line: Line) -> Decimal:
    total = _to_decimal(line.unit_price) * line.quantity * (1 + _to_decimal(line.tax_rate))
    return total.quantize(CENT, rounding=ROUND_HALF_UP)


def line_total(line: Line) -> float:
    return float(_line_total(line))


def invoice_total(lines: list[Line]) -> float:
    total = sum((_line_total(line) for line in lines), Decimal("0"))
    return float(total.quantize(CENT, rounding=ROUND_HALF_UP))


def month_balance(payments: list[Payment], year: int, month: int) -> float:
    start = date(year, month, 1)
    end = date(year + (month == 12), month % 12 + 1, 1)
    total = Decimal("0")
    for payment in payments:
        if start <= payment.on < end:
            amount = _to_decimal(payment.amount)
            total += -amount if payment.refund else amount
    return float(total.quantize(CENT, rounding=ROUND_HALF_UP))
