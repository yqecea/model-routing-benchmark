"""Execute a run batch with any agent CLI, or record externally dispatched runs.

runner command gets these environment variables:
  PME_RUN_ID, PME_TASK, PME_MODEL, PME_TRIAL, PME_BRIEF_FILE, PME_PROJECT_DIR
and runs with cwd set to the project directory. stdout becomes the reply.
"""

import json
import os
import shutil
import subprocess
import time
from pathlib import Path

from .common import save_json


def _load_meta(out: Path) -> dict:
    p = out / "runmeta.json"
    return json.loads(p.read_text()) if p.exists() else {}


def run_batch(out: Path, runner: str, only: list[str] | None = None, timeout: int = 3600) -> dict:
    out = out.resolve()
    runs = json.loads((out / "runs.json").read_text())
    meta = _load_meta(out)
    (out / "replies").mkdir(exist_ok=True)
    (out / "briefs").mkdir(exist_ok=True)
    only_set = set(only or [])
    done = []
    for r in runs:
        if r.get("void"):
            continue
        if only_set and r["id"] not in only_set:
            continue
        if r["id"] in meta and not only_set:
            continue
        project = Path(r["dir"])
        if not project.exists():
            raise SystemExit(f"project dir missing for {r['id']}: {project}")
        brief_file = out / "briefs" / f"{r['id']}.md"
        brief_file.write_text(r["brief"], encoding="utf-8")
        env = os.environ.copy()
        env.update({
            "PME_RUN_ID": r["id"],
            "PME_TASK": r["task"],
            "PME_MODEL": r["model"],
            "PME_TRIAL": str(r["trial"]),
            "PME_BRIEF_FILE": str(brief_file),
            "PME_PROJECT_DIR": str(project),
        })
        t0 = time.monotonic()
        try:
            p = subprocess.run(runner, shell=True, cwd=project, env=env, capture_output=True,
                               text=True, timeout=timeout)
            reply, rc, err = p.stdout, p.returncode, p.stderr
        except subprocess.TimeoutExpired as e:
            reply = (e.stdout or "") if isinstance(e.stdout, str) else (e.stdout or b"").decode(errors="replace")
            rc, err = 124, f"timeout after {timeout}s"
        minutes = round((time.monotonic() - t0) / 60, 1)
        reply_path = out / "replies" / f"{r['id']}.md"
        reply_path.write_text(reply, encoding="utf-8")
        meta[r["id"]] = {
            "minutes": minutes,
            "assistant_msgs": 1 if reply.strip() else 0,
            "commands": None,
            "sandbox_calls": 0,
            "rc75": 0,
            "git_calls": 0,
            "read_harness": False,
            "returncode": rc,
            "runner": runner,
            "stderr_tail": err[-500:] if rc != 0 else "",
        }
        save_json(out / "runmeta.json", meta)
        done.append(r["id"])
        print(f"{r['id']}: {minutes} min, rc={rc}, {len(reply)} chars")
    return meta


def record_run(out: Path, run_id: str, reply_file: Path, minutes: float,
               commands: int | None = None, sandbox_calls: int = 0, rc75: int = 0,
               git_calls: int = 0, read_harness: bool = False, returncode: int = 0) -> dict:
    out = out.resolve()
    runs = json.loads((out / "runs.json").read_text())
    if run_id not in {r["id"] for r in runs}:
        raise SystemExit(f"unknown run id: {run_id}")
    meta = _load_meta(out)
    (out / "replies").mkdir(exist_ok=True)
    dest = out / "replies" / f"{run_id}.md"
    if Path(reply_file).resolve() != dest.resolve():
        shutil.copyfile(reply_file, dest)
    meta[run_id] = {
        "minutes": round(float(minutes), 1),
        "assistant_msgs": 1,
        "commands": commands,
        "sandbox_calls": sandbox_calls,
        "rc75": rc75,
        "git_calls": git_calls,
        "read_harness": read_harness,
        "returncode": returncode,
    }
    save_json(out / "runmeta.json", meta)
    print(f"recorded {run_id} -> {dest}")
    return meta[run_id]
