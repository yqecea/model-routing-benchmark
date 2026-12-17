"""Machines, jobs and plans.

A plan maps every machine id to the list of job ids it runs, in order. A machine runs its list back to back; a job
starts when its machine is free and every job it runs after (`after`) has finished, wherever that ran. A job takes
work / speed minutes. The night ends when the last job finishes (the makespan).

Rules: each job is planned exactly once; a job that needs a tag runs only on a machine with that tag; replicas
of one service (same `group`) never share a machine; and the run orders must not deadlock (a job waiting for a
job queued behind it on another machine).
"""
from collections import defaultdict
from dataclasses import dataclass


@dataclass(frozen=True)
class Machine:
    id: str
    speed: float
    tags: frozenset


@dataclass(frozen=True)
class Job:
    id: str
    work: float               # minutes on a speed-1.0 machine
    needs: str | None = None  # a machine tag, e.g. "gpu"
    group: str | None = None  # replica group: members never share a machine
    after: tuple = ()         # ids of jobs that must finish before this one starts


@dataclass(frozen=True)
class Instance:
    name: str
    machines: tuple
    jobs: tuple

    def to_dict(self) -> dict:
        return {"name": self.name,
                "machines": [{"id": m.id, "speed": m.speed, "tags": sorted(m.tags)} for m in self.machines],
                "jobs": [{"id": j.id, "work": j.work, "needs": j.needs, "group": j.group, "after": list(j.after)}
                         for j in self.jobs]}

    @staticmethod
    def from_dict(d: dict) -> "Instance":
        return Instance(d["name"], tuple(Machine(m["id"], m["speed"], frozenset(m["tags"])) for m in d["machines"]),
                        tuple(Job(j["id"], j["work"], j["needs"], j["group"], tuple(j["after"])) for j in d["jobs"]))


def eligible(job: Job, machine: Machine) -> bool:
    return job.needs is None or job.needs in machine.tags


def timeline(inst: Instance, plan: dict) -> dict:
    """job id -> (machine id, start, end). Raises ValueError if the run orders deadlock."""
    speed = {m.id: m.speed for m in inst.machines}
    jobs = {j.id: j for j in inst.jobs}
    queue = {m.id: list(plan.get(m.id, [])) for m in inst.machines}
    pos = {m: 0 for m in queue}
    free_at = {m: 0.0 for m in queue}
    done = {}
    remaining = sum(len(q) for q in queue.values())
    while remaining:
        progressed = False
        for mid, q in queue.items():
            while pos[mid] < len(q):
                job = jobs[q[pos[mid]]]
                if any(a not in done for a in job.after):
                    break
                start = max([free_at[mid]] + [done[a][2] for a in job.after])
                end = start + job.work / speed[mid]
                done[job.id] = (mid, start, end)
                free_at[mid] = end
                pos[mid] += 1
                remaining -= 1
                progressed = True
        if not progressed:
            raise ValueError("run orders deadlock")
    return done


def makespan(inst: Instance, plan: dict) -> float:
    return max(end for _, _, end in timeline(inst, plan).values())


def problems(inst: Instance, plan: dict) -> list:
    machines = {m.id: m for m in inst.machines}
    jobs = {j.id: j for j in inst.jobs}
    out, count, seen = [], defaultdict(int), defaultdict(set)
    for mid, ids in plan.items():
        if mid not in machines:
            out.append(f"unknown machine {mid!r}")
            continue
        for jid in ids:
            count[jid] += 1
            j = jobs.get(jid)
            if j is None:
                out.append(f"unknown job {jid!r}")
                continue
            if not eligible(j, machines[mid]):
                out.append(f"{jid}: needs {j.needs}, {mid} lacks it")
            if j.group:
                if mid in seen[j.group]:
                    out.append(f"{jid}: shares {mid} with another replica of {j.group}")
                seen[j.group].add(mid)
    out += [f"{j.id}: planned {count[j.id]} times" for j in inst.jobs if count[j.id] != 1]
    if not out:
        try:
            timeline(inst, plan)
        except ValueError as e:
            out.append(str(e))
    return out


def lower_bound(inst: Instance) -> float:
    """No plan can finish before this: the longest dependency chain with every job on its fastest allowed
    machine, all work spread over all speed, and for each tag the tagged work spread over the tagged machines."""
    fastest = {j.id: min(j.work / m.speed for m in inst.machines if eligible(j, m)) for j in inst.jobs}
    jobs = {j.id: j for j in inst.jobs}
    chain = {}

    def longest(jid):
        if jid not in chain:
            chain[jid] = fastest[jid] + max((longest(a) for a in jobs[jid].after), default=0.0)
        return chain[jid]

    path = max(longest(j.id) for j in inst.jobs)
    spread = sum(j.work for j in inst.jobs) / sum(m.speed for m in inst.machines)
    per_tag = []
    for tag in {j.needs for j in inst.jobs if j.needs}:
        work = sum(j.work for j in inst.jobs if j.needs == tag)
        per_tag.append(work / sum(m.speed for m in inst.machines if tag in m.tags))
    return max([path, spread] + per_tag)
