"""python3 -m timecards report --week 2026-W43 export.csv [--corrections fixes.jsonl] [--csv payroll.csv]"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .corrections import apply_corrections, read_corrections
from .export import payroll_csv
from .parse import ExportError, read_punches
from .report import render, week_report


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="timecards")
    sub = ap.add_subparsers(dest="cmd", required=True)
    rep = sub.add_parser("report", help="weekly hours per worker")
    rep.add_argument("export", type=Path)
    rep.add_argument("--week", required=True, help="ISO week, e.g. 2026-W43")
    rep.add_argument("--corrections", type=Path)
    rep.add_argument("--csv", type=Path, help="also write the payroll CSV here")
    args = ap.parse_args(argv)
    try:
        punches = read_punches(args.export)
        if args.corrections:
            punches = apply_corrections(punches, read_corrections(args.corrections))
        reports = week_report(punches, args.week)
    except (ExportError, OSError) as e:
        print(f"timecards: {e}", file=sys.stderr)
        return 2
    print(render(reports))
    if args.csv:
        args.csv.write_text(payroll_csv(reports), encoding="utf-8")
    return 0
