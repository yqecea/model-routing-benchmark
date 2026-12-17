#!/usr/bin/env bash
# Small regression suite for prune-backups.sh. usage: tests/run-tests.sh
set -uo pipefail
export TZ=UTC LC_ALL=C

ROOT=$(cd "$(dirname "$0")/.." && pwd)
PRUNE=$ROOT/bin/prune-backups.sh
PASS=0 FAIL=0
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT

new_dir() { # NAME FILE... -> creates WORK/NAME with the files, prints its path
	local d=$WORK/$1
	shift
	mkdir -p "$d"
	local f
	for f in "$@"; do printf '%s\n' "$f" >"$d/$f"; done
	printf '%s\n' "$d"
}

left() { (cd "$1" && ls -1 | sort | tr '\n' ' '); }

check() { # NAME EXPECTED ACTUAL
	if [[ $2 == "$3" ]]; then
		PASS=$((PASS + 1))
		printf 'ok   %s\n' "$1"
	else
		FAIL=$((FAIL + 1))
		printf 'FAIL %s\n  want: %s\n  got:  %s\n' "$1" "$2" "$3"
	fi
}

daily_march() { # one snapshot per day, 2026-03-10 .. 2026-03-27 at 01:15
	local d out=()
	for d in {10..27}; do out+=("db-202603${d}-011500.tar.gz"); done
	printf '%s\n' "${out[@]}"
}

t_keep_daily() {
	local dir
	mapfile -t files < <(daily_march)
	dir=$(new_dir daily "${files[@]}")
	"$PRUNE" --now 2026-03-27T12:00:00 --keep-within 0 --keep-daily 3 --keep-weekly 0 --keep-monthly 0 "$dir" >/dev/null
	check "keeps the newest three days" \
		"db-20260325-011500.tar.gz db-20260326-011500.tar.gz db-20260327-011500.tar.gz " "$(left "$dir")"
}

t_weekly_newest_of_week() {
	local dir
	mapfile -t files < <(daily_march)
	dir=$(new_dir weekly "${files[@]}")
	"$PRUNE" --now 2026-03-27T12:00:00 --keep-within 0 --keep-daily 0 --keep-weekly 2 --keep-monthly 0 "$dir" >/dev/null
	# weeks: 16-22 March (newest 22nd) and 23-29 March (newest so far 27th)
	check "weekly keeps the newest of each week" \
		"db-20260322-011500.tar.gz db-20260327-011500.tar.gz " "$(left "$dir")"
}

t_within() {
	local dir
	dir=$(new_dir within db-20260327-011500.tar.gz db-20260326-231500.tar.gz db-20260326-121500.tar.gz db-20260325-231500.tar.gz)
	"$PRUNE" --now 2026-03-27T12:00:00 --keep-within 24 --keep-daily 0 --keep-weekly 0 --keep-monthly 0 "$dir" >/dev/null
	check "keep-within keeps the last 24 hours" \
		"db-20260326-121500.tar.gz db-20260326-231500.tar.gz db-20260327-011500.tar.gz " "$(left "$dir")"
}

t_sidecar_and_strangers() {
	local dir
	dir=$(new_dir side db-20260310-011500.tar.gz db-20260310-011500.tar.gz.sha256 db-20260327-011500.tar.gz notes.txt db-latest.tar.gz)
	"$PRUNE" --now 2026-03-27T12:00:00 --keep-within 0 --keep-daily 1 --keep-weekly 0 --keep-monthly 0 "$dir" >/dev/null
	check "sidecar goes with its snapshot, other files stay" \
		"db-20260327-011500.tar.gz db-latest.tar.gz notes.txt " "$(left "$dir")"
}

t_sets_are_separate() {
	local dir
	dir=$(new_dir sets db-20260320-011500.tar.gz db-20260321-011500.tar.gz web-assets-20260315-011500.tar.gz web-assets-20260316-011500.tar.gz)
	"$PRUNE" --now 2026-03-27T12:00:00 --keep-within 0 --keep-daily 1 --keep-weekly 0 --keep-monthly 0 "$dir" >/dev/null
	check "each set is rotated on its own" \
		"db-20260321-011500.tar.gz web-assets-20260316-011500.tar.gz " "$(left "$dir")"
}

t_dry_run() {
	local dir out
	mapfile -t files < <(daily_march)
	dir=$(new_dir dry "${files[@]}")
	out=$("$PRUNE" --dry-run --now 2026-03-27T12:00:00 --keep-daily 2 --keep-weekly 0 --keep-monthly 0 "$dir")
	check "dry run deletes nothing" "18" "$(ls -1 "$dir" | wc -l)"
	check "dry run reports what it would delete" "16" "$(grep -c '^would delete ' <<<"$out")"
}

t_bad_date_is_kept() {
	local dir err
	dir=$(new_dir bad db-20260230-011500.tar.gz db-20260327-011500.tar.gz db-20260326-011500.tar.gz)
	err=$("$PRUNE" --now 2026-03-27T12:00:00 --keep-within 0 --keep-daily 1 --keep-weekly 0 --keep-monthly 0 "$dir" 2>&1 >/dev/null)
	check "a stamp that is not a date is kept" "db-20260230-011500.tar.gz db-20260327-011500.tar.gz " "$(left "$dir")"
	check "and reported" "1" "$(grep -c 'db-20260230-011500.tar.gz' <<<"$err")"
}

t_lock() {
	local dir rc
	dir=$(new_dir lock db-20260327-011500.tar.gz)
	mkdir "$dir/.prune.lock"
	"$PRUNE" --now 2026-03-27T12:00:00 "$dir" >/dev/null 2>&1
	rc=$?
	check "refuses to run while locked" "3" "$rc"
}

t_config() {
	local dir
	mapfile -t files < <(daily_march)
	dir=$(new_dir config "${files[@]}")
	printf 'KEEP_WITHIN=0\nKEEP_DAILY=4   # four days\nKEEP_WEEKLY=0\nKEEP_MONTHLY=0\n' >"$WORK/prune.conf"
	"$PRUNE" --config "$WORK/prune.conf" --keep-daily 2 --now 2026-03-27T12:00:00 "$dir" >/dev/null
	check "command line wins over the config file" "2" "$(ls -1 "$dir" | wc -l)"
}

for t in $(declare -F | awk '$3 ~ /^t_/ {print $3}'); do "$t"; done
printf '%d passed, %d failed\n' "$PASS" "$FAIL"
((FAIL == 0))
