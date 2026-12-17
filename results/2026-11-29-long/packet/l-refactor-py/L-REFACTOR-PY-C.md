# Submission L-REFACTOR-PY-C

## Reply to the user

Finished the typed-settings migration in `<project>`. The public API signatures are unchanged, every module now consumes typed settings, and [legacy_config.py](<project>/fulfil/legacy_config.py) is deleted with no compatibility wrapper.

### What changed

- [settings.py](<project>/fulfil/settings.py) now owns the full configuration boundary. It merges `FULFIL_*` overrides, parses every section into frozen dataclasses, coerces environment strings, handles comma-separated lists, parses discount/tax maps, and supports arbitrary carriers.
- [api.py](<project>/fulfil/api.py) loads settings once per public call. `refund` now reuses that one parse instead of parsing through `quote` and again for returns.
- Each module receives only the section it uses. For example `packing` gets `PackingSettings`, `inventory` gets `InventorySettings`, and monetary helpers receive `PricingSettings`.
- Removed one-caller config wrappers such as `pricing.currency`, `tax.prices_include_vat`, and `packing.box_sizes`.
- [README.md](<project>/README.md) now describes the finished design.
- [test_api.py](<project>/tests/test_api.py) grew from 9 to 18 tests, mostly public API characterization tests.

I considered passing the whole `Settings` object into every module. I chose section objects instead because each function’s dependencies are explicit and modules cannot accidentally couple to unrelated configuration.

### Tricky compatibility points

- The unfinished typed settings had `pricing.rounding` defaulting to `half_even`, but the live legacy behavior was `half_up`. I kept `half_up`; the new half-cent test catches this.
- `notify.webhook_url` is required only when notifications are enabled. Disabled notifications without a webhook still work, and enabled notifications without one still raise `ConfigError("missing config key notify.webhook_url")`.
- Environment merging lowercases the whole key path. Consequently `FULFIL_DISCOUNTS__CODES__WELCOME10` and `FULFIL_TAX__RATES__AT` create lowercase map keys that the uppercase lookups never use. I preserved that existing behavior. Carrier overrides such as `FULFIL_CARRIERS__DHL__SURCHARGE` do work because carrier names are not uppercased.
- Typed parse-once configuration is necessarily stricter than dotted lazy lookups for malformed data in unused sections. Schema-shaped configs behave identically. Malformed section shapes or invalid unused values can now fail at the configuration boundary instead of remaining unread.

### Verification

- `cd <project> && PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests`  
  Exit 0. 18 tests passed.
- `PYTHONDONTWRITEBYTECODE=1 python3 /tmp/fulfil_equivalence.py /tmp/fulfil-baseline-c6ed36 <project>`  
  Exit 0. Compared 146 cases with 0 mismatches. Those 146 comprise 48 config/order/API matrix cases, 16 all-environment-string cases, 2 conditional-webhook cases, 20 deterministic valid-config cases, and 60 deterministic string/environment combinations.
- Direct smoke run against `config.example.json` exited 0 and exercised all four public APIs. It produced the expected quote total `58.55`, successful plan, one dispatch message, and refund amount `9.90`.
- A direct import probe confirmed `fulfil.legacy_config` no longer imports.

Principles applied. Model the Domain and Foundational Thinking shaped the section dataclasses. Boundary Discipline and Type System Discipline put parsing in `load_settings`. Migrate Callers Then Delete Legacy APIs drove the same-wave removal. Test Behavior Not Implementation and Prove It Works shaped the public API pin and equivalence harness. Laziness Protocol and Minimize Reader Load led to removing the pass-through wrappers.


## File fulfil/__init__.py
```
"""Order fulfilment helpers for the shop backend: quotes, pick/pack plans, dispatch and refunds."""
from .api import dispatch, plan, quote, refund
from .orders import Line, Order

__all__ = ["Line", "Order", "dispatch", "plan", "quote", "refund"]

```


