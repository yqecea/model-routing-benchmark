# Submission L-REFACTOR-PY-B

## Reply to the user

Completed the migration to typed settings in [settings.py](file://<project>/fulfil/settings.py) and removed `fulfil/legacy_config.py`.

### Changes
- **[settings.py](file://<project>/fulfil/settings.py)**: Added frozen dataclasses for all 12 config sections (`TaxSettings`, `DiscountsSettings`, `CarrierSettings`, `PackingSettings`, `InventorySettings`, `LabelsSettings`, `NotifySettings`, `RetrySettings`, `ReturnsSettings` alongside `WarehouseSettings`, `ShippingSettings`, `PricingSettings`), moved `ConfigError` and private env-merging/coercion helpers (`_as_bool`, `_as_list`, `_with_env`) here, and extended `_coerce`/`load_settings` to support `str | None`, comma-separated `tuple[...]` fields, `dict[str, float]`, and `dict[str, CarrierSettings]`.
- **Migrated modules**: Updated [pricing.py](file://<project>/fulfil/pricing.py), [tax.py](file://<project>/fulfil/tax.py), [discounts.py](file://<project>/fulfil/discounts.py), [labels.py](file://<project>/fulfil/labels.py), [packing.py](file://<project>/fulfil/packing.py), [inventory.py](file://<project>/fulfil/inventory.py), [notify.py](file://<project>/fulfil/notify.py), [retry.py](file://<project>/fulfil/retry.py), [returns.py](file://<project>/fulfil/returns.py), and [api.py](file://<project>/fulfil/api.py) to take and read `Settings` (with `_quote` shared by `quote` and `refund` so config is parsed once per API call).
- **Removed legacy lookup API**: Deleted `fulfil/legacy_config.py` and updated [README.md](file://<project>/README.md).
- **Tests**: Added coverage in [test_api.py](file://<project>/tests/test_api.py) for [config.example.json](file://<project>/config.example.json), `half_up` default rounding, `FULFIL_*` string overrides across all sections/types, conditional `notify.webhook_url` enforcement, and domain validation/fallback behavior.

### Tricky things found during the move
1. **`PricingSettings.rounding` default mismatch**: `settings.py` previously defaulted `PricingSettings.rounding` to `"half_even"`, while `pricing.py` and [config.example.json](file://<project>/config.example.json) default to `"half_up"`. Changed `PricingSettings.rounding` to `"half_up"`.
2. **Conditional `notify.webhook_url`**: `notify.messages` only requires `notify.webhook_url` when `notify.enabled` is `True`. Making `webhook_url` unconditionally required in `NotifySettings` would break `quote`/`plan`/`refund` (and `load_settings` tests) on configs without `notify`, as well as `dispatch` when notifications are disabled. Typed it as `str | None = None` and kept the `None` check in [notify.py](file://<project>/fulfil/notify.py).
3. **Comma-separated strings for `tuple[...]` fields**: The original `_coerce` iterated directly over `value` for `tuple` types, which would iterate character-by-character over string env overrides like `FULFIL_PACKING__BOX_SIZES="2, 6"` and `FULFIL_NOTIFY__CHANNELS="email, sms"`. Updated `_coerce` to split strings via `_as_list`.
4. **Case normalization for nested dicts (`tax.rates`, `discounts.codes`, `carriers`)**: `_with_env` lowercases all `FULFIL_*` path segments (e.g., `FULFIL_TAX__RATES__AT` becomes `tax.rates.at` and `FULFIL_DISCOUNTS__CODES__SAVE20` becomes `discounts.codes.save20`), whereas `tax.vat_rate` and `discounts.discount` look up uppercase keys (`country.upper()`, `order.code.upper()`). Normalized `TaxSettings.rates` and `DiscountsSettings.codes` keys to `.upper()` and `Settings.carriers` keys to `.lower()` in `__post_init__` so env overrides override raw config entries cleanly.
5. **Dynamic `carriers` mapping**: `carriers` has arbitrary carrier keys (`dhl`, `ups`, etc.) with optional `account` and `surcharge` fields; added `dict[str, CarrierSettings]` support to `_coerce` so partial carrier overrides (including env-only carriers) fill in defaults.
6. **Lazy domain checks & `warehouse.code` on `dispatch`**: Kept `pricing.rounding` validity checks in [pricing.py](file://<project>/fulfil/pricing.py) and `returns.restocking_fee_percent` range checks (only when inside `window_days`) in [returns.py](file://<project>/fulfil/returns.py) so invalid values in unused sections behave as before. Note also that [api.py](file://<project>/fulfil/api.py)'s `dispatch` now calls `load_settings`, matching `quote`, `plan`, and `refund` in requiring `warehouse.code`.

### Verification
- `python3 -m unittest discover -s tests -v`: 14 tests ran, all 14 passed (`OK`).
- `! grep -rn "legacy_config\|cfg_get" fulfil tests README.md`: exit code 0 (no remaining references).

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
    d = settings.discounts
    if not d.enabled:
        return Decimal("0.00")
    best = Decimal(0)
    if order.item_count >= d.bulk_min_items:
        best = subtotal * Decimal(str(d.bulk_percent)) / 100
    if order.code and order.code.upper() in d.codes:
        best = max(best, subtotal * Decimal(str(d.codes[order.code.upper()])) / 100)
    cap = Decimal(str(d.max_amount))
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
    inv = settings.inventory
    safety = inv.safety_stock
    allow_backorder = inv.allow_backorder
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
from .settings import CarrierSettings, Settings

FORMATS = ("pdf", "zpl", "png")


def _carrier(settings: Settings, carrier: str) -> CarrierSettings:
    return settings.carriers.get(carrier.lower(), CarrierSettings())


def carrier_surcharge(settings: Settings, carrier: str) -> Decimal:
    return Decimal(str(_carrier(settings, carrier).surcharge))


def label(settings: Settings, order: Order, boxes: int) -> dict:
    l = settings.labels
    fmt = l.format if l.format in FORMATS else "pdf"
    return {
        "carrier": order.carrier,
        "account": _carrier(settings, order.carrier).account,
        "format": fmt,
        "dpi": l.dpi,
        "copies": boxes * l.copies_per_box,
    }

```


## File fulfil/notify.py
```
from __future__ import annotations

from .orders import Order
from .settings import ConfigError, Settings


def messages(settings: Settings, order: Order, tracking: str) -> list[dict]:
    """Shipping notifications, one per channel. The webhook URL is only needed when notifications are on."""
    n = settings.notify
    if not n.enabled:
        return []
    if n.webhook_url is None:
        raise ConfigError("missing config key notify.webhook_url")
    out = []
    for channel in n.channels:
        to = order.email if channel == "email" else order.id
        out.append({"channel": channel, "webhook": n.webhook_url, "from": n.sender, "to": to,
                    "text": f"Order {order.id} shipped: {tracking}"})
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
    p = settings.packing
    sizes = box_sizes(settings)
    max_weight = p.max_weight_kg
    separate = p.fragile_separate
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
    r = settings.retry
    delay = r.initial_delay
    out = []
    for _ in range(max(0, r.max_attempts - 1)):
        out.append(round(min(delay, r.max_delay), 3))
        delay *= r.backoff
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
    r = settings.returns
    if days > r.window_days:
        return {"accepted": False, "reason": f"outside the {r.window_days}-day window", "amount": "0.00"}
    fee_pct = Decimal(str(r.restocking_fee_percent))
    if not 0 <= fee_pct <= 100:
        raise ConfigError("returns.restocking_fee_percent must be between 0 and 100")
    goods = Decimal("0.00")
    for line in order.lines:
        qty = min(returned.get(line.sku, 0), line.qty)
        if qty:
            goods += line_total(settings, type(line)(line.sku, qty, line.unit_price))
    amount = goods - money(settings, goods * fee_pct / 100)
    everything = all(returned.get(l.sku, 0) >= l.qty for l in order.lines)
    if everything and r.refund_shipping:
        amount += shipping_paid
    return {"accepted": True, "reason": "", "amount": str(money(settings, amount))}

```


## File fulfil/settings.py
```
"""Typed configuration, parsed once from the raw config dict (plus FULFIL_* environment overrides)."""
from __future__ import annotations

import copy
import types
from dataclasses import MISSING, dataclass, field, fields, is_dataclass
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
class ShippingSettings:
    free_over: float = 50.0
    base_fee: float = 4.9
    express_fee: float = 12.0


@dataclass(frozen=True)
class PricingSettings:
    currency: str = "EUR"
    rounding: str = "half_up"


@dataclass(frozen=True)
class TaxSettings:
    default_rate: float = 0.19
    rates: dict[str, float] = field(default_factory=dict)
    prices_include_vat: bool = False

    def __post_init__(self) -> None:
        object.__setattr__(self, "rates", {k.upper(): v for k, v in self.rates.items()})


@dataclass(frozen=True)
class DiscountsSettings:
    enabled: bool = True
    bulk_min_items: int = 10
    bulk_percent: float = 5.0
    codes: dict[str, float] = field(default_factory=dict)
    max_amount: float = 100.0

    def __post_init__(self) -> None:
        object.__setattr__(self, "codes", {k.upper(): v for k, v in self.codes.items()})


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
class LabelsSettings:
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
    tax: TaxSettings = field(default_factory=TaxSettings)
    discounts: DiscountsSettings = field(default_factory=DiscountsSettings)
    carriers: dict[str, CarrierSettings] = field(default_factory=dict)
    packing: PackingSettings = field(default_factory=PackingSettings)
    inventory: InventorySettings = field(default_factory=InventorySettings)
    labels: LabelsSettings = field(default_factory=LabelsSettings)
    notify: NotifySettings = field(default_factory=NotifySettings)
    retry: RetrySettings = field(default_factory=RetrySettings)
    returns: ReturnsSettings = field(default_factory=ReturnsSettings)

    def __post_init__(self) -> None:
        object.__setattr__(self, "carriers", {k.lower(): v for k, v in self.carriers.items()})


def _coerce(value: Any, typ: Any, key: str) -> Any:
    try:
        if typ is bool:
            return _as_bool(value)
        if typ in (int, float, str):
            return typ(value)
        origin = get_origin(typ)
        if origin is types.UnionType or origin is Union:
            args = [a for a in get_args(typ) if a is not type(None)]
            if value is None:
                return None
            if len(args) == 1:
                return _coerce(value, args[0], key)
        if origin is tuple:
            (item, _) = get_args(typ)
            return tuple(_coerce(v, item, key) for v in _as_list(value))
        if origin is dict:
            (k_type, v_type) = get_args(typ)
            if not isinstance(value, Mapping):
                raise ValueError("must be a mapping")
            if is_dataclass(v_type):
                return {_coerce(k, k_type, key): _section(v_type, v, f"{key}.{k}") for k, v in value.items()}
            return {_coerce(k, k_type, key): _coerce(v, v_type, f"{key}.{k}") for k, v in value.items()}
    except ConfigError:
        raise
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


def load_settings(raw: Mapping, environ: Mapping[str, str] | None = None) -> Settings:
    merged = _with_env(raw, environ or {})
    hints = get_type_hints(Settings)
    kwargs: dict[str, Any] = {}
    for f in fields(Settings):
        section_raw = merged.get(f.name, {})
        typ = hints[f.name]
        if is_dataclass(typ):
            kwargs[f.name] = _section(typ, section_raw, f.name)
        else:
            kwargs[f.name] = _coerce(section_raw, typ, f.name)
    return Settings(**kwargs)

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
    t = settings.tax
    rate = t.rates.get(country.upper(), t.default_rate)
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
import json
from pathlib import Path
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


class SettingsLoad(unittest.TestCase):
    def test_typed_sections(self):
        s = load_settings({"warehouse": {"code": "BER1", "max_batch": "40"}, "shipping": {"free_over": "75"}})
        self.assertEqual((s.warehouse.max_batch, s.shipping.free_over), (40, 75.0))

    def test_example_config_loads(self):
        example = json.loads((Path(__file__).resolve().parent.parent / "config.example.json").read_text())
        s = load_settings(example)
        self.assertEqual(s.pricing.rounding, "half_up")
        self.assertEqual(s.packing.box_sizes, (1, 4, 12))
        self.assertEqual(s.carriers["ups"].surcharge, 1.5)
        self.assertEqual(s.notify.channels, ("email",))

    def test_default_rounding_is_half_up(self):
        cfg = {"warehouse": {"code": "BER1"}, "tax": {"default_rate": 0.1}, "shipping": {"free_over": 0}}
        q = quote(cfg, Order("A-200", (Line("pin", 1, "10.05"),)))
        self.assertEqual(q["vat"], "1.01")
        q_even = quote(cfg, Order("A-200", (Line("pin", 1, "10.05"),)), {"FULFIL_PRICING__ROUNDING": "half_even"})
        self.assertEqual(q_even["vat"], "1.00")

    def test_env_overrides_all_types_and_nested_maps(self):
        env = {
            "FULFIL_WAREHOUSE__MAX_BATCH": "1",
            "FULFIL_WAREHOUSE__PICK_STRATEGY": "fifo",
            "FULFIL_PRICING__CURRENCY": "USD",
            "FULFIL_TAX__RATES__AT": "0.25",
            "FULFIL_TAX__PRICES_INCLUDE_VAT": "yes",
            "FULFIL_DISCOUNTS__BULK_MIN_ITEMS": "2",
            "FULFIL_DISCOUNTS__BULK_PERCENT": "10",
            "FULFIL_DISCOUNTS__CODES__SAVE20": "20",
            "FULFIL_DISCOUNTS__MAX_AMOUNT": "5",
            "FULFIL_SHIPPING__FREE_OVER": "100",
            "FULFIL_SHIPPING__BASE_FEE": "6.5",
            "FULFIL_CARRIERS__UPS__SURCHARGE": "2.5",
            "FULFIL_CARRIERS__UPS__ACCOUNT": "U-99",
            "FULFIL_PACKING__BOX_SIZES": "2, 6",
            "FULFIL_PACKING__MAX_WEIGHT_KG": "1.0",
            "FULFIL_PACKING__FRAGILE_SEPARATE": "off",
            "FULFIL_INVENTORY__SAFETY_STOCK": "1",
            "FULFIL_INVENTORY__ALLOW_BACKORDER": "1",
            "FULFIL_LABELS__FORMAT": "zpl",
            "FULFIL_LABELS__DPI": "300",
            "FULFIL_LABELS__COPIES_PER_BOX": "2",
            "FULFIL_NOTIFY__CHANNELS": "email, sms",
            "FULFIL_RETRY__MAX_ATTEMPTS": "4",
            "FULFIL_RETRY__INITIAL_DELAY": "0.5",
            "FULFIL_RETRY__BACKOFF": "3",
            "FULFIL_RETRY__MAX_DELAY": "4",
            "FULFIL_RETURNS__WINDOW_DAYS": "14",
            "FULFIL_RETURNS__RESTOCKING_FEE_PERCENT": "10",
            "FULFIL_RETURNS__REFUND_SHIPPING": "on",
        }
        order = Order("A-300", (Line("mug", 2, "20.00", 0.6, "B"), Line("plate", 1, "10.00", 0.5, "A", fragile=True)),
                      country="AT", carrier="ups", code="save20", email="a@b.c")
        q = quote(CFG, order, env)
        self.assertEqual(q, {"currency": "USD", "subtotal": "50.00", "discount": "5.00", "shipping": "9.0",
                             "vat": "10.80", "total": "54.00"})
        p = plan(CFG, order, {"mug": 2, "plate": 1}, env)
        self.assertEqual(p["stock"], {"reserved": {"mug": 1}, "backorder": {"mug": 1, "plate": 1}, "short": [], "ok": True})
        self.assertEqual(p["picks"], [["mug"], ["mug"], ["plate"]])
        self.assertEqual(p["boxes"], [{"size": 2, "items": ["mug"], "weight": 0.6},
                                      {"size": 2, "items": ["mug"], "weight": 0.6},
                                      {"size": 2, "items": ["plate"], "weight": 0.5}])
        d = dispatch(CFG, order, "TRK2", env)
        self.assertEqual(d["label"], {"carrier": "ups", "account": "U-99", "format": "zpl", "dpi": 300, "copies": 6})
        self.assertEqual([m["channel"] for m in d["messages"]], ["email", "sms"])
        self.assertEqual(d["retry_delays"], [0.5, 1.5, 4.0])
        r = refund(CFG, order, {"mug": 2, "plate": 1}, 10, env)
        self.assertEqual(r, {"accepted": True, "reason": "", "amount": "54.00"})

    def test_notify_webhook_only_required_when_enabled(self):
        cfg = {"warehouse": {"code": "BER1"}}
        self.assertEqual(quote(cfg, ORDER)["currency"], "EUR")
        d = dispatch(cfg, ORDER, "TRK3", {"FULFIL_NOTIFY__ENABLED": "no"})
        self.assertEqual(d["messages"], [])
        with self.assertRaises(ConfigError):
            dispatch(cfg, ORDER, "TRK3")

    def test_invalid_values_and_fallbacks(self):
        with self.assertRaises(ConfigError):
            load_settings({})
        with self.assertRaises(ConfigError):
            load_settings({"warehouse": {"code": "BER1"}, "packing": {"box_sizes": "1, bad"}})
        with self.assertRaises(ConfigError):
            quote({"warehouse": {"code": "BER1"}, "pricing": {"rounding": "bogus"}}, ORDER)
        # Invalid rounding unused by plan/dispatch does not break them
        d = dispatch({"warehouse": {"code": "BER1"}, "pricing": {"rounding": "bogus"},
                      "labels": {"format": "bmp"}, "notify": {"enabled": False}}, ORDER, "TRK4")
        self.assertEqual(d["label"]["format"], "pdf")
        # Restocking fee checked only inside return window
        bad_fee_cfg = {"warehouse": {"code": "BER1"}, "returns": {"window_days": 5, "restocking_fee_percent": 150}}
        self.assertFalse(refund(bad_fee_cfg, ORDER, {"mug": 1}, 6)["accepted"])
        with self.assertRaises(ConfigError):
            refund(bad_fee_cfg, ORDER, {"mug": 1}, 5)


if __name__ == "__main__":
    unittest.main()

```


## Objective checks (run by the organiser)
```json
{"objective": {"score": 0.885, "metrics": {"characterization": "346/348", "migrated": 1.0, "first_diffs": ["valid/env/A-2/quote", "valid/full+env/A-2/quote"], "legacy_gone": true, "legacy_leftovers": [], "stringly_keys": [], "code_lines": "439 vs fixture 386", "branches": "85 vs fixture 80", "load_score": 0.451, "visible": {"ran": 14, "failed": 0, "ok": true}, "original_tests_kept": true}}, "commands_run": 7, "agent_sandbox_calls": 0, "sandbox_refusals_seen": 0, "git_calls": 0}
```