"""Command-line entry point for the model-routing benchmark."""

import argparse
import sys
from pathlib import Path

from .aggregate import aggregate_plain, report_markdown
from .common import RESULTS
from .grade import grade_runs
from .packet import build_packet
from .runner import record_run, run_batch
from .selfcheck import run_selfcheck
from .setup import init_runs


def _csv(value: str | None):
    return [x.strip() for x in value.split(",") if x.strip()] if value else None


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="pme", description="Role-based model routing benchmark for coding agents")
    sub = p.add_subparsers(dest="cmd", required=True)

    sc = sub.add_parser("selfcheck", help="prove every grader discriminates fixture < reference")
    sc.add_argument("tasks", nargs="*")

    it = sub.add_parser("init", help="create sanitized project copies, runs.json and dispatch.jsonl")
    it.add_argument("out")
    it.add_argument("--models", required=True, help="comma-separated letters from candidates.json, e.g. H,S")
    it.add_argument("--tasks", default="", help="comma-separated task names (default: all)")
    it.add_argument("--trials", type=int, default=2)
    it.add_argument("--workdir", default="", help="where project scratch copies go (default: OUT/work)")
    it.add_argument("--worker-file", default="", help="worker preamble path (default: prompts/worker.md)")

    rn = sub.add_parser("run", help="execute pending runs with a user-supplied agent command")
    rn.add_argument("out")
    rn.add_argument("--runner", required=True, help="shell command; uses PME_BRIEF_FILE, PME_PROJECT_DIR, PME_RUN_ID, ...")
    rn.add_argument("--only", default="", help="comma-separated run ids")
    rn.add_argument("--timeout", type=int, default=3600)

    rc = sub.add_parser("record", help="record a reply produced by an external dispatcher")
    rc.add_argument("out")
    rc.add_argument("--id", required=True)
    rc.add_argument("--reply", required=True)
    rc.add_argument("--minutes", type=float, required=True)
    rc.add_argument("--commands", type=int, default=None)
    rc.add_argument("--sandbox-calls", type=int, default=0)
    rc.add_argument("--rc75", type=int, default=0)
    rc.add_argument("--git-calls", type=int, default=0)
    rc.add_argument("--read-harness", action="store_true")
    rc.add_argument("--returncode", type=int, default=0)

    gr = sub.add_parser("grade", help="run hidden-oracle graders on finished runs")
    gr.add_argument("out")
    gr.add_argument("ids", nargs="*")

    pk = sub.add_parser("packet", help="build blind judge packet with random labels")
    pk.add_argument("out")

    ag = sub.add_parser("aggregate", help="unblind judge labels and write summary.json")
    ag.add_argument("out")

    rp = sub.add_parser("report", help="render markdown tables from frozen results")
    rp.add_argument("--results-dir", default=str(RESULTS))
    rp.add_argument("--write", default="", help="write markdown to this file")
    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    if args.cmd == "selfcheck":
        ok, _ = run_selfcheck(args.tasks or None)
        return 0 if ok else 1
    if args.cmd == "init":
        worker_file = Path(args.worker_file) if args.worker_file else Path(__file__).resolve().parents[1] / "prompts" / "worker.md"
        init_runs(Path(args.out), _csv(args.models), _csv(args.tasks), args.trials,
                  Path(args.workdir) if args.workdir else None, worker_file)
        return 0
    if args.cmd == "run":
        run_batch(Path(args.out), args.runner, _csv(args.only), args.timeout)
        return 0
    if args.cmd == "record":
        record_run(Path(args.out), args.id, Path(args.reply), args.minutes, args.commands,
                   args.sandbox_calls, args.rc75, args.git_calls, args.read_harness, args.returncode)
        return 0
    if args.cmd == "grade":
        grade_runs(Path(args.out), args.ids or None)
        return 0
    if args.cmd == "packet":
        build_packet(Path(args.out))
        return 0
    if args.cmd == "aggregate":
        aggregate_plain(Path(args.out))
        return 0
    if args.cmd == "report":
        text = report_markdown(Path(args.results_dir))
        if args.write:
            Path(args.write).write_text(text, encoding="utf-8")
            print(f"wrote {args.write}")
        else:
            print(text, end="")
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
