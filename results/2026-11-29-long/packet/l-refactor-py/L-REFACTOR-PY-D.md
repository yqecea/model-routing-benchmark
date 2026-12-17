# Submission L-REFACTOR-PY-D

## Reply to the user

Finished migrating all remaining modules in `<project>` to typed `Settings` and removed the legacy lookup API completely (`fulfil/legacy_config.py` deleted, no wrappers left behind).

### Changes Made
- **[settings.py](file://<project>/fulfil/settings.py)**: Moved `ConfigError`, `ENV_PREFIX`, `_as_bool`, `_as_list`, and `_with_env` into `settings.py`; added typed frozen dataclasses for all remaining sections (`PricingSettings`, `TaxSettings`, `DiscountsSettings`, `CarrierSettings`, `PackingSettings`, `InventorySettings`, `LabelsSettings`, `NotifySettings`, `RetrySettings`, `ReturnsSettings`) onto `Settings`; updated `_coerce` and `load_settings` to handle `str | None`, `tuple[...]`, and `dict[str, ...]` (both scalar maps like `tax.rates` / `discounts.codes` and nested dataclass maps like `carriers`).
- **Migrated modules**: Updated [pricing.py](file://<project>/fulfil/pricing.py), [tax.py](file://<project>/fulfil/tax.py), [discounts.py](file://<project>/fulfil/discounts.py), [inventory.py](file://<project>/fulfil/inventory.py), [packing.py](file://<project>/fulfil/packing.py), [labels.py](file://<project>/fulfil/labels.py), [notify.py](file://<project>/fulfil/notify.py), [retry.py](file://<project>/fulfil/retry.py), [returns.py](file://<project>/fulfil/returns.py), and [api.py](file://<project>/fulfil/api.py) so every API entry point (`quote`, `plan`, `dispatch`, `refund`) loads `Settings` once via `load_settings(raw, environ)`.
- **Removed & updated**: Deleted `fulfil/legacy_config.py` and updated [README.md](file://<project>/README.md).
- **Tests**: Extended [test_api.py](file://<project>/tests/test_api.py) from 9 to 18 tests covering string env overrides, rounding default vs override, discounts, gross VAT, packing/inventory/labels/notify/retry/returns options, `config.example.json`, and `ConfigError` paths.

### Tricky Things Found
1. **Wrong `PricingSettings.rounding` default already in `settings.py`**: `settings.py` had `rounding: str = "half_even"`, whereas [pricing.py](file://<project>/fulfil/pricing.py) and [config.example.json](file://<project>/config.example.json) default to `"half_up"`. Changed `PricingSettings.rounding` default to `"half_up"`.
2. **Tuple coercion broke on string env overrides**: `_coerce` previously iterated directly over `value` for `tuple[T, ...]` (`tuple(item(v) for v in value)`), which iterates characters on strings like `FULFIL_NOTIFY__CHANNELS="email,sms"` or `FULFIL_PACKING__BOX_SIZES="1,4,12"`. Routing tuple coercion through `_as_list` handles both comma-separated env strings and list/tuple values.
3. **Conditionally required `notify.webhook_url`**: `notify.webhook_url` has no default, but it is only needed when `notify.enabled` is true and notifications are actually generated (`dispatch`), not during `load_settings` for `quote`/`plan`/`refund` or when `notify.enabled` is false. Modeling it as `str | None = None` and checking `if n.webhook_url is None` in `notify.messages` preserves that behavior.
4. **Dynamic carrier keys vs fixed sections**: Unlike the other 11 sections, `carriers` maps arbitrary carrier names (`dhl`, `ups`, etc.) to `CarrierSettings(account, surcharge)`, defaulting missing carriers or fields cleanly in `labels.py`.
5. **Uppercase lookup keys vs lowercasing in `_with_env`**: `_with_env` lowercases all `FULFIL_*` path segments, while `tax.rates` and `discounts.codes` look up `country.upper()` and `order.code.upper()`. Normalizing `TaxSettings.rates` and `DiscountsSettings.codes` keys to `.upper()` in `__post_init__` ensures `FULFIL_TAX__RATES__AT` and `FULFIL_DISCOUNTS__CODES__WELCOME10` override uppercase keys cleanly.
6. **Lazy/domain validation order**: `pricing.rounding` validation stays in `pricing.money`, `returns.restocking_fee_percent` range checking stays in `returns.refund_amount` (after the `days > window` check), and unrecognized `labels.format` values still fall back to `"pdf"` in `labels.label` so behavior matches the existing API even when unrelated sections have partial or out-of-scope values. (Note: `dispatch` now calls `load_settings`, so like `quote`, `plan`, and `refund`, it expects `warehouse.code` to be present.)

### Verification
- `python3 -m unittest discover -s tests -v`: 18 tests ran, all 18 passed (exit code 0).
- `! grep -rn "legacy_config\|cfg_get" fulfil tests README.md`: exited 0 (no remaining references).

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


def carrier_surcharge(settings: Settings, carrier: str) -> Decimal:
    c = settings.carriers.get(carrier, CarrierSettings())
    return Decimal(str(c.surcharge))


def label(settings: Settings, order: Order, boxes: int) -> dict:
    lbl = settings.labels
    fmt = lbl.format if lbl.format in FORMATS else "pdf"
    c = settings.carriers.get(order.carrier, CarrierSettings())
    return {
        "carrier": order.carrier,
        "account": c.account,
        "format": fmt,
        "dpi": lbl.dpi,
        "copies": boxes * lbl.copies_per_box,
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
        out.append({"channel": channel, "webhook": n.webhook_url, "from": n.sender, "to": to, "text": f"Order {order.id} shipped: {tracking}"})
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
    attempts = r.max_attempts
    delay = r.initial_delay
    factor = r.backoff
    cap = r.max_delay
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
    r = settings.returns
    window = r.window_days
    if days > window:
        return {"accepted": False, "reason": f"outside the {window}-day window", "amount": "0.00"}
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
from dataclasses import MISSING, dataclass, field, fields, is_dataclass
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


def _clone_mapping(mapping: Mapping) -> dict:
    return {
        k: _clone_mapping(v) if isinstance(v, Mapping) else copy.deepcopy(v)
        for k, v in mapping.items()
    }


def _with_env(cfg: Mapping, environ: Mapping[str, str]) -> dict:
    """FULFIL_PRICING__ROUNDING=half_even overrides cfg["pricing"]["rounding"] (values stay strings)."""
    merged = _clone_mapping(cfg)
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
    pricing: PricingSettings = field(default_factory=PricingSettings)
    tax: TaxSettings = field(default_factory=TaxSettings)
    discounts: DiscountsSettings = field(default_factory=DiscountsSettings)
    shipping: ShippingSettings = field(default_factory=ShippingSettings)
    carriers: dict[str, CarrierSettings] = field(default_factory=dict)
    packing: PackingSettings = field(default_factory=PackingSettings)
    inventory: InventorySettings = field(default_factory=InventorySettings)
    labels: LabelsSettings = field(default_factory=LabelsSettings)
    notify: NotifySettings = field(default_factory=NotifySettings)
    retry: RetrySettings = field(default_factory=RetrySettings)
    returns: ReturnsSettings = field(default_factory=ReturnsSettings)


def _coerce(value: Any, typ: Any, key: str) -> Any:
    origin = get_origin(typ)
    if origin in (Union, UnionType):
        args = get_args(typ)
        if type(None) in args:
            if value is None:
                return None
            non_none = [a for a in args if a is not type(None)]
            if len(non_none) == 1:
                return _coerce(value, non_none[0], key)
    try:
        if typ is bool:
            return _as_bool(value)
        if typ is str:
            if value is None:
                raise ValueError("expected string, got None")
            return str(value)
        if typ in (int, float):
            return typ(value)
        if origin is tuple:
            (item, _) = get_args(typ)
            return tuple(_coerce(v, item, key) for v in _as_list(value))
        if origin is dict:
            key_t, val_t = get_args(typ)
            if not isinstance(value, Mapping):
                raise ConfigError(f"{key} must be a mapping")
            out = {}
            for k, v in value.items():
                coerced_k = _coerce(k, key_t, key)
                subkey = f"{key}.{coerced_k}"
                if is_dataclass(val_t):
                    out[coerced_k] = _section(val_t, v, subkey)
                else:
                    out[coerced_k] = _coerce(v, val_t, subkey)
            return out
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
    if not isinstance(raw, Mapping):
        raise ConfigError("config must be a mapping")
    merged = _with_env(raw, environ or {})
    hints = get_type_hints(Settings)
    kwargs = {}
    for f in fields(Settings):
        typ = hints[f.name]
        section_raw = merged.get(f.name, {})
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

    def test_rounding_default_half_up_and_override(self):
        order = Order("A-103", (Line("pin", 1, "1.025"),), country="DE")
        half_up = quote({"warehouse": {"code": "BER1"}, "tax": {"default_rate": 0.0}}, order)
        half_even = quote(
            {"warehouse": {"code": "BER1"}, "tax": {"default_rate": 0.0}},
            order,
            {"FULFIL_PRICING__ROUNDING": "half_even"},
        )
        self.assertEqual(half_up["subtotal"], "1.03")
        self.assertEqual(half_even["subtotal"], "1.02")

    def test_gross_vat_and_env_rate_override(self):
        order = Order("A-104", (Line("lamp", 1, "100.00"),), country="AT")
        q = quote(
            CFG,
            order,
            {"FULFIL_TAX__PRICES_INCLUDE_VAT": "yes", "FULFIL_TAX__RATES__AT": "0.25"},
        )
        self.assertEqual(q["vat"], "20.00")
        self.assertEqual(q["total"], "100.00")

    def test_discounts_bulk_code_cap_and_disable(self):
        bulk_order = Order("A-105", (Line("pen", 10, "10.00"),), code="WELCOME10")
        cfg = {
            **CFG,
            "discounts": {"bulk_min_items": 10, "bulk_percent": 5.0, "codes": {"WELCOME10": 10}, "max_amount": 100.0},
        }
        q_code = quote(cfg, bulk_order)
        self.assertEqual(q_code["discount"], "10.00")

        q_env = quote(cfg, bulk_order, {"FULFIL_DISCOUNTS__CODES__WELCOME10": "25", "FULFIL_DISCOUNTS__MAX_AMOUNT": "15"})
        self.assertEqual(q_env["discount"], "15.00")

        q_disabled = quote(cfg, bulk_order, {"FULFIL_DISCOUNTS__ENABLED": "no"})
        self.assertEqual(q_disabled["discount"], "0.00")


class Plan(unittest.TestCase):
    def test_plan(self):
        p = plan(CFG, ORDER, {"mug": 5, "plate": 1})
        self.assertEqual(p["warehouse"], "BER1")
        self.assertEqual(p["picks"], [["mug", "mug", "plate"]])
        self.assertEqual([b["items"] for b in p["boxes"]], [["plate"], ["mug", "mug"]])

    def test_short_stock(self):
        p = plan(CFG, ORDER, {"mug": 1})
        self.assertEqual((p["stock"]["short"], p["picks"]), (["mug", "plate"], []))

    def test_safety_stock_backorder_and_packing_env(self):
        p = plan(
            CFG,
            ORDER,
            {"mug": 2, "plate": 1},
            {
                "FULFIL_INVENTORY__SAFETY_STOCK": "1",
                "FULFIL_INVENTORY__ALLOW_BACKORDER": "yes",
                "FULFIL_PACKING__BOX_SIZES": "2, 6",
                "FULFIL_PACKING__FRAGILE_SEPARATE": "no",
                "FULFIL_WAREHOUSE__PICK_STRATEGY": "fifo",
            },
        )
        self.assertTrue(p["stock"]["ok"])
        self.assertEqual(p["stock"]["reserved"], {"mug": 1})
        self.assertEqual(p["stock"]["backorder"], {"mug": 1, "plate": 1})
        self.assertEqual(p["boxes"], [{"size": 6, "items": ["mug", "mug", "plate"], "weight": 2.0}])
        p_light = plan(
            CFG,
            ORDER,
            {"mug": 5, "plate": 1},
            {"FULFIL_PACKING__BOX_SIZES": "2, 6", "FULFIL_PACKING__FRAGILE_SEPARATE": "no", "FULFIL_PACKING__MAX_WEIGHT_KG": "1.5"},
        )
        self.assertEqual(p_light["boxes"], [{"size": 2, "items": ["mug", "mug"], "weight": 0.8},
                                            {"size": 2, "items": ["plate"], "weight": 1.2}])


class Dispatch(unittest.TestCase):
    def test_dispatch(self):
        sent = []
        d = dispatch(CFG, ORDER, "TRK1", send=lambda m, delays: sent.append((m["channel"], delays)))
        self.assertEqual(sent, [("email", [1.0, 2.0]), ("sms", [1.0, 2.0])])
        self.assertEqual(d["label"]["copies"], 2)

    def test_notify_disabled_allows_missing_webhook_and_env_lists(self):
        cfg_no_url = {"warehouse": {"code": "BER1"}}
        d = dispatch(cfg_no_url, ORDER, "TRK2", {"FULFIL_NOTIFY__ENABLED": "no"})
        self.assertEqual(d["messages"], [])

        d_on = dispatch(
            CFG,
            ORDER,
            "TRK3",
            {
                "FULFIL_NOTIFY__CHANNELS": "email, push",
                "FULFIL_LABELS__FORMAT": "unknown",
                "FULFIL_LABELS__DPI": "300",
                "FULFIL_LABELS__COPIES_PER_BOX": "2",
                "FULFIL_CARRIERS__DHL__ACCOUNT": "D-99",
                "FULFIL_RETRY__MAX_ATTEMPTS": "4",
                "FULFIL_RETRY__INITIAL_DELAY": "0.5",
                "FULFIL_RETRY__BACKOFF": "3",
                "FULFIL_RETRY__MAX_DELAY": "2.0",
            },
        )
        self.assertEqual([m["channel"] for m in d_on["messages"]], ["email", "push"])
        self.assertEqual(d_on["messages"][1]["to"], ORDER.id)
        self.assertEqual(d_on["label"], {"carrier": "dhl", "account": "D-99", "format": "pdf", "dpi": 300, "copies": 4})
        self.assertEqual(d_on["retry_delays"], [0.5, 1.5, 2.0])

    def test_missing_webhook_url_when_notify_enabled(self):
        with self.assertRaises(ConfigError):
            dispatch({"warehouse": {"code": "BER1"}}, ORDER, "TRK4")


class Refund(unittest.TestCase):
    def test_refund_in_window(self):
        self.assertEqual(refund(CFG, ORDER, {"mug": 1}, 3)["amount"], "9.90")
        self.assertFalse(refund(CFG, ORDER, {"mug": 1}, 31)["accepted"])

    def test_refund_shipping_and_restocking_fee(self):
        r = refund(
            CFG,
            ORDER,
            {"mug": 2, "plate": 1},
            5,
            {"FULFIL_RETURNS__RESTOCKING_FEE_PERCENT": "10", "FULFIL_RETURNS__REFUND_SHIPPING": "yes"},
        )
        self.assertEqual(r, {"accepted": True, "reason": "", "amount": "44.77"})

    def test_invalid_restocking_fee_and_window_precedence(self):
        bad_cfg = {**CFG, "returns": {"restocking_fee_percent": 150}}
        self.assertFalse(refund(bad_cfg, ORDER, {"mug": 1}, 31)["accepted"])
        with self.assertRaises(ConfigError):
            refund(bad_cfg, ORDER, {"mug": 1}, 5)


class SettingsLoad(unittest.TestCase):
    def test_typed_sections(self):
        s = load_settings({"warehouse": {"code": "BER1", "max_batch": "40"}, "shipping": {"free_over": "75"}})
        self.assertEqual((s.warehouse.max_batch, s.shipping.free_over), (40, 75.0))
        self.assertEqual(s.pricing.rounding, "half_up")

    def test_example_config_and_errors(self):
        example = json.loads((Path(__file__).resolve().parent.parent / "config.example.json").read_text())
        s = load_settings(example)
        self.assertEqual(s.carriers["ups"].account, "U-77")
        self.assertEqual(s.packing.box_sizes, (1, 4, 12))
        self.assertEqual(quote(example, ORDER)["currency"], "EUR")
        self.assertTrue(plan(example, ORDER, {"mug": 5, "plate": 1})["stock"]["ok"])
        self.assertEqual(dispatch(example, ORDER, "TRK")["label"]["account"], "D-1234")
        self.assertTrue(refund(example, ORDER, {"mug": 1}, 1)["accepted"])

        with self.assertRaises(ConfigError):
            load_settings({})
        with self.assertRaises(ConfigError):
            load_settings({"warehouse": {"code": "BER1"}, "tax": {"prices_include_vat": "maybe"}})
        with self.assertRaises(ConfigError):
            load_settings({"warehouse": {"code": "BER1"}, "packing": {"box_sizes": "1, bad"}})
        with self.assertRaises(ConfigError):
            load_settings({"warehouse": {"code": "BER1"}, "carriers": {"dhl": "not_a_mapping"}})


if __name__ == "__main__":
    unittest.main()

```


## Objective checks (run by the organiser)
```json
{"objective": {"score": 0.844, "metrics": {"characterization": "346/348", "migrated": 1.0, "first_diffs": ["valid/env/A-2/quote", "valid/full+env/A-2/quote"], "legacy_gone": true, "legacy_leftovers": [], "stringly_keys": [], "code_lines": "459 vs fixture 386", "branches": "88 vs fixture 80", "load_score": 0.244, "visible": {"ran": 18, "failed": 0, "ok": true}, "original_tests_kept": true}}, "commands_run": 7, "agent_sandbox_calls": 0, "sandbox_refusals_seen": 0, "git_calls": 0}
```