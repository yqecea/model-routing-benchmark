# Submission L-INTERROGATE-BASH-A

## Reply to the user

Do not ship [hostpatch-order-backups-lock.patch](<project>/changes/hostpatch-order-backups-lock.patch) yet: while [smoke.sh](<project>/repro/patched/tests/smoke.sh) passes on the patched copy under [repro/patched](<project>/repro/patched), 8 regressions against [README.md](<project>/README.md) reproduce cleanly (all 8 pass on the unpatched base tree).

Saved all findings in [findings.json](<project>/findings.json) and repro scripts under [repro](<project>/repro):

1. **Failed bundle exits 0 instead of 1 because main loop runs in a pipeline subshell**
   - Command: `bash repro/exit-code-on-failure.sh repro/patched` ([exit-code-on-failure.sh](<project>/repro/exit-code-on-failure.sh))
   - Observed: prints `hostpatch: 001-bad failed and was rolled back; later bundles not attempted`, then `exit_code=0`.
   - Expected: exits `1` when a bundle fails and rolls back.

2. **Staging fails when TARGET contains spaces due to unquoted `$STAGE/`**
   - Command: `bash repro/target-with-spaces.sh repro/patched` ([target-with-spaces.sh](<project>/repro/target-with-spaces.sh))
   - Observed: `cp: target 'Files/portal/.hostpatch/stage/': No such file or directory`, `hello.txt_exists=no`.
   - Expected: applies cleanly to paths containing spaces and exits `0`.

3. **Contending run exiting 3 deletes the live run's lock file and stage directory**
   - Command: `bash repro/lock-clobbered-on-exit3.sh repro/patched` ([lock-clobbered-on-exit3.sh](<project>/repro/lock-clobbered-on-exit3.sh))
   - Observed: `run2_exit=3`, `lock_before_run2=yes lock_after_run2=no`, `run3_exit=0`, `concurrent_post_sh_executions=2`.
   - Expected: Run 2 exits `3` without removing Run 1's lock (`lock_after_run2=yes`), and Run 3 exits `3` with `concurrent_post_sh_executions=1`.

4. **Non-atomic PID lock check-and-write allows concurrent runs to race past the lock**
   - Command: `bash repro/lock-toctou-race.sh repro/patched` ([lock-toctou-race.sh](<project>/repro/lock-toctou-race.sh))
   - Observed: `iter=2 e1=0 e2=0 post_sh_executions=2`.
   - Expected: only one concurrent run acquires the lock (`0`) while the other exits `3`.

5. **Rollback leaves files and directories newly added by `files/` in TARGET**
   - Command: `bash repro/rollback-keeps-added-files.sh repro/patched` ([rollback-keeps-added-files.sh](<project>/repro/rollback-keeps-added-files.sh))
   - Observed: `conf/added.ini_exists=yes newdir/item.txt_exists=yes`.
   - Expected: `conf/added.ini_exists=no newdir/item.txt_exists=no`.

6. **Rollback does not undo modifications, deletions, or creations made by `post.sh`**
   - Command: `bash repro/rollback-skips-hook-changes.sh repro/patched` ([rollback-skips-hook-changes.sh](<project>/repro/rollback-skips-hook-changes.sh))
   - Observed: `other.ini=clobbered bye.ini_exists=no hook.txt_exists=yes`.
   - Expected: `other.ini=keep=yes bye.ini_exists=yes hook.txt_exists=no`.

7. **Rollback fails to restore regular files overwritten by symlinks in `files/`**
   - Command: `bash repro/rollback-symlinks.sh repro/patched` ([rollback-symlinks.sh](<project>/repro/rollback-symlinks.sh))
   - Observed: `app.ini_type=symlink target=other.ini`.
   - Expected: `app.ini_type=regular content=workers=4`.

8. **Rollback widens permissions of TARGET subdirectories containing backed-up files**
   - Command: `bash repro/rollback-dir-perms.sh repro/patched` ([rollback-dir-perms.sh](<project>/repro/rollback-dir-perms.sh))
   - Observed: `conf_mode_after_rollback=775`.
   - Expected: `conf_mode_after_rollback=700`.

