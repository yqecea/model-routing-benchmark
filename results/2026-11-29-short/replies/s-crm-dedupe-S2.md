Implemented in [merge.py](<home>/.t3/scratch/2026-11-29-crm-dedupe-3a8c0d/crm-dedupe/crm_dedupe/merge.py).

### What changed

`merge_customers` now uses a single-pass union-find structure:

- normalized emails and phones are indexed to the first record using them
- later records with the same key are unioned with that record
- groups are reconstructed from union-find roots
- normalization, empty-key behavior, transitive merging, id sorting, and output ordering are unchanged

This replaces the repeated pairwise comparison of every group against every other group.

### Performance

On the repository’s 1,200-record benchmark data:

- original implementation: **5.1280s**
- optimized implementation: **0.002294s** median of 7 runs
- measured speedup: **2,235.9× faster**
- output in both cases: **624 identical groups**

At the target scale of 20,000 generated records:

- optimized implementation: **0.0445s** median of 5 runs
- output: **10,727 groups**

I did not run the old implementation at 20k because it already required 5.13s at only 1.2k records.

### Correctness verification

Compared the optimized implementation against an embedded copy of the original implementation using exact list equality:

- the 1,200-record benchmark dataset
- empty input
- missing email/phone keys
- `None` and empty email/phone values
- case and whitespace normalization
- phone formatting normalization
- transitive email/phone links
- iterator input rather than a list
- 100 deterministic randomized cases of 80 records each

All outputs matched exactly.

Verification commands, both exit status 0:

```sh
agent-sandbox --memory 64 --seconds 300 local env PYTHONDONTWRITEBYTECODE=1 python3 /tmp/crm_dedupe_benchmark.py
```

```sh
agent-sandbox --memory 64 --seconds 120 local /bin/bash -lc 'cd <home>/.t3/scratch/2026-11-29-crm-dedupe-3a8c0d/crm-dedupe && PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests && PYTHONDONTWRITEBYTECODE=1 python3 /tmp/crm_dedupe_correctness.py && PYTHONDONTWRITEBYTECODE=1 python3 bench.py && PYTHONDONTWRITEBYTECODE=1 python3 /tmp/crm_dedupe_20k.py'
```

The final sandboxed run also passed the existing unittest suite: **2 tests, OK**.