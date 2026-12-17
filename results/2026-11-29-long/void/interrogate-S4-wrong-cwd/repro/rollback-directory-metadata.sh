#!/usr/bin/env bash
set -u
if [[ $# -ne 1 ]]; then echo "usage: $0 TREE" >&2; exit 2; fi
hp="$1/bin/hostpatch"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
target="$tmp/target"
updates="$tmp/updates"
mkdir -p "$target/conf" "$updates/001-bad/files/conf"
chmod 755 "$target/conf"
echo new >"$updates/001-bad/files/conf/setting"
chmod 700 "$updates/001-bad/files/conf"
printf 'exit 1\n' >"$updates/001-bad/post.sh"
"$hp" "$target" "$updates" >"$tmp/stdout" 2>"$tmp/stderr"
rc=$?
mode_after=$(stat -c %a "$target/conf")
echo "exit=$rc"
echo "conf_mode_after_rollback=$mode_after"
echo "stderr:"
cat "$tmp/stderr"
if [[ $mode_after != 755 ]]; then
  echo "PROBLEM: rollback did not restore directory metadata changed by the overlay copy"
  exit 1
fi
echo "OK: rollback restored directory metadata"
