from __future__ import annotations

import math
import threading


class _Bucket:
    __slots__ = ("tokens", "last")

    def __init__(self, tokens: float, last: float) -> None:
        self.tokens = tokens
        self.last = last


def _validate_now(now: float) -> float:
    if isinstance(now, bool) or not isinstance(now, (int, float)) or math.isnan(now):
        raise ValueError("now must be a non-NaN number")
    return float(now)


class Limiter:
    """Thread-safe in-process token-bucket rate limiter."""

    def __init__(self, rate: float, capacity: int) -> None:
        if (
            isinstance(rate, bool)
            or not isinstance(rate, (int, float))
            or not math.isfinite(rate)
            or rate <= 0
        ):
            raise ValueError("rate must be a finite number > 0")
        if isinstance(capacity, bool) or not isinstance(capacity, int) or capacity < 1:
            raise ValueError("capacity must be an integer >= 1")

        self._rate = float(rate)
        self._capacity = capacity
        self._buckets: dict[str, _Bucket] = {}
        self._lock = threading.Lock()

    @property
    def rate(self) -> float:
        return self._rate

    @property
    def capacity(self) -> int:
        return self._capacity

    def _validate_cost(self, cost: int) -> None:
        if (
            isinstance(cost, bool)
            or not isinstance(cost, int)
            or cost < 1
            or cost > self._capacity
        ):
            raise ValueError(
                f"cost must be an integer in [1, {self._capacity}], got {cost!r}"
            )

    def _tokens_at(self, bucket: _Bucket, now: float) -> float:
        if now <= bucket.last:
            return bucket.tokens
        elapsed = now - bucket.last
        return min(self._capacity, bucket.tokens + elapsed * self._rate)

    def allow(self, key: str, now: float, cost: int = 1) -> bool:
        """Attempt to consume `cost` tokens for `key` at timestamp `now`."""
        now = _validate_now(now)
        self._validate_cost(cost)
        with self._lock:
            bucket = self._buckets.get(key)
            if bucket is None:
                self._buckets[key] = _Bucket(float(self._capacity - cost), now)
                return True

            tokens = self._tokens_at(bucket, now)
            if now > bucket.last:
                bucket.tokens = tokens
                bucket.last = now

            if tokens < cost:
                return False

            bucket.tokens = tokens - cost
            return True

    def retry_after(self, key: str, now: float, cost: int = 1) -> float:
        """Seconds until `allow(key, now + t, cost)` would succeed; 0.0 if ready now."""
        now = _validate_now(now)
        self._validate_cost(cost)
        with self._lock:
            bucket = self._buckets.get(key)
            if bucket is None:
                return 0.0

            tokens = self._tokens_at(bucket, now)
            if tokens >= cost:
                return 0.0

            eff_last = now if now > bucket.last else bucket.last
            wait = (eff_last - now) + (cost - tokens) / self._rate

            # Ensure allow(key, now + wait, cost) observes >= cost tokens despite float rounding.
            for _ in range(16):
                call_now = now + wait
                if not math.isfinite(call_now):
                    break
                if self._tokens_at(bucket, call_now) >= cost:
                    break
                nxt = math.nextafter(call_now, math.inf)
                cand = nxt - now
                wait = cand if now + cand > call_now else math.nextafter(wait, math.inf)

            return wait

    def prune(self, now: float) -> int:
        """Drop all buckets that are full at `now` and return the number dropped."""
        now = _validate_now(now)
        with self._lock:
            full_keys = [
                key
                for key, bucket in self._buckets.items()
                if self._tokens_at(bucket, now) >= self._capacity
            ]
            for key in full_keys:
                del self._buckets[key]
            return len(full_keys)
