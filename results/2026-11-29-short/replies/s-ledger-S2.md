Goal: fix the ledger so invoice totals are exact to the cent and refunds are attributed to the correct month, without changing public function signatures. Smallest change: correct the money rounding and refund period attribution at their source, then prove it with the project’s tests.

Fixed the ledger in `<home>/.t3/scratch/2026-11-29-ledger-653fd1/ledger`.

### What was wrong

- Invoice rounding used Python’s `round()`. Python uses banker’s rounding over binary floats, so `round(2.675, 2)` produced `2.67` instead of the required accounting half-up `2.68`.
- The monthly window used an inclusive end date. February’s end was March 1, so a March 1 refund counted in both February and March.

### What changed

- Money is now represented internally as exact `Decimal` cents and converted back to `float` only at the public boundary.
- Line totals use `ROUND_HALF_UP`.
- Invoice totals sum the already-rounded line totals.
- Month ranges are now start-inclusive and end-exclusive with `start <= payment.on < end`.
- Public function names and signatures are unchanged.

Changed files:

- [ledger/invoice.py](<home>/.t3/scratch/2026-11-29-ledger-653fd1/ledger/ledger/invoice.py)
- [tests/test_invoice.py](<home>/.t3/scratch/2026-11-29-ledger-653fd1/ledger/tests/test_invoice.py)

### Verification

Failing regression run before the fix:

```text
FAIL: test_half_up_cent
AssertionError: 2.67 != 2.68

FAIL: test_invoice_total_sums_rounded_lines
AssertionError: 2.68 != 2.69

FAIL: test_refund_on_first_belongs_only_to_that_month
AssertionError: 70.0 != 100.0

Ran 6 tests in 0.001s
FAILED (failures=3)
```

Original repro after the fix:

```text
line_total(2.675 x 1) = 2.68
February balance with March 1 refund = 100.0
March balance with March 1 refund = -30.0
invoice_total([2.675]) = 2.68
```

Final test run:

```text
......
----------------------------------------------------------------------
Ran 6 tests in 0.000s

OK
```

Principles applied. **Fix Root Causes** changed the rounding mechanism and month-boundary predicate rather than compensating downstream. **Test Behavior, Not Implementation** added tests through the public functions. **Prove It Works** verified both the original repro and the real test suite.
