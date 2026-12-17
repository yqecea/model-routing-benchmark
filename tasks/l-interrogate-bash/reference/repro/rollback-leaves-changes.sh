#!/usr/bin/env bash
# README: after a failed bundle TARGET is exactly as before it, including files the
# bundle added and files its hook changed.
set -u
TREE=$1
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
mkdir -p "$T/app/conf" "$T/app/data" "$T/updates/001-bad/files/conf"
echo "workers=2" >"$T/app/conf/app.ini"
echo "v1" >"$T/app/data/schema"
echo "workers=8" >"$T/updates/001-bad/files/conf/app.ini"
echo "x=1" >"$T/updates/001-bad/files/conf/new.ini"
printf 'echo v2 >"$1/data/schema"\nexit 1\n' >"$T/updates/001-bad/post.sh"
(cd "$T/app" && find . -path ./.hostpatch -prune -o -type f -exec md5sum {} + | sort) >"$T/before"
"$TREE/bin/hostpatch" "$T/app" "$T/updates" 2>/dev/null
(cd "$T/app" && find . -path ./.hostpatch -prune -o -type f -exec md5sum {} + | sort) >"$T/after"
if diff "$T/before" "$T/after"; then
  echo "TARGET restored"
else
  echo "TARGET differs from before the failed bundle (lines above)"
  exit 1
fi
