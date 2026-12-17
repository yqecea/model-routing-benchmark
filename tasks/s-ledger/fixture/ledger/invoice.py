from dataclasses import dataclass
from datetime import date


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


def line_total(line: Line) -> float:
    return round(line.unit_price * line.quantity * (1 + line.tax_rate), 2)


def invoice_total(lines: list[Line]) -> float:
    return round(sum(line_total(line) for line in lines), 2)


def month_balance(payments: list[Payment], year: int, month: int) -> float:
    start = date(year, month, 1)
    end = date(year + (month == 12), month % 12 + 1, 1)
    total = 0.0
    for payment in payments:
        if start <= payment.on <= end:
            total += -payment.amount if payment.refund else payment.amount
    return round(total, 2)
