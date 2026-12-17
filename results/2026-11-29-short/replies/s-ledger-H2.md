Fixed both issues in [invoice.py](file://<home>/.t3/scratch/2026-11-29-ledger-f3b34d/ledger/ledger/invoice.py) while keeping all public dataclasses, function names, and signatures unchanged.

### What was wrong
1. **Cent-off invoice and line totals ([invoice.py:23-38](file://<home>/.t3/scratch/2026-11-29-ledger-f3b34d/ledger/ledger/invoice.py#L23-L38)):** `line_total` and `invoice_total` previously used binary `float` arithmetic with Python's built-in `round(..., 2)`. Binary floats cannot represent decimal half-cents accurately (for example `2.675` is stored slightly below `2.675`), and `round()` uses round-half-to-even (banker's rounding) instead of half-up accounting rounding.
   - **Fix:** Switched calculations in `_line_total_decimal`, `line_total`, and `invoice_total` to `decimal.Decimal` (converted via `Decimal(str(...))`) and quantized line totals with `ROUND_HALF_UP` to `Decimal("0.01")`, summing exact rounded `Decimal` line totals before returning `float`.
2. **March 1 transactions appearing in February's balance ([invoice.py:41-49](file://<home>/.t3/scratch/2026-11-29-ledger-f3b34d/ledger/ledger/invoice.py#L41-L49)):** `month_balance` computed `end` as the first day of the next month (e.g., `2026-03-01` for February 2026) and checked `start <= payment.on <= end`, causing any payment or refund on the 1st of the next month to be counted in both months.
   - **Fix:** Changed the range check to half-open `start <= payment.on < end` and accumulated payments using `Decimal` with `ROUND_HALF_UP` cent quantization.

### Tests & Verification
Added regression tests in [test_invoice.py](file://<home>/.t3/scratch/2026-11-29-ledger-f3b34d/ledger/tests/test_invoice.py#L11-L58) covering half-up rounding with and without tax, invoice summing, month/year/leap-year boundary exclusion (`< end`), and decimal precision.

Ran `python3 -m unittest discover -s tests -v` in `<home>/.t3/scratch/2026-11-29-ledger-f3b34d/ledger`:
- Exit code: `0`
- Result: `Ran 8 tests in 0.001s` — `OK` (all 8 tests passed).