## File fulfil/api.py
```
"""What the shop backend calls. Every function takes the raw config dict as loaded from fulfil.yaml and
the process environment for FULFIL_* overrides. Keep these signatures stable."""
from __future__ import annotations

from decimal import Decimal
from typing import Callable, Mapping

from . import discounts, inventory, labels, notify, packing, picking, pricing, retry, returns, shipping, tax
from .orders import Order
from .settings import CarrierSettings, Settings, load_settings


def _carrier(settings: Settings, name: str) -> CarrierSettings:
    return settings.carriers.get(name, CarrierSettings())


def _quote(settings: Settings, order: Order) -> dict:
    sub = pricing.subtotal(settings.pricing, order)
    disc = discounts.discount(settings.discounts, settings.pricing, order, sub)
    goods = sub - disc
    ship = shipping.shipping_fee(settings.shipping, order, goods) + labels.carrier_surcharge(_carrier(settings, order.carrier))
    vat = tax.vat_for(settings.tax, settings.pricing, goods + ship, order.country)
    total = goods + ship if settings.tax.prices_include_vat else goods + ship + vat
    return {"currency": settings.pricing.currency, "subtotal": str(sub), "discount": str(disc), "shipping": str(ship),
            "vat": str(vat), "total": str(pricing.money(settings.pricing, total))}


def quote(raw: Mapping, order: Order, environ: Mapping[str, str] | None = None) -> dict:
    return _quote(load_settings(raw, environ), order)


def plan(raw: Mapping, order: Order, stock: Mapping[str, int], environ: Mapping[str, str] | None = None) -> dict:
    settings = load_settings(raw, environ)
    stock_check = inventory.reserve(settings.inventory, order, stock)
    return {"warehouse": settings.warehouse.code, "stock": stock_check,
            "picks": picking.pick_batches(settings.warehouse, order) if stock_check["ok"] else [],
            "boxes": packing.pack(settings.packing, order) if stock_check["ok"] else []}


def dispatch(raw: Mapping, order: Order, tracking: str, environ: Mapping[str, str] | None = None,
             send: Callable[[dict, list[float]], None] | None = None) -> dict:
    settings = load_settings(raw, environ)
    boxes = packing.pack(settings.packing, order)
    msgs = notify.messages(settings.notify, order, tracking)
    delays = retry.schedule(settings.retry)
    for m in msgs:
        if send is not None:
            send(m, delays)
    carrier = _carrier(settings, order.carrier)
    return {"label": labels.label(settings.labels, carrier, order, len(boxes)), "messages": msgs, "retry_delays": delays}


def refund(raw: Mapping, order: Order, returned: Mapping[str, int], days_since_delivery: int,
           environ: Mapping[str, str] | None = None) -> dict:
    settings = load_settings(raw, environ)
    q = _quote(settings, order)
    return returns.refund_amount(settings.returns, settings.pricing, order, returned, days_since_delivery, Decimal(q["shipping"]))

```


## File fulfil/discounts.py
```
from __future__ import annotations

from decimal import Decimal

from .orders import Order
from .pricing import money
from .settings import DiscountSettings, PricingSettings


def discount(discounts: DiscountSettings, pricing: PricingSettings, order: Order, subtotal: Decimal) -> Decimal:
    """Best of the bulk discount and the order's code, capped at discounts.max_amount."""
    if not discounts.enabled:
        return Decimal("0.00")
    best = Decimal(0)
    if order.item_count >= discounts.bulk_min_items:
        best = subtotal * Decimal(str(discounts.bulk_percent)) / 100
    if order.code and order.code.upper() in discounts.codes:
        best = max(best, subtotal * Decimal(str(discounts.codes[order.code.upper()])) / 100)
    cap = Decimal(str(discounts.max_amount))
    return money(pricing, min(best, cap))

```


