Fixed both bugs in [invoice.py](file://<home>/.t3/scratch/2026-11-29-ledger-5f0c8d/ledger/ledger/invoice.py) while keeping all public classes, functions, and signatures (`Line`, `Payment`, `line_total`, `invoice_total`, `month_balance`) unchanged.

### What was wrong
1. **Cent rounding & binary float inaccuracy ([invoice.py:20-26](file://<home>/.t3/scratch/2026-11-29-ledger-5f0c8d/ledger/ledger/invoice.py#L20-L26) before edit):** `line_total` previously multiplied floats and used Python's `round(..., 2)`, which uses round-half-to-even (banker's rounding) and suffers from binary float representation error (e.g., `2.675` or `1.005` rounding down to `2.67` / `1.0` instead of `2.68` / `1.01`). `invoice_total` also summed and rounded floats.
   - **Fix:** Added `_to_decimal` (`Decimal(str(value))`) and `_line_total_decimal` in [invoice.py:22-36](file://<home>/.t3/scratch/2026-11-29-ledger-5f0c8d/ledger/ledger/invoice.py#L22-L36) to compute `unit_price * quantity * (1 + tax_rate)` in `Decimal` and quantize to `0.01` with `ROUND_HALF_UP`. Updated `invoice_total` ([invoice.py:39-41](file://<home>/.t3/scratch/2026-11-29-ledger-5f0c8d/ledger/ledger/invoice.py#L39-L41)) to sum the rounded `Decimal` line totals before converting to `float`.
2. **Inclusive upper month boundary ([invoice.py:33](file://<home>/.t3/scratch/2026-11-29-ledger-5f0c8d/ledger/ledger/invoice.py#L33) before edit):** `month_balance` computed `end` as the 1st of the next month (`date(2026, 3, 1)` for February 2026) and checked `start <= payment.on <= end`, so payments or refunds on the 1st of the next month (such as March 1) were counted in both months.
   - **Fix:** Changed the filter to `start <= payment.on < end` and accumulated amounts using `Decimal` with `ROUND_HALF_UP` quantization in [invoice.py:44-52](file://<home>/.t3/scratch/2026-11-29-ledger-5f0c8d/ledger/ledger/invoice.py#L44-L52).

### Verification
Expanded [test_invoice.py](file://<home>/.t3/scratch/2026-11-29-ledger-5f0c8d/ledger/tests/test_invoice.py) with cases for half-up cent rounding (`2.675`, `2.685`, `1.005`, taxed `10.0 * 1.0825`), sum of rounded line totals, and month boundaries (February/March and December/January).

Ran:
```bash
cd <home>/.t3/scratch/2026-11-29-ledger-5f0c8d/ledger && python3 -m unittest discover -s tests -v
```
Exit code `0` — `Ran 6 tests in 0.001s` (`OK`).