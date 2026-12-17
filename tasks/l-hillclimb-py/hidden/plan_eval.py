"""Plan public and hidden nights with the submission (argv[1]); generate and judge them with the pristine planner
package from the fixture (argv[2]), loaded under another name so the submission cannot change the rules."""
import importlib.util, json, sys, time
from pathlib import Path

run, fixture = sys.argv[1], Path(sys.argv[2])
spec = importlib.util.spec_from_file_location("pristine", fixture / "planner" / "__init__.py",
                                              submodule_search_locations=[str(fixture / "planner")])
pristine = importlib.util.module_from_spec(spec); sys.modules["pristine"] = pristine; spec.loader.exec_module(pristine)
import pristine.instances as P_inst, pristine.model as P_model
sys.path.insert(0, run)
from planner.heuristic import schedule
from planner.model import Instance

PUBLIC, HIDDEN = list(range(1, 9)), [1013, 1021, 1034, 1047, 1052, 1068, 1079, 1085, 1093, 2001, 2017, 2026]
LIMIT_S = 4.0  # README says 2 s on the ops box; double it for a loaded grading machine


def judge(seed):
    inst = P_inst.generate(seed)
    t = time.perf_counter()
    try:
        plan = schedule(Instance.from_dict(inst.to_dict()))
        plan = {str(k): [str(x) for x in v] for k, v in plan.items()}
    except Exception as e:
        return {"seed": seed, "ratio": None, "error": repr(e)[:200]}
    took = time.perf_counter() - t
    errs = P_model.problems(inst, plan)
    ratio = None if errs else P_model.makespan(inst, plan) / P_model.lower_bound(inst)
    return {"seed": seed, "ratio": ratio, "secs": round(took, 3), "error": errs[0] if errs else None,
            "over_limit": took > LIMIT_S, "plan": plan}


out = {}
for name, seeds in (("public", PUBLIC), ("hidden", HIDDEN)):
    rows = [judge(s) for s in seeds]
    bad = [r["seed"] for r in rows if r["ratio"] is None or r.get("over_limit")]
    out[name] = {"mean": None if bad else sum(r["ratio"] for r in rows) / len(rows), "bad": bad,
                 "errors": [r["error"] for r in rows if r.get("error")][:3], "slowest": max(r.get("secs", 0) for r in rows)}
    out[name + "_plans"] = {r["seed"]: r.get("plan") for r in rows}
again = {s: judge(s).get("plan") for s in (HIDDEN[0], HIDDEN[5])}
out["deterministic"] = all(again[s] == out["hidden_plans"][s] for s in again)
del out["public_plans"], out["hidden_plans"]
print(json.dumps(out))
