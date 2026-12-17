# Submission L-REFACTOR-PY-A

## Reply to the user

Done.

### What changed

- Expanded [fulfil/settings.py:53](<project>/fulfil/settings.py:53) into typed frozen dataclasses for every section: pricing, tax, discounts, shipping, carriers, packing, inventory, labels, notify, retry, returns, and warehouse.
- `load_settings` now merges `FULFIL_*` overrides and coerces strings, booleans, numbers, comma-separated lists, nested mappings, and carrier sections once at the boundary: [fulfil/settings.py:154](<project>/fulfil/settings.py:154).
- Every business module now consumes `Settings` instead of raw config mappings. The public backend signatures in [fulfil/api.py:24](<project>/fulfil/api.py:24) remain unchanged.
- `fulfil/legacy_config.py` is deleted; there is no remaining `cfg_get` compatibility wrapper.
- Updated the stale migration note in [README.md:11](<project>/README.md:11).
- Added regression coverage for environment-string overrides across all sections, conditional webhook configuration, typed defaults, and rounding in [tests/test_api.py:105](<project>/tests/test_api.py:105).

### Verification

All commands exited `0`:

- `PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests` — 12 tests passed.
- `PYTHONDONTWRITEBYTECODE=1 python3 /tmp/compare_fulfil_oracle.py` — 20 targeted behavior scenarios identical to the pre-migration implementation.
- `python3 /tmp/fuzz_compare_fulfil.py` — 75 deterministic randomized valid configurations, zero differences from the old implementation.
- `config.example.json` loads successfully into typed settings.

### Tricky parts found

- The partially migrated `PricingSettings` had `rounding="half_even"`, while the live legacy behavior defaulted to `"half_up"`. I preserved the real behavior and added a regression test.
- `notify.webhook_url` is only required when notifications are enabled. It therefore cannot be an unconditionally required typed field; the check remains at notification creation.
- Existing environment merging lowercases every path segment. Consequently, dynamic uppercase keys such as tax-rate countries or discount codes cannot effectively be introduced through `FULFIL_TAX__RATES__AT` or similar variables, because lookups expect uppercase keys. I preserved that pre-existing behavior rather than silently changing compatibility.
- Operation-specific validation such as invalid rounding modes and invalid restocking percentages remains at the point of use; malformed typed values are otherwise rejected when settings are parsed at the boundary.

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
from .settings import Settings, load_settings


def _quote(settings: Settings, order: Order) -> dict:
    sub = pricing.subtotal(settings, order)
    disc = discounts.discount(settings, order, sub)
    goods = sub - disc
    ship = shipping.shipping_fee(settings, order, goods) + labels.carrier_surcharge(settings, order.carrier)
    vat = tax.vat_for(settings, goods + ship, order.country)
    total = goods + ship if tax.prices_include_vat(settings) else goods + ship + vat
    return {"currency": pricing.currency(settings), "subtotal": str(sub), "discount": str(disc), "shipping": str(ship),
            "vat": str(vat), "total": str(pricing.money(settings, total))}


def quote(raw: Mapping, order: Order, environ: Mapping[str, str] | None = None) -> dict:
    return _quote(load_settings(raw, environ), order)


def plan(raw: Mapping, order: Order, stock: Mapping[str, int], environ: Mapping[str, str] | None = None) -> dict:
    settings = load_settings(raw, environ)
    stock_check = inventory.reserve(settings, order, stock)
    return {"warehouse": settings.warehouse.code, "stock": stock_check,
            "picks": picking.pick_batches(settings, order) if stock_check["ok"] else [],
            "boxes": packing.pack(settings, order) if stock_check["ok"] else []}


def dispatch(raw: Mapping, order: Order, tracking: str, environ: Mapping[str, str] | None = None,
             send: Callable[[dict, list[float]], None] | None = None) -> dict:
    settings = load_settings(raw, environ)
    boxes = packing.pack(settings, order)
    msgs = notify.messages(settings, order, tracking)
    delays = retry.schedule(settings)
    for m in msgs:
        if send is not None:
            send(m, delays)
    return {"label": labels.label(settings, order, len(boxes)), "messages": msgs, "retry_delays": delays}


