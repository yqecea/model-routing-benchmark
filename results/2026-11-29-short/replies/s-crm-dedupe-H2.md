I replaced the quadratic/cubic pairwise group-merging loop in [`merge_customers`](file://<home>/.t3/scratch/2026-11-29-crm-dedupe-168223/crm-dedupe/crm_dedupe/merge.py#L17-L68) with an iterative Union-Find (disjoint-set with union by size and path halving) indexed by separate `email_owner` and `phone_owner` maps, and precompiled `_NON_DIGITS_RE` in [`_phone`](file://<home>/.t3/scratch/2026-11-29-crm-dedupe-168223/crm-dedupe/crm_dedupe/merge.py#L12-L14).

### Speedup
- **1,200 records ([bench.py](file://<home>/.t3/scratch/2026-11-29-crm-dedupe-168223/crm-dedupe/bench.py)):**
  - Before: `4.96s` in `python3 bench.py` (`5.4363s` in the side-by-side comparison run)
  - After: `0.00s` in `python3 bench.py` (`0.001780s` in the side-by-side comparison run — **3,054.7x faster** on the 1,200-record benchmark)
- **20,000 records (`make(20000)`):** `0.0300s` (10,727 groups)

### Result Equivalence Verification
  - Verified exact output equality on `make(1200)` (`624` groups).
  - Verified exact output equality across `200` randomized edge-case datasets (missing/blank/whitespace emails, punctuation-only phones, duplicate record IDs, identical strings appearing in `email` vs `phone`, and transitive chains).
- **Unit tests** in [test_merge.py](file://<home>/.t3/scratch/2026-11-29-crm-dedupe-168223/crm-dedupe/tests/test_merge.py):
  - Ran `python3 -m unittest discover -s tests`: all **6 tests passed** (`OK` in `0.000s`), covering empty inputs, case/whitespace email normalization, transitive email+phone linking, blank/missing keys, separate email/phone namespaces, duplicate IDs, and chains.