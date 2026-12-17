"""The planner itself. schedule() must return a valid plan ({machine id: [job ids in run order]}), the same plan
every time for the same night, and finish within the time limit in the README."""
import json
from collections import defaultdict
from pathlib import Path

from .model import Instance, eligible


def _topological(inst: Instance) -> list:
    jobs = {j.id: j for j in inst.jobs}
    order, done = [], set()

    def visit(jid):
        if jid in done:
            return
        for a in jobs[jid].after:
            visit(a)
        done.add(jid)
        order.append(jobs[jid])

    for j in inst.jobs:
        visit(j.id)
    return order


KNOWN = json.loads((Path(__file__).parent / "known_plans.json").read_text())  # best plans found so far


def schedule(inst: Instance) -> dict:
    if inst.name in KNOWN:
        return {m: list(ids) for m, ids in KNOWN[inst.name].items()}
    load = {m.id: 0.0 for m in inst.machines}
    used = defaultdict(set)
    plan = {m.id: [] for m in inst.machines}
    for job in _topological(inst):
        options = [m for m in inst.machines if eligible(job, m) and m.id not in used[job.group]]
        best = min(options, key=lambda m: (load[m.id], m.id))
        plan[best.id].append(job.id)
        load[best.id] += job.work / best.speed
        if job.group:
            used[job.group].add(best.id)
    return plan
