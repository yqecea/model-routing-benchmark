# ledger

Tiny invoicing helpers used by our billing cron.

- Every line total is `unit_price * quantity * (1 + tax_rate)`, rounded **half-up to whole cents**
  (accounting rounding: 2.675 -> 2.68, never banker's rounding).
- An invoice total is the sum of its rounded line totals.
- `month_balance(payments, year, month)` is the net of payments dated inside that calendar month;
  refunds count negative. Every payment belongs to exactly one month.

Run the tests with `python3 -m unittest discover -s tests`.
