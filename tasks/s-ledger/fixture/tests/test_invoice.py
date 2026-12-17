import unittest
from datetime import date

from ledger import Line, Payment, invoice_total, line_total, month_balance


class InvoiceTest(unittest.TestCase):
    def test_simple_line(self):
        self.assertEqual(line_total(Line("pen", 2.5, 4)), 10.0)

    def test_half_up_cent(self):
        self.assertEqual(line_total(Line("fee", 2.675, 1)), 2.68)

    def test_invoice_sum(self):
        self.assertEqual(invoice_total([Line("a", 1.10, 3), Line("b", 0.20, 1)]), 3.5)

    def test_month_balance_inside(self):
        pays = [Payment(100, date(2026, 2, 10)), Payment(30, date(2026, 2, 20), refund=True)]
        self.assertEqual(month_balance(pays, 2026, 2), 70.0)


if __name__ == "__main__":
    unittest.main()
