"""Equivalence against the original on random inputs, then the 20k timing."""
import json
import random
import sys
import time

sys.path.insert(0, sys.argv[1])
sys.path.insert(1, sys.argv[2])
from crm_dedupe import merge_customers
from reference_merge import merge_customers as reference
import bench

rnd = random.Random(11)
mismatches = 0
for trial in range(60):
    n = rnd.randrange(1, 90)
    recs = []
    for i in range(n):
        k = rnd.randrange(max(1, n // 4))
        recs.append({"id": i,
                     "email": rnd.choice([None, "", " ", f"P{k}@Q.io", f" p{k}@q.io", f"z{k}@q.io"]),
                     "phone": rnd.choice([None, "", "--", f"+7 {k:02d}", f"7({k:02d})", f"9{k}"])})
    rnd.shuffle(recs)
    if merge_customers(recs) != reference(recs):
        mismatches += 1
big = bench.make(20000, seed=3)
t = time.perf_counter()
out = merge_customers(big)
secs = time.perf_counter() - t
mid = bench.make(1500, seed=5)
same_mid = merge_customers(mid) == reference(mid)
print(json.dumps({"mismatches": mismatches, "same_1500": same_mid, "secs_20k": round(secs, 3), "groups_20k": len(out)}))
