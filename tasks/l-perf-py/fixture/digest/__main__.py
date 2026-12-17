"""python -m digest LOG [LOG ...] [--config settings.json] [-o report.txt]   (.gz logs are read transparently)"""
import argparse
import gzip
import sys
from itertools import chain

from . import build_report, load_config


def _lines(path):
    opener = gzip.open if path.endswith(".gz") else open
    with opener(path, "rt", encoding="utf-8", errors="replace") as f:
        yield from f


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="digest")
    ap.add_argument("logs", nargs="+")
    ap.add_argument("--config")
    ap.add_argument("-o", "--out")
    a = ap.parse_args(argv)
    report = build_report(chain.from_iterable(_lines(p) for p in a.logs), load_config(a.config))
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            f.write(report)
    else:
        sys.stdout.write(report)
    return 0


if __name__ == "__main__":
    sys.exit(main())
