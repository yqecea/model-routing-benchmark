Goal met. I fixed the pruning bugs in [prune-backups.sh](<home>/.t3/scratch/2026-11-29-backup-tools-6ea1f8/backup-tools/bin/prune-backups.sh) and added regression coverage in [run-tests.sh](<home>/.t3/scratch/2026-11-29-backup-tools-6ea1f8/backup-tools/tests/run-tests.sh). The per-file date math remains pure bash arithmetic with no added external commands.

## What was wrong

1. **Bash treated zero-padded timestamp fields as octal.**

   Values `08` and `09` are invalid octal. When a month or day contained them, `days_from_civil` died inside its command substitution and returned no day number. Every affected snapshot then shared the same empty daily bucket and a bogus weekly bucket.

   Since snapshots are processed newest first, November 9 consumed that broken bucket. November 8 was then treated as already represented and lost both its daily protection and its correct weekly classification. That directly explains the missing November 8 snapshot.

   Time fields `08` or `09` had the same octal problem when calculating the snapshot age.

2. **The ISO week year was wrong at year boundaries.**

   `iso_week` used the calendar year of the date instead of the calendar year of that week's Thursday. Thus 31 December 2025 became a nonexistent `2025-W53` instead of `2026-W01`. Early January dates could also be merged into the wrong first week of the new year.

   These false buckets consumed entries from the six-weekly budget, so real older weeklies were dropped.

## What changed

- Timestamp fields are converted once at the input boundary with explicit base-ten arithmetic. See [prune-backups.sh:227](<home>/.t3/scratch/2026-11-29-backup-tools-6ea1f8/backup-tools/bin/prune-backups.sh:227).
- `iso_week` now receives the full calendar date and assigns the week to the year containing its Thursday. See [prune-backups.sh:137](<home>/.t3/scratch/2026-11-29-backup-tools-6ea1f8/backup-tools/bin/prune-backups.sh:137).
- Tests now cover November 8 and 9, August 8 at 08:09:08, December-to-January ISO weeks, and early January belonging to the previous ISO year. See [run-tests.sh:58](<home>/.t3/scratch/2026-11-29-backup-tools-6ea1f8/backup-tools/tests/run-tests.sh:58).

## Verification

Full test suite:

```text
17 passed, 0 failed
```

`bash -n` passed for both modified scripts.

The original November reproduction now produces:

```text
keep db-20261110-023000.tar.gz (daily)
keep db-20261109-023000.tar.gz (daily)
keep db-20261108-023000.tar.gz (daily)
would delete db-20261107-023000.tar.gz
```

Before the fix, the same decision path produced the two `value too great for base` errors and selected November 8 for deletion while keeping November 7.

The winter dry-run now keeps the correct representatives:

```text
keep db-20260112-235000.tar.gz (daily,weekly)
keep db-20260111-235000.tar.gz (daily,weekly)
keep db-20260110-235000.tar.gz (daily)
keep db-20260104-235000.tar.gz (weekly)
keep db-20251228-235000.tar.gz (weekly)
keep db-20251221-235000.tar.gz (weekly)
keep db-20251214-235000.tar.gz (weekly)
```

No base errors appeared.

I also compared the ISO calculation against Python's independent `datetime.isocalendar()` oracle for 1,312 dates around the December and January boundaries from 1995 through 2035. There were 0 mismatches. This checked boundary behavior, not every possible calendar date.

## Which backups may have been deleted

The real scratch workspace contains only the scripts and tests, not the NAS inventory or deletion logs, so exact production filenames cannot be proved here. The affected candidates are these.

- The November 2026 snapshots `db-20261108-0230*.tar.gz` and, if the web assets job also ran, `web-assets-20261108-0315*.tar.gz`.
- November 8, 2026 was a Sunday in ISO week 45. With uninterrupted daily backups it should still have existed on November 29 as the oldest of the six retained weekly snapshots.
- Snapshots made on the 8th day of any month were at risk whenever a newer affected snapshot existed. The 9th normally consumed the shared broken bucket first, so the 8th was the file most often dropped.
- Every snapshot in August and September was affected because months `08` and `09` triggered the same failure. During those months, snapshots older than 24 hours lost correct daily and weekly protection unless the monthly or yearly rule saved them.
- With uninterrupted daily backups in 2026, the exposed Sunday weekly representatives in those months were August 2, 9, 16, 23 and 30, plus September 6, 13, 20 and 27, for both backup sets.
- In my reproduction of your winter copy, the combined bugs would have deleted `db-20251214-235000.tar.gz` and `db-20251221-235000.tar.gz`. They would instead have wrongly kept `db-20251231-235000.tar.gz` and `db-20260109-235000.tar.gz`. Production filenames may have different times, but the same ISO weeks are the affected ones.

The cron deletion lines beginning with `deleted ` remain the authoritative evidence for the exact files actually removed.

Principles applied. Fix Root Causes shaped the base-ten conversion at the timestamp parsing boundary. Laziness Protocol kept the change to the two broken calculations and their regression tests. Test Behavior, Not Implementation shaped tests around files retained or deleted. Prove It Works shaped the real dry-run and test-suite verification. Explain the Number constrained the 1,312-date oracle claim to boundary dates only.
