`merge_customers` in [merge.py](file://<home>/.t3/scratch/2026-11-29-crm-dedupe-1d4f72/crm-dedupe/crm_dedupe/merge.py#L22-L58) was replaced with a linear-time Disjoint Set Union (Union-Find) algorithm with separate `email_owner` and `phone_owner` lookup tables and a precompiled `_NON_DIGIT_RE` regex, eliminating the repeated pairwise group comparisons and repeated field normalization.

### Speedup
- **1,200 records (`bench.py`)**: dropped from **5.90s** (`bench.py` baseline; **5.4232s** in an isolated `perf_counter` baseline run) to **0.00s** (`bench.py` printed `0.00s`; **4.27ms** in the final `perf_counter` check — ~**1,270x faster**).
- **20,000 records (`bench.make(20000)`)**: completed in **41.84ms** (`10,727` groups).

### Verification of identical results
1. **Baseline output comparison**: Captured the original `merge_customers(make(1200))` output (`624` groups) before editing and asserted exact equality against the updated implementation after the final edit.
2. **Unit & randomized equivalence tests**: Expanded [test_merge.py](file://<home>/.t3/scratch/2026-11-29-crm-dedupe-1d4f72/crm-dedupe/tests/test_merge.py) and ran `python3 -m unittest discover -s tests -v` (**8 tests passed in 0.063s**), including:
   - Edge cases: empty and generator inputs, missing/blank/punctuation-only fields, separate email vs. phone namespaces (e.g. `"12345"` email vs. `"12345"` phone), duplicate record `id`s, and bridging existing components.
   - `test_matches_reference_on_random_graphs`: 40 randomized datasets (`seed=0..39`, up to 60 records each) verified against `_reference_merge_customers` (the original naive implementation).