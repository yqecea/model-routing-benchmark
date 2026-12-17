#!/usr/bin/env bash
set -u
TREE=$(cd "$1" && pwd)
HP="$TREE/bin/hostpatch"
T=$(mktemp -d)
trap 'rm -rf "$T"' EXIT

mkdir -p "$T/app/conf" "$T/upd/001-meta/files/conf"
chmod 700 "$T/app/conf"
chmod 755 "$T/upd/001-meta/files/conf"
printf 'before\n' >"$T/app/conf/app.ini"
printf 'after\n' >"$T/upd/001-meta/files/conf/app.ini"
printf 'exit 1\n' >"$T/upd/001-meta/post.sh"

"$HP" "$T/app" "$T/upd" >/dev/null 2>&1 || true
mode=$(stat -c '%a' "$T/app/conf")
printf 'directory mode after rollback: %s\n' "$mode"
[[ $mode == 700 ]]
