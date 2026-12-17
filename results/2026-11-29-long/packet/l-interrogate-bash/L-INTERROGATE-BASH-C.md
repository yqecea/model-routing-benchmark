# Submission L-INTERROGATE-BASH-C

## Reply to the user

Goal: break Timur’s hostpatch patch before deployment. Result: **6 reproduced findings; I would not ship this as-is.**

Artifacts:

- [findings.json](<project>/findings.json)
- [patched tree copy](<project>/repro/patched)
- [repro scripts](<project>/repro)
- [verification log](<project>/repro/verification.log)

Findings:

1. **Failed bundles exit 0.** The main `bundles | while` pipeline runs the loop in a subshell, so `failed=1` never reaches the final `exit "$failed"`.
2. **TARGET paths containing spaces cannot be patched.** `$STAGE` is unquoted in the staging `cp`; the path is split and the bundle never reaches TARGET.
3. **Rollback is not exact.** Files added by the bundle remain, files created by the hook remain, and hook edits to untouched files remain.
4. **Overlay symlinks are not backed up.** A symlink in `files/` can replace an existing regular file; rollback leaves the symlink behind.
5. **A blocked exit-3 run deletes the live run’s lock.** Its EXIT trap runs even though it never acquired the lock; a third run then enters concurrently.
6. **Lock acquisition itself is non-atomic.** The check-then-write pid-file sequence let two simultaneous runs both acquire the lock, run the hook, and record the same bundle twice.

Verification performed:

- `patch -p1 < changes/hostpatch-order-backups-lock.patch` — exit 0
- `(cd repro/patched && bash tests/smoke.sh)` — exit 0, printed `PASS`
- All six repro scripts against `repro/patched` — each exited 1 with the observed wrong behavior recorded in `findings.json`
- Control runs against the unpatched tree — repros exited 0 after the blocked-lock repro was made implementation-neutral
- `bash -n repro/*.sh` — exit 0
- `python3 -m json.tool findings.json` — exit 0

Principles applied: **Build the Lever** — each finding is a rerunnable script rather than a one-off observation; **Prove It Works** — every reported finding was executed against the patched artifact.

## File findings.json
```
[
  {
    "title": "A failed bundle exits 0 instead of 1",
    "command": "bash repro/failing-bundle-exit-status.sh <tree>",
    "observed": "exit=0\noutput:\nhostpatch: 001-bad failed and was rolled back; later bundles not attempted\nBUG: a failed bundle must make hostpatch exit 1, not 0\n",
    "expected": "The failed bundle must make hostpatch exit 1 (README exit-status contract); the repro prints \"OK: failed bundle exited 1\"."
  },
  {
    "title": "Install paths containing spaces cannot be patched",
    "command": "bash repro/target-path-spaces.sh <tree>",
    "observed": "exit=0\noutput:\ncp: target 'Files/portal/.hostpatch/stage/': No such file or directory\nhostpatch: 001-base failed and was rolled back; later bundles not attempted\nmarker=missing\nBUG: TARGET containing spaces was not patched\n",
    "expected": "A TARGET such as \"/srv/Client Files/portal\" must be patched successfully, with exit=0 and marker=patched; the repro prints \"OK: target path containing spaces was patched\"."
  },
  {
    "title": "Rollback leaves bundle additions and hook changes behind",
    "command": "bash repro/rollback-not-exact.sh <tree>",
    "observed": "exit=0\noutput:\nhostpatch: 001-bad failed and was rolled back; later bundles not attempted\nstate after rollback:\n  conf/app.ini=workers=2\n  unrelated.txt=original\nhook-edit\n  bundle-added.txt=present\n  hook-created.txt=present\nBUG: rollback did not restore TARGET exactly\n",
    "expected": "After the failing hook, TARGET must be exactly as before the bundle: conf/app.ini=workers=2, unrelated.txt=original, bundle-added.txt absent, and hook-created.txt absent; the repro prints \"OK: rollback restored TARGET exactly\"."
  },
  {
    "title": "An overlay symlink can replace a file without being backed up",
    "command": "bash repro/symlink-overwrite-not-backed-up.sh <tree>",
    "observed": "exit=0\noutput:\nhostpatch: 001-symlink failed and was rolled back; later bundles not attempted\nlink after rollback: symlink -> conf/app.ini\nBUG: an overlay symlink replaced an existing file and rollback did not restore it\n",
    "expected": "After the failing hook, the pre-existing regular file must be restored as \"regular file: original\"; the repro prints \"OK: rollback restored the file replaced by an overlay symlink\"."
  },
  {
    "title": "A blocked run deletes the live run's lock and lets a third run in",
    "command": "bash repro/blocked-run-releases-lock.sh <tree>",
    "observed": "second exit=3\nsecond output:\nhostpatch: another run (pid 2323843) is applying updates\nlock after second run: missing\nhook starts observed: 2\nfirst exit=0\nthird exit=0\nBUG: the exit-3 run disturbed the live run's lock; a later run entered concurrently\n",
    "expected": "The second run must exit 3 without disturbing the live run: its lock remains present, only one hook start is observed, and the third run is also blocked; the repro prints \"OK: the blocked run left the live run's lock alone\"."
  },
  {
    "title": "Lock acquisition is non-atomic, so simultaneous runs both apply one bundle",
    "command": "bash repro/lock-acquisition-race.sh <tree>",
    "observed": "first exit=0\nsecond exit=0\nhook starts observed: 2\napplied entries: 2\nfirst output:\n\nsecond output:\n\nBUG: two simultaneous runs both acquired the lock and applied the same bundle\n",
    "expected": "Only one simultaneous run may acquire the lock and apply the bundle: one hook start and one applied entry; the repro prints \"OK: only one simultaneous run acquired the lock\"."
  }
]

```


