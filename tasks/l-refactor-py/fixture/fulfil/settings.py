"""Typed configuration, parsed once from the raw config dict (plus FULFIL_* environment overrides).

Replaces the dotted-key lookups in legacy_config.py. Migrated so far: shipping, picking.
"""
from __future__ import annotations

from dataclasses import MISSING, dataclass, field, fields
from typing import Any, Mapping, get_args, get_origin, get_type_hints

from .legacy_config import ConfigError, as_bool, with_env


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
    rounding: str = "half_even"


@dataclass(frozen=True)
class Settings:
    warehouse: WarehouseSettings
    shipping: ShippingSettings = field(default_factory=ShippingSettings)
    pricing: PricingSettings = field(default_factory=PricingSettings)


def _coerce(value: Any, typ: Any, key: str) -> Any:
    try:
        if typ is bool:
            return as_bool(value)
        if typ in (int, float, str):
            return typ(value)
        if get_origin(typ) is tuple:
            (item, _) = get_args(typ)
            return tuple(item(v) for v in value)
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
    merged = with_env(raw, environ or {})
    return Settings(
        warehouse=_section(WarehouseSettings, merged.get("warehouse", {}), "warehouse"),
        shipping=_section(ShippingSettings, merged.get("shipping", {}), "shipping"),
        pricing=_section(PricingSettings, merged.get("pricing", {}), "pricing"),
    )
