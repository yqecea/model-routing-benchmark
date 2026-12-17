"""Characterization probe: calls the public api over a grid of configs and orders and prints one JSON object.
usage: probe.py PROJECT_ROOT   (run once on the shipped fixture and once on the submission, then compare)"""
import json
import sys

sys.path.insert(0, sys.argv[1])
from fulfil import Line, Order, dispatch, plan, quote, refund  # noqa: E402

MIN = {"warehouse": {"code": "BER1"}}
FULL = {
    "warehouse": {"code": "BER1", "max_batch": 4, "pick_strategy": "fifo"},
    "pricing": {"currency": "EUR"},
    "tax": {"default_rate": 0.19, "rates": {"AT": 0.2, "CH": 0.081}, "prices_include_vat": False},
    "discounts": {"enabled": True, "bulk_min_items": 10, "bulk_percent": 5.0, "codes": {"WELCOME10": 10}, "max_amount": 100.0},
    "shipping": {"free_over": 50.0, "base_fee": 4.9, "express_fee": 12.0},
    "carriers": {"dhl": {"account": "D-1234", "surcharge": 0.0}, "ups": {"account": "U-77", "surcharge": 1.5}},
    "packing": {"box_sizes": [1, 4, 12], "max_weight_kg": 20.0, "fragile_separate": True},
    "inventory": {"safety_stock": 1, "allow_backorder": False},
    "labels": {"format": "zpl", "dpi": 300, "copies_per_box": 2},
    "notify": {"enabled": True, "webhook_url": "https://hooks.example/ship", "sender": "ops@example.com", "channels": ["email", "push"]},
    "retry": {"max_attempts": 4, "initial_delay": 1.5, "backoff": 3.0, "max_delay": 10.0},
    "returns": {"window_days": 14, "restocking_fee_percent": 10.0, "refund_shipping": True},
}
STRINGS = {
    "warehouse": {"code": "HAM2", "max_batch": "2", "pick_strategy": "zone"},
    "pricing": {"currency": "CHF", "rounding": "half_even"},
    "tax": {"default_rate": "0.077", "rates": {"AT": "0.2"}, "prices_include_vat": "yes"},
    "discounts": {"enabled": "on", "bulk_min_items": "3", "bulk_percent": "12.5", "codes": {"VIP": "20"}, "max_amount": "5"},
    "shipping": {"free_over": "30", "base_fee": "3.5", "express_fee": "9"},
    "carriers": {"ups": {"surcharge": "2.25", "account": "U-1"}},
    "packing": {"box_sizes": "2, 6", "max_weight_kg": "3.5", "fragile_separate": "no"},
    "inventory": {"safety_stock": "0", "allow_backorder": "true"},
    "labels": {"format": "tiff", "dpi": "600", "copies_per_box": "1"},
    "notify": {"enabled": "1", "webhook_url": "https://h.example", "channels": "email, sms, push", "sender": "x@example.com"},
    "retry": {"max_attempts": "5", "initial_delay": "0.5", "backoff": "3", "max_delay": "4"},
    "returns": {"window_days": "30", "restocking_fee_percent": "0", "refund_shipping": "no"},
}
ENV = {"FULFIL_NOTIFY__CHANNELS": "sms,email", "FULFIL_RETRY__MAX_ATTEMPTS": "4", "FULFIL_DISCOUNTS__ENABLED": "no",
       "FULFIL_CARRIERS__UPS__SURCHARGE": "3", "FULFIL_TAX__RATES__AT": "0.1", "FULFIL_PACKING__BOX_SIZES": "3,9",
       "FULFIL_NOTIFY__WEBHOOK_URL": "https://env.example", "FULFIL_LABELS__DPI": "600", "FULFIL_WAREHOUSE__MAX_BATCH": "5",
       "FULFIL_PRICING__CURRENCY": "GBP", "HOME": "/root"}
VALID = {  # name -> (raw, environ)
    "minimal": (MIN, {}),
    "full": (FULL, {}),
    "strings": (STRINGS, {}),
    "env": (MIN, ENV),
    "full+env": (FULL, ENV),
    "notify-off": ({**MIN, "notify": {"enabled": False}}, {}),
    "notify-off-env": (MIN, {"FULFIL_NOTIFY__ENABLED": "off"}),
    "half-cents": ({**MIN, "discounts": {"bulk_min_items": 2, "bulk_percent": 2.5}}, {}),
}
INVALID = {
    "bad-bool": ({**MIN, "discounts": {"enabled": "maybe"}}, {}),
    "bad-rounding": ({**MIN, "pricing": {"rounding": "up"}}, {}),
    "bad-int": ({**MIN, "retry": {"max_attempts": "three"}}, {}),
    "no-warehouse": ({"pricing": {"currency": "EUR"}}, {}),
}
ORDERS = [
    Order("A-1", (Line("mug", 2, "9.90", 0.4), Line("plate", 1, "24.50", 1.2, "B", fragile=True)), email="kim@example.com"),
    Order("A-2", (Line("cup", 12, "2.125", 0.2, "C"), Line("pen", 1, "0.005", 0.01)), country="AT", carrier="ups", code="welcome10"),
    Order("A-3", (Line("vase", 1, "49.995", 2.5, fragile=True), Line("anvil", 1, "120.00", 25.0, "D")), express=True,
          carrier="fedex", code="VIP", country="CH", email="ana@example.com"),
    Order("A-4", (Line("tee", 3, "16.665", 0.3), Line("cap", 2, "7.775", 0.1, "B")), country="FR", code="nope"),
]
STOCK = {"mug": 3, "plate": 1, "cup": 12, "pen": 0, "vase": 2, "anvil": 1, "tee": 9, "cap": 1}


def call(fn, *a, **k):
    try:
        return fn(*a, **k)
    except Exception as e:  # the exception class is part of the behaviour
        return {"error": type(e).__name__}


out = {}
for group, table in (("valid", VALID), ("invalid", INVALID)):
    for name, (raw, env) in table.items():
        for o in ORDERS:
            sent = []
            out[f"{group}/{name}/{o.id}/quote"] = call(quote, raw, o, env)
            out[f"{group}/{name}/{o.id}/plan"] = call(plan, raw, o, STOCK, env)
            out[f"{group}/{name}/{o.id}/dispatch"] = call(dispatch, raw, o, "TRK9", env, send=lambda m, d: sent.append([m["channel"], d]))
            out[f"{group}/{name}/{o.id}/sent"] = sent
            out[f"{group}/{name}/{o.id}/refund-some"] = call(refund, raw, o, {o.lines[0].sku: 1}, 5, env)
            out[f"{group}/{name}/{o.id}/refund-all"] = call(refund, raw, o, {l.sku: l.qty for l in o.lines}, 10, env)
            out[f"{group}/{name}/{o.id}/refund-late"] = call(refund, raw, o, {o.lines[0].sku: 1}, 20, env)
        out[f"{group}/{name}/dispatch-no-url"] = call(dispatch, {k: v for k, v in raw.items() if k != "notify"}, ORDERS[0], "T", env)
print(json.dumps(out, sort_keys=True, default=str))
