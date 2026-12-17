import argparse
import json
import re
import sys
from datetime import datetime, timedelta, timezone

from .parse import parse_ts
from .summary import summarize, top_messages

UNITS = {"s": "seconds", "m": "minutes", "h": "hours", "d": "days"}


def parse_since(text, now=None):
    """'2h', '30m', '1d' relative to now, or an absolute timestamp."""
    m = re.fullmatch(r"(\d+)([smhd])", text)
    if m:
        now = now or datetime.now(timezone.utc)
        return now - timedelta(**{UNITS[m.group(2)]: int(m.group(1))})
    return parse_ts(text)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="logstat", description="Summarize an application log.")
    ap.add_argument("path")
    ap.add_argument("--since", help="only records newer than this: 2h, 30m, 1d or a timestamp")
    ap.add_argument("--top", type=int, default=5, metavar="N", help="show the N most frequent error messages")
    ap.add_argument("--json", action="store_true", help="print JSON instead of text")
    ap.add_argument("--legacy-format", action="store_true", help=argparse.SUPPRESS)
    a = ap.parse_args(argv)

    since = parse_since(a.since) if a.since else None
    with open(a.path, encoding="utf-8") as f:
        counts, entries = summarize(f, since)
    top = top_messages(entries, a.top)

    if a.json:
        print(json.dumps({"counts": counts, "top_errors": top}))
    else:
        print(" ".join(f"{k.lower()}={v}" for k, v in counts.items()))
        for msg, n in top:
            print(f"{n:6d}  {msg}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
