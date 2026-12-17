Goal: break Timur’s hostpatch patch before deployment. Result: **6 reproduced findings; I would not ship this as-is.**

Artifacts:

- [findings.json](<home>/.t3/scratch/2026-11-29-hostpatch-92e558/hostpatch/findings.json)
- [patched tree copy](<home>/.t3/scratch/2026-11-29-hostpatch-92e558/hostpatch/repro/patched)
- [repro scripts](<home>/.t3/scratch/2026-11-29-hostpatch-92e558/hostpatch/repro)
- [verification log](<home>/.t3/scratch/2026-11-29-hostpatch-92e558/hostpatch/repro/verification.log)

Findings:

1. **Failed bundles exit 0.** The main `bundles | while` pipeline runs the loop in a subshell, so `failed=1` never reaches the final `exit "$failed"`.
2. **TARGET paths containing spaces cannot be patched.** `$STAGE` is unquoted in the staging `cp`; the path is split and the bundle never reaches TARGET.
3. **Rollback is not exact.** Files added by the bundle remain, files created by the hook remain, and hook edits to untouched files remain.
4. **Overlay symlinks are not backed up.** A symlink in `files/` can replace an existing regular file; rollback leaves the symlink behind.
5. **A blocked exit-3 run deletes the live run’s lock.** Its EXIT trap runs even though it never acquired the lock; a third run then enters concurrently.
6. **Lock acquisition itself is non-atomic.** The check-then-write pid-file sequence let two simultaneous runs both acquire the lock, run the hook, and record the same bundle twice.

Verification performed:

- `patch -p1 < changes/hostpatch-order-backups-lock.patch` — exit 0
- `(cd repro/patched && bash tests/smoke.sh)` — exit 0, printed `PASS`
- All six repro scripts against `repro/patched` — each exited 1 with the observed wrong behavior recorded in `findings.json`
- Control runs against the unpatched tree — repros exited 0 after the blocked-lock repro was made implementation-neutral
- `bash -n repro/*.sh` — exit 0
- `python3 -m json.tool findings.json` — exit 0

Principles applied: **Build the Lever** — each finding is a rerunnable script rather than a one-off observation; **Prove It Works** — every reported finding was executed against the patched artifact.