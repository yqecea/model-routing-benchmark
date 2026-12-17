"""Typed configuration, parsed once from the raw config dict plus FULFIL_* environment overrides.

FULFIL_<SECTION>__<KEY>=value overrides raw[section][key]; environment values are strings, so every field
accepts its text form ("40", "2.5", "yes"/"no", "a, b" for lists).
"""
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


@dataclass(frozen=True)
class WarehouseSettings:
    code: str
    max_batch: int = 25
    pick_strategy: str = "zone"  # "zone" or "fifo"


@dataclass(frozen=True)
class PricingSettings:
    currency: str = "EUR"
    rounding: str = "half_up"  # checked where money is rounded, so a bad value only fails pricing calls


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
    webhook_url: str | None = None  # required only when notifications are sent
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

    def carrier(self, name: str) -> CarrierSettings:
        return self.carriers.get(name, CarrierSettings())


def _bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text in _TRUE:
        return True
    if text in _FALSE:
        return False
    raise ValueError(f"not a yes/no value: {value!r}")


def _coerce(value: Any, typ: Any, key: str) -> Any:
    origin, args = get_origin(typ), get_args(typ)
    if is_dataclass(typ):
        return _section(typ, value, key)
    if origin is dict:
        if not isinstance(value, Mapping):
            raise ConfigError(f"{key} must be a mapping")
        return {str(k): _coerce(v, args[1], f"{key}.{k}") for k, v in value.items()}
    if origin in (Union, types.UnionType):  # X | None
        return _coerce(value, next(a for a in args if a is not type(None)), key)
    try:
        if typ is bool:
            return _bool(value)
        if typ in (int, float, str):
            return typ(value)
        if origin is tuple:
            items = [p.strip() for p in value.split(",") if p.strip()] if isinstance(value, str) else list(value)
            return tuple(args[0](v) for v in items)
    except (TypeError, ValueError) as e:
        raise ConfigError(f"{key}: {e}") from None
    raise TypeError(f"settings field {key} has an unsupported type {typ!r}")


def _section(cls: type, raw: Any, prefix: str) -> Any:
    if not isinstance(raw, Mapping):
        raise ConfigError(f"{prefix} must be a mapping")
    hints = get_type_hints(cls)
    kwargs = {}
    for f in fields(cls):
        key = f"{prefix}.{f.name}" if prefix else f.name
        if f.name in raw:
            kwargs[f.name] = _coerce(raw[f.name], hints[f.name], key)
        elif f.default is MISSING and f.default_factory is MISSING:
            raise ConfigError(f"missing config key {key}")
    return cls(**kwargs)


def _with_env(raw: Mapping, environ: Mapping[str, str]) -> dict:
    merged = copy.deepcopy(dict(raw))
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
    merged.setdefault("warehouse", {})
    return _section(Settings, merged, "")
