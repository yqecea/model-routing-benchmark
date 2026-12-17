import unittest
from datetime import date

from ledger import Line, Payment, invoice_total, line_total, month_balance


class Hidden(unittest.TestCase):
    def test_half_up_1005(self):
        self.assertEqual(line_total(Line("x", 1.005, 1)), 1.01)

    def test_half_up_with_tax(self):
        # 10.05 * 1 * 1.05 = 10.5525 -> 10.55 ; 0.125 * 1 -> 0.13
        self.assertEqual(line_total(Line("x", 10.05, 1, 0.05)), 10.55)
        self.assertEqual(line_total(Line("x", 0.125, 1)), 0.13)

    def test_half_up_qty(self):
        # 0.335 * 3 = 1.005 -> 1.01
        self.assertEqual(line_total(Line("x", 0.335, 3)), 1.01)

    def test_invoice_of_half_cents(self):
        self.assertEqual(invoice_total([Line("a", 0.005, 1)] * 10), 0.1)

    def test_first_of_next_month_not_counted(self):
        pays = [Payment(50, date(2026, 3, 1), refund=True), Payment(200, date(2026, 2, 28))]
        self.assertEqual(month_balance(pays, 2026, 2), 200.0)
        self.assertEqual(month_balance(pays, 2026, 3), -50.0)

    def test_every_payment_one_month(self):
        pays = [Payment(10, date(2026, m, d)) for m in (1, 2, 3) for d in (1, 15, 28)]
        self.assertEqual(sum(month_balance(pays, 2026, m) for m in (1, 2, 3)), 90.0)

    def test_december_wrap(self):
        pays = [Payment(5, date(2026, 12, 31)), Payment(7, date(2027, 1, 1))]
        self.assertEqual(month_balance(pays, 2026, 12), 5.0)
        self.assertEqual(month_balance(pays, 2027, 1), 7.0)

    def test_cents_sum_exact(self):
        pays = [Payment(0.1, date(2026, 5, 2))] * 3
        self.assertEqual(month_balance(pays, 2026, 5), 0.3)

    def test_returns_numbers(self):
        self.assertIsInstance(line_total(Line("pen", 2.5, 4)) + 0, (int, float))


if __name__ == "__main__":
    unittest.main()
