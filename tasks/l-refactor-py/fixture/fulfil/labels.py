from __future__ import annotations

from decimal import Decimal
from typing import Mapping

from .legacy_config import cfg_get
from .orders import Order

FORMATS = ("pdf", "zpl", "png")


def carrier_surcharge(cfg: Mapping, carrier: str) -> Decimal:
    return Decimal(str(cfg_get(cfg, f"carriers.{carrier}.surcharge", 0.0, float)))


def label(cfg: Mapping, order: Order, boxes: int) -> dict:
    fmt = cfg_get(cfg, "labels.format", "pdf")
    if fmt not in FORMATS:
        fmt = "pdf"
    return {
        "carrier": order.carrier,
        "account": cfg_get(cfg, f"carriers.{order.carrier}.account", ""),
        "format": fmt,
        "dpi": cfg_get(cfg, "labels.dpi", 203, int),
        "copies": boxes * cfg_get(cfg, "labels.copies_per_box", 1, int),
    }
