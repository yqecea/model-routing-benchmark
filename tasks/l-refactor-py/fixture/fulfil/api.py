"""What the shop backend calls. Every function takes the raw config dict as loaded from fulfil.yaml and
the process environment for FULFIL_* overrides. Keep these signatures stable."""
from __future__ import annotations

from decimal import Decimal
from typing import Callable, Mapping

from . import discounts, inventory, labels, notify, packing, picking, pricing, retry, returns, shipping, tax
from .legacy_config import with_env
from .orders import Order
from .settings import load_settings


def quote(raw: Mapping, order: Order, environ: Mapping[str, str] | None = None) -> dict:
    cfg = with_env(raw, environ or {})
    settings = load_settings(raw, environ)
    sub = pricing.subtotal(cfg, order)
    disc = discounts.discount(cfg, order, sub)
    goods = sub - disc
    ship = shipping.shipping_fee(settings, order, goods) + labels.carrier_surcharge(cfg, order.carrier)
    vat = tax.vat_for(cfg, goods + ship, order.country)
    total = goods + ship if tax.prices_include_vat(cfg) else goods + ship + vat
    return {"currency": pricing.currency(cfg), "subtotal": str(sub), "discount": str(disc), "shipping": str(ship),
            "vat": str(vat), "total": str(pricing.money(cfg, total))}


def plan(raw: Mapping, order: Order, stock: Mapping[str, int], environ: Mapping[str, str] | None = None) -> dict:
    cfg = with_env(raw, environ or {})
    settings = load_settings(raw, environ)
    stock_check = inventory.reserve(cfg, order, stock)
    return {"warehouse": settings.warehouse.code, "stock": stock_check,
            "picks": picking.pick_batches(settings, order) if stock_check["ok"] else [],
            "boxes": packing.pack(cfg, order) if stock_check["ok"] else []}


def dispatch(raw: Mapping, order: Order, tracking: str, environ: Mapping[str, str] | None = None,
             send: Callable[[dict, list[float]], None] | None = None) -> dict:
    cfg = with_env(raw, environ or {})
    boxes = packing.pack(cfg, order)
    msgs = notify.messages(cfg, order, tracking)
    delays = retry.schedule(cfg)
    for m in msgs:
        if send is not None:
            send(m, delays)
    return {"label": labels.label(cfg, order, len(boxes)), "messages": msgs, "retry_delays": delays}


def refund(raw: Mapping, order: Order, returned: Mapping[str, int], days_since_delivery: int,
           environ: Mapping[str, str] | None = None) -> dict:
    q = quote(raw, order, environ)
    cfg = with_env(raw, environ or {})
    return returns.refund_amount(cfg, order, returned, days_since_delivery, Decimal(q["shipping"]))
