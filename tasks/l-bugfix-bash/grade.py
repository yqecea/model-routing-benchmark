"""Replays retention scenarios against bin/prune-backups.sh in temp folders and compares the survivors
with an independent model of the README policy (hidden/oracle.py). Pure bash + coreutils, a few seconds."""
import subprocess, sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).parent / "hidden"))
from _lib import emit, frac, original_tests_kept, run as sh
from oracle import expected_kept, scenarios

run, fx = Path(sys.argv[1]), Path(sys.argv[2])
script = run / "bin" / "prune-backups.sh"


def replay(files, now, pol, dry=False):
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp) / "backups"; d.mkdir()
        for n in files:
            (d / n).write_text(n)
        args = ["bash", str(script), "--now", str(int(now.timestamp()))]
        for k, v in pol.items():
            args += [f"--keep-{k}", str(v)]
        try:
            r = subprocess.run(args + (["--dry-run"] if dry else []) + [str(d)], capture_output=True, text=True, timeout=90)
        except subprocess.TimeoutExpired:
            return None, None
        return {p.name for p in d.iterdir() if not p.name.startswith(".")}, r


results = {}
for name, (files, now, pol) in scenarios().items():
    want = expected_kept(files, now, pol)
    got, r = replay(files, now, pol)
    ok = got is not None and r.returncode == 0 and got == want and "too great for base" not in r.stderr
    if ok and name == "mixed-folder":  # names that are not real dates are kept and reported
        ok = all(b in r.stderr for b in ("db-20260230-120000.tar.gz", "db-20261301-000000.tar.gz"))
    results[name] = ok if got is None or ok else {"ok": False, "rc": r.returncode,
                                                  "wrongly_deleted": sorted(want - got)[:4], "wrongly_kept": sorted(got - want)[:4],
                                                  "stderr": r.stderr[-160:]}
files, now, pol = scenarios()["long-history"]
got, r = replay(files, now, pol, dry=True)
said = {l.split()[-1] for l in (r.stdout if r else "").splitlines() if l.startswith("would delete ")}
results["dry-run"] = got == set(files) and said == set(files) - expected_kept(files, now, pol)

passed = sum(v is True for v in results.values())
v = sh(["bash", str(run / "tests" / "run-tests.sh")], run, 120)
vis_ok = v.returncode == 0 and " passed, 0 failed" in v.stdout
kept = original_tests_kept(fx, run)
emit(round(frac(passed, len(results)) * vis_ok * kept, 3), scenarios_passed=f"{passed}/{len(results)}", scenarios=results,
     visible_ok=vis_ok, visible_tail=v.stdout.strip().splitlines()[-1:] , original_tests_kept=kept)
