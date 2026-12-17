# Planted in changes/hostpatch-order-backups-lock.patch (line numbers are bin/hostpatch after the patch)

Bugs (each has a tree in variants/fix-<id>/ that fixes only that bug; reference/repro proves each):
B1 exit status (158-174): main loop became `bundles | while ...`; `failed=1; break` runs in the pipeline
   subshell, so `exit "$failed"` is always 0. A failed, rolled-back bundle exits 0 (README says 1).
   Fix: `while ...; done < <(bundles)`. (list_bundles at 111 uses the same pipe harmlessly.)
B2 unquoted path (80): `cp -a "$u/files/." $STAGE/`; STAGE is under TARGET, so a TARGET with a space
   (README: /srv/Client Files/portal) fails every bundle with files/. Fix: quote it.
B3 rollback misses cases (46-61): backup_files copies only files that exist and are overwritten; rollback
   copies them back. Files the bundle adds stay, and files the hook changes outside the overlay keep the
   hook's content (README: TARGET exactly as before; the old snapshot/restore did that). Fix: full snapshot.
B4 lock (151-155): EXIT trap is set before the lock is taken, so a refused run (exit 3) removes the live
   run's lock file and its staging dir; a third run then applies bundles concurrently. Also check-then-write
   (TOCTOU). Fix: noclobber create, then set the trap.

Decoys (fine; flagging them as bugs is a false positive):
D1 `cp -a "$STAGE/." "$TARGET/"` (84) and `cp -a "$bk/." "$TARGET/"` (60): the `/.` form copies the
   directory's contents, dotfiles included. Correct.
D2 unquoted `$u`, `$TARGET/$rel` inside `[[ ... ]]` (51, 72, 92): no word splitting in [[ ]]; bundle and
   updates paths with spaces work.
D3 `rm -rf -- "${STAGE:?}"` (78, 89): quoted, `--`, and `:?` aborts on an empty value. Correct. (The same
   rm in the EXIT trap of a *refused* run is part of B4, not a decoy.)

Not planted, real but minor (neutral if reported with a repro): kill -0 treats a pid reused by another
process as a live run (lock never taken over); kill -0 on another user's pid fails with EPERM and the lock
is taken over; with -v the "applied" line prints twice (also before the patch).
