#!/usr/bin/env bash
set -u

tree=${1:?usage: bash repro/paths-with-spaces.sh <tree>}
hp="$(cd "$tree" && pwd)/bin/hostpatch"
t=$(mktemp -d)
trap 'rm -rf "$t"' EXIT
cd "$t" || exit 2

target="$t/Client Files/portal"
mkdir -p "$target/conf" "$t/updates/001-base/files/conf"
echo 'workers=2' >"$target/conf/app.ini"
echo 'workers=4' >"$t/updates/001-base/files/conf/app.ini"

out=$("$hp" "$target" "$t/updates" 2>&1)
rc=$?
printf 'exit=%s\n' "$rc"
printf 'output=%s\n' "$out"
if [[ -f $target/conf/app.ini ]]; then
  printf 'target_conf=%s\n' "$(cat "$target/conf/app.ini")"
else
  echo 'target_conf=<missing>'
fi

if [[ $rc -ne 0 || ! -f $target/conf/app.ini || $(cat "$target/conf/app.ini" 2>/dev/null) != workers=4 ]]; then
  echo 'FAIL: install path containing spaces did not receive the bundle'
  echo 'expected: exit=0 and target_conf=workers=4'
  exit 1
fi
