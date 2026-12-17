#!/usr/bin/env bash
TREE=$1
T=$(mktemp -d)
mkdir -p "$T/app" "$T/u/001-my bundle/files"
echo ok >"$T/u/001-my bundle/files/f"
echo 'touch "$1/hook-ran"' >"$T/u/001-my bundle/post.sh"
"$TREE/bin/hostpatch" "$T/app" "$T/u"
[[ -f $T/app/hook-ran ]]
