"""Time one build_report over the day file for the project at argv[1]. Prints {"secs", "sha"} as JSON."""
import hashlib, json, sys, time
sys.path.insert(0, sys.argv[1])
from digest import build_report
lines = open(sys.argv[2], encoding="utf-8").read().splitlines()
t = time.perf_counter()
report = build_report(lines)
secs = time.perf_counter() - t
print(json.dumps({"secs": round(secs, 4), "sha": hashlib.sha256(report.encode()).hexdigest()}))
