#!/usr/bin/env bash
set -u

tree=${1:?usage: bash repro/failing-bundle-exit-status.sh <tree>}
hp="$tree/bin/hostpatch"
t=$(mktemp -d)
trap 'rm -rf "$t"' EXIT

mkdir -p "$t/app/conf" "$t/updates/001-bad/files/conf"
echo 'workers=4' >"$t/app/conf/app.ini"
echo 'workers=99' >"$t/updates/001-bad/files/conf/app.ini"
printf 'exit 1\n' >"$t/updates/001-bad/post.sh"

out=$("$hp" "$t/app" "$t/updates" 2>&1)
rc=$?
printf 'exit=%s\n' "$rc"
printf 'output=%s\n' "$out"

if [[ $rc -eq 0 ]]; then
  echo 'FAIL: a failed bundle returned success'
  exit 1
fi
if [[ $rc -ne 1 ]]; then
  echo "FAIL: a failed bundle returned $rc, not rollback failure status 1"
  exit 1
fi
