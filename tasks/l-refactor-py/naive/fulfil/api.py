"""What the shop backend calls. Every function takes the raw config dict as loaded from fulfil.yaml and
the process environment for FULFIL_* overrides. Keep these signatures stable."""
from __future__ import annotations

from decimal import Decimal
from typing import Callable, Mapping

from . import discounts, inventory, labels, notify, packing, picking, pricing, retry, returns, shipping, tax
from .orders import Order
from .settings import Settings, load_settings


def _quote(s: Settings, order: Order) -> dict:
    sub = pricing.subtotal(s, order)
    disc = discounts.discount(s, order, sub)
    goods = sub - disc
    ship = shipping.shipping_fee(s, order, goods) + Decimal(str(s.carrier(order.carrier).surcharge))
    vat = tax.vat_for(s, goods + ship, order.country)
    total = goods + ship if s.tax.prices_include_vat else goods + ship + vat
    return {"currency": s.pricing.currency, "subtotal": str(sub), "discount": str(disc), "shipping": str(ship),
            "vat": str(vat), "total": str(pricing.money(s, total))}


def quote(raw: Mapping, order: Order, environ: Mapping[str, str] | None = None) -> dict:
    return _quote(load_settings(raw, environ), order)


def plan(raw: Mapping, order: Order, stock: Mapping[str, int], environ: Mapping[str, str] | None = None) -> dict:
    s = load_settings(raw, environ)
    stock_check = inventory.reserve(s, order, stock)
    return {"warehouse": s.warehouse.code, "stock": stock_check,
            "picks": picking.pick_batches(s, order) if stock_check["ok"] else [],
            "boxes": packing.pack(s, order) if stock_check["ok"] else []}


def dispatch(raw: Mapping, order: Order, tracking: str, environ: Mapping[str, str] | None = None,
             send: Callable[[dict, list[float]], None] | None = None) -> dict:
    s = load_settings(raw, environ)
    boxes = packing.pack(s, order)
    msgs = notify.messages(s, order, tracking)
    delays = retry.schedule(s)
    for m in msgs:
        if send is not None:
            send(m, delays)
    return {"label": labels.label(s, order, len(boxes)), "messages": msgs, "retry_delays": delays}


def refund(raw: Mapping, order: Order, returned: Mapping[str, int], days_since_delivery: int,
           environ: Mapping[str, str] | None = None) -> dict:
    s = load_settings(raw, environ)
    shipping_paid = Decimal(_quote(s, order)["shipping"])
    return returns.refund_amount(s, order, returned, days_since_delivery, shipping_paid)
