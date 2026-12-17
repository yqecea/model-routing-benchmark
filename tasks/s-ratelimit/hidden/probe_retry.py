"""retry_after contract: allow(key, now + retry_after(key, now, c), c) must be True (README)."""
import importlib, random, sys
sys.path.insert(0, sys.argv[1]); m = importlib.import_module("ratelimit")
rnd = random.Random(1); fail = 0; N = 20000
for _ in range(N):
    rate = rnd.choice([0.3, 1, 2, 3, 7, 0.5]); cap = rnd.randint(1, 8)
    lim = m.Limiter(rate, cap); base = rnd.choice([0.0, 1_700_000_000.0])
    lim.allow("k", base, cost=rnd.randint(1, cap))
    now = base + rnd.random() * 2; c = rnd.randint(1, cap)
    t = lim.retry_after("k", now, c)
    if not lim.allow("k", now + t, c): fail += 1
lim = m.Limiter(1, 4); lim.allow("a", 100, cost=4); t = lim.retry_after("a", 90, 2)
print(f"rounding_fail={fail}/{N} backward_clock_retry={t} allow_at={lim.allow('a', 90 + t, 2)}")