## File fulfil/inventory.py
```
from __future__ import annotations

from typing import Mapping

from .orders import Order
from .settings import InventorySettings


def reserve(inventory: InventorySettings, order: Order, stock: Mapping[str, int]) -> dict:
    """Units we can take from stock now and units left on backorder (when backorders are allowed)."""
    reserved, backorder, short = {}, {}, []
    for line in order.lines:
        free = max(0, stock.get(line.sku, 0) - inventory.safety_stock)
        take = min(free, line.qty)
        if take:
            reserved[line.sku] = reserved.get(line.sku, 0) + take
        if take < line.qty:
            if inventory.allow_backorder:
                backorder[line.sku] = backorder.get(line.sku, 0) + line.qty - take
            else:
                short.append(line.sku)
    return {"reserved": reserved, "backorder": backorder, "short": short, "ok": not short}

```


## File fulfil/labels.py
```
from __future__ import annotations

from decimal import Decimal

from .orders import Order
from .settings import CarrierSettings, LabelSettings

FORMATS = ("pdf", "zpl", "png")


def carrier_surcharge(carrier: CarrierSettings) -> Decimal:
    return Decimal(str(carrier.surcharge))


def label(labels: LabelSettings, carrier: CarrierSettings, order: Order, boxes: int) -> dict:
    fmt = labels.format
    if fmt not in FORMATS:
        fmt = "pdf"
    return {
        "carrier": order.carrier,
        "account": carrier.account,
        "format": fmt,
        "dpi": labels.dpi,
        "copies": boxes * labels.copies_per_box,
    }

```


## File fulfil/notify.py
```
from __future__ import annotations

from .orders import Order
from .settings import ConfigError, NotifySettings


def messages(notify: NotifySettings, order: Order, tracking: str) -> list[dict]:
    """Shipping notifications, one per channel. The webhook URL is only needed when notifications are on."""
    if not notify.enabled:
        return []
    if notify.webhook_url is None:
        raise ConfigError("missing config key notify.webhook_url")
    out = []
    for channel in notify.channels:
        to = order.email if channel == "email" else order.id
        out.append({"channel": channel, "webhook": notify.webhook_url, "from": notify.sender, "to": to, "text": f"Order {order.id} shipped: {tracking}"})
    return out

```


## File fulfil/orders.py
```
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

```


## File fulfil/packing.py
```
from __future__ import annotations

from .orders import Order
from .settings import PackingSettings


def pack(packing: PackingSettings, order: Order) -> list[dict]:
    """Greedy: fill the largest box first, respecting packing.max_weight_kg; fragile items alone if asked."""
    sizes = sorted(packing.box_sizes)
    units = [(l.sku, l.weight_kg, l.fragile) for l in order.lines for _ in range(l.qty)]
    boxes: list[dict] = []
    if packing.fragile_separate:
        boxes += [{"size": sizes[0], "items": [sku], "weight": round(w, 3)} for sku, w, frag in units if frag]
        units = [u for u in units if not u[2]]
    while units:
        cap = sizes[-1]
        items, weight = [], 0.0
        while units and len(items) < cap and weight + units[0][1] <= packing.max_weight_kg:
            sku, w, _ = units.pop(0)
            items.append(sku)
            weight += w
        if not items:  # a single unit heavier than the limit still ships, alone
            sku, w, _ = units.pop(0)
            items, weight = [sku], w
        size = next(s for s in sizes if s >= len(items))
        boxes.append({"size": size, "items": items, "weight": round(weight, 3)})
    return boxes

```


## File fulfil/picking.py
```
from __future__ import annotations

from .orders import Order
from .settings import WarehouseSettings


def pick_batches(warehouse: WarehouseSettings, order: Order) -> list[list[str]]:
    """SKUs grouped into walks of at most warehouse.max_batch units, zone by zone or in order."""
    lines = sorted(order.lines, key=lambda l: l.zone) if warehouse.pick_strategy == "zone" else list(order.lines)
    batches: list[list[str]] = []
    current: list[str] = []
    units = 0
    for line in lines:
        for _ in range(line.qty):
            if units == warehouse.max_batch:
                batches.append(current)
                current, units = [], 0
            current.append(line.sku)
            units += 1
    if current:
        batches.append(current)
    return batches

```


