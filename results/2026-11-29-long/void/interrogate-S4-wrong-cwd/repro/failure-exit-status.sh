#!/usr/bin/env bash
set -u
if [[ $# -ne 1 ]]; then echo "usage: $0 TREE" >&2; exit 2; fi
hp="$1/bin/hostpatch"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
target="$tmp/target"
updates="$tmp/updates"
mkdir -p "$target" "$updates/001-bad/files"
echo new >"$updates/001-bad/files/marker"
printf 'exit 1\n' >"$updates/001-bad/post.sh"
"$hp" "$target" "$updates" >"$tmp/stdout" 2>"$tmp/stderr"
rc=$?
echo "exit=$rc"
echo "stderr:"
cat "$tmp/stderr"
if [[ $rc -ne 1 ]]; then
  echo "PROBLEM: a failed bundle did not exit 1"
  exit 1
fi
echo "OK: failed bundle exited 1"
