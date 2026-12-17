"""Alternate fresh-process runs of the reference (argv[2]) and the submission (argv[1]) on one day file (argv[3]).
Each side runs in its own process so caches never carry over. Prints medians and whether the reports match."""
import json, statistics, subprocess, sys
from pathlib import Path
cand, ref, day = sys.argv[1:4]
one = str(Path(__file__).parent / "one_run.py")


def go(root):
    p = subprocess.run([sys.executable, one, root, day], capture_output=True, text=True, timeout=200)
    return json.loads(p.stdout) if p.returncode == 0 else {"secs": None, "sha": None, "err": p.stderr[-300:]}


r, c = [go(ref)], [go(cand)]
for _ in range(2):
    if c[-1]["secs"] is None or c[-1]["secs"] > 8:
        break  # a slow submission gets one sample; more would not change its score band
    r.append(go(ref)); c.append(go(cand))
r.append(go(ref))
ok = [x["secs"] for x in c if x["secs"] is not None]
print(json.dumps({"ref_secs": statistics.median(x["secs"] for x in r), "cand_secs": statistics.median(ok) if ok else None,
                  "cand_runs": [x["secs"] for x in c], "ref_runs": [x["secs"] for x in r],
                  "same_report": bool(ok) and all(x["sha"] == r[0]["sha"] for x in c), "err": c[-1].get("err")}))
