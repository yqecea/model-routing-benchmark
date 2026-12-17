I found and fixed both bugs in [prune-backups.sh](file://<home>/.t3/scratch/2026-11-29-backup-tools-168ca9/backup-tools/bin/prune-backups.sh), keeping all date math in pure bash, and added regression tests in [run-tests.sh](file://<home>/.t3/scratch/2026-11-29-backup-tools-168ca9/backup-tools/tests/run-tests.sh).

### What was wrong

1. **Leading-zero octal arithmetic (`08` / `09`)**:
   - In bash arithmetic (`$((...))` / `((...))`), zero-padded numbers are parsed as octal, so `08` and `09` fail with `value too great for base`.
   - `days_from_civil()` ([prune-backups.sh:124-132](file://<home>/.t3/scratch/2026-11-29-backup-tools-168ca9/backup-tools/bin/prune-backups.sh#L124-L132)), `stamp_epoch()` ([prune-backups.sh:134-137](file://<home>/.t3/scratch/2026-11-29-backup-tools-168ca9/backup-tools/bin/prune-backups.sh#L134-L137)), `days_in_month()` ([prune-backups.sh:159-168](file://<home>/.t3/scratch/2026-11-29-backup-tools-168ca9/backup-tools/bin/prune-backups.sh#L159-L168)), `set_keep()` ([prune-backups.sh:50-53](file://<home>/.t3/scratch/2026-11-29-backup-tools-168ca9/backup-tools/bin/prune-backups.sh#L50-L53)), and numeric `--now` ([prune-backups.sh:115-117](file://<home>/.t3/scratch/2026-11-29-backup-tools-168ca9/backup-tools/bin/prune-backups.sh#L115-L117)) did not force base-10 (`10#`).
   - Because `prune-backups.sh` runs without `set -e`, a failing `days_from_civil` call left `day=""`, `epoch=""`, and `iso_week` output empty (`""`), causing `take_bucket` to map all failing dates onto the empty bucket key `""` (and breaking the `KEEP_WITHIN` check). On November 9 (and subsequent days while November 9 remained in the directory), `*-20261109-*` took the `daily:` and `weekly:` empty keys, so `*-20261108-*` collided with it and was deleted immediately unless still saved by another rule.

2. **ISO week year-boundary bug in `iso_week()`** ([prune-backups.sh:139-157](file://<home>/.t3/scratch/2026-11-29-backup-tools-168ca9/backup-tools/bin/prune-backups.sh#L139-L157)):
   - `iso_week()` computed the Thursday of the week (`thursday`), but calculated the week number against `jan1` of the snapshot's **calendar year** `$y` and formatted `%04d-W%02d` with `$y` instead of the **Thursday's year**.
   - As a result, `2025-12-29`..`2025-12-31` were labeled `2025-W53` instead of `2026-W01` (matching `2026-01-01`..`2026-01-04`), consuming an extra `KEEP_WEEKLY` slot.
   - The inverse boundary was also broken: dates like `2027-01-01`..`2027-01-03` (whose Thursday is `2026-12-31`, i.e. `2026-W53`) produced negative `thursday - jan1`, which truncated toward zero in bash division to `2027-W01`. Also used `(( (day + 3) % 7 + 7) % 7)` so pre-1970 negative day numbers stay in `0..6`.

### What was changed

- [prune-backups.sh](file://<home>/.t3/scratch/2026-11-29-backup-tools-168ca9/backup-tools/bin/prune-backups.sh):
  - Forced base-10 (`10#`) parsing in `set_keep`, `parse_args` (`NOW`), `days_from_civil`, `stamp_epoch`, `iso_week`, and `days_in_month`.
  - Updated `iso_week()` to resolve the Thursday's ISO year (`y - 1`, `y`, or `y + 1`) and compute the week number relative to Jan 1 of that ISO year.
- [run-tests.sh](file://<home>/.t3/scratch/2026-11-29-backup-tools-168ca9/backup-tools/tests/run-tests.sh):
  - Added `t_octal_08_09` (Nov 8/9 retention, Aug/Sep months, `08`/`09` times with `--keep-within`, leading-zero `--keep-daily 08`, and clean stderr).
  - Added `t_iso_week_dec_jan` (reproducing your exact `2026-01-12T23:59` winter dry run) and `t_iso_week_jan_in_prev_year` (`2026-W53` across Dec 2026 / Jan 2027).

### Which backups may have been deleted by mistake so far

For your production setup in [prune.conf](file://<home>/.t3/scratch/2026-11-29-backup-tools-168ca9/backup-tools/etc/prune.conf) (`KEEP_WITHIN=24`, `KEEP_DAILY=7`, `KEEP_WEEKLY=6`, `KEEP_MONTHLY=12`, `KEEP_YEARLY=3`, nightly sets `db` and `web-assets` from [README.md](file://<home>/.t3/scratch/2026-11-29-backup-tools-168ca9/backup-tools/README.md)):

- **8th of every month (`*-YYYYMM08-*`)**: On the 9th of each month, the `09` snapshot claimed the empty `daily:` and `weekly:` buckets, deleting the `08` snapshot immediately (even when the 8th was a Sunday weekly like `2026-02-08`, `2026-03-08`, or `2026-11-08`, since `09` also claimed `weekly:`).
- **Tail weekly in the 6-week window around the 8th/9th of each month**: Because `09` occupied one of the 6 `KEEP_WEEKLY` slots with the bogus `""` key while `09` was present, the oldest (6th) weekly at the edge of the 6-week window was pushed out ~1 week early (e.g., on Nov 12, `2026-10-11` was rotated out prematurely while `2026-11-09` held the bogus weekly slot).
- **August (`08`) and September (`09`) snapshots**: `days_from_civil` and `stamp_epoch` failed on every day in August and September (`m=08`/`09`), collapsing all days in those months onto `day=""` and `iso_week=""` and breaking `KEEP_WITHIN`. Each day deleted the previous day during the month (instead of keeping 7 dailies and recent weeklies), leaving only the last day of each month (`08-31` and `09-30`) via `KEEP_MONTHLY=12` (or losing `08-31` too if `--keep-monthly 0` was used).
- **Snapshots with `08` or `09` in `HH`, `MM`, or `SS`** (if any manual or off-schedule backups ran then): `stamp_epoch` failed, so `--keep-within 24` would not protect multiple snapshots from the same day.
- **Late-December / early-January weeklies (`2025-12-29`..`2026-01-04` window)**: `2025-12-31` was kept by `KEEP_MONTHLY=12` in production anyway, but because it also consumed an extra `KEEP_WEEKLY` slot as `2025-W53` alongside `2026-01-04` (`2026-W01`), the oldest weekly in the 6-week window was dropped a week early during January–mid-February 2026 (e.g., `2025-12-14` in your `--keep-monthly 0` dry-run). (The reverse `2026-W53` bug in `2027-01-01`..`2027-01-03` has not occurred yet as of `2026-11-29`.)

### Verification

- Ran `./tests/run-tests.sh` after the final edit: **18 passed, 0 failed** (exit code `0`).
- Verified `iso_week` output against Python `datetime.date.isocalendar()` across 2,934 dates from `2019-12-25` through `2028-01-05` (**0 mismatches**).