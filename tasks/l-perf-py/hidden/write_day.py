"""Write the hidden timing day with the pristine generator (argv[1] = fixture dir) to argv[2]. Generation only."""
import importlib.util, sys
from pathlib import Path
fixture = Path(sys.argv[1])
sys.path.insert(0, str(fixture))
spec = importlib.util.spec_from_file_location("gen", fixture / "tools" / "sample_day.py")
gen = importlib.util.module_from_spec(spec); spec.loader.exec_module(gen)
lines = gen.make_day(users=8800, seed=90210, day="2026-06-02", ranges=gen.load_ranges(fixture / "digest" / "data" / "ip_ranges.csv"))
Path(sys.argv[2]).write_text("\n".join(lines) + "\n", encoding="utf-8")
print(len(lines))
