"""Typed configuration, parsed once from the raw config dict plus FULFIL_* environment overrides.

FULFIL_<SECTION>__<KEY>=value overrides raw[section][key]; environment values are strings, so every field
accepts its text form ("40", "2.5", "yes"/"no", "a, b" for lists).
"""
from __future__ import annotations

import types
from dataclasses import MISSING, dataclass, field, fields, is_dataclass
from typing import Any, Mapping, Union, get_args, get_origin, get_type_hints

# kept so older imports keep working
from .legacy_config import ConfigError, as_bool as _bool, with_env as _with_env  # noqa: F401



@dataclass(frozen=True)
class WarehouseSettings:
    code: str
    max_batch: int = 25
    pick_strategy: str = "zone"  # "zone" or "fifo"


@dataclass(frozen=True)
class PricingSettings:
    currency: str = "EUR"
    rounding: str = "half_even"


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
    webhook_url: str = ""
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



def load_settings(raw: Mapping, environ: Mapping[str, str] | None = None) -> Settings:
    merged = _with_env(raw, environ or {})
    merged.setdefault("warehouse", {})
    return _section(Settings, merged, "")
