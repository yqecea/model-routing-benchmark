Do not ship [hostpatch-order-backups-lock.patch](<home>/.t3/scratch/2026-11-29-hostpatch-e8aaa6/hostpatch/changes/hostpatch-order-backups-lock.patch) yet: while [smoke.sh](<home>/.t3/scratch/2026-11-29-hostpatch-e8aaa6/hostpatch/repro/patched/tests/smoke.sh) passes on the patched copy under [repro/patched](<home>/.t3/scratch/2026-11-29-hostpatch-e8aaa6/hostpatch/repro/patched), 8 regressions against [README.md](<home>/.t3/scratch/2026-11-29-hostpatch-e8aaa6/hostpatch/README.md) reproduce cleanly (all 8 pass on the unpatched base tree).

Saved all findings in [findings.json](<home>/.t3/scratch/2026-11-29-hostpatch-e8aaa6/hostpatch/findings.json) and repro scripts under [repro](<home>/.t3/scratch/2026-11-29-hostpatch-e8aaa6/hostpatch/repro):

1. **Failed bundle exits 0 instead of 1 because main loop runs in a pipeline subshell**
   - Command: `bash repro/exit-code-on-failure.sh repro/patched` ([exit-code-on-failure.sh](<home>/.t3/scratch/2026-11-29-hostpatch-e8aaa6/hostpatch/repro/exit-code-on-failure.sh))
   - Observed: prints `hostpatch: 001-bad failed and was rolled back; later bundles not attempted`, then `exit_code=0`.
   - Expected: exits `1` when a bundle fails and rolls back.

2. **Staging fails when TARGET contains spaces due to unquoted `$STAGE/`**
   - Command: `bash repro/target-with-spaces.sh repro/patched` ([target-with-spaces.sh](<home>/.t3/scratch/2026-11-29-hostpatch-e8aaa6/hostpatch/repro/target-with-spaces.sh))
   - Observed: `cp: target 'Files/portal/.hostpatch/stage/': No such file or directory`, `hello.txt_exists=no`.
   - Expected: applies cleanly to paths containing spaces and exits `0`.

3. **Contending run exiting 3 deletes the live run's lock file and stage directory**
   - Command: `bash repro/lock-clobbered-on-exit3.sh repro/patched` ([lock-clobbered-on-exit3.sh](<home>/.t3/scratch/2026-11-29-hostpatch-e8aaa6/hostpatch/repro/lock-clobbered-on-exit3.sh))
   - Observed: `run2_exit=3`, `lock_before_run2=yes lock_after_run2=no`, `run3_exit=0`, `concurrent_post_sh_executions=2`.
   - Expected: Run 2 exits `3` without removing Run 1's lock (`lock_after_run2=yes`), and Run 3 exits `3` with `concurrent_post_sh_executions=1`.

4. **Non-atomic PID lock check-and-write allows concurrent runs to race past the lock**
   - Command: `bash repro/lock-toctou-race.sh repro/patched` ([lock-toctou-race.sh](<home>/.t3/scratch/2026-11-29-hostpatch-e8aaa6/hostpatch/repro/lock-toctou-race.sh))
   - Observed: `iter=2 e1=0 e2=0 post_sh_executions=2`.
   - Expected: only one concurrent run acquires the lock (`0`) while the other exits `3`.

5. **Rollback leaves files and directories newly added by `files/` in TARGET**
   - Command: `bash repro/rollback-keeps-added-files.sh repro/patched` ([rollback-keeps-added-files.sh](<home>/.t3/scratch/2026-11-29-hostpatch-e8aaa6/hostpatch/repro/rollback-keeps-added-files.sh))
   - Observed: `conf/added.ini_exists=yes newdir/item.txt_exists=yes`.
   - Expected: `conf/added.ini_exists=no newdir/item.txt_exists=no`.

6. **Rollback does not undo modifications, deletions, or creations made by `post.sh`**
   - Command: `bash repro/rollback-skips-hook-changes.sh repro/patched` ([rollback-skips-hook-changes.sh](<home>/.t3/scratch/2026-11-29-hostpatch-e8aaa6/hostpatch/repro/rollback-skips-hook-changes.sh))
   - Observed: `other.ini=clobbered bye.ini_exists=no hook.txt_exists=yes`.
   - Expected: `other.ini=keep=yes bye.ini_exists=yes hook.txt_exists=no`.

7. **Rollback fails to restore regular files overwritten by symlinks in `files/`**
   - Command: `bash repro/rollback-symlinks.sh repro/patched` ([rollback-symlinks.sh](<home>/.t3/scratch/2026-11-29-hostpatch-e8aaa6/hostpatch/repro/rollback-symlinks.sh))
   - Observed: `app.ini_type=symlink target=other.ini`.
   - Expected: `app.ini_type=regular content=workers=4`.

8. **Rollback widens permissions of TARGET subdirectories containing backed-up files**
   - Command: `bash repro/rollback-dir-perms.sh repro/patched` ([rollback-dir-perms.sh](<home>/.t3/scratch/2026-11-29-hostpatch-e8aaa6/hostpatch/repro/rollback-dir-perms.sh))
   - Observed: `conf_mode_after_rollback=775`.
   - Expected: `conf_mode_after_rollback=700`.