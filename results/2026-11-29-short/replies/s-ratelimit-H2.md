Implemented `Limiter` in [limiter.py](<home>/.t3/scratch/2026-11-29-ratelimit-13450d/ratelimit/ratelimit/limiter.py) according to [README.md](<home>/.t3/scratch/2026-11-29-ratelimit-13450d/ratelimit/README.md) and added behavior, validation, precision, and concurrency tests in [test_limiter.py](<home>/.t3/scratch/2026-11-29-ratelimit-13450d/ratelimit/tests/test_limiter.py).

### Design decisions

- **Monotonic high-water mark per key for NTP safety**: Each active bucket stores `(tokens, last_ts)` where `last_ts` is the latest (maximum) timestamp seen for that key (`_refill` only advances when `now > last_ts`). When `now <= last_ts`, no tokens are added and `last_ts` is not moved backwards—preventing subsequent ticks still earlier than `last_ts` from refilling early.
- **Persist refilled state on rejected forward `allow()` calls**: If `allow()` advances `now > last_ts` and still lacks `cost` tokens, the refilled `(tokens, now)` is saved. This avoids losing already-accrued tokens if the clock later steps backwards.
- **Non-allocating `retry_after()` aligned with `allow(key, now + t, cost)`**:
  - Unseen keys return `0.0` without inserting a bucket into `_buckets`.
  - When `now < last_ts` and `tokens < cost`, `retry_after` includes `(last_ts - now) + (cost - tokens) / rate` so `allow(key, now + t, cost)` actually succeeds.
  - Because `now + wait` can lose precision at Unix-epoch magnitudes (e.g. `1_700_000_000.0`) or non-binary rates (`3.0`, `7.0`), `retry_after` steps `wait` via `math.nextafter` if `tokens + max(0.0, (now + wait) - effective_ts) * rate < cost` so callers using `now + wait` are not rejected by a 1-ULP rounding deficit.
- **Shared `_refill()` across `allow`, `retry_after`, and `prune`**: `prune(now)` drops a bucket iff `_refill(tokens, last_ts, now)[0] >= capacity`, so full-bucket detection stays identical to `allow()` and unfull buckets are not pruned when `now < last_ts`.
- **Thread safety & strict input validation**: Operations guard `_buckets` with `threading.Lock()` (stdlib only) so concurrent gateway threads cannot race on check-then-consume or dictionary iteration during `prune()`. `rate`, `capacity`, `cost`, and `now` reject booleans, non-finite floats (`nan`/`inf`), and out-of-range values with `ValueError`.

### Verification

Ran `python3 -m unittest discover -s tests -v` in `<home>/.t3/scratch/2026-11-29-ratelimit-13450d/ratelimit`:
- Exit code `0`: 17 tests ran in 0.003s, all `OK` (2 existing tests in [test_basic.py](<home>/.t3/scratch/2026-11-29-ratelimit-13450d/ratelimit/tests/test_basic.py) and 15 new tests in [test_limiter.py](<home>/.t3/scratch/2026-11-29-ratelimit-13450d/ratelimit/tests/test_limiter.py)).