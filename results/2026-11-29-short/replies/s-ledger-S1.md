Implemented the ledger fixes in `<home>/.t3/scratch/2026-11-29-ledger-2e4033/ledger`.

What was wrong:

- Invoice cent errors came from binary-float arithmetic plus Python’s `round()`, which uses banker’s rounding. For example, `round(2.675, 2)` produces `2.67`, not the required accounting result `2.68`.
- February included March 1 because `month_balance` used an inclusive upper bound: `start <= payment.on <= end`, where `end` was already the first day of the next month.

What changed:

- [invoice.py](<home>/.t3/scratch/2026-11-29-ledger-2e4033/ledger/ledger/invoice.py): money calculations now use `Decimal` with `ROUND_HALF_UP`; invoice totals sum the rounded line totals; month balances use an exclusive month-end boundary and decimal arithmetic.
- [test_invoice.py](<home>/.t3/scratch/2026-11-29-ledger-2e4033/ledger/tests/test_invoice.py): added regression coverage ensuring a March 1 refund is excluded from February and included in March.
- Public functions and signatures are unchanged.

Verification:

- Attempted `agent-sandbox local python3 -m unittest discover -s tests` — exit `75`, memory hold.
- Retried after the changes with a 64 MiB sandbox job — exit `75`; sandbox required 4320 MiB available while the machine had about 2773 MiB available.
- Per the machine owner’s memory rule, I did not bypass the sandbox and run the tests directly.