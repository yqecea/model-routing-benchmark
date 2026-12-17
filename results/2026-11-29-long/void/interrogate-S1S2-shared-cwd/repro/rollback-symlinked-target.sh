#!/usr/bin/env bash
set -u
TREE=$(cd "$1" && pwd)
HP="$TREE/bin/hostpatch"
T=$(mktemp -d)
trap 'rm -rf "$T"' EXIT

mkdir -p "$T/app" "$T/upd/001-config/files"
printf 'before\n' >"$T/app/real"
ln -s real "$T/app/config"
printf 'after\n' >"$T/upd/001-config/files/config"
printf 'exit 1\n' >"$T/upd/001-config/post.sh"

"$HP" "$T/app" "$T/upd" >/dev/null 2>&1 || true
content=$(cat "$T/app/real")
printf 'target of symlinked config after rollback: %s\n' "$content"
[[ $content == before ]]
