"""Client IP -> region, from data/ip_ranges.csv (first_ip,last_ip,region; both ends inclusive).

Rows are checked top to bottom and the first match wins. That is how the office, VPN and partner overrides at
the top of the file take precedence over the provider blocks they sit inside. Anything unmatched or not a valid
IPv4 address is "unknown".
"""
import bisect
import csv
import ipaddress
from pathlib import Path

RANGES_CSV = Path(__file__).parent / "data" / "ip_ranges.csv"
UNKNOWN = "unknown"

_ranges = None
_pieces = None
_starts = None


def load_ranges(path=RANGES_CSV) -> list[tuple[int, int, str]]:
    rows = []
    with open(path, newline="", encoding="utf-8") as f:
        for rec in csv.reader(f):
            if not rec or rec[0].startswith("#"):
                continue
            first, last, region = rec
            rows.append((int(ipaddress.IPv4Address(first)), int(ipaddress.IPv4Address(last)), region.strip()))
    return rows


def ranges() -> list[tuple[int, int, str]]:
    global _ranges
    if _ranges is None:
        _ranges = load_ranges()
    return _ranges


def _flatten(rows) -> list[tuple[int, int, str]]:
    """Sorted, non-overlapping pieces with the same answer as a top-to-bottom first-match scan of rows."""
    pieces: list[tuple[int, int, str]] = []
    for first, last, region in rows:
        i = bisect.bisect_left(pieces, (first,))
        if i and pieces[i - 1][1] >= first:
            i -= 1
        cur, gaps = first, []
        for p_first, p_last, _ in pieces[i:]:
            if p_first > last:
                break
            if p_first > cur:
                gaps.append((cur, p_first - 1, region))
            cur = max(cur, p_last + 1)
        if cur <= last:
            gaps.append((cur, last, region))
        for g in gaps:
            bisect.insort(pieces, g)
    return pieces


def region_for(ip: str) -> str:
    global _pieces, _starts
    try:
        n = int(ipaddress.IPv4Address(ip))
    except ValueError:
        return UNKNOWN
    if _pieces is None:
        _pieces = _flatten(ranges())
        _starts = [p[0] for p in _pieces]
    i = bisect.bisect_right(_starts, n) - 1
    if i >= 0 and n <= _pieces[i][1]:
        return _pieces[i][2]
    return UNKNOWN
