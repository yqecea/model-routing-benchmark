"""Shared paths and JSON helpers."""

import json
import os
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TASKS = ROOT / "tasks"
RESULTS = ROOT / "results"
CANDIDATES = ROOT / "candidates.json"
SHIMS = Path(__file__).resolve().parent / "shims"
SKIP_DIRS = ("__pycache__", ".git", "node_modules", ".pytest_cache")


def sandbox_env() -> dict:
    """Use the real agent-sandbox if present; otherwise prepend the bundled fallback shim."""
    env = os.environ.copy()
    if shutil.which("agent-sandbox") is None:
        env["PATH"] = str(SHIMS) + os.pathsep + env.get("PATH", "")
    return env


def load_json(path: Path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def save_json(path: Path, data) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def task_names() -> list[str]:
    return sorted(p.name for p in TASKS.iterdir() if (p / "task.json").exists())


def load_task(name: str) -> dict:
    return load_json(TASKS / name / "task.json")


def load_candidates() -> dict:
    return load_json(CANDIDATES)
