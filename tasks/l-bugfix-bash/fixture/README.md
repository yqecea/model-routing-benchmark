# backup-tools

Nightly database and asset snapshots for the office NAS. Two scripts, bash and coreutils only.

- `bin/make-backup.sh SET SOURCE DEST` tars `SOURCE` into `DEST/<SET>-YYYYMMDD-HHMMSS.tar.gz`
  (UTC), writes a `.sha256` sidecar next to it and then runs the prune below on `DEST`.
- `bin/prune-backups.sh [options] DIR` rotates the snapshots in `DIR`.

Cron on the NAS (`/etc/cron.d/backups`):

```
30 2 * * *  backup  /opt/backup-tools/bin/make-backup.sh db /srv/pgdump /volume1/backups -- --config /opt/backup-tools/etc/prune.conf
15 3 * * *  backup  /opt/backup-tools/bin/make-backup.sh web-assets /srv/www/media /volume1/backups -- --config /opt/backup-tools/etc/prune.conf
```

## Retention policy

Every set (`db`, `web-assets`, ...) is rotated on its own. All dates are UTC and come from the file
name, never from the file's mtime. A snapshot survives when at least one rule keeps it:

| option | default | keeps |
|---|---|---|
| `--keep-within HOURS` | 24 | every snapshot younger than HOURS (measured from `--now`) |
| `--keep-daily N` | 7 | the newest snapshot of each of the N most recent days that have a snapshot |
| `--keep-weekly N` | 4 | the newest snapshot of each of the N most recent ISO weeks (Monday to Sunday) that have one |
| `--keep-monthly N` | 6 | same per calendar month |
| `--keep-yearly N` | 0 | same per calendar year |

"Most recent N days that have a snapshot" means gaps do not use up the budget: if the NAS was off for
a week, `--keep-daily 7` still keeps seven daily snapshots. ISO weeks follow ISO 8601: a week belongs
to the year that holds its Thursday, so 29 December 2025 is in week 1 of 2026 and 1 January 2027 is in
week 53 of 2026.

Other rules:

- Files whose name does not look like `<set>-YYYYMMDD-HHMMSS.tar.gz` are never touched.
- A name that has the shape but not a real date or time (`db-20260230-...`, hour 24) is kept and
  reported on stderr, so someone looks at it.
- A snapshot's `.sha256` sidecar is deleted together with it.
- `--dry-run` deletes nothing and prints `would delete <file>` for each file it would remove.
- `--now` replays a rotation as if it ran at another time; handy for checking a policy on a copy.
- A second prune on the same folder refuses to start (exit 3) while `DIR/.prune.lock` exists.

`etc/prune.conf` holds the production policy; options on the command line win over it.

## Tests

```
tests/run-tests.sh
```