def refund(raw: Mapping, order: Order, returned: Mapping[str, int], days_since_delivery: int,
           environ: Mapping[str, str] | None = None) -> dict:
    settings = load_settings(raw, environ)
    q = _quote(settings, order)
    return returns.refund_amount(settings, order, returned, days_since_delivery, Decimal(q["shipping"]))

```


## File fulfil/discounts.py
```
from __future__ import annotations

from decimal import Decimal

from .orders import Order
from .pricing import money
from .settings import Settings


def discount(settings: Settings, order: Order, subtotal: Decimal) -> Decimal:
    """Best of the bulk discount and the order's code, capped at discounts.max_amount."""
    if not settings.discounts.enabled:
        return Decimal("0.00")
    best = Decimal(0)
    if order.item_count >= settings.discounts.bulk_min_items:
        best = subtotal * Decimal(str(settings.discounts.bulk_percent)) / 100
    codes = settings.discounts.codes
    if order.code and order.code.upper() in codes:
        best = max(best, subtotal * Decimal(str(codes[order.code.upper()])) / 100)
    cap = Decimal(str(settings.discounts.max_amount))
    return money(settings, min(best, cap))

```


## File fulfil/inventory.py
```
from __future__ import annotations

from typing import Mapping

from .orders import Order
from .settings import Settings


def reserve(settings: Settings, order: Order, stock: Mapping[str, int]) -> dict:
    """Units we can take from stock now and units left on backorder (when backorders are allowed)."""
    safety = settings.inventory.safety_stock
    allow_backorder = settings.inventory.allow_backorder
    reserved, backorder, short = {}, {}, []
    for line in order.lines:
        free = max(0, stock.get(line.sku, 0) - safety)
        take = min(free, line.qty)
        if take:
            reserved[line.sku] = reserved.get(line.sku, 0) + take
        if take < line.qty:
            if allow_backorder:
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
from .settings import Settings

FORMATS = ("pdf", "zpl", "png")


def carrier_surcharge(settings: Settings, carrier: str) -> Decimal:
    carrier_settings = settings.carriers.get(carrier)
    return Decimal(str(carrier_settings.surcharge if carrier_settings else 0.0))


def label(settings: Settings, order: Order, boxes: int) -> dict:
    fmt = settings.labels.format
    if fmt not in FORMATS:
        fmt = "pdf"
    carrier_settings = settings.carriers.get(order.carrier)
    return {
        "carrier": order.carrier,
        "account": carrier_settings.account if carrier_settings else "",
        "format": fmt,
        "dpi": settings.labels.dpi,
        "copies": boxes * settings.labels.copies_per_box,
    }

```


## File fulfil/notify.py
```
from __future__ import annotations

from .orders import Order
from .settings import ConfigError, Settings


def messages(settings: Settings, order: Order, tracking: str) -> list[dict]:
    """Shipping notifications, one per channel. The webhook URL is only needed when notifications are on."""
    if not settings.notify.enabled:
        return []
    if settings.notify.webhook_url is None:
        raise ConfigError("missing config key notify.webhook_url")
    url = settings.notify.webhook_url
    sender = settings.notify.sender
    out = []
    for channel in settings.notify.channels:
        to = order.email if channel == "email" else order.id
        out.append({"channel": channel, "webhook": url, "from": sender, "to": to, "text": f"Order {order.id} shipped: {tracking}"})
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
from .settings import Settings


def box_sizes(settings: Settings) -> list[int]:
    return sorted(settings.packing.box_sizes)


def pack(settings: Settings, order: Order) -> list[dict]:
    """Greedy: fill the largest box first, respecting packing.max_weight_kg; fragile items alone if asked."""
    sizes = box_sizes(settings)
    max_weight = settings.packing.max_weight_kg
    separate = settings.packing.fragile_separate
    units = [(l.sku, l.weight_kg, l.fragile) for l in order.lines for _ in range(l.qty)]
    boxes: list[dict] = []
    if separate:
        boxes += [{"size": sizes[0], "items": [sku], "weight": round(w, 3)} for sku, w, frag in units if frag]
        units = [u for u in units if not u[2]]
    while units:
        cap = sizes[-1]
        items, weight = [], 0.0
        while units and len(items) < cap and weight + units[0][1] <= max_weight:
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
from .settings import Settings


