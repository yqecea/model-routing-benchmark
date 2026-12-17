#!/usr/bin/env bash
set -u
if [[ $# -ne 1 ]]; then echo "usage: $0 TREE" >&2; exit 2; fi
hp="$1/bin/hostpatch"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
target="$tmp/target"
updates="$tmp/updates"
mkdir -p "$target" "$updates/001-bad/files"
echo original-config >"$target/config"
echo symlink-payload >"$tmp/payload"
ln -s "$tmp/payload" "$updates/001-bad/files/config"
printf 'exit 1\n' >"$updates/001-bad/post.sh"
"$hp" "$target" "$updates" >"$tmp/stdout" 2>"$tmp/stderr"
rc=$?
if [[ -L $target/config ]]; then type_after=symlink; elif [[ -f $target/config ]]; then type_after=regular-file; else type_after=other-or-missing; fi
content=$(cat "$target/config" 2>/dev/null)
echo "exit=$rc"
echo "config_type_after_rollback=$type_after"
echo "config_content_after_rollback=$content"
echo "stderr:"
cat "$tmp/stderr"
if [[ $type_after != regular-file || $content != original-config ]]; then
  echo "PROBLEM: rollback did not restore the file replaced by an overlay symlink"
  exit 1
fi
echo "OK: rollback restored the file replaced by an overlay symlink"
