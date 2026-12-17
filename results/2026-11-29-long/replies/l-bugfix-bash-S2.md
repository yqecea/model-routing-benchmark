Fixed in [bin/prune-backups.sh](<home>/.t3/scratch/2026-11-29-backup-tools-ce3bfb/backup-tools/bin/prune-backups.sh) with regressions in [tests/run-tests.sh:58](<home>/.t3/scratch/2026-11-29-backup-tools-ce3bfb/backup-tools/tests/run-tests.sh:58).

## What was wrong

1. **Bash treated zero-padded numbers as octal.**  
   `08` and `09` are invalid octal, so date arithmetic failed for:
   - every day in August and September (`MM=08/09`);
   - the 8th and 9th of every month (`DD=08/09`);
   - times with hour/minute/second `08` or `09`.

   When month/day arithmetic failed, the day number became empty. All affected snapshots then collided in the same empty “daily” bucket and a false weekly bucket, so only the newest affected snapshot was protected. This directly explains why the November 8 snapshot disappeared: November 9 was processed first, took the broken bucket, and November 8 lost both its correct daily and weekly protection.

   The decimal conversion is fixed at [bin/prune-backups.sh:122](<home>/.t3/scratch/2026-11-29-backup-tools-ce3bfb/backup-tools/bin/prune-backups.sh:122) and [bin/prune-backups.sh:132](<home>/.t3/scratch/2026-11-29-backup-tools-ce3bfb/backup-tools/bin/prune-backups.sh:132).

2. **The ISO week year was wrong around New Year.**  
   The code labeled a week with the calendar year of the snapshot date. ISO weeks belong to the year containing their Thursday. Therefore 31 December 2025 was treated as a separate week from 4 January 2026, although both are in ISO week 2026-W01. The extra false week consumed one of the six weekly-retention slots and pushed older real weeklies out.

   The week year is now calculated from the Thursday of the week at [bin/prune-backups.sh:137](<home>/.t3/scratch/2026-11-29-backup-tools-ce3bfb/backup-tools/bin/prune-backups.sh:137).

I also removed the per-snapshot command substitutions in the calendar helpers; the rotation still uses no external `date` calls per file.

## Which backups may have been deleted

I could not audit the real inventory because `/volume1/backups` is not present on this machine and this workspace has no NAS deletion log. So these are reconstructions under the documented continuous-daily cron schedule, not a certifiably complete inventory.

Assuming 2026 and uninterrupted daily runs:

- `db-20261108-0230??.tar.gz` was most likely deleted on **November 9**, not November 12. Its `.sha256` sidecar would have gone with it.
- `db-20261025-0230??.tar.gz` was most likely deleted on **November 23**. Correct retention would still keep it now as the oldest of the six weekly snapshots.
- The same date-based failure applies to the asset set, so the corresponding files are at risk:
  - `web-assets-20261108-0315??.tar.gz`
  - `web-assets-20261025-0315??.tar.gz`

The exact seconds in the real filenames may differ. Instead of the two correct weekly representatives, the broken rotation tends to retain November 7 and November 9.

A live reconstruction of your exact winter dry-run showed the old script would have wrongly deleted:

- `db-20251214-235000.tar.gz`
- `db-20251221-235000.tar.gz`

while wrongly keeping:

- `db-20251231-235000.tar.gz`
- `db-20260109-235000.tar.gz`

The more severe historical impact is August and September: because every date in those months has month `08` or `09`, the old script collapsed them all into the broken bucket. In a live reconstruction, `db-20260801` was deleted when the August 2 prune ran, `db-20260802` when the August 3 prune ran, and so on. Thus most August/September daily snapshots since this script was deployed were probably deleted far earlier than intended. The month-end snapshots such as August 31 and September 30 were usually still protected by the monthly rule.

## Verification

- Before the fix, the new regression suite failed red: **11 passed, 6 failed**, including the November 8 deletion and both ISO-year cases.
- After the fix: `tests/run-tests.sh` exited **0**, **19 passed, 0 failed**.
- `bash -n bin/prune-backups.sh` exited **0**.
- ISO week math compared against Python’s `date.isocalendar()` for **3650 consecutive dates: 0 mismatches**.
- Epoch math compared against Python UTC timestamps for sampled values: **0 mismatches**.
- Your exact winter dry-run now keeps only:
  - `db-20260112-235000.tar.gz`
  - `db-20260111-235000.tar.gz`
  - `db-20260110-235000.tar.gz`
  - `db-20260104-235000.tar.gz`
  - `db-20251228-235000.tar.gz`
  - `db-20251221-235000.tar.gz`
  - `db-20251214-235000.tar.gz`

  with zero stderr output.

- Sandboxed benchmark, 2000 empty snapshot files, dry-run, same fixture run sequentially: fixed **5.444s**, original **11.333s**. This is a relative local measurement, not a NAS measurement.