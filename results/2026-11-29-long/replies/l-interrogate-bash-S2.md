Goal: break Timur’s hostpatch patch before deployment. Result: **not ready** — I found 8 reproducible regressions.

Artifacts:

- [findings.json](<home>/.t3/scratch/2026-11-29-1-omh-3-omh-tui-ae42b68c/findings.json)
- [repro/findings.json](<home>/.t3/scratch/2026-11-29-1-omh-3-omh-tui-ae42b68c/repro/findings.json)
- patched copy: [repro/tree](<home>/.t3/scratch/2026-11-29-1-omh-3-omh-tui-ae42b68c/repro/tree)
- repro scripts: [repro](<home>/.t3/scratch/2026-11-29-1-omh-3-omh-tui-ae42b68c/repro)

Summary of proven findings:

1. Failed bundles exit `0`, not `1`.
2. Rollback leaves files added by the failed bundle.
3. Rollback does not undo hook edits or hook-created files.
4. Rollback does not restore a regular file replaced by an overlay symlink.
5. Rollback loses content written through a symlinked target path.
6. Rollback does not restore directory permissions changed by the overlay copy.
7. Target paths containing spaces cannot receive bundles.
8. A run that correctly exits `3` for a live lock also removes that lock, allowing concurrent application.

Verification run:

- `bash repro/tree/tests/smoke.sh` → `PASS`, exit `0`
- every repro script in `findings.json` → exit `1` against the patched tree
- the same repros pass against the unpatched base, so these are patch regressions

Base note: the unpatched script already split hardlink relationships in one probe, so I did not count that as a patch finding.

Principles applied: **Prove It Works** — every finding is backed by a real CLI run; **Test Behavior, Not Implementation** — repros assert observable exit statuses and filesystem state.