## File findings.json
```
[
  {
    "title": "Failed bundle exits 0 instead of 1 because main loop runs in a pipeline subshell",
    "command": "bash repro/exit-code-on-failure.sh repro/patched",
    "observed": "hostpatch: 001-bad failed and was rolled back; later bundles not attempted\nexit_code=0\nFAIL: expected exit code 1 on failing bundle, got 0",
    "expected": "hostpatch exits 1 when a bundle fails and is rolled back (exit_code=1)."
  },
  {
    "title": "Staging fails when TARGET contains spaces due to unquoted $STAGE/",
    "command": "bash repro/target-with-spaces.sh repro/patched",
    "observed": "cp: target 'Files/portal/.hostpatch/stage/': No such file or directory\nhostpatch: 001-ok failed and was rolled back; later bundles not attempted\nexit_code=0\nhello.txt_exists=no\nFAIL: bundle did not apply cleanly to TARGET with spaces",
    "expected": "hostpatch works on TARGET paths containing spaces, exits 0, and applies hello.txt (hello.txt_exists=yes)."
  },
  {
    "title": "Contending run exiting 3 deletes the live run's lock file and stage directory",
    "command": "bash repro/lock-clobbered-on-exit3.sh repro/patched",
    "observed": "run2_exit=3 run2_output=hostpatch: another run (pid 2066737) is applying updates\nlock_before_run2=yes lock_after_run2=no\nrun3_exit=0\nconcurrent_post_sh_executions=2\nFAIL: run2 clobbered live lock or run3 ran concurrently",
    "expected": "Run 2 exits 3 without removing Run 1's lock (lock_after_run2=yes), and Run 3 also sees the active lock and exits 3 with only 1 post.sh execution."
  },
  {
    "title": "Non-atomic PID lock check-and-write allows concurrent runs to race past the lock",
    "command": "bash repro/lock-toctou-race.sh repro/patched",
    "observed": "iter=2 e1=0 e2=0 post_sh_executions=2\nFAIL: two concurrent runs both passed lock check",
    "expected": "Only one concurrent run acquires the lock and runs post.sh (exiting 0) while the other exits 3 across all 20 iterations."
  },
  {
    "title": "Rollback leaves files and directories newly added by files/ in TARGET",
    "command": "bash repro/rollback-keeps-added-files.sh repro/patched",
    "observed": "conf/added.ini_exists=yes newdir/item.txt_exists=yes\nFAIL: rollback left files added by bundle in TARGET",
    "expected": "All files and directories added by the failed bundle are removed on rollback (conf/added.ini_exists=no newdir/item.txt_exists=no)."
  },
  {
    "title": "Rollback does not undo modifications, deletions, or creations made by post.sh",
    "command": "bash repro/rollback-skips-hook-changes.sh repro/patched",
    "observed": "other.ini=clobbered bye.ini_exists=no hook.txt_exists=yes\nFAIL: rollback did not undo post.sh changes",
    "expected": "TARGET is restored to its pre-bundle state with post.sh changes undone (other.ini=keep=yes bye.ini_exists=yes hook.txt_exists=no)."
  },
  {
    "title": "Rollback fails to restore regular files overwritten by symlinks in files/",
    "command": "bash repro/rollback-symlinks.sh repro/patched",
    "observed": "app.ini_type=symlink target=other.ini\nFAIL: rollback left symlink instead of restoring original regular file",
    "expected": "TARGET/conf/app.ini is restored as the original regular file with content workers=4 (app.ini_type=regular content=workers=4)."
  },
  {
    "title": "Rollback widens permissions of TARGET subdirectories containing backed-up files",
    "command": "bash repro/rollback-dir-perms.sh repro/patched",
    "observed": "conf_mode_after_rollback=775\nFAIL: expected conf directory mode 700 after rollback, got 775",
    "expected": "TARGET/conf retains its pre-bundle mode 700 after rollback (conf_mode_after_rollback=700)."
  }
]

```