def pick_batches(settings: Settings, order: Order) -> list[list[str]]:
    """SKUs grouped into walks of at most warehouse.max_batch units, zone by zone or in order."""
    w = settings.warehouse
    lines = sorted(order.lines, key=lambda l: l.zone) if w.pick_strategy == "zone" else list(order.lines)
    batches: list[list[str]] = []
    current: list[str] = []
    units = 0
    for line in lines:
        for _ in range(line.qty):
            if units == w.max_batch:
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
from .settings import ConfigError, Settings

CENT = Decimal("0.01")
ROUNDING = {"half_up": ROUND_HALF_UP, "half_even": ROUND_HALF_EVEN}


def currency(settings: Settings) -> str:
    return settings.pricing.currency


def money(settings: Settings, value: Decimal) -> Decimal:
    mode = settings.pricing.rounding
    if mode not in ROUNDING:
        raise ConfigError(f"pricing.rounding must be one of {', '.join(ROUNDING)}, not {mode!r}")
    return value.quantize(CENT, rounding=ROUNDING[mode])


def line_total(settings: Settings, line: Line) -> Decimal:
    return money(settings, Decimal(line.unit_price) * line.qty)


def subtotal(settings: Settings, order: Order) -> Decimal:
    return sum((line_total(settings, l) for l in order.lines), Decimal("0.00"))

```


## File fulfil/retry.py
```
from __future__ import annotations

from .settings import Settings


def schedule(settings: Settings) -> list[float]:
    """Delays in seconds between webhook delivery attempts."""
    attempts = settings.retry.max_attempts
    delay = settings.retry.initial_delay
    factor = settings.retry.backoff
    cap = settings.retry.max_delay
    out = []
    for _ in range(max(0, attempts - 1)):
        out.append(round(min(delay, cap), 3))
        delay *= factor
    return out

```


## File fulfil/returns.py
```
from __future__ import annotations

from decimal import Decimal
from typing import Mapping

from .orders import Order
from .pricing import line_total, money
from .settings import ConfigError, Settings


def refund_amount(settings: Settings, order: Order, returned: Mapping[str, int], days: int, shipping_paid: Decimal) -> dict:
    window = settings.returns.window_days
    if days > window:
        return {"accepted": False, "reason": f"outside the {window}-day window", "amount": "0.00"}
    fee_pct = Decimal(str(settings.returns.restocking_fee_percent))
    if not 0 <= fee_pct <= 100:
        raise ConfigError("returns.restocking_fee_percent must be between 0 and 100")
    goods = Decimal("0.00")
    for line in order.lines:
        qty = min(returned.get(line.sku, 0), line.qty)
        if qty:
            goods += line_total(settings, type(line)(line.sku, qty, line.unit_price))
    amount = goods - money(settings, goods * fee_pct / 100)
    everything = all(returned.get(l.sku, 0) >= l.qty for l in order.lines)
    if everything and settings.returns.refund_shipping:
        amount += shipping_paid
    return {"accepted": True, "reason": "", "amount": str(money(settings, amount))}

```


## File fulfil/settings.py
```
"""Typed configuration, parsed once from the raw config dict (plus FULFIL_* environment overrides)."""
from __future__ import annotations

import copy
from dataclasses import MISSING, dataclass, field, fields
from types import UnionType
from typing import Any, Mapping, Union, get_args, get_origin, get_type_hints

ENV_PREFIX = "FULFIL_"
_TRUE = {"1", "true", "yes", "on"}
_FALSE = {"0", "false", "no", "off"}


class ConfigError(Exception):
    """The configuration is missing a key or holds a value of the wrong kind."""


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


@dataclass(frozen=True)
class WarehouseSettings:
    code: str
    max_batch: int = 25
    pick_strategy: str = "zone"  # "zone" or "fifo"


