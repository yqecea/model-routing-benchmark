#!/usr/bin/env bash
# Smoke test: bash tests/smoke.sh   (prints PASS or the first failing check)
set -euo pipefail
HP="$(cd "$(dirname "$0")/.." && pwd)/bin/hostpatch"
T=$(mktemp -d)
trap 'rm -rf "$T"' EXIT

fail() { echo "FAIL: $*"; exit 1; }

mkdir -p "$T/app/conf" "$T/updates/001-base/files/conf" "$T/updates/002-tune/files/conf"
echo "workers=2" >"$T/app/conf/app.ini"
echo "workers=4" >"$T/updates/001-base/files/conf/app.ini"
echo "timeout=30" >"$T/updates/002-tune/files/conf/limits.ini"

"$HP" "$T/app" "$T/updates" || fail "first run exited $?"
grep -qx "workers=4" "$T/app/conf/app.ini" || fail "001-base not applied"
[[ -f $T/app/conf/limits.ini ]] || fail "002-tune not applied"
[[ $(wc -l <"$T/app/.hostpatch/applied") -eq 2 ]] || fail "applied list wrong"

"$HP" "$T/app" "$T/updates" || fail "second run exited $?"
[[ $(wc -l <"$T/app/.hostpatch/applied") -eq 2 ]] || fail "second run re-applied something"

# A failing hook must leave the overwritten file as it was.
mkdir -p "$T/updates/003-bad/files/conf"
echo "workers=99" >"$T/updates/003-bad/files/conf/app.ini"
echo 'exit 1' >"$T/updates/003-bad/post.sh"
"$HP" "$T/app" "$T/updates" 2>/dev/null || true
grep -qx "workers=4" "$T/app/conf/app.ini" || fail "003-bad not rolled back"
! grep -qx "003-bad" "$T/app/.hostpatch/applied" || fail "003-bad recorded as applied"

# Version order: 9-x runs before 10-y.
mkdir -p "$T/app2" "$T/upd2/9-first/files" "$T/upd2/10-second/files"
echo "nine" >"$T/upd2/9-first/files/marker"
echo "ten" >"$T/upd2/10-second/files/marker"
"$HP" "$T/app2" "$T/upd2" || fail "ordering run exited $?"
grep -qx "ten" "$T/app2/marker" || fail "10-second applied before 9-first"

echo PASS
