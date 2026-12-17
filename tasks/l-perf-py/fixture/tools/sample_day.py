"""Build a production-like day of edge log lines and run the digest on it.

    python tools/sample_day.py                    # ~100k lines, prints line count, report hash and build time
    python tools/sample_day.py --write day.jsonl  # also keep the log, e.g. for python -m digest day.jsonl
    python tools/sample_day.py --out report.txt   # also keep the report

The shape follows what the edge sees on a weekday: bursty per-user sessions, a few bots, out-of-order delivery,
about 3% redelivered duplicates (most within seconds, a few replayed much later) and the odd truncated line.
"""
import argparse
import hashlib
import ipaddress
import json
import random
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from digest import build_report  # noqa: E402
from digest.geo import load_ranges  # noqa: E402

UAS = [
    ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36", 30),
    ("Mozilla/5.0 (Macintosh; Intel Mac OS X 14_5) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 Safari/605.1.15", 12),
    ("Mozilla/5.0 (X11; Linux x86_64; rv:133.0) Gecko/20100101 Firefox/133.0", 5),
    ("Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148", 22),
    ("Mozilla/5.0 (Linux; Android 14; SM-S918B) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Mobile Safari/537.36", 18),
    ("Mozilla/5.0 (iPad; CPU OS 17_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 Mobile/15E148", 4),
    ("Mozilla/5.0 (Linux; Android 13; SM-X710) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36", 2),
    ("ShopApp/5.12 (iOS 17.5; iPhone15,2)", 3),
    ("", 1),
]
BOT_UAS = ["Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)",
           "Mozilla/5.0 (compatible; bingbot/2.0; +http://www.bing.com/bingbot.htm)",
           "python-requests/2.32.3", "curl/8.5.0", "Mozilla/5.0 (X11; Linux x86_64) HeadlessChrome/131.0"]
SLUGS = ["shoes", "running", "kids", "outdoor", "sale", "new-in", "bags", "home-kitchen", "garden", "electronics"]
WORDS = ["red", "boots", "jacket", "usb-c", "cable", "kettle", "tent", "lamp", "mug", "socks"]


def _path(rnd: random.Random) -> tuple[str, str]:
    r = rnd.random()
    pid = rnd.randrange(1, 6000)
    if r < 0.08:
        return "GET", "/"
    if r < 0.38:
        return "GET", f"/products/{pid}" + ("?ref=mail" if rnd.random() < 0.1 else "")
    if r < 0.43:
        return "GET", f"/products/{pid}/reviews"
    if r < 0.53:
        return "GET", f"/categories/{rnd.choice(SLUGS)}" + ("/" if rnd.random() < 0.05 else "")
    if r < 0.63:
        return "GET", f"/search?q={rnd.choice(WORDS)}+{rnd.choice(WORDS)}"
    if r < 0.69:
        return "GET", "/cart"
    if r < 0.73:
        return "POST", "/checkout" + rnd.choice(["", "/shipping", "/payment", "/review"])
    if r < 0.75:
        return "GET", "/orders/" + "".join(rnd.choice("ABCDEFGHJKLMNPQRSTUVWXYZ0123456789") for _ in range(8))
    if r < 0.87:
        return "GET", f"/api/v2/items/{pid}"
    if r < 0.92:
        return rnd.choice(["POST", "DELETE"]), "/api/v2/cart/items" + (f"/{pid}" if rnd.random() < 0.5 else "")
    if r < 0.95:
        return "GET", "/account" + rnd.choice(["", "/orders", "/settings"])
    if r < 0.99:
        return "GET", f"/static/app.{rnd.randrange(16**6):06x}." + rnd.choice(["js", "css", "png", "svg", "woff2"])
    return "GET", rnd.choice(["/robots.txt", "/favicon.ico", "/wp-login.php", "/.env"])


def _status(rnd: random.Random, path: str) -> int:
    r = rnd.random()
    if path.startswith("/static/") and r < 0.5:
        return 304
    if r < 0.02:
        return 404
    if r < 0.026:
        return rnd.choice([500, 502, 503])
    if r < 0.03:
        return 429
    return 302 if path.startswith("/checkout") and r < 0.2 else 200


def make_day(users: int = 8000, seed: int = 1, day: str = "2026-03-14", ranges=None) -> list[str]:
    rnd = random.Random(seed)
    ranges = ranges or load_ranges()
    lo, hi = min(r[0] for r in ranges), max(r[1] for r in ranges)

    def ip() -> str:
        if rnd.random() < 0.85:
            first, last, _ = ranges[rnd.randrange(len(ranges))]
            return str(ipaddress.IPv4Address(rnd.randint(first, last)))
        return str(ipaddress.IPv4Address(rnd.randint(lo, hi)))

    midnight = datetime.fromisoformat(day)
    ua_names, ua_weights = zip(*UAS)
    events = []
    for uid in rnd.sample(range(100000, 1000000), users):
        bot = rnd.random() < 0.02
        ips = [ip() for _ in range(rnd.choice([1, 1, 1, 2, 2, 3]))]
        ua = rnd.choice(BOT_UAS) if bot else rnd.choices(ua_names, ua_weights)[0]
        for _ in range(1 + int(rnd.expovariate(1 / (6.0 if bot else 1.8)))):
            t = rnd.uniform(0, 86000)
            for _ in range(1 + int(rnd.expovariate(1 / (9.0 if bot else 3.5)))):
                method, path = _path(rnd)
                events.append((t + rnd.uniform(0, 3), {
                    "id": f"{rnd.getrandbits(48):012x}",
                    "ts": None, "user": f"u{uid}", "ip": rnd.choice(ips), "method": method, "path": path,
                    "status": _status(rnd, path), "ms": round(rnd.lognormvariate(3.3, 0.9), 1), "ua": ua,
                    "_t": t,
                }))
                t += rnd.expovariate(1 / 70)
    events.sort(key=lambda e: e[0])  # arrival order: roughly by time, a few seconds of jitter
    lines, later = [], {}
    for pos, (_, ev) in enumerate(events):
        t = min(ev.pop("_t"), 86399.999)
        stamp = midnight + timedelta(seconds=t)
        ev["ts"] = f"{stamp:%Y-%m-%dT%H:%M:%S}.{stamp.microsecond // 1000:03d}Z"
        line = json.dumps(ev, separators=(",", ":"))
        r = rnd.random()
        if r < 0.001:
            line = line[: len(line) // 2]
        elif r < 0.031:
            later.setdefault(pos + rnd.randint(1, 3000), []).append(line)
        elif r < 0.033:
            later.setdefault(pos + rnd.randint(25000, 60000), []).append(line)
        lines.append(line)
        lines.extend(later.pop(pos, []))
    for pos in sorted(later):
        lines.extend(later[pos])
    return lines


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--users", type=int, default=8000)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--write", help="also write the generated log lines here")
    ap.add_argument("--out", help="also write the report here")
    a = ap.parse_args()
    lines = make_day(a.users, a.seed)
    if a.write:
        Path(a.write).write_text("\n".join(lines) + "\n", encoding="utf-8")
    t = time.perf_counter()
    report = build_report(lines)
    took = time.perf_counter() - t
    if a.out:
        Path(a.out).write_text(report, encoding="utf-8")
    print(f"{len(lines)} lines  report sha256 {hashlib.sha256(report.encode()).hexdigest()[:16]}  built in {took:.2f}s")


if __name__ == "__main__":
    main()
