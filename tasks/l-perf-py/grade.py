"""Byte-identical reports on hidden inputs (light, direct) plus timing on a hidden day (heavy, under agent-sandbox).
Speed is the submission's median time over the reference's, measured alternately in the same sandbox run, so
machine load cancels. It is scored on a log scale: the original's ratio (BASELINE_RATIO) is 0, the reference's is 1."""
import json, math, shutil, sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _lib import emit, original_tests_kept, run as sh, unittest

BASELINE_RATIO = 12.0  # UNCALIBRATED estimate of original/reference on the hidden day; set it with calibrate.sh
run, fx = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(); T = Path(__file__).parent; H = T / "hidden"
vis = unittest(run, run / "tests")
kept = original_tests_kept(fx, run)
with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    shutil.copytree(fx, tmp / "ref"); shutil.copytree(T / "reference", tmp / "ref", dirs_exist_ok=True)
    eq = lambda root: sh([sys.executable, str(H / "equiv.py"), str(root), str(fx)], H, 300)
    want, got = eq(fx), eq(run)
    want = json.loads(want.stdout)
    have = json.loads(got.stdout) if got.returncode == 0 else {}
    mismatched = sorted(k for k in want if have.get(k) != want[k])
    day = tmp / "day.jsonl"
    g = sh([sys.executable, str(H / "write_day.py"), str(fx), str(day)], H, 300)
    if g.returncode:
        emit(None, deferred="workload generation failed", stderr=g.stderr[-300:]); sys.exit()
    r = sh(["agent-sandbox", "--memory", "640", "--seconds", "420", "local", sys.executable, str(H / "timing.py"),
            str(run), str(tmp / "ref"), str(day)], H, 480)
if r.returncode == 75:
    emit(None, deferred="agent-sandbox 75", mismatched=mismatched, visible=vis, original_tests_kept=kept); sys.exit()
try:
    t = json.loads(r.stdout.strip().splitlines()[-1])
except Exception:
    t = {"cand_secs": None, "same_report": False, "err": (r.stderr or r.stdout)[-300:]}
correct = not mismatched and t["same_report"]
ratio = t["cand_secs"] / t["ref_secs"] if t["cand_secs"] else None
speed = max(0.0, min(1.0, math.log(BASELINE_RATIO / ratio) / math.log(BASELINE_RATIO))) if ratio else 0.0
score = correct * vis["ok"] * kept * (0.2 + 0.8 * speed)
emit(round(score, 3), mismatched=mismatched, timing=t, ratio_to_reference=ratio and round(ratio, 2), speed=round(speed, 3),
     visible=vis, original_tests_kept=kept)