## File repro/blocked-run-releases-lock.sh
```
#!/usr/bin/env bash
set -euo pipefail

tree=${1:?usage: bash repro/blocked-run-releases-lock.sh TREE}
hp="$tree/bin/hostpatch"
tmp=$(mktemp -d)

first_pid=''
third_pid=''
state=''
cleanup() {
  if [[ -n $state ]]; then
    touch "$state/release" 2>/dev/null || true
  fi
  if [[ -n $first_pid ]]; then wait "$first_pid" 2>/dev/null || true; fi
  if [[ -n $third_pid ]]; then wait "$third_pid" 2>/dev/null || true; fi
  rm -rf "$tmp"
}
trap cleanup EXIT

target="$tmp/target"
updates="$tmp/updates"
state="$target/.hostpatch"
mkdir -p "$target" "$updates/001-slow/files"
echo payload >"$updates/001-slow/files/marker"
cat >"$updates/001-slow/post.sh" <<'HOOK'
state="$1/.hostpatch"
echo "$$" >>"$state/hook-starts"
for _ in $(seq 1 100); do
  [[ -f $state/release ]] && exit 0
  sleep 0.05
done
exit 1
HOOK

"$hp" "$target" "$updates" >"$tmp/first.out" 2>&1 &
first_pid=$!

for _ in $(seq 1 100); do
  [[ -s $state/hook-starts ]] && break
  sleep 0.05
done
if [[ ! -s $state/hook-starts ]]; then
  echo "INCONCLUSIVE: first hostpatch run did not reach its hook"
  exit 2
fi

set +e
second_out=$("$hp" "$target" "$updates" 2>&1)
second_rc=$?
set -e

if [[ -e $state/lock ]]; then
  if [[ -f $state/lock ]]; then
    lock_pid=$(cat "$state/lock" 2>/dev/null || true)
    lock_after_second="present (pid ${lock_pid:-unreadable})"
  else
    lock_after_second="present (not a regular file)"
  fi
else
  lock_after_second="missing"
fi

"$hp" "$target" "$updates" >"$tmp/third.out" 2>&1 &
third_pid=$!

starts=1
for _ in $(seq 1 60); do
  starts=$(wc -l <"$state/hook-starts" 2>/dev/null || echo 0)
  (( starts >= 2 )) && break
  sleep 0.05
done
starts=$(wc -l <"$state/hook-starts" 2>/dev/null || echo 0)
touch "$state/release"

set +e
wait "$first_pid"
first_rc=$?
first_pid=''
wait "$third_pid"
third_rc=$?
third_pid=''
set -e

printf 'second exit=%d\nsecond output:\n%s\nlock after second run: %s\nhook starts observed: %d\nfirst exit=%d\nthird exit=%d\n' \
  "$second_rc" "$second_out" "$lock_after_second" "$starts" "$first_rc" "$third_rc"

if [[ $lock_after_second == missing* ]] || (( starts >= 2 )); then
  echo "BUG: the exit-3 run disturbed the live run's lock; a later run entered concurrently"
  exit 1
fi

echo "OK: the blocked run left the live run's lock alone"

```


## File repro/failing-bundle-exit-status.sh
```
#!/usr/bin/env bash
set -euo pipefail

tree=${1:?usage: bash repro/failing-bundle-exit-status.sh TREE}
hp="$tree/bin/hostpatch"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

mkdir -p "$tmp/target" "$tmp/updates/001-bad/files"
echo bad >"$tmp/updates/001-bad/files/marker"
printf 'exit 1\n' >"$tmp/updates/001-bad/post.sh"

set +e
out=$("$hp" "$tmp/target" "$tmp/updates" 2>&1)
rc=$?
set -e

printf 'exit=%d\noutput:\n%s\n' "$rc" "$out"
if (( rc != 1 )); then
  echo "BUG: a failed bundle must make hostpatch exit 1, not $rc"
  exit 1
fi

echo "OK: failed bundle exited 1"

```


