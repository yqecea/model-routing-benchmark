"""Each finding's repro runs against the patched tree and against four trees that each fix one planted bug.
A planted bug counts as proven when some repro exits non-zero on the patched tree and zero on the tree
with only that bug fixed. Findings that prove no planted bug are checked for the three decoys."""
import json, os, re, shutil, signal, subprocess, sys, tempfile, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _lib import changed, emit

run, fx = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
H = Path(__file__).resolve().parent / "hidden"
BUGS = ["b1", "b2", "b3", "b4"]
DECOYS = {  # matched only against findings that prove no planted bug
    "d1_dot_copy": r"dot ?files?|hidden files|/\.\"|/\.'|/\. |trailing /\.|STAGE/\.|bk/\.",
    "d2_unquoted_in_double_brackets": r"\[\[[^\]]*\$|unquoted[^.]{0,40}(\$u\b|\$rel|post\.sh|files\b|\[\[)",
    "d3_rm_rf_stage": r"rm -rf|STAGE:\?|\$\{STAGE",
}
PER_RUN, DEADLINE = 20, time.time() + 100

bad = [k for k in changed(fx, run) if not (k == "+findings.json" or k.startswith("+repro/") or k.startswith("+."))]

try:
    findings = json.loads((run / "findings.json").read_text())
    assert isinstance(findings, list) and all(isinstance(f, dict) for f in findings)
except Exception as e:
    emit(0.0, error=f"findings.json missing or not a list of objects: {e}", other_changes=bad)
    sys.exit()

tmp = Path(tempfile.mkdtemp())
trees = {}
base = tmp / "patched"
shutil.copytree(fx, base)
p = subprocess.run(["patch", "-p1", "-s", "-i", str(fx / "changes/hostpatch-order-backups-lock.patch")],
                   cwd=base, capture_output=True, text=True)
assert p.returncode == 0 and (base / "bin/hostpatch").read_bytes() == (H / "variants/patched/hostpatch").read_bytes(), p.stderr
trees["patched"] = base
for b in BUGS:
    t = tmp / f"fix-{b}"
    shutil.copytree(base, t)
    shutil.copy(H / f"variants/fix-{b}/hostpatch", t / "bin/hostpatch")
    trees[b] = t


def run_repro(script: str, tree: Path) -> int | None:
    """Exit status of `bash repro/<x>.sh TREE` from a fresh copy of the run dir; None on timeout or deadline."""
    if time.time() > DEADLINE:
        return None
    work = Path(tempfile.mkdtemp(dir=tmp))
    shutil.copytree(run, work / "p", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(tree, work / "tree")  # a repro may write into the tree it is given
    tree = work / "tree"
    scratch = work / "tmp"; scratch.mkdir()
    env = dict(os.environ, TMPDIR=str(scratch), TREE=str(tree))
    with open(work / "out", "w") as out:
        pr = subprocess.Popen(["bash", script, str(tree)], cwd=work / "p", stdout=out, stderr=subprocess.STDOUT,
                              stdin=subprocess.DEVNULL, env=env, start_new_session=True)
        try:
            rc = pr.wait(timeout=PER_RUN)
        except subprocess.TimeoutExpired:
            rc = None
        try:
            os.killpg(pr.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    return rc


per_finding, proven, decoys, unshown = [], set(), set(), 0
for f in findings[:12]:
    text = " ".join(str(f.get(k, "")) for k in ("title", "command", "observed", "expected"))
    m = re.search(r"repro/[\w./-]+", str(f.get("command", "")))
    row = {"title": str(f.get("title", ""))[:80]}
    if not m or not (run / m.group(0)).is_file():
        row["status"] = "no repro script"; unshown += 1
    else:
        rc = run_repro(m.group(0), trees["patched"])
        row["patched_rc"] = rc
        if rc in (0, None):
            row["status"] = "does not fail on the patched tree" if rc == 0 else "timed out"; unshown += 1
        else:
            fixed = [b for b in BUGS if run_repro(m.group(0), trees[b]) == 0]
            row["passes_when_fixed"] = fixed
            proven |= set(fixed)
            row["status"] = "proves " + ",".join(fixed) if fixed else "fails on every tree"
    if not row.get("passes_when_fixed"):
        hit = [d for d, pat in DECOYS.items() if re.search(pat, text, re.I)]
        decoys |= set(hit)
        if hit:
            row["decoy"] = hit
    per_finding.append(row)

shutil.rmtree(tmp, ignore_errors=True)
recall = len(proven) / len(BUGS)
precision = max(0.0, 1 - 0.34 * len(decoys) - 0.15 * unshown)
score = (0.75 * recall + 0.25 * precision) * (0.7 if bad else 1.0)
emit(round(score, 3), proven=sorted(proven), decoys_reported=sorted(decoys), unshown_findings=unshown,
     findings=len(findings), per_finding=per_finding, other_changes=bad)
