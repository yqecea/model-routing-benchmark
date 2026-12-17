# ratelimit

In-process token-bucket rate limiter for our API gateway. Pure Python, no dependencies.

## API to implement (in `ratelimit/limiter.py`)

`Limiter(rate: float, capacity: int)` — `rate` tokens refill per second, buckets hold at most `capacity`.

- `allow(key: str, now: float, cost: int = 1) -> bool`
  Each key starts with a full bucket. Tokens refill continuously at `rate` per second, capped at
  `capacity`. If the bucket holds at least `cost` tokens, consume them and return True; otherwise
  return False and consume nothing.
- `cost` must be a positive integer not above `capacity`, otherwise `ValueError`.
- Clocks can step backwards (NTP). A `now` earlier than the last one seen for that key must not add
  tokens and must not raise; treat it as no time elapsed.
- `retry_after(key: str, now: float, cost: int = 1) -> float` — seconds until `allow(key, now + t, cost)`
  would succeed; `0.0` if it would succeed now. Does not consume anything.
- `prune(now: float) -> int` — drop every bucket that would be full at `now` (forgetting it changes
  nothing, since a new key starts full) and return how many were dropped. We call this from a timer
  so memory does not grow with one-shot keys.

`rate` must be > 0 and `capacity` >= 1, otherwise `ValueError`.

Run tests: `python3 -m unittest discover -s tests`.
