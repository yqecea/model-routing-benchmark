#!/usr/bin/env bash
set -u

tree=${1:?usage: bash repro/rollback-removes-added-files.sh <tree>}
hp="$tree/bin/hostpatch"
t=$(mktemp -d)
trap 'rm -rf "$t"' EXIT

mkdir -p "$t/app" "$t/updates/001-bad/files/newdir"
echo 'new file from the bundle' >"$t/updates/001-bad/files/newdir/added.txt"
printf 'exit 1\n' >"$t/updates/001-bad/post.sh"

"$hp" "$t/app" "$t/updates" >/dev/null 2>&1
if [[ -e $t/app/newdir/added.txt ]]; then
  echo 'observed: newdir/added.txt still exists after the failing bundle was rolled back'
  echo 'expected: files added by the failed bundle are removed'
  exit 1
fi