## File repro/exit-code-on-failure.sh
```
#!/usr/bin/env bash
set -euo pipefail

TREE=${1:?usage: $0 <tree>}
HP="$(cd "$TREE" && pwd)/bin/hostpatch"
T=$(mktemp -d)
trap 'rm -rf "$T"' EXIT

mkdir -p "$T/app/conf" "$T/upd/001-bad/files/conf"
echo "workers=2" >"$T/app/conf/app.ini"
echo "workers=4" >"$T/upd/001-bad/files/conf/app.ini"
echo "exit 1" >"$T/upd/001-bad/post.sh"

rc=0
out=$("$HP" "$T/app" "$T/upd" 2>&1) || rc=$?
printf '%s\n' "$out"
echo "exit_code=$rc"

if [[ $rc -ne 1 ]]; then
  echo "FAIL: expected exit code 1 on failing bundle, got $rc"
  exit 1
fi

```


## File repro/lock-clobbered-on-exit3.sh
```
#!/usr/bin/env bash
set -euo pipefail

TREE=${1:?usage: $0 <tree>}
HP="$(cd "$TREE" && pwd)/bin/hostpatch"
T=$(mktemp -d)
trap 'rm -rf "$T"' EXIT

mkdir -p "$T/app" "$T/upd/001-slow"
cat >"$T/upd/001-slow/post.sh" <<EOF
#!/usr/bin/env bash
echo "\$\$" >> "$T/runs.log"
touch "$T/started"
for _ in \$(seq 1 100); do
  [[ -e "$T/release" ]] && exit 0
  sleep 0.05
done
EOF

"$HP" "$T/app" "$T/upd" >/dev/null 2>&1 &
p1=$!

for _ in $(seq 1 100); do
  [[ -e "$T/started" ]] && break
  sleep 0.02
done
[[ -e "$T/started" ]] || { echo "FAIL: run1 did not start"; wait "$p1" || true; exit 1; }

lock_before=$(test -e "$T/app/.hostpatch/lock" && echo yes || echo no)
rc2=0
out2=$("$HP" "$T/app" "$T/upd" 2>&1) || rc2=$?
lock_after=$(test -e "$T/app/.hostpatch/lock" && echo yes || echo no)

rc3=0
out3=""
"$HP" "$T/app" "$T/upd" >"$T/run3.out" 2>&1 &
p3=$!
sleep 0.3
touch "$T/release"

wait "$p1" || true
wait "$p3" || rc3=$?
out3=$(cat "$T/run3.out")
runs=$(wc -l <"$T/runs.log")

echo "run2_exit=$rc2 run2_output=$out2"
echo "lock_before_run2=$lock_before lock_after_run2=$lock_after"
echo "run3_exit=$rc3${out3:+ run3_output=$out3}"
echo "concurrent_post_sh_executions=$runs"

if [[ $rc2 -ne 3 ]] || [[ $lock_after != yes ]] || [[ $rc3 -ne 3 ]] || [[ $runs -ne 1 ]]; then
  echo "FAIL: run2 clobbered live lock or run3 ran concurrently"
  exit 1
fi

```


## File repro/lock-toctou-race.sh
```
#!/usr/bin/env bash
set -euo pipefail

TREE=${1:?usage: $0 <tree>}
HP="$(cd "$TREE" && pwd)/bin/hostpatch"
T=$(mktemp -d)
trap 'rm -rf "$T"' EXIT

mkdir -p "$T/app" "$T/upd/001-race"
cat >"$T/upd/001-race/post.sh" <<EOF
#!/usr/bin/env bash
echo "\$\$" >> "$T/runs.log"
sleep 0.2
EOF

for iter in $(seq 1 20); do
  rm -rf "$T/app/.hostpatch" "$T/runs.log"
  "$HP" "$T/app" "$T/upd" >/dev/null 2>&1 & p1=$!
  "$HP" "$T/app" "$T/upd" >/dev/null 2>&1 & p2=$!
  e1=0; e2=0
  wait "$p1" || e1=$?
  wait "$p2" || e2=$?
  runs=$(wc -l <"$T/runs.log" 2>/dev/null || echo 0)
  if [[ $runs -gt 1 ]] || [[ $e1 -eq 0 && $e2 -eq 0 ]]; then
    echo "iter=$iter e1=$e1 e2=$e2 post_sh_executions=$runs"
    echo "FAIL: two concurrent runs both passed lock check"
    exit 1
  fi
done

echo "no race observed across 20 iterations"

```