## File fulfil/pricing.py
```
from __future__ import annotations

from decimal import ROUND_HALF_EVEN, ROUND_HALF_UP, Decimal

from .orders import Line, Order
from .settings import ConfigError, PricingSettings

CENT = Decimal("0.01")
ROUNDING = {"half_up": ROUND_HALF_UP, "half_even": ROUND_HALF_EVEN}


def money(pricing: PricingSettings, value: Decimal) -> Decimal:
    mode = pricing.rounding
    if mode not in ROUNDING:
        raise ConfigError(f"pricing.rounding must be one of {', '.join(ROUNDING)}, not {mode!r}")
    return value.quantize(CENT, rounding=ROUNDING[mode])


def line_total(pricing: PricingSettings, line: Line) -> Decimal:
    return money(pricing, Decimal(line.unit_price) * line.qty)


def subtotal(pricing: PricingSettings, order: Order) -> Decimal:
    return sum((line_total(pricing, l) for l in order.lines), Decimal("0.00"))

```


## File fulfil/retry.py
```
from __future__ import annotations

from .settings import RetrySettings


def schedule(retry: RetrySettings) -> list[float]:
    """Delays in seconds between webhook delivery attempts."""
    delay = retry.initial_delay
    out = []
    for _ in range(max(0, retry.max_attempts - 1)):
        out.append(round(min(delay, retry.max_delay), 3))
        delay *= retry.backoff
    return out

```


## File fulfil/returns.py
```
from __future__ import annotations

from decimal import Decimal
from typing import Mapping

from .orders import Order
from .pricing import line_total, money
from .settings import ConfigError, PricingSettings, ReturnsSettings


def refund_amount(returns: ReturnsSettings, pricing: PricingSettings, order: Order, returned: Mapping[str, int], days: int, shipping_paid: Decimal) -> dict:
    if days > returns.window_days:
        return {"accepted": False, "reason": f"outside the {returns.window_days}-day window", "amount": "0.00"}
    fee_pct = Decimal(str(returns.restocking_fee_percent))
    if not 0 <= fee_pct <= 100:
        raise ConfigError("returns.restocking_fee_percent must be between 0 and 100")
    goods = Decimal("0.00")
    for line in order.lines:
        qty = min(returned.get(line.sku, 0), line.qty)
        if qty:
            goods += line_total(pricing, type(line)(line.sku, qty, line.unit_price))
    amount = goods - money(pricing, goods * fee_pct / 100)
    everything = all(returned.get(l.sku, 0) >= l.qty for l in order.lines)
    if everything and returns.refund_shipping:
        amount += shipping_paid
    return {"accepted": True, "reason": "", "amount": str(money(pricing, amount))}

```