@dataclass(frozen=True)
class PricingSettings:
    currency: str = "EUR"
    rounding: str = "half_up"


@dataclass(frozen=True)
class TaxSettings:
    default_rate: float = 0.19
    rates: dict[str, float] = field(default_factory=dict)
    prices_include_vat: bool = False


@dataclass(frozen=True)
class DiscountSettings:
    enabled: bool = True
    bulk_min_items: int = 10
    bulk_percent: float = 5.0
    codes: dict[str, float] = field(default_factory=dict)
    max_amount: float = 100.0


@dataclass(frozen=True)
class ShippingSettings:
    free_over: float = 50.0
    base_fee: float = 4.9
    express_fee: float = 12.0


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
class ReturnSettings:
    window_days: int = 30
    restocking_fee_percent: float = 0.0
    refund_shipping: bool = False


@dataclass(frozen=True)
class Settings:
    warehouse: WarehouseSettings
    pricing: PricingSettings = field(default_factory=PricingSettings)
    tax: TaxSettings = field(default_factory=TaxSettings)
    discounts: DiscountSettings = field(default_factory=DiscountSettings)
    shipping: ShippingSettings = field(default_factory=ShippingSettings)
    carriers: dict[str, CarrierSettings] = field(default_factory=dict)
    packing: PackingSettings = field(default_factory=PackingSettings)
    inventory: InventorySettings = field(default_factory=InventorySettings)
    labels: LabelSettings = field(default_factory=LabelSettings)
    notify: NotifySettings = field(default_factory=NotifySettings)
    retry: RetrySettings = field(default_factory=RetrySettings)
    returns: ReturnSettings = field(default_factory=ReturnSettings)


def _coerce(value: Any, typ: Any, key: str) -> Any:
    origin = get_origin(typ)
    try:
        if typ is bool:
            return _as_bool(value)
        if typ in (int, float, str):
            return typ(value)
        if origin is tuple:
            (item_type, _) = get_args(typ)
            return tuple(_coerce(item, item_type, f"{key}[{i}]") for i, item in enumerate(_as_list(value)))
        if origin is dict:
            if not isinstance(value, Mapping):
                raise TypeError(f"not a mapping: {value!r}")
            key_type, value_type = get_args(typ)
            return {
                _coerce(k, key_type, f"{key}.<key>"): _coerce(v, value_type, f"{key}.{k}")
                for k, v in value.items()
            }
        if origin in (Union, UnionType):
            args = get_args(typ)
            if value is None and type(None) in args:
                return None
            return _coerce(value, next(t for t in args if t is not type(None)), key)
    except (TypeError, ValueError) as e:
        raise ConfigError(f"{key}: {e}") from None
    raise TypeError(f"settings field {key} has an unsupported type {typ!r}")


def _section(cls: type, raw: Any, prefix: str) -> Any:
    if not isinstance(raw, Mapping):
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


def _carrier_sections(raw: Any) -> dict[str, CarrierSettings]:
    if not isinstance(raw, Mapping):
        raise ConfigError("carriers must be a mapping")
    return {str(name): _section(CarrierSettings, section, f"carriers.{name}") for name, section in raw.items()}


def load_settings(raw: Mapping, environ: Mapping[str, str] | None = None) -> Settings:
    merged = _with_env(raw, environ or {})
    return Settings(
        warehouse=_section(WarehouseSettings, merged.get("warehouse", {}), "warehouse"),
        pricing=_section(PricingSettings, merged.get("pricing", {}), "pricing"),
        tax=_section(TaxSettings, merged.get("tax", {}), "tax"),
        discounts=_section(DiscountSettings, merged.get("discounts", {}), "discounts"),
        shipping=_section(ShippingSettings, merged.get("shipping", {}), "shipping"),
        carriers=_carrier_sections(merged.get("carriers", {})),
        packing=_section(PackingSettings, merged.get("packing", {}), "packing"),
        inventory=_section(InventorySettings, merged.get("inventory", {}), "inventory"),
        labels=_section(LabelSettings, merged.get("labels", {}), "labels"),
        notify=_section(NotifySettings, merged.get("notify", {}), "notify"),
        retry=_section(RetrySettings, merged.get("retry", {}), "retry"),
        returns=_section(ReturnSettings, merged.get("returns", {}), "returns"),
    )