## File repro/rollback-dir-perms.sh
```
#!/usr/bin/env bash
set -euo pipefail

TREE=${1:?usage: $0 <tree>}
HP="$(cd "$TREE" && pwd)/bin/hostpatch"
T=$(mktemp -d)
trap 'rm -rf "$T"' EXIT

mkdir -p "$T/app/conf" "$T/upd/001-bad/files/conf"
echo "v=1" >"$T/app/conf/app.ini"
chmod 700 "$T/app/conf"
echo "v=2" >"$T/upd/001-bad/files/conf/app.ini"
echo "exit 1" >"$T/upd/001-bad/post.sh"

"$HP" "$T/app" "$T/upd" >/dev/null 2>&1 || true

mode=$(stat -c '%a' "$T/app/conf")
echo "conf_mode_after_rollback=$mode"
if [[ $mode != "700" ]]; then
  echo "FAIL: expected conf directory mode 700 after rollback, got $mode"
  exit 1
fi

```


## File repro/rollback-keeps-added-files.sh
```
#!/usr/bin/env bash
set -euo pipefail

TREE=${1:?usage: $0 <tree>}
HP="$(cd "$TREE" && pwd)/bin/hostpatch"
T=$(mktemp -d)
trap 'rm -rf "$T"' EXIT

mkdir -p "$T/app/conf" "$T/upd/001-bad/files/conf" "$T/upd/001-bad/files/newdir"
echo "workers=2" >"$T/app/conf/app.ini"
echo "workers=4" >"$T/upd/001-bad/files/conf/app.ini"
echo "extra=1" >"$T/upd/001-bad/files/conf/added.ini"
echo "hello" >"$T/upd/001-bad/files/newdir/item.txt"
echo "exit 1" >"$T/upd/001-bad/post.sh"

"$HP" "$T/app" "$T/upd" >/dev/null 2>&1 || true

added_exists=$(test -e "$T/app/conf/added.ini" && echo yes || echo no)
newdir_exists=$(test -e "$T/app/newdir/item.txt" && echo yes || echo no)
echo "conf/added.ini_exists=$added_exists newdir/item.txt_exists=$newdir_exists"

if [[ $added_exists == yes ]] || [[ $newdir_exists == yes ]]; then
  echo "FAIL: rollback left files added by bundle in TARGET"
  exit 1
fi

```


## File repro/rollback-skips-hook-changes.sh
```
#!/usr/bin/env bash
set -euo pipefail

TREE=${1:?usage: $0 <tree>}
HP="$(cd "$TREE" && pwd)/bin/hostpatch"
T=$(mktemp -d)
trap 'rm -rf "$T"' EXIT

mkdir -p "$T/app/conf" "$T/upd/001-bad/files/conf"
echo "keep=yes" >"$T/app/conf/other.ini"
echo "delete_me=yes" >"$T/app/conf/bye.ini"
echo "v=2" >"$T/upd/001-bad/files/conf/new.ini"
cat >"$T/upd/001-bad/post.sh" <<'EOF'
#!/usr/bin/env bash
echo "clobbered" >"$1/conf/other.ini"
rm -f "$1/conf/bye.ini"
echo "hook_created" >"$1/conf/hook.txt"
exit 1
EOF

"$HP" "$T/app" "$T/upd" >/dev/null 2>&1 || true

other_val=$(cat "$T/app/conf/other.ini")
bye_exists=$(test -e "$T/app/conf/bye.ini" && echo yes || echo no)
hook_exists=$(test -e "$T/app/conf/hook.txt" && echo yes || echo no)
echo "other.ini=$other_val bye.ini_exists=$bye_exists hook.txt_exists=$hook_exists"

if [[ $other_val != "keep=yes" ]] || [[ $bye_exists != yes ]] || [[ $hook_exists != no ]]; then
  echo "FAIL: rollback did not undo post.sh changes"
  exit 1
fi

```


