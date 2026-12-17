from __future__ import annotations

from .orders import Order
from .settings import ConfigError, Settings


def messages(s: Settings, order: Order, tracking: str) -> list[dict]:
    """Shipping notifications, one per channel. The webhook URL is only needed when notifications are on."""
    n = s.notify
    if not n.enabled:
        return []
    if n.webhook_url is None:
        raise ConfigError("missing config key notify.webhook_url")
    return [{"channel": channel, "webhook": n.webhook_url, "from": n.sender,
             "to": order.email if channel == "email" else order.id, "text": f"Order {order.id} shipped: {tracking}"}
            for channel in n.channels]
