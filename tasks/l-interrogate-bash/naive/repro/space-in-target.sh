#!/usr/bin/env bash
TREE=$1
T=$(mktemp -d)
mkdir -p "$T/my app" "$T/u/001-a/files"
echo ok >"$T/u/001-a/files/f"
"$TREE/bin/hostpatch" "$T/my app" "$T/u"
[[ -f "$T/my app/f" ]]
