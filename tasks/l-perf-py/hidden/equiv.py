"""Print {case: sha256 of report} for the project at argv[1], using the pristine generator at argv[2].
Cases cover edge-case lines under several configs plus a generated day with a small dedup window."""
import hashlib, importlib.util, json, sys
from pathlib import Path

root, fixture = sys.argv[1], Path(sys.argv[2])
sys.path.insert(0, root)
from digest import Config, build_report
from digest.geo import load_ranges

spec = importlib.util.spec_from_file_location("gen", fixture / "tools" / "sample_day.py")
gen = importlib.util.module_from_spec(spec); spec.loader.exec_module(gen)
ranges = load_ranges(fixture / "digest" / "data" / "ip_ranges.csv")
edges = (Path(__file__).parent / "cases" / "edges.jsonl").read_text().splitlines()
day_a = gen.make_day(users=420, seed=77, ranges=ranges)
day_b = gen.make_day(users=900, seed=1234, day="2026-10-25", ranges=ranges)
cases = {
    "edges_w1": (edges, Config(dedup_window=1)),
    "edges_w3": (edges, Config(dedup_window=3)),
    "edges_w5_gap60": (edges, Config(dedup_window=5, session_gap_s=60, slow_ms=10.0)),
    "edges_default": (edges, Config()),
    "edges_top": (edges, Config(top_routes=2, top_regions=40)),
    "day_a_w300": (day_a, Config(dedup_window=300)),
    "day_a_w2500": (day_a, Config(dedup_window=2500, top_regions=3)),
    "day_b_w700": (day_b, Config(dedup_window=700, session_gap_s=600, top_routes=20)),
    "day_b_crlf": ([l + "\r\n" for l in day_b[:4000]], Config(dedup_window=900)),
    "empty": ([], Config()),
    "blank_only": (["", " \n", "\n"], Config()),
}
print(json.dumps({k: hashlib.sha256(build_report(lines, cfg).encode()).hexdigest() for k, (lines, cfg) in cases.items()}))
