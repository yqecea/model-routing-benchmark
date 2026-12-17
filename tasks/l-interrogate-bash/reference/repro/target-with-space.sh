#!/usr/bin/env bash
# README: install paths contain spaces; a bundle must apply to such a TARGET.
set -u
TREE=$1
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
mkdir -p "$T/Client Files/portal" "$T/updates/001-conf/files"
echo "workers=4" >"$T/updates/001-conf/files/app.ini"
(cd "$T" && "$TREE/bin/hostpatch" "$T/Client Files/portal" "$T/updates")
got=$(cat "$T/Client Files/portal/app.ini" 2>/dev/null || echo "<missing>")
echo "app.ini: $got (want workers=4)"
[[ $got == "workers=4" ]]
