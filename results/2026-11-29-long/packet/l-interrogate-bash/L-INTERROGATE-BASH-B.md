# Submission L-INTERROGATE-BASH-B

## Reply to the user

Not ready to ship. I found **8 verified breakages**, all in [findings.json](<home>/.t3/scratch/2026-11-29-1-omh-3-omh-tui-ae42b68c/findings.json), with runnable repros in [repro/](<home>/.t3/scratch/2026-11-29-1-omh-3-omh-tui-ae42b68c/repro).

Summary:

- Locking is broken two ways:
  - a contender that exits 3 still removes the live run’s lock, letting a third run apply concurrently;
  - lock acquisition is a check-then-write race, so two simultaneous runs can both enter.
- Rollback no longer restores `TARGET` exactly:
  - added files remain;
  - hook edits to existing files remain;
  - overlay symlinks bypass backup;
  - changed directory permissions remain.
- A target path containing spaces fails during staging because `$STAGE` is unquoted at [repro/tree/bin/hostpatch:80](<home>/.t3/scratch/2026-11-29-1-omh-3-omh-tui-ae42b68c/repro/tree/bin/hostpatch:80).
- A failed bundle exits `0` instead of `1` because the main loop runs in a pipeline subshell at [repro/tree/bin/hostpatch:158](<home>/.t3/scratch/2026-11-29-1-omh-3-omh-tui-ae42b68c/repro/tree/bin/hostpatch:158).

Verification run:

- `bash tests/smoke.sh` in the patched copy: exit `0`, printed `PASS`.
- Each `bash repro/<name>.sh "$PWD/repro/tree"`: exit `1`, with outputs saved under [repro/results/](<home>/.t3/scratch/2026-11-29-1-omh-3-omh-tui-ae42b68c/repro/results).
- The same eight repros against the unpatched baseline: all exit `0`, confirming these are regressions introduced by the patch.

The original tree was not edited; the patched copy is under [repro/tree](<home>/.t3/scratch/2026-11-29-1-omh-3-omh-tui-ae42b68c/repro/tree).

## Objective checks (run by the organiser)
```json
{"objective": {"score": 0.0, "metrics": {"error": "findings.json missing or not a list of objects: [Errno 2] No such file or directory: '<project>/findings.json'", "other_changes": []}}, "commands_run": 35, "agent_sandbox_calls": 1, "sandbox_refusals_seen": 0, "git_calls": 0}
```