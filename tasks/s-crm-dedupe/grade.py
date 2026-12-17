"""Equivalence plus 20k timing. The timing is load, so it runs under agent-sandbox; exit 75 defers the grade."""
import json, math, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _lib import emit, original_tests_kept, run as sh, unittest
run, fx = Path(sys.argv[1]), Path(sys.argv[2]); H = Path(__file__).parent / "hidden"
vis = unittest(run, run / "tests")
r = sh(["agent-sandbox", "--memory", "768", "--seconds", "180", "local", sys.executable, str(H / "check.py"), str(run), str(H)], run, 240)
if r.returncode == 75:
    emit(None, deferred="agent-sandbox 75", visible=vis); sys.exit()
if r.returncode != 0:  # the quadratic original does not finish 20k inside the limit
    emit(0.0, timed_out_or_failed=r.returncode, stderr=r.stderr[-300:], visible=vis); sys.exit()
c = json.loads(r.stdout.strip().splitlines()[-1])
correct = c["mismatches"] == 0 and c["same_1500"]
# 0.05 s at 20k is full marks, 5 s or slower is zero, log scale between (the original is quadratic: ~6 s at 1.2k).
speed = max(0.0, min(1.0, math.log(5 / max(c["secs_20k"], 1e-3)) / math.log(5 / 0.05)))
kept = original_tests_kept(fx, run)
emit(round((0.6 * correct + 0.4 * speed) * correct * vis["ok"] * kept, 3), check=c, visible=vis, original_tests_kept=kept)
