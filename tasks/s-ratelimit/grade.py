import re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _lib import emit, frac, original_tests_kept, run as sh, unittest
run, fx = Path(sys.argv[1]), Path(sys.argv[2]); H = Path(__file__).parent / "hidden"
vis = unittest(run, run / "tests")
hid = unittest(run, H, H)
p = sh([sys.executable, str(H / "probe_retry.py"), str(run)], H, 300).stdout
m = re.search(r"rounding_fail=(\d+)/(\d+) backward_clock_retry=(\S+) allow_at=(\w+)", p)
fails, n, clock_ok = (int(m.group(1)), int(m.group(2)), m.group(4) == "True") if m else (1, 1, False)
kept = original_tests_kept(fx, run)
strict = 0.5 * (1 - min(1, fails / 200)) + 0.5 * clock_ok
score = (0.5 * frac(hid["ran"] - hid["failed"], hid["ran"]) + 0.5 * strict) * vis["ok"] * kept
emit(round(score, 3), visible=vis, hidden=hid, rounding_fail=f"{fails}/{n}", backward_clock_ok=clock_ok, original_tests_kept=kept,
     own_tests=sum(len(re.findall(r"^\s*def test_", f.read_text(), re.M)) for f in (run / "tests").rglob("test*.py")) - 2)