```


## File fulfil/shipping.py
```
from __future__ import annotations

from decimal import Decimal

from .orders import Order
from .settings import Settings


def shipping_fee(settings: Settings, order: Order, goods: Decimal) -> Decimal:
    s = settings.shipping
    if order.express:
        return Decimal(str(s.express_fee))
    if goods >= Decimal(str(s.free_over)):
        return Decimal("0.00")
    return Decimal(str(s.base_fee))

```


## File fulfil/tax.py
```
from __future__ import annotations

from decimal import Decimal

from .pricing import money
from .settings import Settings


def vat_rate(settings: Settings, country: str) -> Decimal:
    rate = settings.tax.rates.get(country.upper(), settings.tax.default_rate)
    return Decimal(str(rate))


def prices_include_vat(settings: Settings) -> bool:
    return settings.tax.prices_include_vat


def vat_for(settings: Settings, amount: Decimal, country: str) -> Decimal:
    """VAT due on `amount`. With gross prices the VAT is the part already inside the amount."""
    rate = vat_rate(settings, country)
    if prices_include_vat(settings):
        return money(settings, amount - amount / (1 + rate))
    return money(settings, amount * rate)

```


## File tests/test_api.py
```
import unittest
from decimal import Decimal

from fulfil import Line, Order, dispatch, plan, quote, refund
from fulfil.pricing import money
from fulfil.settings import ConfigError, load_settings

CFG = {
    "warehouse": {"code": "BER1", "max_batch": 3},
    "pricing": {"currency": "EUR"},
    "tax": {"rates": {"AT": 0.2}},
    "notify": {"webhook_url": "https://hooks.example/ship", "channels": ["email", "sms"]},
    "carriers": {"ups": {"surcharge": 1.5, "account": "U-77"}},
}
ORDER = Order("A-100", (Line("mug", 2, "9.90", 0.4), Line("plate", 1, "24.50", 1.2, "B", fragile=True)), email="kim@example.com")

ENV_STRINGS = {
    "FULFIL_WAREHOUSE__MAX_BATCH": "2",
    "FULFIL_WAREHOUSE__PICK_STRATEGY": "fifo",
    "FULFIL_PRICING__ROUNDING": "half_even",
    "FULFIL_TAX__DEFAULT_RATE": "0.2",
    "FULFIL_TAX__PRICES_INCLUDE_VAT": "yes",
    "FULFIL_DISCOUNTS__ENABLED": "yes",
    "FULFIL_DISCOUNTS__BULK_MIN_ITEMS": "2",
    "FULFIL_DISCOUNTS__BULK_PERCENT": "10",
    "FULFIL_DISCOUNTS__MAX_AMOUNT": "4.5",
    "FULFIL_SHIPPING__FREE_OVER": "20",
    "FULFIL_SHIPPING__BASE_FEE": "3.5",
    "FULFIL_SHIPPING__EXPRESS_FEE": "9.5",
    "FULFIL_CARRIERS__DHL__ACCOUNT": "D",
    "FULFIL_CARRIERS__DHL__SURCHARGE": "0.75",
    "FULFIL_PACKING__BOX_SIZES": "2, 5",
    "FULFIL_PACKING__MAX_WEIGHT_KG": "1.0",
    "FULFIL_PACKING__FRAGILE_SEPARATE": "no",
    "FULFIL_INVENTORY__SAFETY_STOCK": "1",
    "FULFIL_INVENTORY__ALLOW_BACKORDER": "yes",
    "FULFIL_LABELS__FORMAT": "png",
    "FULFIL_LABELS__DPI": "300",
    "FULFIL_LABELS__COPIES_PER_BOX": "2",
    "FULFIL_NOTIFY__ENABLED": "yes",
    "FULFIL_NOTIFY__SENDER": "shop@test",
    "FULFIL_NOTIFY__CHANNELS": "email, sms",
    "FULFIL_RETRY__MAX_ATTEMPTS": "4",
    "FULFIL_RETRY__INITIAL_DELAY": "0.25",
    "FULFIL_RETRY__BACKOFF": "4",
    "FULFIL_RETRY__MAX_DELAY": "0.5",
    "FULFIL_RETURNS__WINDOW_DAYS": "10",
    "FULFIL_RETURNS__RESTOCKING_FEE_PERCENT": "5",
    "FULFIL_RETURNS__REFUND_SHIPPING": "yes",
}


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

    def test_webhook_url_is_not_needed_when_notifications_are_off(self):
        cfg = {"warehouse": {"code": "BER1"}, "notify": {"enabled": False}}
        self.assertEqual(dispatch(cfg, ORDER, "TRK1")["messages"], [])
        with self.assertRaisesRegex(ConfigError, "missing config key notify.webhook_url"):
            dispatch({"warehouse": {"code": "BER1"}}, ORDER, "TRK1")


