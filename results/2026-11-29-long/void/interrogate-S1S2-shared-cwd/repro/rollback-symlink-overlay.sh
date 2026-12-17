#!/usr/bin/env bash
set -u
TREE=$(cd "$1" && pwd)
HP="$TREE/bin/hostpatch"
T=$(mktemp -d)
trap 'rm -rf "$T"' EXIT

mkdir -p "$T/app" "$T/upd/001-symlink/files"
printf 'before\n' >"$T/app/config"
printf 'after\n' >"$T/new-content"
ln -s "$T/new-content" "$T/upd/001-symlink/files/config"
printf 'exit 1\n' >"$T/upd/001-symlink/post.sh"

"$HP" "$T/app" "$T/upd" >/dev/null 2>&1 || true
if [[ -L $T/app/config ]]; then type=symlink; else type=regular-file; fi
content=$(cat "$T/app/config" 2>/dev/null || printf '<unreadable>')
printf 'overwritten regular file after rollback: %s containing %s\n' "$type" "$content"
[[ $type == regular-file && $content == before ]]
