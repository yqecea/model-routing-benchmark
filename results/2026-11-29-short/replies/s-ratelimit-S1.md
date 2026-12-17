Implemented the token-bucket limiter in [limiter.py](<home>/.t3/scratch/2026-11-29-ratelimit-844fdf/ratelimit/ratelimit/limiter.py) and added behavioral tests in [test_limiter.py](<home>/.t3/scratch/2026-11-29-ratelimit-844fdf/ratelimit/tests/test_limiter.py).

Design decisions:
- Each key stores `(remaining_tokens, last_seen_timestamp)`.
- Backwards clocks never rewind `last_seen_timestamp`; later time is a high-water mark, so a backwards call cannot create extra refill.
- `retry_after` calculates against a projected state and never writes or consumes anything.
- Failed `allow` calls still checkpoint refilled tokens but consume nothing.
- `prune` uses the same projection logic and removes only buckets that are full at the supplied time.
- `cost` validation rejects non-integers, booleans, non-positive values, and costs above capacity.

Verification:
- `python3 -m unittest discover -s tests` — exit 0, 12 tests passing.
- `python3 -m compileall -q ratelimit tests` — exit 0.