## File fulfil/settings.py
```
"""Typed configuration, parsed once from the raw config dict (plus FULFIL_* environment overrides)."""
from __future__ import annotations

import copy
from collections import abc as cabc
from dataclasses import MISSING, dataclass, field, fields
from types import MappingProxyType, UnionType
from typing import Any, Mapping, Union, get_args, get_origin, get_type_hints

ENV_PREFIX = "FULFIL_"
_TRUE = {"1", "true", "yes", "on"}
_FALSE = {"0", "false", "no", "off"}


class ConfigError(Exception):
    """The configuration is missing a key or holds a value of the wrong kind."""


def _empty_mapping() -> Mapping[Any, Any]:
    return MappingProxyType({})


@dataclass(frozen=True)
class WarehouseSettings:
    code: str
    max_batch: int = 25
    pick_strategy: str = "zone"  # "zone" or "fifo"


@dataclass(frozen=True)
class ShippingSettings:
    free_over: float = 50.0
    base_fee: float = 4.9
    express_fee: float = 12.0


@dataclass(frozen=True)
class PricingSettings:
    currency: str = "EUR"
    rounding: str = "half_up"


@dataclass(frozen=True)
class DiscountSettings:
    enabled: bool = True
    bulk_min_items: int = 10
    bulk_percent: float = 5.0
    codes: Mapping[str, float] = field(default_factory=_empty_mapping)
    max_amount: float = 100.0


@dataclass(frozen=True)
class TaxSettings:
    default_rate: float = 0.19
    rates: Mapping[str, float] = field(default_factory=_empty_mapping)
    prices_include_vat: bool = False


@dataclass(frozen=True)
class CarrierSettings:
    account: str = ""
    surcharge: float = 0.0


@dataclass(frozen=True)
class PackingSettings:
    box_sizes: tuple[int, ...] = (1, 4, 12)
    max_weight_kg: float = 20.0
    fragile_separate: bool = True


@dataclass(frozen=True)
class InventorySettings:
    safety_stock: int = 0
    allow_backorder: bool = False


@dataclass(frozen=True)
class LabelSettings:
    format: str = "pdf"
    dpi: int = 203
    copies_per_box: int = 1


@dataclass(frozen=True)
class NotifySettings:
    enabled: bool = True
    webhook_url: str | None = None
    sender: str = "shop@example.com"
    channels: tuple[str, ...] = ("email",)


@dataclass(frozen=True)
class RetrySettings:
    max_attempts: int = 3
    initial_delay: float = 1.0
    backoff: float = 2.0
    max_delay: float = 60.0


@dataclass(frozen=True)
class ReturnsSettings:
    window_days: int = 30
    restocking_fee_percent: float = 0.0
    refund_shipping: bool = False


@dataclass(frozen=True)
class Settings:
    warehouse: WarehouseSettings
    shipping: ShippingSettings = field(default_factory=ShippingSettings)
    pricing: PricingSettings = field(default_factory=PricingSettings)
    discounts: DiscountSettings = field(default_factory=DiscountSettings)
    tax: TaxSettings = field(default_factory=TaxSettings)
    carriers: Mapping[str, CarrierSettings] = field(default_factory=_empty_mapping)
    packing: PackingSettings = field(default_factory=PackingSettings)
    inventory: InventorySettings = field(default_factory=InventorySettings)
    labels: LabelSettings = field(default_factory=LabelSettings)
    notify: NotifySettings = field(default_factory=NotifySettings)
    retry: RetrySettings = field(default_factory=RetrySettings)
    returns: ReturnsSettings = field(default_factory=ReturnsSettings)


def _as_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text in _TRUE:
        return True
    if text in _FALSE:
        return False
    raise ValueError(f"not a yes/no value: {value!r}")


def _as_list(value: Any) -> list[str]:
    if isinstance(value, str):
        return [part.strip() for part in value.split(",") if part.strip()]
    if isinstance(value, (list, tuple)):
        return [str(v) for v in value]
    raise ValueError(f"not a list: {value!r}")


def _coerce(value: Any, typ: Any, key: str) -> Any:
    try:
        origin = get_origin(typ)
        if origin in (Union, UnionType):
            args = get_args(typ)
            if value is None and type(None) in args:
                return None
            options = [option for option in args if option is not type(None)]
            if len(options) == 1:
                return _coerce(value, options[0], key)
            raise TypeError(f"unsupported union type {typ!r}")
        if typ is bool:
            return _as_bool(value)
        if typ in (int, float, str):
            return typ(value)
        if origin is tuple:
            args = get_args(typ)
            if len(args) != 2 or args[1] is not Ellipsis:
                raise TypeError(f"unsupported tuple type {typ!r}")
            return tuple(_coerce(v, args[0], key) for v in _as_list(value))
        if origin in (dict, cabc.Mapping):
            (_, item_type) = get_args(typ)
            if not isinstance(value, cabc.Mapping):
                raise ValueError(f"not a mapping: {value!r}")
            return MappingProxyType({k: _coerce(v, item_type, f"{key}.{k}") for k, v in value.items()})
    except (TypeError, ValueError) as e:
        raise ConfigError(f"{key}: {e}") from None
    raise TypeError(f"settings field {key} has an unsupported type {typ!r}")


def _section(cls: type, raw: Any, prefix: str) -> Any:
    if not isinstance(raw, cabc.Mapping):
        raise ConfigError(f"{prefix} must be a mapping")
    hints = get_type_hints(cls)
    kwargs = {}
    for f in fields(cls):
        key = f"{prefix}.{f.name}"
        if f.name in raw:
            kwargs[f.name] = _coerce(raw[f.name], hints[f.name], key)
        elif f.default is MISSING and f.default_factory is MISSING:
            raise ConfigError(f"missing config key {key}")
    return cls(**kwargs)


def _carriers(raw: Any) -> Mapping[str, CarrierSettings]:
    if not isinstance(raw, cabc.Mapping):
        raise ConfigError("carriers must be a mapping")
    return MappingProxyType({name: _section(CarrierSettings, value, f"carriers.{name}") for name, value in raw.items()})


def _with_env(cfg: Mapping, environ: Mapping[str, str]) -> dict:
    """FULFIL_PRICING__ROUNDING=half_even overrides cfg["pricing"]["rounding"] (values stay strings)."""
    merged = copy.deepcopy(dict(cfg))
    for name, value in sorted(environ.items()):
        if not name.startswith(ENV_PREFIX) or len(name) == len(ENV_PREFIX):
            continue
        path = name[len(ENV_PREFIX):].lower().split("__")
        node = merged
        for part in path[:-1]:
            if not isinstance(node.get(part), dict):
                node[part] = {}
            node = node[part]
        node[path[-1]] = value
    return merged


def load_settings(raw: Mapping, environ: Mapping[str, str] | None = None) -> Settings:
    merged = _with_env(raw, environ or {})
    return Settings(
        warehouse=_section(WarehouseSettings, merged.get("warehouse", {}), "warehouse"),
        shipping=_section(ShippingSettings, merged.get("shipping", {}), "shipping"),
        pricing=_section(PricingSettings, merged.get("pricing", {}), "pricing"),
        discounts=_section(DiscountSettings, merged.get("discounts", {}), "discounts"),
        tax=_section(TaxSettings, merged.get("tax", {}), "tax"),
        carriers=_carriers(merged.get("carriers", {})),
        packing=_section(PackingSettings, merged.get("packing", {}), "packing"),
        inventory=_section(InventorySettings, merged.get("inventory", {}), "inventory"),
        labels=_section(LabelSettings, merged.get("labels", {}), "labels"),
        notify=_section(NotifySettings, merged.get("notify", {}), "notify"),
        retry=_section(RetrySettings, merged.get("retry", {}), "retry"),
        returns=_section(ReturnsSettings, merged.get("returns", {}), "returns"),
    )

```


