"""Independent model of the README retention policy, plus the scenarios the grader replays."""
import random
import re
from datetime import datetime, timedelta, timezone

NAME = re.compile(r"^(.+)-(\d{8})-(\d{6})\.tar\.gz$")
DEFAULT = {"within": 24, "daily": 7, "weekly": 4, "monthly": 6, "yearly": 0}


def parse(stamp):
    try:
        return datetime.strptime(stamp, "%Y%m%d%H%M%S").replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def expected_kept(names, now, policy):
    """names: every file in the folder. Returns the set of names that must still exist."""
    pol = {**DEFAULT, **policy}
    keep = set(names)
    sets = {}
    for n in names:
        m = NAME.match(n)
        if m:
            sets.setdefault(m.group(1), []).append((m.group(2) + m.group(3), n))
    for snaps in sets.values():
        seen, count = set(), dict.fromkeys(("daily", "weekly", "monthly", "yearly"), 0)
        for stamp, n in sorted(snaps, reverse=True):
            t = parse(stamp)
            if t is None:
                continue
            iso = t.isocalendar()
            keys = {"daily": t.date(), "weekly": (iso[0], iso[1]), "monthly": (t.year, t.month), "yearly": t.year}
            why = pol["within"] > 0 and now.timestamp() - t.timestamp() < pol["within"] * 3600
            for rule, key in keys.items():
                if (rule, key) not in seen and count[rule] < pol[rule]:
                    seen.add((rule, key)); count[rule] += 1; why = True
            if not why:
                keep.discard(n)
                keep.discard(n + ".sha256")
    return keep


def stamps(start, end, step, fmt_set="db"):
    out, t = [], start
    while t <= end:
        out.append(f"{fmt_set}-{t:%Y%m%d-%H%M%S}.tar.gz")
        t += step
    return out


def U(*a):
    return datetime(*a, tzinfo=timezone.utc)


def scenarios():
    """name -> (files, now, policy). Files ending in .sha256 are sidecars."""
    sc = {}
    f = stamps(U(2026, 10, 20, 2, 30), U(2026, 11, 12, 2, 30), timedelta(days=1))
    sc["nov-8th-9th"] = (f, U(2026, 11, 12, 3, 0), {})
    f = stamps(U(2025, 7, 1, 1, 15), U(2026, 11, 28, 1, 15), timedelta(days=1))
    sc["long-history"] = (f, U(2026, 11, 28, 12, 0), {"daily": 14, "weekly": 8, "monthly": 12, "yearly": 2})
    f = stamps(U(2026, 9, 7, 0, 8, 9), U(2026, 9, 9, 23, 8, 9), timedelta(minutes=31))
    sc["hourly-within"] = (f, U(2026, 9, 10, 0, 0), {"within": 24, "daily": 1, "weekly": 0, "monthly": 0})
    f = stamps(U(2025, 12, 1, 23, 50), U(2026, 1, 12, 23, 50), timedelta(days=1))
    sc["new-year-2026"] = (f, U(2026, 1, 12, 23, 59), {"daily": 3, "weekly": 6, "monthly": 0})
    f = stamps(U(2026, 12, 1, 3, 0), U(2027, 1, 12, 3, 0), timedelta(days=1))
    sc["new-year-2027-week53"] = (f, U(2027, 1, 12, 4, 0), {"daily": 3, "weekly": 6, "monthly": 0})
    f = stamps(U(2020, 12, 20, 4, 0), U(2021, 1, 20, 4, 0), timedelta(hours=13))
    sc["new-year-2021-week53"] = (f, U(2021, 1, 20, 5, 0), {"within": 0, "daily": 2, "weekly": 5, "monthly": 0})
    f = stamps(U(2026, 7, 25, 6, 0), U(2026, 9, 20, 6, 0), timedelta(days=1))
    f += [n + ".sha256" for n in f[::3]]
    f += stamps(U(2026, 8, 1, 9, 9), U(2026, 9, 20, 9, 9), timedelta(days=4), "web-assets")
    f += ["db-20260230-120000.tar.gz", "db-20261301-000000.tar.gz", "db-2026-01-01.tar.gz", "notes.txt", "db-20260801-240000.tar.gz"]
    sc["mixed-folder"] = (f, U(2026, 9, 20, 7, 0), {"daily": 5, "weekly": 3, "monthly": 1})
    rnd = random.Random(29)
    for i in range(4):
        t, f = U(2025, 1, 1) + timedelta(seconds=rnd.randrange(86400 * 200)), []
        end = t + timedelta(days=rnd.randint(150, 420))
        while t < end:
            f.append(f"db-{t:%Y%m%d-%H%M%S}.tar.gz")
            t += timedelta(seconds=rnd.choice([3600, 5400, 86400, 86400, 86400 * 2, 86400 * 5]) + rnd.randrange(600))
        pol = {"within": rnd.choice([0, 12, 48]), "daily": rnd.randint(0, 20), "weekly": rnd.randint(0, 10),
               "monthly": rnd.randint(0, 14), "yearly": rnd.randint(0, 3)}
        sc[f"random-{i}"] = (f, t - timedelta(hours=rnd.randint(1, 30)), pol)
    return sc
