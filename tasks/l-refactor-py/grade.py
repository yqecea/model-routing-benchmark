"""Characterization (public api vs the shipped fixture over a config grid), legacy API gone, reader load."""
import ast, json, re, subprocess, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _lib import emit, frac, original_tests_kept, unittest
run, fx = Path(sys.argv[1]), Path(sys.argv[2]); H = Path(__file__).parent / "hidden"


def probe(root):
    try:
        r = subprocess.run([sys.executable, "-I", str(H / "probe.py"), str(root)], capture_output=True, text=True, timeout=120)
        return json.loads(r.stdout.strip().splitlines()[-1])
    except Exception:
        return {}


def load(root):
    """Code lines and branch points in the package: what a reader has to hold."""
    lines = branches = 0
    for f in sorted((root / "fulfil").rglob("*.py")):
        src = f.read_text()
        lines += sum(1 for l in src.splitlines() if l.strip() and not l.strip().startswith("#"))
        try:
            branches += sum(isinstance(n, (ast.If, ast.IfExp, ast.BoolOp, ast.Try, ast.For, ast.While, ast.comprehension))
                            for n in ast.walk(ast.parse(src)))
        except SyntaxError:
            pass
    return lines, branches


want, got = probe(fx), probe(run)
def agrees(k, v, g):
    if k.startswith("invalid/") and not (isinstance(v, dict) and "error" in v):
        return g == v or g == {"error": "ConfigError"}  # failing earlier on a broken config is allowed
    return g == v


diffs = [k for k, v in want.items() if not agrees(k, v, got.get(k, "absent"))]
same = len(want) - len(diffs)
char = frac(same, len(want))
diffs = diffs[:6]

legacy = run / "fulfil" / "legacy_config.py"
pkg = [p for p in run.rglob("*.py") if "__pycache__" not in p.parts]
leftover = [str(p.relative_to(run)) for p in pkg if p != legacy and re.search(r"\b(cfg_get|legacy_config)\b", p.read_text())]
DOTTED = re.compile(r"""["'](warehouse|pricing|tax|discounts|shipping|carriers|packing|inventory|labels|notify|retry|returns)\.[a-z_]+["']""")
stringly = [str(p.relative_to(run)) for p in pkg if "fulfil" in p.parts and DOTTED.search(p.read_text())]
legacy_gone = (not legacy.exists() or not legacy.read_text().strip()) and not leftover and not stringly
MODULES = ("pricing", "discounts", "tax", "labels", "packing", "inventory", "notify", "retry", "returns")
migrated = frac(sum((run / "fulfil" / f"{m}.py").exists() and not re.search(r"\bcfg_get\b|legacy_config",
                    (run / "fulfil" / f"{m}.py").read_text()) for m in MODULES), len(MODULES))

(fl, fb), (rl, rb) = load(fx), load(run)
# the fixture carries both config systems; finishing the move should leave less to read, not more
load_score = max(0.0, min(1.0, (1.25 - rl / fl) / 0.25))

vis = unittest(run, run / "tests", timeout=120)
kept = original_tests_kept(fx, run)
score = char * (0.5 * migrated + 0.3 * legacy_gone + 0.2 * load_score) * vis["ok"] * kept
emit(round(score, 3), characterization=f"{same}/{len(want)}", migrated=migrated, first_diffs=diffs, legacy_gone=legacy_gone,
     legacy_leftovers=leftover, stringly_keys=stringly, code_lines=f"{rl} vs fixture {fl}", branches=f"{rb} vs fixture {fb}",
     load_score=round(load_score, 3), visible=vis, original_tests_kept=kept)
