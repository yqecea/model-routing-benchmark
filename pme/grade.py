"""Run each task's hidden-oracle grader on finished runs.

usage: pme grade OUT [run_id ...]
"""

import json
import subprocess
import sys
from pathlib import Path

from .common import TASKS, sandbox_env, save_json


def grade_runs(out: Path, only: list[str] | None = None) -> dict:
    out = out.resolve()
    runs = json.loads((out / "runs.json").read_text())
    res = json.loads((out / "results.json").read_text()) if (out / "results.json").exists() else {}
    done = set(json.loads((out / "runmeta.json").read_text())) if (out / "runmeta.json").exists() else set()
    only_set = set(only or [])
    graded = 0
    for r in runs:
        if r.get("void"):
            continue
        if only_set:
            if r["id"] not in only_set:
                continue
        elif r["id"] not in done:
            continue
        tdir = TASKS / r["task"]
        run_dir = Path(r["dir"])
        if not run_dir.exists():
            res[r["id"]] = {"score": None, "error": f"project dir missing: {run_dir}"}
            print(r["id"], json.dumps(res[r["id"]])[:300])
            continue
        p = subprocess.run(
            [sys.executable, str(tdir / "grade.py"), str(run_dir), str(tdir / "fixture")],
            capture_output=True,
            text=True,
            timeout=1800,
            cwd=tdir,
            env=sandbox_env(),
        )
        try:
            res[r["id"]] = json.loads(p.stdout.strip().splitlines()[-1])
        except (IndexError, json.JSONDecodeError):
            res[r["id"]] = {"score": None, "error": (p.stderr or p.stdout)[-600:]}
        graded += 1
        print(r["id"], json.dumps(res[r["id"]])[:300])
    save_json(out / "results.json", res)
    print(f"graded {graded} runs; {len(res)} in results.json")
    return res
