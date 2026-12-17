import unittest

from fulfil import Line, Order, dispatch, plan, quote, refund
from fulfil.settings import load_settings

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


if __name__ == "__main__":
    unittest.main()