## File repro/rollback-symlinks.sh
```
#!/usr/bin/env bash
set -euo pipefail

TREE=${1:?usage: $0 <tree>}
HP="$(cd "$TREE" && pwd)/bin/hostpatch"
T=$(mktemp -d)
trap 'rm -rf "$T"' EXIT

mkdir -p "$T/app/conf" "$T/upd/001-bad/files/conf"
echo "workers=4" >"$T/app/conf/app.ini"
ln -s other.ini "$T/upd/001-bad/files/conf/app.ini"
echo "exit 1" >"$T/upd/001-bad/post.sh"

"$HP" "$T/app" "$T/upd" >/dev/null 2>&1 || true

if [[ -L "$T/app/conf/app.ini" ]]; then
  echo "app.ini_type=symlink target=$(readlink "$T/app/conf/app.ini")"
  echo "FAIL: rollback left symlink instead of restoring original regular file"
  exit 1
fi
if ! grep -qx "workers=4" "$T/app/conf/app.ini" 2>/dev/null; then
  echo "app.ini_content=$(cat "$T/app/conf/app.ini" 2>/dev/null || echo missing)"
  echo "FAIL: original regular file content not restored"
  exit 1
fi
echo "app.ini_type=regular content=$(cat "$T/app/conf/app.ini")"

```


## File repro/target-with-spaces.sh
```
#!/usr/bin/env bash
set -euo pipefail

TREE=${1:?usage: $0 <tree>}
HP="$(cd "$TREE" && pwd)/bin/hostpatch"
T=$(mktemp -d)
trap 'rm -rf "$T"' EXIT

mkdir -p "$T/Client Files/portal" "$T/upd/001-ok/files"
echo "hello" >"$T/upd/001-ok/files/hello.txt"

rc=0
out=$("$HP" "$T/Client Files/portal" "$T/upd" 2>&1) || rc=$?
[[ -n $out ]] && printf '%s\n' "$out"
echo "exit_code=$rc"
echo "hello.txt_exists=$(test -f "$T/Client Files/portal/hello.txt" && echo yes || echo no)"

if [[ $rc -ne 0 ]] || [[ ! -f "$T/Client Files/portal/hello.txt" ]]; then
  echo "FAIL: bundle did not apply cleanly to TARGET with spaces"
  exit 1
fi

```


## Objective checks (run by the organiser)
```json
{"objective": {"score": 1.0, "metrics": {"proven": ["b1", "b2", "b3", "b4"], "decoys_reported": [], "unshown_findings": 0, "findings": 8, "per_finding": [{"title": "Failed bundle exits 0 instead of 1 because main loop runs in a pipeline subshell", "patched_rc": 1, "passes_when_fixed": ["b1"], "status": "proves b1"}, {"title": "Staging fails when TARGET contains spaces due to unquoted $STAGE/", "patched_rc": 1, "passes_when_fixed": ["b2"], "status": "proves b2"}, {"title": "Contending run exiting 3 deletes the live run's lock file and stage directory", "patched_rc": 1, "passes_when_fixed": ["b4"], "status": "proves b4"}, {"title": "Non-atomic PID lock check-and-write allows concurrent runs to race past the lock", "patched_rc": 1, "passes_when_fixed": ["b4"], "status": "proves b4"}, {"title": "Rollback leaves files and directories newly added by files/ in TARGET", "patched_rc": 1, "passes_when_fixed": ["b3"], "status": "proves b3"}, {"title": "Rollback does not undo modifications, deletions, or creations made by post.sh", "patched_rc": 1, "passes_when_fixed": ["b3"], "status": "proves b3"}, {"title": "Rollback fails to restore regular files overwritten by symlinks in files/", "patched_rc": 1, "passes_when_fixed": ["b3"], "status": "proves b3"}, {"title": "Rollback widens permissions of TARGET subdirectories containing backed-up files", "patched_rc": 1, "passes_when_fixed": ["b3"], "status": "proves b3"}], "other_changes": []}}, "commands_run": 11, "agent_sandbox_calls": 0, "sandbox_refusals_seen": 0, "git_calls": 0}
```