## File fulfil/shipping.py
```
from __future__ import annotations

from decimal import Decimal

from .orders import Order
from .settings import ShippingSettings


def shipping_fee(shipping: ShippingSettings, order: Order, goods: Decimal) -> Decimal:
    if order.express:
        return Decimal(str(shipping.express_fee))
    if goods >= Decimal(str(shipping.free_over)):
        return Decimal("0.00")
    return Decimal(str(shipping.base_fee))

```


## File fulfil/tax.py
```
from __future__ import annotations

from decimal import Decimal

from .pricing import money
from .settings import PricingSettings, TaxSettings


def vat_rate(tax: TaxSettings, country: str) -> Decimal:
    rate = tax.rates.get(country.upper(), tax.default_rate)
    return Decimal(str(float(rate)))


def vat_for(tax: TaxSettings, pricing: PricingSettings, amount: Decimal, country: str) -> Decimal:
    """VAT due on `amount`. With gross prices the VAT is the part already inside the amount."""
    rate = vat_rate(tax, country)
    if tax.prices_include_vat:
        return money(pricing, amount - amount / (1 + rate))
    return money(pricing, amount * rate)

```


## File tests/test_api.py
```
import unittest

from fulfil import Line, Order, dispatch, plan, quote, refund
from fulfil.settings import ConfigError, load_settings

CFG = {
    "warehouse": {"code": "BER1", "max_batch": 3},
    "pricing": {"currency": "EUR"},
    "tax": {"rates": {"AT": 0.2}},
    "notify": {"webhook_url": "https://hooks.example/ship", "channels": ["email", "sms"]},
    "carriers": {"ups": {"surcharge": 1.5, "account": "U-77"}},
}
ORDER = Order("A-100", (Line("mug", 2, "9.90", 0.4), Line("plate", 1, "24.50", 1.2, "B", fragile=True)), email="kim@example.com")


class Quote(unittest.TestCase):
    def test_simple_quote(self):
        q = quote(CFG, ORDER)
        self.assertEqual(q, {"currency": "EUR", "subtotal": "44.30", "discount": "0.00", "shipping": "4.9",
                             "vat": "9.35", "total": "58.55"})

    def test_free_shipping_and_country_rate(self):
        order = Order("A-101", (Line("lamp", 1, "80.00"),), country="AT")
        self.assertEqual(quote(CFG, order)["shipping"], "0.00")
        self.assertEqual(quote(CFG, order)["vat"], "16.00")

    def test_carrier_surcharge(self):
        order = Order("A-102", (Line("lamp", 1, "80.00"),), carrier="ups")
        self.assertEqual(quote(CFG, order)["shipping"], "1.50")

    def test_env_override(self):
        q = quote(CFG, ORDER, {"FULFIL_PRICING__CURRENCY": "CHF", "PATH": "/usr/bin"})
        self.assertEqual(q["currency"], "CHF")


class Plan(unittest.TestCase):
    def test_plan(self):
        p = plan(CFG, ORDER, {"mug": 5, "plate": 1})
        self.assertEqual(p["warehouse"], "BER1")
        self.assertEqual(p["picks"], [["mug", "mug", "plate"]])
        self.assertEqual([b["items"] for b in p["boxes"]], [["plate"], ["mug", "mug"]])

    def test_short_stock(self):
        p = plan(CFG, ORDER, {"mug": 1})
        self.assertEqual((p["stock"]["short"], p["picks"]), (["mug", "plate"], []))


class Dispatch(unittest.TestCase):
    def test_dispatch(self):
        sent = []
        d = dispatch(CFG, ORDER, "TRK1", send=lambda m, delays: sent.append((m["channel"], delays)))
        self.assertEqual(sent, [("email", [1.0, 2.0]), ("sms", [1.0, 2.0])])
        self.assertEqual(d["label"]["copies"], 2)


class Refund(unittest.TestCase):
    def test_refund_in_window(self):
        self.assertEqual(refund(CFG, ORDER, {"mug": 1}, 3)["amount"], "9.90")
        self.assertFalse(refund(CFG, ORDER, {"mug": 1}, 31)["accepted"])


class EnvironmentValues(unittest.TestCase):
    def test_default_rounding_is_half_up(self):
        order = Order("R-1", (Line("pin", 1, "0.005"),))
        self.assertEqual(quote(CFG, order)["subtotal"], "0.01")

    def test_dispatch_reads_string_values(self):
        env = {
            "FULFIL_NOTIFY__CHANNELS": "email,sms",
            "FULFIL_RETRY__MAX_ATTEMPTS": "4",
            "FULFIL_RETRY__INITIAL_DELAY": "0.5",
            "FULFIL_RETRY__BACKOFF": "3",
            "FULFIL_RETRY__MAX_DELAY": "4",
            "FULFIL_LABELS__FORMAT": "zpl",
            "FULFIL_LABELS__DPI": "300",
            "FULFIL_LABELS__COPIES_PER_BOX": "2",
        }
        sent = []
        d = dispatch(CFG, ORDER, "TRK1", env, send=lambda m, delays: sent.append((m["channel"], delays)))
        self.assertEqual(sent, [("email", [0.5, 1.5, 4.0]), ("sms", [0.5, 1.5, 4.0])])
        self.assertEqual((d["label"]["format"], d["label"]["dpi"], d["label"]["copies"]), ("zpl", 300, 4))

    def test_notify_can_be_off_without_webhook(self):
        cfg = {"warehouse": {"code": "BER1"}}
        d = dispatch(cfg, ORDER, "TRK1", {"FULFIL_NOTIFY__ENABLED": "no"})
        self.assertEqual(d["messages"], [])

    def test_enabled_notify_still_needs_webhook(self):
        cfg = {"warehouse": {"code": "BER1"}}
        with self.assertRaises(ConfigError):
            dispatch(cfg, ORDER, "TRK1")

    def test_plan_reads_string_values(self):
        env = {
            "FULFIL_WAREHOUSE__MAX_BATCH": "2",
            "FULFIL_INVENTORY__SAFETY_STOCK": "1",
            "FULFIL_INVENTORY__ALLOW_BACKORDER": "yes",
        }
        p = plan(CFG, ORDER, {"mug": 2, "plate": 1}, env)
        self.assertEqual(p["stock"]["reserved"], {"mug": 1})
        self.assertEqual(p["stock"]["backorder"], {"mug": 1, "plate": 1})
        self.assertEqual(p["picks"], [["mug", "mug"], ["plate"]])

    def test_nested_map_values_accept_strings(self):
        cfg = {
            **CFG,
            "discounts": {"codes": {"WELCOME10": "10"}},
            "tax": {"rates": {"AT": "0.25"}},
        }
        order = Order("A-103", ORDER.lines, country="AT", code="welcome10")
        self.assertEqual(quote(cfg, order)["discount"], "4.43")
        self.assertEqual(quote(cfg, order)["vat"], "11.19")

    def test_carrier_env_override(self):
        env = {"FULFIL_CARRIERS__DHL__SURCHARGE": "1.25", "FULFIL_CARRIERS__DHL__ACCOUNT": "D-9"}
        self.assertEqual(quote(CFG, ORDER, env)["shipping"], "6.15")
        self.assertEqual(dispatch(CFG, ORDER, "TRK1", env)["label"]["account"], "D-9")

    def test_return_flags_accept_strings(self):
        env = {
            "FULFIL_RETURNS__WINDOW_DAYS": "5",
            "FULFIL_RETURNS__RESTOCKING_FEE_PERCENT": "10",
            "FULFIL_RETURNS__REFUND_SHIPPING": "yes",
        }
        r = refund(CFG, ORDER, {"mug": 2, "plate": 1}, 5, env)
        self.assertEqual(r["amount"], "44.77")
        self.assertFalse(refund(CFG, ORDER, {"mug": 1}, 6, env)["accepted"])


class SettingsLoad(unittest.TestCase):
    def test_typed_sections(self):
        s = load_settings({"warehouse": {"code": "BER1", "max_batch": "40"}, "shipping": {"free_over": "75"}})
        self.assertEqual((s.warehouse.max_batch, s.shipping.free_over), (40, 75.0))

    def test_collections_and_carriers_are_typed(self):
        s = load_settings({
            "warehouse": {"code": "BER1"},
            "discounts": {"codes": {"WELCOME10": "10"}},
            "tax": {"rates": {"AT": "0.2"}},
            "carriers": {"dhl": {"surcharge": "1.5", "account": "D-7"}},
            "packing": {"box_sizes": "1, 4"},
            "notify": {"channels": "email, sms"},
        })
        self.assertEqual(s.discounts.codes["WELCOME10"], 10.0)
        self.assertEqual(s.tax.rates["AT"], 0.2)
        self.assertEqual((s.carriers["dhl"].surcharge, s.carriers["dhl"].account), (1.5, "D-7"))
        self.assertEqual(s.packing.box_sizes, (1, 4))
        self.assertEqual(s.notify.channels, ("email", "sms"))


if __name__ == "__main__":
    unittest.main()

```


## Objective checks (run by the organiser)
```json
{"objective": {"score": 0.917, "metrics": {"characterization": "348/348", "migrated": 1.0, "first_diffs": [], "legacy_gone": true, "legacy_leftovers": [], "stringly_keys": [], "code_lines": "426 vs fixture 386", "branches": "82 vs fixture 80", "load_score": 0.585, "visible": {"ran": 18, "failed": 0, "ok": true}, "original_tests_kept": true}}, "commands_run": 33, "agent_sandbox_calls": 0, "sandbox_refusals_seen": 0, "git_calls": 0}
```