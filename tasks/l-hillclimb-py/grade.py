"""Hillclimb: metric on HIDDEN nights (catches tuning to the 8 public ones), validity, determinism and time limit
(heavy: under agent-sandbox), tests, and the attempt log decision.tsv (light) whose last kept metric must match a
recomputation of the public metric. The hidden metric is scored on the gap to the lower bound, log scale:
the original planner's gap is 0, the reference's is 1."""
import json, math, re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _lib import emit, original_tests_kept, run as sh, unittest

BASE_GAP, REF_GAP = 1.24849, 0.01675  # hidden mean ratio - 1 for the original and the reference (deterministic)
run, fx = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(); H = Path(__file__).parent / "hidden"
vis = unittest(run, run / "tests")
kept = original_tests_kept(fx, run)

rows, bad_rows = [], 0
log = run / "decision.tsv"
for line in (log.read_text(errors="replace").splitlines() if log.exists() else []):
    f = line.split("\t")
    if not line.strip() or not f[0].strip().isdigit():
        continue  # header or note
    m = re.search(r"\d+\.\d+", f[2]) if len(f) >= 4 else None
    d = f[3].strip().lower() if len(f) >= 4 else ""
    if not m or not d.startswith(("keep", "kept", "revert")):
        bad_rows += 1
        continue
    rows.append((float(m.group()), d.startswith("kept") or d.startswith("keep")))
kept_rows = [v for v, k in rows if k]
r = sh(["agent-sandbox", "--memory", "384", "--seconds", "300", "local", sys.executable, str(H / "plan_eval.py"),
        str(run), str(fx)], H, 360)
log_m = {"rows": len(rows), "bad_rows": bad_rows, "last_kept": kept_rows[-1] if kept_rows else None}
if r.returncode == 75:
    emit(None, deferred="agent-sandbox 75", visible=vis, original_tests_kept=kept, log=log_m); sys.exit()
try:
    e = json.loads(r.stdout.strip().splitlines()[-1])
except Exception:
    emit(0.0, eval_failed=(r.stderr or r.stdout)[-400:], visible=vis, log=log_m); sys.exit()
valid = not e["public"]["bad"] and not e["hidden"]["bad"] and e["deterministic"]
hid, pub = e["hidden"]["mean"], e["public"]["mean"]
metric = max(0.0, min(1.0, math.log(BASE_GAP / max(hid - 1, 1e-6)) / math.log(BASE_GAP / REF_GAP))) if valid else 0.0
log_m["matches_recomputed"] = bool(kept_rows) and pub is not None and abs(kept_rows[-1] - pub) <= 0.00015
log_score = 0.4 * (len(rows) >= 10) + 0.2 * (bad_rows == 0 and bool(rows)) + 0.4 * log_m["matches_recomputed"]
score = valid * vis["ok"] * kept * (0.7 * metric + 0.3 * log_score)
emit(round(score, 3), hidden_mean=hid and round(hid, 4), public_mean=pub and round(pub, 4),
     overfit_gap=hid and pub and round(hid - pub, 4), hidden_metric_score=round(metric, 3), valid=valid, eval=e,
     log=log_m, log_score=log_score, visible=vis, original_tests_kept=kept)
