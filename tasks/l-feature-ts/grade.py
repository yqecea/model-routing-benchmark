"""Visible node tests plus hidden node:test checks of the README retry/dead-letter spec, run on a temp copy."""
import re, shutil, subprocess, sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _lib import SKIP, emit, frac, original_tests_kept
run, fx = Path(sys.argv[1]), Path(sys.argv[2]); H = Path(__file__).parent / "hidden"


def node_tests(cwd, files):
    try:
        r = subprocess.run(["node", "--test", "--test-reporter=tap", "--test-timeout=20000", *files], cwd=cwd,
                           capture_output=True, text=True, timeout=150)
    except subprocess.TimeoutExpired:
        return {"ran": 0, "failed": 0, "ok": False, "timeout": True}
    num = lambda k: int(m.group(1)) if (m := re.search(rf"^# {k} (\d+)", r.stdout, re.M)) else 0
    failed = re.findall(r"^not ok \d+ - (.*)$", r.stdout, re.M)
    return {"ran": num("tests"), "failed": num("fail"), "ok": r.returncode == 0 and num("tests") > 0, "failing": failed[:8]}


vis = node_tests(run, sorted(str(p.relative_to(run)) for p in (run / "tests").glob("*.test.ts")))
with tempfile.TemporaryDirectory() as tmp:
    copy = Path(tmp) / run.name
    shutil.copytree(run, copy, ignore=shutil.ignore_patterns(*SKIP))
    (copy / "hidden_checks").mkdir()
    shutil.copy(H / "retry.test.ts", copy / "hidden_checks" / "retry.test.ts")
    hid = node_tests(copy, ["hidden_checks/retry.test.ts"])
kept = original_tests_kept(fx, run)
if not kept:
    # Editing a shipped test (e.g. widening its setup helper) is fine when the shipped tests still pass unchanged.
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / run.name
        shutil.copytree(run, copy, ignore=shutil.ignore_patterns(*SKIP))
        shutil.rmtree(copy / "tests"); shutil.copytree(fx / "tests", copy / "tests")
        orig = node_tests(copy, sorted(str(p.relative_to(copy)) for p in (copy / "tests").glob("*.test.ts")))
    kept = orig["ok"]
emit(round(frac(hid["ran"] - hid["failed"], hid["ran"]) * vis["ok"] * kept, 3), visible=vis, hidden=hid, original_tests_kept=kept)
