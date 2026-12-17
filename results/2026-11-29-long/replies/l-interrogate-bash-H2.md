Do not ship [changes/hostpatch-order-backups-lock.patch](file://<home>/.t3/scratch/2026-11-29-hostpatch-4464f2/hostpatch/changes/hostpatch-order-backups-lock.patch) to the servers yet. Although [tests/smoke.sh](file://<home>/.t3/scratch/2026-11-29-hostpatch-4464f2/hostpatch/repro/patched/tests/smoke.sh) passes on the patched copy at [repro/patched](file://<home>/.t3/scratch/2026-11-29-hostpatch-4464f2/hostpatch/repro/patched), I reproduced **9 breaking regressions** against the requirements in [README.md](file://<home>/.t3/scratch/2026-11-29-hostpatch-4464f2/hostpatch/README.md).

All repro scripts are under [repro/](file://<home>/.t3/scratch/2026-11-29-hostpatch-4464f2/hostpatch/repro) (all exit `1` on [repro/patched](file://<home>/.t3/scratch/2026-11-29-hostpatch-4464f2/hostpatch/repro/patched) and `0` on the unpatched tree), and structured results are saved in [findings.json](file://<home>/.t3/scratch/2026-11-29-hostpatch-4464f2/hostpatch/findings.json).

### Findings

1. **Failing bundle exits 0 instead of 1 because `failed=1` is lost in pipeline subshell**
   - **Command:** `bash repro/exit-zero-on-failure.sh repro/patched` ([exit-zero-on-failure.sh](file://<home>/.t3/scratch/2026-11-29-hostpatch-4464f2/hostpatch/repro/exit-zero-on-failure.sh))
   - **Observed:** `exit_code=0` (`bundles | while` runs `failed=1` in a subshell; parent exits `0`).
   - **Expected:** Exit status `1` when a bundle fails and is rolled back.

2. **`TARGET` containing spaces fails every bundle with `files/` due to unquoted `$STAGE/`**
   - **Command:** `bash repro/target-with-spaces.sh repro/patched` ([target-with-spaces.sh](file://<home>/.t3/scratch/2026-11-29-hostpatch-4464f2/hostpatch/repro/target-with-spaces.sh))
   - **Observed:** `cp: target 'Files/portal/.hostpatch/stage/': No such file or directory`, `hello.txt exists: no`, `exit_code=0`.
   - **Expected:** Applies the bundle cleanly when `TARGET` contains spaces.

3. **Second run exiting 3 deletes the live run's lock file via pre-check `EXIT` trap**
   - **Command:** `bash repro/exit3-deletes-live-lock.sh repro/patched` ([exit3-deletes-live-lock.sh](file://<home>/.t3/scratch/2026-11-29-hostpatch-4464f2/hostpatch/repro/exit3-deletes-live-lock.sh))
   - **Observed:** `run2_exit=3`, then `$STATE/lock` disappears (`No such file or directory`), and a third concurrent run executes `001-slow` (`run3_exit=0`, `ran_count=2`).
   - **Expected:** `run2` exits `3` without touching the live lock or stage directory, and `run3` also exits `3` with `ran_count=1`.

4. **Non-atomic PID lock check-and-write allows concurrent runs (TOCTOU race)**
   - **Command:** `bash repro/lock-toctou-race.sh repro/patched` ([lock-toctou-race.sh](file://<home>/.t3/scratch/2026-11-29-hostpatch-4464f2/hostpatch/repro/lock-toctou-race.sh))
   - **Observed:** `round=1 concurrent_runs=2` (multiple simultaneous invocations entered `post.sh` together).
   - **Expected:** Only one run acquires the lock; concurrent runs exit `3`.

5. **Rollback leaves newly added files and directories in `TARGET`**
   - **Command:** `bash repro/rollback-keeps-added-files.sh repro/patched` ([rollback-keeps-added-files.sh](file://<home>/.t3/scratch/2026-11-29-hostpatch-4464f2/hostpatch/repro/rollback-keeps-added-files.sh))
   - **Observed:** `conf/new.ini exists: yes`, `newdir exists: yes` after `001-add` failed and rolled back.
   - **Expected:** Files and directories added by a failed bundle are removed on rollback.

6. **Rollback does not undo modifications, creations, or deletions made by `post.sh`**
   - **Command:** `bash repro/rollback-keeps-hook-changes.sh repro/patched` ([rollback-keeps-hook-changes.sh](file://<home>/.t3/scratch/2026-11-29-hostpatch-4464f2/hostpatch/repro/rollback-keeps-hook-changes.sh))
   - **Observed:** `other.ini=corrupted`, `gone.ini exists=no`, `hook_created.txt exists=yes` after `post.sh` exited `1`.
   - **Expected:** Whatever `post.sh` modified, created, or deleted in `TARGET` is undone on rollback.

7. **`backup_files` uses `find -type f` and skips symlinks in `files/`, losing overwritten symlinks on rollback**
   - **Command:** `bash repro/rollback-skips-symlinks.sh repro/patched` ([rollback-skips-symlinks.sh](file://<home>/.t3/scratch/2026-11-29-hostpatch-4464f2/hostpatch/repro/rollback-skips-symlinks.sh))
   - **Observed:** `link -> real_b` after rollback.
   - **Expected:** Overwritten symlinks are restored to their original target (`real_a`).

8. **Rollback fails with `Permission denied` when restoring over a read-only (`0444`) file installed by the bundle**
   - **Command:** `bash repro/rollback-fails-on-readonly.sh repro/patched` ([rollback-fails-on-readonly.sh](file://<home>/.t3/scratch/2026-11-29-hostpatch-4464f2/hostpatch/repro/rollback-fails-on-readonly.sh))
   - **Observed:** `cp: cannot create regular file '.../ro.txt': Permission denied` and `ro.txt=new` after rollback.
   - **Expected:** `ro.txt` is restored to `old`.

9. **`post.sh` reading stdin consumes remaining bundle paths from the `bundles | while` pipe**
   - **Command:** `bash repro/hook-stdin-skips-next-bundle.sh repro/patched` ([hook-stdin-skips-next-bundle.sh](file://<home>/.t3/scratch/2026-11-29-hostpatch-4464f2/hostpatch/repro/hook-stdin-skips-next-bundle.sh))
   - **Observed:** `two exists: no`, and `.hostpatch/applied` only contains `001-first` (`002-second` was silently skipped).
   - **Expected:** `002-second` is still applied after `001-first/post.sh` reads from stdin.