"""Plan the reference nights and print how long they take relative to the lower bound (lower is better).

    python tools/measure.py          # the 8 reference nights
    python tools/measure.py 3 4 5    # only these seeds
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from planner.heuristic import schedule  # noqa: E402
from planner.instances import generate  # noqa: E402
from planner.model import lower_bound, makespan, problems  # noqa: E402

seeds = [int(a) for a in sys.argv[1:]] or list(range(1, 9))
ratios, slowest, bad = [], 0.0, 0
for seed in seeds:
    inst = generate(seed)
    t = time.perf_counter()
    plan = schedule(inst)
    took = time.perf_counter() - t
    errs = problems(inst, plan)
    bad += bool(errs)
    slowest = max(slowest, took)
    ratios.append(makespan(inst, plan) / lower_bound(inst))
    print(f"seed {seed:>3}  {len(inst.jobs):>3} jobs  {len(inst.machines):>2} machines  ratio {ratios[-1]:.4f}  "
          f"{took:.2f}s  {'INVALID: ' + errs[0] if errs else 'ok'}")
print(f"metric {sum(ratios) / len(ratios):.4f}  ({len(seeds)} nights, {bad} invalid, slowest {slowest:.2f}s)")
