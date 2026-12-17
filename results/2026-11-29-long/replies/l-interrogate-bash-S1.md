I’ll apply the patch only to a copy under `repro/`, then build executable repro scripts and run each against that copy before recording any finding.

Review complete. I applied the patch to a clean copy at [repro/tree](<home>/.t3/scratch/2026-11-29-1-omh-3-omh-tui-ae42b68c/repro/tree) and did not modify the original tree.

Artifacts:

- Findings JSON: [repro/findings.json](<home>/.t3/scratch/2026-11-29-1-omh-3-omh-tui-ae42b68c/repro/findings.json)
- Repro scripts: [repro/](<home>/.t3/scratch/2026-11-29-1-omh-3-omh-tui-ae42b68c/repro)
- Captured outputs: [repro/results](<home>/.t3/scratch/2026-11-29-1-omh-3-omh-tui-ae42b68c/repro/results)

`bash repro/tree/tests/smoke.sh` prints `PASS`, but all six repro scripts exit `1` against the patched copy:

1. **Failed bundle exits 0** — `failed=1` is set inside the `bundles | while` pipeline subshell, so the final `exit "$failed"` still returns success.
2. **Rollback leaves added files behind** — the backup records only pre-existing overwritten files, not their prior absence.
3. **Rollback does not undo hook changes** — hook edits to files outside the overlay and files created by the hook survive rollback.
4. **Overlay symlinks defeat rollback** — a regular target file replaced by a symlink from the overlay is not backed up or restored.
5. **Target paths containing spaces fail** — `$STAGE` is unquoted in the staging `cp`, splitting paths such as `/srv/Client Files/portal`.
6. **A contender removes the active lock** — the EXIT trap runs even when the process exits 3 because another run owns the lock; a third run then enters and the same hook runs concurrently twice.

The exact command, observed output, and required output for each are in [findings.json](<home>/.t3/scratch/2026-11-29-1-omh-3-omh-tui-ae42b68c/repro/findings.json).