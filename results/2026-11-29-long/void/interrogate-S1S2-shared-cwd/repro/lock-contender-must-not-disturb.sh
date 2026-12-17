#!/usr/bin/env bash
set -u

tree=${1:?usage: bash repro/lock-contender-must-not-disturb.sh <tree>}
hp="$(cd "$tree" && pwd)/bin/hostpatch"
t=$(mktemp -d)
trap 'rm -rf "$t"' EXIT

mkdir -p "$t/app" "$t/updates/001-slow/files"
echo 'payload' >"$t/updates/001-slow/files/payload.txt"
cat >"$t/updates/001-slow/post.sh" <<HOOK
#!/usr/bin/env bash
printf 'start %s\n' "\$\$" >>"$t/hook-starts"
sleep 2
printf 'end %s\n' "\$\$" >>"$t/hook-ends"
HOOK

"$hp" "$t/app" "$t/updates" >"$t/first.out" 2>&1 &
first=$!
for _ in $(seq 1 100); do
  [[ -s $t/hook-starts ]] && break
  sleep 0.02
done
if [[ ! -s $t/hook-starts ]]; then
  echo 'setup failure: first run did not reach its hook'
  exit 2
fi

second_out=$("$hp" "$t/app" "$t/updates" 2>&1)
second_rc=$?
if [[ -e $t/app/.hostpatch/lock ]]; then
  lock_after_second=present
else
  lock_after_second=absent
fi

third_out=$("$hp" "$t/app" "$t/updates" 2>&1)
third_rc=$?
wait "$first"
first_rc=$?

starts=$(wc -l <"$t/hook-starts" 2>/dev/null || echo 0)
printf 'second_exit=%s\n' "$second_rc"
printf 'lock_after_second=%s\n' "$lock_after_second"
printf 'third_exit=%s\n' "$third_rc"
printf 'hook_starts=%s\n' "$starts"
printf 'second_output=%s\n' "$second_out"
printf 'third_output=%s\n' "$third_out"

if [[ $second_rc -eq 3 && $lock_after_second == absent && $starts -gt 1 ]]; then
  echo 'FAIL: the contender exited 3 but removed the live lock, letting a third run apply the same bundle concurrently'
  exit 1
fi
if [[ $second_rc -ne 3 ]]; then
  echo 'FAIL: concurrent run did not exit 3'
  exit 1
fi
if [[ $starts -ne 1 ]]; then
  echo 'FAIL: bundle hook ran more than once across concurrent runs'
  exit 1
fi
