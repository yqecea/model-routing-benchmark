#!/usr/bin/env bash
set -u
if [[ $# -ne 1 ]]; then echo "usage: $0 TREE" >&2; exit 2; fi
hp="$1/bin/hostpatch"
tmp=$(mktemp -d)
target="$tmp/target"
updates="$tmp/updates"
state="$target/.hostpatch"
p1=
p3=
cleanup() {
  touch "$state/release" 2>/dev/null || true
  [[ -n $p1 ]] && kill "$p1" 2>/dev/null || true
  [[ -n $p3 ]] && kill "$p3" 2>/dev/null || true
  [[ -n $p1 ]] && wait "$p1" 2>/dev/null || true
  [[ -n $p3 ]] && wait "$p3" 2>/dev/null || true
  rm -rf "$tmp"
}
trap cleanup EXIT
mkdir -p "$target" "$updates/001-slow/files"
echo payload >"$updates/001-slow/files/marker"
cat >"$updates/001-slow/post.sh" <<'HOOK'
state="$1/.hostpatch"
echo "$$" >>"$state/hook-pids"
for _ in $(seq 1 250); do
  [[ -f $state/release ]] && exit 0
  sleep 0.02
done
exit 1
HOOK
hook_lines() {
  if [[ -f $state/hook-pids ]]; then wc -l <"$state/hook-pids"; else echo 0; fi
}
"$hp" "$target" "$updates" >"$tmp/first.out" 2>&1 & p1=$!
first_started=no
for _ in $(seq 1 200); do
  if [[ $(hook_lines) -ge 1 ]]; then first_started=yes; break; fi
  sleep 0.025
done
"$hp" "$target" "$updates" >"$tmp/second.out" 2>&1
rc2=$?
lock_after_second=no
[[ -e $state/lock ]] && lock_after_second=yes
"$hp" "$target" "$updates" >"$tmp/third.out" 2>&1 & p3=$!
concurrent=no
for _ in $(seq 1 160); do
  if [[ $(hook_lines) -ge 2 ]]; then concurrent=yes; break; fi
  sleep 0.025
done
touch "$state/release"
wait "$p1" 2>/dev/null; rc1=$?
wait "$p3" 2>/dev/null; rc3=$?
final_hook_lines=$(hook_lines)
echo "first_hook_started=$first_started"
echo "second_exit=$rc2"
echo "lock_after_second=$lock_after_second"
echo "concurrent_hook_starts=$concurrent"
echo "hook_start_lines=$final_hook_lines"
echo "first_exit=$rc1 third_exit=$rc3"
echo "second_stderr:"
cat "$tmp/second.out"
echo "third_stderr:"
cat "$tmp/third.out"
if [[ $rc2 -ne 3 || $lock_after_second == no || $concurrent == yes ]]; then
  echo "PROBLEM: the contender disturbed the live lock and allowed overlapping application"
  exit 1
fi
echo "OK: contender exited 3 without disturbing the live lock"