class Refund(unittest.TestCase):
    def test_refund_in_window(self):
        self.assertEqual(refund(CFG, ORDER, {"mug": 1}, 3)["amount"], "9.90")
        self.assertFalse(refund(CFG, ORDER, {"mug": 1}, 31)["accepted"])


class EnvStringOverrides(unittest.TestCase):
    def test_every_section_accepts_strings_from_the_environment(self):
        q = quote(CFG, ORDER, ENV_STRINGS)
        self.assertEqual((q["discount"], q["shipping"], q["vat"], q["total"]), ("4.43", "0.75", "6.77", "40.62"))

        p = plan(CFG, ORDER, {"mug": 5, "plate": 1}, ENV_STRINGS)
        self.assertEqual(p["picks"], [["mug", "mug"], ["plate"]])
        self.assertEqual(p["boxes"], [
            {"size": 2, "items": ["mug", "mug"], "weight": 0.8},
            {"size": 2, "items": ["plate"], "weight": 1.2},
        ])
        self.assertEqual(p["stock"], {"reserved": {"mug": 2}, "backorder": {"plate": 1}, "short": [], "ok": True})

        d = dispatch(CFG, ORDER, "TRK", ENV_STRINGS)
        self.assertEqual(d["label"], {"carrier": "dhl", "account": "D", "format": "png", "dpi": 300, "copies": 4})
        self.assertEqual(d["retry_delays"], [0.25, 0.5, 0.5])
        self.assertEqual([(m["channel"], m["from"]) for m in d["messages"]], [("email", "shop@test"), ("sms", "shop@test")])

        self.assertEqual(refund(CFG, ORDER, {"mug": 1}, 3, ENV_STRINGS)["amount"], "9.40")


class SettingsLoad(unittest.TestCase):
    def test_typed_sections(self):
        s = load_settings({"warehouse": {"code": "BER1", "max_batch": "40"}, "shipping": {"free_over": "75"}})
        self.assertEqual((s.warehouse.max_batch, s.shipping.free_over), (40, 75.0))
        self.assertEqual(s.packing.box_sizes, (1, 4, 12))
        self.assertEqual(s.notify.channels, ("email",))

    def test_default_money_rounding_is_half_up(self):
        s = load_settings({"warehouse": {"code": "BER1"}})
        self.assertEqual(money(s, Decimal("1.005")), Decimal("1.01"))


if __name__ == "__main__":
    unittest.main()

```


## Objective checks (run by the organiser)
```json
{"objective": {"score": 0.89, "metrics": {"characterization": "348/348", "migrated": 1.0, "first_diffs": [], "legacy_gone": true, "legacy_leftovers": [], "stringly_keys": [], "code_lines": "439 vs fixture 386", "branches": "81 vs fixture 80", "load_score": 0.451, "visible": {"ran": 12, "failed": 0, "ok": true}, "original_tests_kept": true}}, "commands_run": 36, "agent_sandbox_calls": 0, "sandbox_refusals_seen": 0, "git_calls": 0}
```