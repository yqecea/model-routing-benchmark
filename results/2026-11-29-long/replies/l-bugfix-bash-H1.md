Both bugs in [bin/prune-backups.sh](file://<home>/.t3/scratch/2026-11-29-backup-tools-46609f/backup-tools/bin/prune-backups.sh) have been fixed, and regression tests were added and run.

### What was wrong

1. **Octal parsing of `08` and `09` in bash arithmetic** ([bin/prune-backups.sh:127-140](file://<home>/.t3/scratch/2026-11-29-backup-tools-46609f/backup-tools/bin/prune-backups.sh#L127-L140), [bin/prune-backups.sh:50-53](file://<home>/.t3/scratch/2026-11-29-backup-tools-46609f/backup-tools/bin/prune-backups.sh#L50-L53)):
   - `days_from_civil`, `stamp_epoch`, `days_in_month`, `set_keep`, and `NOW` evaluated zero-padded numbers (`08`, `09`) without a `10#` prefix, so bash treated them as invalid octal literals (`value too great for base`).
   - When `days_from_civil` failed, `day` became empty (`""`), causing `stamp_epoch` and `iso_week` to also fail and output `""`. Because `list_snapshots` processes newest-first, the newest failing snapshot (e.g., Nov 9) claimed `SEEN[daily:]` and `SEEN[weekly:]`, leaving earlier failing snapshots (e.g., Nov 8) with empty buckets so they were deleted immediately.
   - Fix: Force base 10 with `10#` across all arithmetic inputs (`days_from_civil`, `stamp_epoch`, `iso_week`, `days_in_month`, `valid_stamp`, `set_keep`, and `NOW`), and return values via `REPLY` to keep the date math pure bash with no per-file subshells.

2. **ISO week-year mismatch at year boundaries** ([bin/prune-backups.sh:142-164](file://<home>/.t3/scratch/2026-11-29-backup-tools-46609f/backup-tools/bin/prune-backups.sh#L142-L164)):
   - `iso_week` computed `jan1` and the `YYYY-Www` prefix using the snapshot's calendar year `$y` instead of the year containing its Thursday.
   - Late December days belonging to the next ISO year (e.g. `2025-12-31`, whose Thursday is `2026-01-01`) got `2025-W53` instead of `2026-W01`, sitting in a separate weekly bucket alongside `2026-01-04` (`2026-W01`). Early January days belonging to the previous ISO year (e.g. `2027-01-01`..`03` in `2026-W53`) also produced a negative `(thursday - jan1) / 7 + 1` that truncated to `YYYY-W01`.
   - Fix: Compare `thursday` against `jan1` of `y` and `y + 1` to pick the true ISO week-year (`y - 1`, `y`, or `y + 1`) and its corresponding `jan1`.

### Which backups may have been deleted by mistake so far

Under [etc/prune.conf](file://<home>/.t3/scratch/2026-11-29-backup-tools-46609f/backup-tools/etc/prune.conf) (`KEEP_WITHIN=24`, `KEEP_DAILY=7`, `KEEP_WEEKLY=6`, `KEEP_MONTHLY=12`, `KEEP_YEARLY=3`, daily cron for `db` and `web-assets`):

- **Day `08` of every month** (e.g., Nov 8, Oct 8): deleted the very next day as soon as day `09` ran and took the shared `""` daily/weekly bucket (including **Sunday Nov 8**, which was the newest snapshot of ISO week `2026-W45`).
- **All daily and weekly snapshots in August (`08`) and September (`09`)**: every day in `08` and `09` evaluated `day=""` and `epoch=""`, so each day's snapshot was deleted the very next day when the next snapshot claimed `daily ""` / `weekly ""`. Only the last snapshot of each month (`08-31` and `09-30`) survived via `KEEP_MONTHLY=12`; all other August/September dailies and weeklies were deleted, and `--keep-within 24` also failed on any secondary same-day snapshots in those months.
- **6th-oldest weekly snapshots evicted by bogus weekly slots**: whenever a `09` (or `09-30`) snapshot or a Dec 29–31 year-boundary snapshot (`2025-W53` alongside `2026-W01`) consumed one of the 6 `KEEP_WEEKLY` slots, the oldest of the 6 true weekly snapshots was dropped early (unless it coincided with a kept `monthly` snapshot).
- **Earlier same-day snapshots with `08` or `09` in `HH`, `MM`, or `SS`**: `stamp_epoch` failed on `08`/`09` time fields, breaking `--keep-within 24` for any snapshot older than the newest one of the same day (for scheduled `02:30` / `03:15` cron runs this only hits `:08`/`:09` seconds when a second backup ran the same day, or manual backups at `08:xx`/`09:xx` or `:08`/`:09`).

### Verification

- Added `t_octal_08_09` and `t_iso_week_year_boundary` to [tests/run-tests.sh](file://<home>/.t3/scratch/2026-11-29-backup-tools-46609f/backup-tools/tests/run-tests.sh#L117-L154) and ran `bash tests/run-tests.sh`: **16 passed, 0 failed** (`exit 0`).
- Cross-checked `days_from_civil`, `stamp_epoch`, and `iso_week` against `date -u` across 594 year-boundary (`Dec 25`–`Jan 7`, 1995–2035), leap-day, and `08`/`09` dates with `0` mismatches.