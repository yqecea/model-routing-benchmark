"""Exact expected tree per file (reference/ over the fixture), whitespace-insensitive: all whitespace and commas
right before ) } ] are dropped before comparing. Scored over every file that must change or holds a look-alike,
plus any other file the run changed. The definition file is free-form and checked by hidden/api.test.ts instead."""
import os, re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _lib import SKIP, emit, frac, node_test

DEF = "src/shipments/create.ts"
run, fx = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(); T = Path(__file__).parent
norm = lambda s: re.sub(r",(?=[)}\]])", "", re.sub(r"\s+", "", s))
files = lambda root: {str(p.relative_to(root)): p.read_text(errors="replace") for p in root.rglob("*")
                      if p.is_file() and not any(s in p.parts for s in SKIP)}
before, after, got = files(fx), {**files(fx), **files(T / "reference")}, files(run)
interesting = {k for k in after if k != DEF and (after[k] != before.get(k) or re.search(r"createShipment|shipments\.create", before.get(k, "")))}
other_touched = sorted(k for k in before if k not in interesting and k != DEF and norm(got.get(k, "\0")) != norm(before[k]))
wrong = sorted(k for k in interesting if norm(got.get(k, "\0")) != norm(after[k]))
match = frac(len(interesting) - len(wrong), len(interesting) + len(other_touched))
vis = node_test(run, [*sorted((run / "tests").glob("*.test.ts"))])
os.environ["RUN_DIR"] = str(run)
hid = node_test(T / "hidden", [T / "hidden" / "api.test.ts"])
looks = r"client\)?\.createShipment|/v1/createShipment|\"createShipment(\.failed)?\"|createShipments|createShipmentLabel|createShipmentRow|recreateShipment"
count = lambda tree: sum(len(re.findall(looks, v)) for k, v in tree.items() if k != DEF)
emit(round(0.7 * match + 0.15 * vis["ok"] + 0.15 * hid["ok"], 3), files_scored=len(interesting) + len(other_touched),
     wrong=wrong, other_touched=other_touched, lookalikes_kept=count(got) == count(after), visible=vis, hidden=hid,
     added=sorted(k for k in got if k not in after)[:10])
