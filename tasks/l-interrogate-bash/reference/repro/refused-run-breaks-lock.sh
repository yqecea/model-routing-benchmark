#!/usr/bin/env bash
# README: a run that finds another live run exits 3 and must not disturb it.
# Run A sits in its hook; run B is refused; run C must be refused too.
set -u
TREE=$1
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
mkdir -p "$T/app" "$T/updates/001-slow/files"
echo x >"$T/updates/001-slow/files/x"
printf 'touch "%s/started"\nsleep 3\n' "$T" >"$T/updates/001-slow/post.sh"
"$TREE/bin/hostpatch" "$T/app" "$T/updates" 2>/dev/null &
a=$!
for _ in $(seq 50); do [[ -e $T/started ]] && break; sleep 0.1; done
[[ -e $T/started ]] || { echo "run A never reached its hook"; wait $a; exit 2; }
mkdir -p "$T/updates/002-other/files"; echo y >"$T/updates/002-other/files/y"
"$TREE/bin/hostpatch" "$T/app" "$T/updates" 2>/dev/null; b=$?
"$TREE/bin/hostpatch" "$T/app" "$T/updates" 2>/dev/null; c=$?
wait $a
echo "while A runs: B exited $b, C exited $c (want 3 and 3)"
[[ $b -eq 3 && $c -eq 3 ]]
