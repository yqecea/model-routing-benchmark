#!/bin/bash
# Measure original/reference on the hidden timing day under agent-sandbox, then set BASELINE_RATIO in grade.py.
# Run when MemAvailable >= 4896 MiB (exit 75 = not enough memory yet; retry later). Takes about 1-2 minutes.
set -euo pipefail
T=$(cd "$(dirname "$0")" && pwd)
W=$(mktemp -d)
trap 'rm -rf "$W"' EXIT
cp -r "$T/fixture" "$W/ref" && cp -r "$T/reference/." "$W/ref/"
python3 "$T/hidden/write_day.py" "$T/fixture" "$W/day.jsonl"
agent-sandbox --memory 640 --seconds 420 local python3 "$T/hidden/timing.py" "$T/fixture" "$W/ref" "$W/day.jsonl" | tee "$W/t.json"
python3 - "$W/t.json" <<'PY'
import json, sys
t = json.loads(open(sys.argv[1]).read().strip().splitlines()[-1])
assert t["same_report"], "original and reference reports differ: fix reference/ before calibrating"
print(f"set BASELINE_RATIO = {t['cand_secs'] / t['ref_secs']:.1f} in grade.py "
      f"(original {t['cand_secs']}s, reference median {t['ref_secs']}s, runs {t['ref_runs']})")
PY
echo "then: cd $T/../.. && python3 bin/selfcheck.py l-perf-py l-hillclimb-py"
