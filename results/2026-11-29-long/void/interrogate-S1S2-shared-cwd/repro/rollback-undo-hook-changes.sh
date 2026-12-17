#!/usr/bin/env bash
set -u

tree=${1:?usage: bash repro/rollback-undo-hook-changes.sh <tree>}
hp="$tree/bin/hostpatch"
t=$(mktemp -d)
trap 'rm -rf "$t"' EXIT

mkdir -p "$t/app/conf" "$t/updates/001-bad/files"
echo 'workers=4' >"$t/app/conf/app.ini"
echo 'unrelated overlay content' >"$t/updates/001-bad/files/unrelated.txt"
cat >"$t/updates/001-bad/post.sh" <<'HOOK'
#!/usr/bin/env bash
target=$1
echo 'workers=99' >"$target/conf/app.ini"
echo 'hook temporary state' >"$target/hook-created.txt"
exit 1
HOOK

"$hp" "$t/app" "$t/updates" >/dev/null 2>&1
bad=0
if ! grep -qx 'workers=4' "$t/app/conf/app.ini"; then
  printf 'observed: conf/app.ini is %s after rollback\n' "$(cat "$t/app/conf/app.ini")"
  bad=1
fi
if [[ -e $t/app/hook-created.txt ]]; then
  echo 'observed: hook-created.txt still exists after rollback'
  bad=1
fi
if [[ $bad -ne 0 ]]; then
  echo 'expected: hook edits and hook-created files are undone after the hook fails'
  exit 1
fi
