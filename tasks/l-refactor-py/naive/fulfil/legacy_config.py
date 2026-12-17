"""Deprecated: dotted-key lookups into the raw config dict. Kept for backward compatibility with
external scripts; all fulfil modules now use `fulfil.settings.Settings`."""
from __future__ import annotations

import copy
from typing import Any, Callable, Mapping

ENV_PREFIX = "FULFIL_"
_MISSING = object()
_TRUE = {"1", "true", "yes", "on"}
_FALSE = {"0", "false", "no", "off"}


class ConfigError(Exception):
    """The configuration is missing a key or holds a value of the wrong kind."""


def as_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text in _TRUE:
        return True
    if text in _FALSE:
        return False
    raise ValueError(f"not a yes/no value: {value!r}")


def as_list(value: Any) -> list[str]:
    if isinstance(value, str):
        return [part.strip() for part in value.split(",") if part.strip()]
    if isinstance(value, (list, tuple)):
        return [str(v) for v in value]
    raise ValueError(f"not a list: {value!r}")


def cfg_get(cfg: Mapping, key: str, default: Any = _MISSING, cast: Callable[[Any], Any] | None = None) -> Any:
    """cfg_get(cfg, "warehouse.max_batch", 25, int). Missing key: default, or ConfigError without one.
    `cast` is applied to values found in the config, not to the default."""
    node: Any = cfg
    for part in key.split("."):
        if not isinstance(node, Mapping) or part not in node:
            if default is _MISSING:
                raise ConfigError(f"missing config key {key}")
            return default
        node = node[part]
    if cast is None:
        return node
    try:
        return cast(node)
    except (TypeError, ValueError) as e:
        raise ConfigError(f"{key}: {e}") from None


def with_env(cfg: Mapping, environ: Mapping[str, str]) -> dict:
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