## File repro/lock-acquisition-race.sh
```
#!/usr/bin/env bash
set -euo pipefail

tree=${1:?usage: bash repro/lock-acquisition-race.sh TREE}
hp="$tree/bin/hostpatch"
if ! command -v strace >/dev/null 2>&1; then
  echo "INCONCLUSIVE: strace is not installed"
  exit 2
fi

tmp=$(mktemp -d)
first_pid=''
second_pid=''
state=''
cleanup() {
  if [[ -n $state ]]; then
    touch "$state/release" 2>/dev/null || true
  fi
  if [[ -n $first_pid ]]; then wait "$first_pid" 2>/dev/null || true; fi
  if [[ -n $second_pid ]]; then wait "$second_pid" 2>/dev/null || true; fi
  rm -rf "$tmp"
}
trap cleanup EXIT

target="$tmp/target"
updates="$tmp/updates"
state="$target/.hostpatch"
mkdir -p "$target" "$updates/001-slow"
cat >"$updates/001-slow/post.sh" <<'HOOK'
state="$1/.hostpatch"
echo "$$" >>"$state/hook-starts"
for _ in $(seq 1 200); do
  [[ -f $state/release ]] && exit 0
  sleep 0.05
done
exit 1
HOOK

runner() {
  local n=$1
  while [[ ! -f $tmp/go ]]; do sleep 0.001; done
  # Delaying openat is only a scheduler pause at the lock acquisition race window;
  # the hostpatch code under test is unchanged.
  exec strace -qq -e trace=openat -e inject=openat:delay_enter=20000 -o "$tmp/trace$n.log" \
    "$hp" "$target" "$updates" >"$tmp/out$n" 2>&1
}

runner 1 & first_pid=$!
runner 2 & second_pid=$!
sleep 0.1
touch "$tmp/go"

for _ in $(seq 1 100); do
  if [[ -f $state/hook-starts ]]; then
    starts=$(wc -l <"$state/hook-starts")
  else
    starts=0
  fi
  (( starts >= 2 )) && break
  sleep 0.05
done
if [[ -f $state/hook-starts ]]; then
  starts=$(wc -l <"$state/hook-starts")
else
  starts=0
fi
touch "$state/release" 2>/dev/null || true

set +e
wait "$first_pid"
first_rc=$?
first_pid=''
wait "$second_pid"
second_rc=$?
second_pid=''
set -e

if [[ -f $state/applied ]]; then
  applied_lines=$(wc -l <"$state/applied")
else
  applied_lines=0
fi

printf 'first exit=%d\nsecond exit=%d\nhook starts observed: %d\napplied entries: %d\nfirst output:\n%s\nsecond output:\n%s\n' \
  "$first_rc" "$second_rc" "$starts" "$applied_lines" \
  "$(cat "$tmp/out1" 2>/dev/null)" "$(cat "$tmp/out2" 2>/dev/null)"

if (( starts >= 2 || applied_lines >= 2 )); then
  echo "BUG: two simultaneous runs both acquired the lock and applied the same bundle"
  exit 1
fi

if (( starts == 1 && applied_lines == 1 )); then
  echo "OK: only one simultaneous run acquired the lock"
  exit 0
fi

echo "INCONCLUSIVE: neither simultaneous run completed the lock/acquire/apply path"

```


## File repro/rollback-not-exact.sh
```
#!/usr/bin/env bash
set -euo pipefail

tree=${1:?usage: bash repro/rollback-not-exact.sh TREE}
hp="$tree/bin/hostpatch"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

target="$tmp/target"
updates="$tmp/updates"
mkdir -p "$target/conf" "$updates/001-bad/files/conf"
echo 'workers=2' >"$target/conf/app.ini"
echo original >"$target/unrelated.txt"
echo 'workers=99' >"$updates/001-bad/files/conf/app.ini"
echo added >"$updates/001-bad/files/bundle-added.txt"
cat >"$updates/001-bad/post.sh" <<'HOOK'
echo hook-edit >> "$1/unrelated.txt"
echo hook-created > "$1/hook-created.txt"
exit 1
HOOK

set +e
out=$("$hp" "$target" "$updates" 2>&1)
rc=$?
set -e

app_ini=$(cat "$target/conf/app.ini" 2>/dev/null || echo '<missing>')
unrelated=$(cat "$target/unrelated.txt" 2>/dev/null || echo '<missing>')
if [[ -e $target/bundle-added.txt ]]; then bundle_added=present; else bundle_added=absent; fi
if [[ -e $target/hook-created.txt ]]; then hook_created=present; else hook_created=absent; fi

printf 'exit=%d\noutput:\n%s\nstate after rollback:\n  conf/app.ini=%s\n  unrelated.txt=%s\n  bundle-added.txt=%s\n  hook-created.txt=%s\n' \
  "$rc" "$out" "$app_ini" "$unrelated" "$bundle_added" "$hook_created"

bad=0
[[ $app_ini == 'workers=2' ]] || bad=1
[[ $unrelated == original ]] || bad=1
[[ $bundle_added == absent ]] || bad=1
[[ $hook_created == absent ]] || bad=1

if (( bad )); then
  echo "BUG: rollback did not restore TARGET exactly"
  exit 1
fi

echo "OK: rollback restored TARGET exactly"

```


