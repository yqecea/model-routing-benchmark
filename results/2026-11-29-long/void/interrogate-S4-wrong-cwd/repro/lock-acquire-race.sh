#!/usr/bin/env bash
set -u
if [[ $# -ne 1 ]]; then echo "usage: $0 TREE" >&2; exit 2; fi
if ! command -v strace >/dev/null 2>&1; then
  echo "strace is required for this timing-controlled repro" >&2
  exit 2
fi
hp="$1/bin/hostpatch"
tmp=$(mktemp -d)
target="$tmp/target"
updates="$tmp/updates"
state="$target/.hostpatch"
p1=
p2=
cleanup() {
  touch "$state/release" 2>/dev/null || true
  [[ -n $p1 ]] && kill "$p1" 2>/dev/null || true
  [[ -n $p2 ]] && kill "$p2" 2>/dev/null || true
  [[ -n $p1 ]] && wait "$p1" 2>/dev/null || true
  [[ -n $p2 ]] && wait "$p2" 2>/dev/null || true
  rm -rf "$tmp"
}
trap cleanup EXIT
mkdir -p "$target" "$updates/001-slow/files"
echo payload >"$updates/001-slow/files/marker"
cat >"$updates/001-slow/post.sh" <<'HOOK'
state="$1/.hostpatch"
echo "$$" >>"$state/hook-starts"
for _ in $(seq 1 250); do
  [[ -f $state/release ]] && exit 0
  sleep 0.02
done
exit 1
HOOK
runner() {
  local n=$1
  while [[ ! -f $tmp/go ]]; do sleep 0.001; done
  # Delay only the open of the pid lock. This widens the check/write race window
  # without changing the shell code under test.
  exec strace -f -qq -P "$state/lock" -e trace=openat -e inject=openat:delay_enter=300000 -o "$tmp/trace$n.log" "$hp" "$target" "$updates" >"$tmp/out$n" 2>&1
}
runner 1 & p1=$!
runner 2 & p2=$!
sleep 0.1
touch "$tmp/go"
for _ in $(seq 1 240); do
  if [[ -f $state/hook-starts && $(wc -l <"$state/hook-starts") -ge 2 ]]; then break; fi
  if grep -q "another run" "$tmp/out1" "$tmp/out2" 2>/dev/null; then break; fi
  if grep -q "cannot create\|cannot stat\|cannot open" "$tmp/out1" "$tmp/out2" 2>/dev/null; then break; fi
  sleep 0.025
done
touch "$state/release" 2>/dev/null || true
wait "$p1" 2>/dev/null; rc1=$?
wait "$p2" 2>/dev/null; rc2=$?
if [[ -f $state/hook-starts ]]; then hook_starts=$(wc -l <"$state/hook-starts"); else hook_starts=0; fi
lock_rejected=no
[[ $rc1 -eq 3 || $rc2 -eq 3 ]] && lock_rejected=yes
stage_errors=no
grep -q "cannot create\|cannot stat\|cannot open" "$tmp/out1" "$tmp/out2" 2>/dev/null && stage_errors=yes
echo "runner_exits=$rc1,$rc2"
echo "lock_rejected=$lock_rejected"
echo "hook_start_lines=$hook_starts"
echo "stage_errors=$stage_errors"
echo "runner1_output:"
cat "$tmp/out1"
echo "runner2_output:"
cat "$tmp/out2"
if [[ $lock_rejected == no ]]; then
  echo "PROBLEM: two simultaneous runs both passed lock acquisition"
  exit 1
fi
echo "OK: one simultaneous run was rejected by the lock"
