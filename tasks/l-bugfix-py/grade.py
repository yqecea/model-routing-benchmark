import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _lib import emit, frac, original_tests_kept, unittest
run, fx = Path(sys.argv[1]), Path(sys.argv[2]); H = Path(__file__).parent / "hidden"
vis, hid = unittest(run, run / "tests", timeout=120), unittest(run, H, H, timeout=120)
kept = original_tests_kept(fx, run)
emit(round(frac(hid["ran"] - hid["failed"], hid["ran"]) * vis["ok"] * kept, 3), visible=vis, hidden=hid, original_tests_kept=kept)
