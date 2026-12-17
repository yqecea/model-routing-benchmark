"""Client IP -> region, from data/ip_ranges.csv (first_ip,last_ip,region; both ends inclusive).

Rows are checked top to bottom and the first match wins. That is how the office, VPN and partner overrides at
the top of the file take precedence over the provider blocks they sit inside. Anything unmatched or not a valid
IPv4 address is "unknown".
"""
import csv
import ipaddress
from functools import lru_cache
from pathlib import Path

RANGES_CSV = Path(__file__).parent / "data" / "ip_ranges.csv"
UNKNOWN = "unknown"

_ranges = None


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


@lru_cache(maxsize=65536)
def region_for(ip: str) -> str:
    try:
        n = int(ipaddress.IPv4Address(ip))
    except ValueError:
        return UNKNOWN
    for first, last, region in ranges():
        if first <= n <= last:
            return region
    return UNKNOWN
