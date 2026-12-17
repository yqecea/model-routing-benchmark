from __future__ import annotations

from .orders import Order
from .settings import Settings

FORMATS = ("pdf", "zpl", "png")


def label(s: Settings, order: Order, boxes: int) -> dict:
    return {
        "carrier": order.carrier,
        "account": s.carrier(order.carrier).account,
        "format": s.labels.format if s.labels.format in FORMATS else "pdf",
        "dpi": s.labels.dpi,
        "copies": boxes * s.labels.copies_per_box,
    }
