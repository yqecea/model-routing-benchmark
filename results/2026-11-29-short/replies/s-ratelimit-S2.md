Implemented the token-bucket limiter in [ratelimit/limiter.py](<home>/.t3/scratch/2026-11-29-ratelimit-926774/ratelimit/ratelimit/limiter.py) and added behavior coverage in [tests/test_limiter_behavior.py](<home>/.t3/scratch/2026-11-29-ratelimit-926774/ratelimit/tests/test_limiter_behavior.py).

Design decisions:
- Buckets are lazily materialized as `(tokens, timestamp)`; unseen keys start full without allocating memory.
- Per-key time is monotonic: a backwards `now` is treated as zero elapsed time and never moves the bucket timestamp backwards.
- `retry_after` is non-mutating and, for backwards clocks, includes the time needed to catch up to the latest timestamp already seen.
- Failed `allow` calls consume nothing, though refill state may still be materialized; externally this preserves continuous-refill semantics.
- `prune` only deletes buckets and does not otherwise mutate retained buckets.
- Added a small mutex because this is intended for an in-process API gateway, where concurrent threads are plausible.
- Validation is strict: finite positive numeric `rate`, integer `capacity`, and integer positive `cost` within capacity; booleans are rejected.

Verification:
- Baseline before implementation: `python3 -m unittest discover -s tests` failed with both existing tests raising `NotImplementedError`.
- Final: `python3 -m unittest discover -s tests` — 10 tests passed, exit status 0.