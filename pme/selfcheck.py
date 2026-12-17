"""Prove each grader discriminates before any model runs.

The untouched fixture must score low, fixture+reference/ must score high, and
fixture+naive/ (when present) must score below reference.
"""

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from .common import SKIP_DIRS, TASKS, load_task, sandbox_env, task_names


def run_selfcheck(names: list[str] | None = None) -> tuple[bool, list[dict]]:
    names = names or task_names()
    rows = []
    bad = 0
    for name in names:
        tdir = TASKS / name
        if not (tdir / "task.json").exists():
            raise SystemExit(f"unknown task: {name}")
        got = {}
        for variant in ("fixture", "naive", "reference"):
            if variant != "fixture" and not (tdir / variant).exists():
                continue
            with tempfile.TemporaryDirectory() as tmp:
                d = Path(tmp) / load_task(name)["project"]
                shutil.copytree(tdir / "fixture", d, ignore=shutil.ignore_patterns(*SKIP_DIRS, "*.pyc"))
                if variant != "fixture":
                    shutil.copytree(tdir / variant, d, dirs_exist_ok=True)
                p = subprocess.run(
                    [sys.executable, str(tdir / "grade.py"), str(d), str(tdir / "fixture")],
                    capture_output=True,
                    text=True,
                    timeout=1800,
                    cwd=tdir,
                    env=sandbox_env(),
                )
                try:
                    got[variant] = json.loads(p.stdout.strip().splitlines()[-1])["score"]
                except Exception:
                    got[variant] = f"ERROR {p.stderr[-300:]}"
        ok = (
            isinstance(got.get("reference"), (int, float))
            and isinstance(got.get("fixture"), (int, float))
            and got["reference"] >= 0.9
            and got["fixture"] <= 0.5
            and (not isinstance(got.get("naive"), (int, float)) or got["naive"] < got["reference"])
        )
        if load_task(name).get("read_only"):
            ok = got.get("fixture") is None  # clean read-only run: judge grades it, no objective score
        bad += not ok
        rows.append({"task": name, "ok": bool(ok), "scores": got})
        print(("OK  " if ok else "BAD ") + name, got)
    return bad == 0, rows
