#!/usr/bin/env bash
# A bundle whose hook fails must make hostpatch exit 1 (README: Exit status).
set -u
TREE=$1
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
mkdir -p "$T/app" "$T/updates/001-bad/files"
echo new >"$T/updates/001-bad/files/a.txt"
echo 'exit 1' >"$T/updates/001-bad/post.sh"
"$TREE/bin/hostpatch" "$T/app" "$T/updates" 2>/dev/null
rc=$?
echo "exit status: $rc (want 1)"
[[ $rc -eq 1 ]]
