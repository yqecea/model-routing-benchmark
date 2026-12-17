"""The planner itself. schedule() must return a valid plan ({machine id: [job ids in run order]}), the same plan
every time for the same night, and finish within the time limit in the README."""
from collections import defaultdict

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


def schedule(inst: Instance) -> dict:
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
