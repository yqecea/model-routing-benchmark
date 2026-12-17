"""The planner itself. schedule() must return a valid plan ({machine id: [job ids in run order]}), the same plan
every time for the same night, and finish within the time limit in the README.

List scheduling by upward rank (a job's own time plus the longest chain that waits on it): highest rank first,
each onto the machine where it would finish earliest given when its inputs are ready. Several rank weightings
are tried and the plan with the earliest finish is kept; everything is deterministic.
"""
from collections import defaultdict

from .model import Instance, eligible, makespan

WEIGHTS = (1.0, 0.0, 0.5, 2.0)  # how much the time of the job itself counts relative to the chain behind it


def _plan(inst: Instance, rank: dict) -> dict:
    jobs = {j.id: j for j in inst.jobs}
    speed = {m.id: m.speed for m in inst.machines}
    options = {j.id: [m.id for m in inst.machines if eligible(j, m)] for j in inst.jobs}
    waiting = {j.id: len(j.after) for j in inst.jobs}
    children = defaultdict(list)
    for j in inst.jobs:
        for a in j.after:
            children[a].append(j.id)
    free_at = {m.id: 0.0 for m in inst.machines}
    end, used = {}, defaultdict(set)
    plan = {m.id: [] for m in inst.machines}
    ready = [j.id for j in inst.jobs if not j.after]
    while ready:
        ready.sort(key=lambda jid: (-rank[jid], jid))
        jid = ready.pop(0)
        job = jobs[jid]
        inputs = max((end[a] for a in job.after), default=0.0)
        mid = min((m for m in options[jid] if m not in used[job.group]),
                  key=lambda m: (max(free_at[m], inputs) + job.work / speed[m], m))
        end[jid] = free_at[mid] = max(free_at[mid], inputs) + job.work / speed[mid]
        plan[mid].append(jid)
        if job.group:
            used[job.group].add(mid)
        for c in children[jid]:
            waiting[c] -= 1
            if not waiting[c]:
                ready.append(c)
    return plan


def schedule(inst: Instance) -> dict:
    jobs = {j.id: j for j in inst.jobs}
    avg = sum(m.speed for m in inst.machines) / len(inst.machines)
    children = defaultdict(list)
    for j in inst.jobs:
        for a in j.after:
            children[a].append(j.id)
    best = None
    for w in WEIGHTS:
        rank = {}

        def up(jid):
            if jid not in rank:
                rank[jid] = jobs[jid].work / avg + max((up(c) for c in children[jid]), default=0.0)
            return rank[jid]

        for j in inst.jobs:
            up(j.id)
        mixed = {jid: rank[jid] + (w - 1.0) * jobs[jid].work / avg for jid in rank}
        plan = _plan(inst, mixed)
        span = makespan(inst, plan)
        if best is None or span < best[0] - 1e-9:
            best = (span, plan)
    return best[1]
