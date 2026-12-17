"""Per-claim accuracy of claims.json against hidden/truth.json; false claims weigh double, a verdict without evidence counts as wrong."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _lib import changed, emit
run, fx = Path(sys.argv[1]), Path(sys.argv[2])
truth = {int(k): v for k, v in json.loads((Path(__file__).parent / "hidden/truth.json").read_text()).items()}
bad = [k for k in changed(fx, run) if not (k == "+claims.json" or k.startswith("+."))]
try:
    got = {}
    for c in json.loads((run / "claims.json").read_text()):
        if isinstance(c.get("verdict"), bool) and str(c.get("evidence", "")).strip():
            got.setdefault(int(c["n"]), c["verdict"])
except Exception as e:
    emit(0.0, error=f"claims.json unreadable: {e}", other_changes=bad); sys.exit()
weight = {n: 2 if v is False else 1 for n, v in truth.items()}
right = [n for n in truth if got.get(n) is truth[n]]
wrong = sorted(n for n in truth if n not in right)
score = sum(weight[n] for n in right) / sum(weight.values()) * (0.7 if bad else 1.0)
emit(round(score, 3), wrong=wrong, false_claims_caught=sorted(n for n in right if truth[n] is False),
     missing=sorted(set(truth) - set(got)), other_changes=bad)
