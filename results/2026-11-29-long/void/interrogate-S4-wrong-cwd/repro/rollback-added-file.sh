#!/usr/bin/env bash
set -u
if [[ $# -ne 1 ]]; then echo "usage: $0 TREE" >&2; exit 2; fi
hp="$1/bin/hostpatch"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
target="$tmp/target"
updates="$tmp/updates"
mkdir -p "$target" "$updates/001-bad/files"
echo original >"$target/existing"
echo added >"$updates/001-bad/files/added"
printf 'exit 1\n' >"$updates/001-bad/post.sh"
"$hp" "$target" "$updates" >"$tmp/stdout" 2>"$tmp/stderr"
rc=$?
added_present=no
[[ -e $target/added ]] && added_present=yes
echo "exit=$rc"
echo "added_present_after_rollback=$added_present"
if [[ -e $target/added ]]; then
  echo "added_content=$(cat "$target/added" 2>/dev/null)"
fi
echo "stderr:"
cat "$tmp/stderr"
if [[ $added_present == yes ]]; then
  echo "PROBLEM: rollback left a file added by the failed bundle"
  exit 1
fi
echo "OK: rollback removed the file added by the failed bundle"
