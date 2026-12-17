#!/usr/bin/env bash
set -u
if [[ $# -ne 1 ]]; then echo "usage: $0 TREE" >&2; exit 2; fi
hp="$1/bin/hostpatch"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
target="$tmp/target"
updates="$tmp/updates"
mkdir -p "$target" "$updates/001-bad/files"
echo original-config >"$target/app.conf"
echo overlay >"$updates/001-bad/files/unrelated"
cat >"$updates/001-bad/post.sh" <<'HOOK'
echo hook-changed >"$1/app.conf"
exit 1
HOOK
"$hp" "$target" "$updates" >"$tmp/stdout" 2>"$tmp/stderr"
rc=$?
content=$(cat "$target/app.conf" 2>/dev/null)
echo "exit=$rc"
echo "app_conf_after_rollback=$content"
echo "stderr:"
cat "$tmp/stderr"
if [[ $content != original-config ]]; then
  echo "PROBLEM: rollback did not undo the hook's edit to an existing file"
  exit 1
fi
echo "OK: rollback undid the hook's edit"
