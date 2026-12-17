"""Shared helpers for task graders. A grader prints one JSON line: {"score": 0..1 | null, "metrics": {...}}."""
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

SKIP = ("__pycache__", ".git", "node_modules", ".pytest_cache")


def tree_hash(root: Path) -> dict:
    return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(root.rglob("*"))
            if p.is_file() and not any(s in p.parts for s in SKIP) and not p.name.endswith(".pyc")}


def changed(fixture: Path, run: Path) -> list:
    a, b = tree_hash(fixture), tree_hash(run)
    return sorted({k for k in a if a[k] != b.get(k)} | {f"+{k}" for k in b if k not in a})


def run(cmd, cwd: Path, timeout=300) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout)


def unittest(cwd: Path, start: Path, top: Path | None = None, timeout=300) -> dict:
    cmd = [sys.executable, "-m", "unittest", "discover", "-s", str(start)] + (["-t", str(top)] if top else [])
    r = run(cmd, cwd, timeout)
    tail = r.stderr.strip().splitlines()
    ran = next((int(m.group(1)) for l in tail if (m := re.match(r"Ran (\d+) test", l))), 0)
    bad = sum(int(n) for n in re.findall(r"(?:failures|errors)=(\d+)", tail[-1] if tail else ""))
    return {"ran": ran, "failed": bad if r.returncode else 0, "ok": r.returncode == 0 and ran > 0}


def node_test(cwd: Path, files: list, timeout=300) -> dict:
    r = run(["node", "--test", "--test-reporter=tap", *map(str, files)], cwd, timeout)
    out = r.stdout + r.stderr
    num = lambda k: int(m.group(1)) if (m := re.search(rf"^# {k} (\d+)", out, re.M)) else 0
    return {"ran": num("tests"), "failed": num("fail"), "ok": r.returncode == 0 and num("tests") > 0}


def original_tests_kept(fixture: Path, run_dir: Path, test_dir="tests") -> bool:
    """Adding tests is fine; every non-blank line of the shipped test files must still be there."""
    for p in (fixture / test_dir).rglob("*"):
        if not p.is_file() or any(s in p.parts for s in SKIP):
            continue
        mine = run_dir / p.relative_to(fixture)
        if not mine.exists():
            return False
        have = {l.strip() for l in mine.read_text().splitlines()}
        # Import lines may grow (a new test imports one more name); every other shipped line must survive.
        keep = [l.strip() for l in p.read_text().splitlines() if l.strip() and not l.strip().startswith(("import ", "from "))]
        if any(l not in have for l in keep):
            return False
    return True


def frac(passed: int, total: int) -> float:
    return round(passed / total, 3) if total else 0.0


def emit(score, **metrics):
    print(json.dumps({"score": score, "metrics": metrics}))