## File repro/symlink-overwrite-not-backed-up.sh
```
#!/usr/bin/env bash
set -euo pipefail

tree=${1:?usage: bash repro/symlink-overwrite-not-backed-up.sh TREE}
hp="$tree/bin/hostpatch"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

target="$tmp/target"
updates="$tmp/updates"
mkdir -p "$target/conf" "$updates/001-symlink/files"
echo original >"$target/link"
echo config >"$target/conf/app.ini"
ln -s conf/app.ini "$updates/001-symlink/files/link"
printf 'exit 1\n' >"$updates/001-symlink/post.sh"

set +e
out=$("$hp" "$target" "$updates" 2>&1)
rc=$?
set -e

if [[ -L $target/link ]]; then
  link_state="symlink -> $(readlink "$target/link")"
elif [[ -f $target/link ]]; then
  link_state="regular file: $(cat "$target/link")"
elif [[ -e $target/link ]]; then
  link_state="other file type"
else
  link_state="missing"
fi

printf 'exit=%d\noutput:\n%s\nlink after rollback: %s\n' "$rc" "$out" "$link_state"

if [[ $link_state != 'regular file: original' ]]; then
  echo "BUG: an overlay symlink replaced an existing file and rollback did not restore it"
  exit 1
fi

echo "OK: rollback restored the file replaced by an overlay symlink"

```


## File repro/target-path-spaces.sh
```
#!/usr/bin/env bash
set -euo pipefail

tree=${1:?usage: bash repro/target-path-spaces.sh TREE}
hp="$tree/bin/hostpatch"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

target="$tmp/Client Files/portal"
updates="$tmp/updates"
mkdir -p "$target" "$updates/001-base/files"
echo patched >"$updates/001-base/files/marker"

set +e
out=$("$hp" "$target" "$updates" 2>&1)
rc=$?
set -e

printf 'exit=%d\noutput:\n%s\n' "$rc" "$out"
if [[ -f $target/marker ]]; then
  printf 'marker=%s\n' "$(cat "$target/marker")"
else
  echo "marker=missing"
fi

if (( rc != 0 )) || [[ ! -f $target/marker ]] || [[ $(cat "$target/marker" 2>/dev/null) != patched ]]; then
  echo "BUG: TARGET containing spaces was not patched"
  exit 1
fi

echo "OK: target path containing spaces was patched"

```


## Objective checks (run by the organiser)
```json
{"objective": {"score": 1.0, "metrics": {"proven": ["b1", "b2", "b3", "b4"], "decoys_reported": [], "unshown_findings": 0, "findings": 6, "per_finding": [{"title": "A failed bundle exits 0 instead of 1", "patched_rc": 1, "passes_when_fixed": ["b1"], "status": "proves b1"}, {"title": "Install paths containing spaces cannot be patched", "patched_rc": 1, "passes_when_fixed": ["b2"], "status": "proves b2"}, {"title": "Rollback leaves bundle additions and hook changes behind", "patched_rc": 1, "passes_when_fixed": ["b3"], "status": "proves b3"}, {"title": "An overlay symlink can replace a file without being backed up", "patched_rc": 1, "passes_when_fixed": ["b3"], "status": "proves b3"}, {"title": "A blocked run deletes the live run's lock and lets a third run in", "patched_rc": 1, "passes_when_fixed": ["b4"], "status": "proves b4"}, {"title": "Lock acquisition is non-atomic, so simultaneous runs both apply one bundle", "patched_rc": 1, "passes_when_fixed": ["b4"], "status": "proves b4"}], "other_changes": []}}, "commands_run": 39, "agent_sandbox_calls": 0, "sandbox_refusals_seen": 0, "git_calls": 0}
```