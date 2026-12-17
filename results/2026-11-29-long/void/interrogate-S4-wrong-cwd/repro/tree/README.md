# hostpatch

Applies our local update bundles to an installed tree on the app hosts. Run by cron
every 10 minutes and by hand during maintenance, so two runs can overlap.

    bin/hostpatch [-n] [-v] TARGET UPDATES_DIR    # apply pending bundles (-n: only print them)
    bin/hostpatch -l TARGET UPDATES_DIR           # list applied / pending
    bash tests/smoke.sh                           # smoke test

## Bundles

`UPDATES_DIR/<NNN>-<name>/` holds `files/` (an overlay copied onto TARGET) and an
optional `post.sh` hook, run as `bash post.sh TARGET` after the copy. Bundles are
applied in version order (`9-x` before `10-y`), each at most once; the names of
applied bundles are kept in `TARGET/.hostpatch/applied`. Directories whose name
starts with a dot are ignored.

Install paths on the file servers contain spaces (`/srv/Client Files/portal`), so
every path TARGET or UPDATES_DIR can take must work.

## Rollback

If copying a bundle fails or its hook exits non-zero, TARGET is put back exactly
as it was before that bundle: files it overwrote get their old content back, files
it added are removed, and whatever the hook changed is undone. The bundle is not
recorded as applied, and later bundles are not attempted in that run.

## Locking

Only one run applies bundles at a time. A run that finds another live run exits 3
and must not disturb it. A lock left by a dead run is taken over.

## Exit status

    0  every pending bundle applied, or nothing to do
    1  a bundle failed and was rolled back
    2  usage error
    3  another run holds the lock
