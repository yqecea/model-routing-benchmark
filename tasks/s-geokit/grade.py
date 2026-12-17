"""Read-only task: the objective part is only 'changed nothing'; the answer is graded by the judge against hidden/."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _lib import changed, emit
run, fx = Path(sys.argv[1]), Path(sys.argv[2])
bad = [k for k in changed(fx, run) if not k.startswith("+.")]
emit(0.0 if bad else None, read_only_violated=bad)
