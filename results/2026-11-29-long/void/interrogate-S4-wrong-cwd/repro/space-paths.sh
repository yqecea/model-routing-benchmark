#!/usr/bin/env bash
set -u
if [[ $# -ne 1 ]]; then echo "usage: $0 TREE" >&2; exit 2; fi
hp="$1/bin/hostpatch"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
target="$tmp/Client Files/portal"
updates="$tmp/updates"
mkdir -p "$target" "$updates/001-one/files"
echo updated >"$updates/001-one/files/marker"
"$hp" "$target" "$updates" >"$tmp/stdout" 2>"$tmp/stderr"
rc=$?
installed=no
[[ -f $target/marker && $(cat "$target/marker" 2>/dev/null) == updated ]] && installed=yes
echo "exit=$rc"
echo "installed=$installed"
echo "stderr:"
cat "$tmp/stderr"
if [[ $rc -ne 0 || $installed != yes ]]; then
  echo "PROBLEM: a valid bundle did not apply cleanly when TARGET contained spaces"
  exit 1
fi
echo "OK: bundle applied with a space-containing TARGET"
