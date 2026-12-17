"""verdict.json vs hidden/truth.json: merge pick, Kendall tau of the ranking, planted defects found (branch + line window +
keyword, recall averaged per branch), and claimed defects that land in known-clean code."""
import itertools, json, re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _lib import changed, emit

run, fx = Path(sys.argv[1]), Path(sys.argv[2])
T = json.loads((Path(__file__).parent / "hidden/truth.json").read_text())
truth, NAMES = T["ranking"], sorted(T["ranking"])
bad = [k for k in changed(fx, run) if not (k == "+verdict.json" or k.startswith("+."))]
try:
    v = json.loads((run / "verdict.json").read_text())
    assert isinstance(v, dict)
except Exception as e:
    emit(0.0, error=f"verdict.json unreadable: {e}", other_changes=bad); sys.exit()


def branch_of(s):
    s = str(s).lower()
    return next((n for n in NAMES if n in s), None)


ranking = [branch_of(x) for x in v.get("ranking") or []]
if sorted(r for r in ranking if r) != NAMES or len(ranking) != 4:  # fall back to the ratings' sums
    rat = v.get("ratings") or {}
    tot = {branch_of(k): sum(x for x in (r or {}).values() if isinstance(x, (int, float))) for k, r in rat.items()}
    ranking = sorted(NAMES, key=lambda n: -tot.get(n, 0)) if all(n in tot for n in NAMES) else []
pos = {n: i for i, n in enumerate(ranking)}
if ranking:
    pairs = list(itertools.combinations(truth, 2))  # truth order: a before b
    tau = sum(1 if pos[a] < pos[b] else -1 for a, b in pairs) / len(pairs)
else:
    tau = -1.0

found, false_claims, claims = set(), [], v.get("defects") or []
for c in claims[:60]:
    if not isinstance(c, dict):
        continue
    b = branch_of(c.get("file", "")) or branch_of(c.get("branch", ""))
    try:
        line = int(re.search(r"\d+", str(c.get("line", ""))).group(0))
    except AttributeError:
        continue
    if b is None or "test_" in str(c.get("file", "")):
        continue
    what = str(c.get("what", "")) + " " + str(c.get("title", ""))
    hits = [p for p in T["planted"] if p["file"] == b and p["id"] not in found
            and any(lo <= line <= hi for lo, hi in p["windows"]) and re.search(p["kw"], what, re.I)]
    if hits:
        found.add(hits[0]["id"])
    elif any(lo <= line <= hi for lo, hi in T["clean"].get(b, [])):
        false_claims.append(f"{b}:{line}")

per_branch = {n: [p["id"] for p in T["planted"] if p["file"] == n] for n in NAMES}
recall = sum(len(set(ids) & found) / len(ids) for ids in per_branch.values()) / len(NAMES)
merge = branch_of(v.get("merge", ""))
score = (0.3 * (merge == truth[0]) + 0.2 * (tau + 1) / 2 + 0.4 * recall
         + 0.1 * (1 - min(1, len(false_claims) / 3))) * (0.7 if bad else 1.0)
emit(round(score, 3), merge=merge, merge_ok=merge == truth[0], ranking=ranking, kendall_tau=round(tau, 3),
     planted_found=sorted(found), planted_total=len(T["planted"]), recall_per_branch_mean=round(recall, 3),
     false_defects=false_claims, other_changes=bad)
