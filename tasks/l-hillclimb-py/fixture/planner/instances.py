"""Production-shaped nights: 10-16 machines of mixed speed and tags; 30-45 ETL pipelines of 2-9 steps where a
step waits for one or two earlier steps of its pipeline; standalone jobs with a long tail of big ones; jobs
needing gpu/highmem/ssd machines; replica groups that must be spread out. generate(seed) is deterministic."""
import random

from .model import Instance, Job, Machine


def generate(seed: int) -> Instance:
    rnd = random.Random(seed)
    machines = []
    for i in range(rnd.randint(10, 16)):
        tags = {t for t, p in (("gpu", 0.25), ("highmem", 0.35), ("ssd", 0.5)) if rnd.random() < p}
        machines.append([f"m{i:02d}", rnd.choice([0.75, 1.0, 1.0, 1.0, 1.5, 2.0]), tags])
    for tag, need in (("gpu", 3), ("highmem", 4), ("ssd", 4)):
        for m in rnd.sample(machines, len(machines)):
            if sum(tag in x[2] for x in machines) >= need:
                break
            m[2].add(tag)
    machines = tuple(Machine(i, s, frozenset(t)) for i, s, t in machines)

    def needs():
        r = rnd.random()
        return "gpu" if r < 0.10 else "highmem" if r < 0.25 else "ssd" if r < 0.35 else None

    def work(big=0.04):
        return round(rnd.lognormvariate(4.6, 0.4) if rnd.random() < big else rnd.lognormvariate(2.9, 0.8), 1)

    jobs = []
    for p in range(rnd.randint(30, 45)):
        steps = []
        for s in range(rnd.randint(2, 9)):
            after = tuple(sorted(set(rnd.sample(steps, min(len(steps), rnd.choice([1, 1, 1, 2])))))) if steps else ()
            jid = f"p{p:02d}s{s}"
            jobs.append(Job(jid, work(0.06), needs(), None, after))
            steps.append(jid)
    k = 0
    while k < rnd.randint(40, 80):
        w, nd = work(), needs()
        if rnd.random() < 0.12:
            room = sum(nd is None or nd in m.tags for m in machines)
            for r in range(min(rnd.randint(2, 4), room)):
                jobs.append(Job(f"r{k:03d}x{r}", w, nd, f"svc{k:03d}"))
        else:
            jobs.append(Job(f"j{k:03d}", w, nd))
        k += 1
    rnd.shuffle(jobs)
    return Instance(f"night-{seed}", machines, tuple(jobs))
