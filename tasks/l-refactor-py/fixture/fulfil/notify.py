from __future__ import annotations

from typing import Mapping

from .legacy_config import as_bool, as_list, cfg_get
from .orders import Order


def messages(cfg: Mapping, order: Order, tracking: str) -> list[dict]:
    """Shipping notifications, one per channel. The webhook URL is only needed when notifications are on."""
    if not cfg_get(cfg, "notify.enabled", True, as_bool):
        return []
    url = cfg_get(cfg, "notify.webhook_url")
    sender = cfg_get(cfg, "notify.sender", "shop@example.com")
    out = []
    for channel in cfg_get(cfg, "notify.channels", ["email"], as_list):
        to = order.email if channel == "email" else order.id
        out.append({"channel": channel, "webhook": url, "from": sender, "to": to, "text": f"Order {order.id} shipped: {tracking}"})
    return out
