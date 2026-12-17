# Submission L-BUGFIX-BASH-A

## Reply to the user

I found and fixed both bugs in [prune-backups.sh](file://<project>/bin/prune-backups.sh), keeping all date math in pure bash, and added regression tests in [run-tests.sh](file://<project>/tests/run-tests.sh).

### What was wrong

1. **Leading-zero octal arithmetic (`08` / `09`)**:
   - In bash arithmetic (`$((...))` / `((...))`), zero-padded numbers are parsed as octal, so `08` and `09` fail with `value too great for base`.
   - `days_from_civil()` ([prune-backups.sh:124-132](file://<project>/bin/prune-backups.sh#L124-L132)), `stamp_epoch()` ([prune-backups.sh:134-137](file://<project>/bin/prune-backups.sh#L134-L137)), `days_in_month()` ([prune-backups.sh:159-168](file://<project>/bin/prune-backups.sh#L159-L168)), `set_keep()` ([prune-backups.sh:50-53](file://<project>/bin/prune-backups.sh#L50-L53)), and numeric `--now` ([prune-backups.sh:115-117](file://<project>/bin/prune-backups.sh#L115-L117)) did not force base-10 (`10#`).
   - Because `prune-backups.sh` runs without `set -e`, a failing `days_from_civil` call left `day=""`, `epoch=""`, and `iso_week` output empty (`""`), causing `take_bucket` to map all failing dates onto the empty bucket key `""` (and breaking the `KEEP_WITHIN` check). On November 9 (and subsequent days while November 9 remained in the directory), `*-20261109-*` took the `daily:` and `weekly:` empty keys, so `*-20261108-*` collided with it and was deleted immediately unless still saved by another rule.

2. **ISO week year-boundary bug in `iso_week()`** ([prune-backups.sh:139-157](file://<project>/bin/prune-backups.sh#L139-L157)):
   - `iso_week()` computed the Thursday of the week (`thursday`), but calculated the week number against `jan1` of the snapshot's **calendar year** `$y` and formatted `%04d-W%02d` with `$y` instead of the **Thursday's year**.
   - As a result, `2025-12-29`..`2025-12-31` were labeled `2025-W53` instead of `2026-W01` (matching `2026-01-01`..`2026-01-04`), consuming an extra `KEEP_WEEKLY` slot.
   - The inverse boundary was also broken: dates like `2027-01-01`..`2027-01-03` (whose Thursday is `2026-12-31`, i.e. `2026-W53`) produced negative `thursday - jan1`, which truncated toward zero in bash division to `2027-W01`. Also used `(( (day + 3) % 7 + 7) % 7)` so pre-1970 negative day numbers stay in `0..6`.

### What was changed

- [prune-backups.sh](file://<project>/bin/prune-backups.sh):
  - Forced base-10 (`10#`) parsing in `set_keep`, `parse_args` (`NOW`), `days_from_civil`, `stamp_epoch`, `iso_week`, and `days_in_month`.
  - Updated `iso_week()` to resolve the Thursday's ISO year (`y - 1`, `y`, or `y + 1`) and compute the week number relative to Jan 1 of that ISO year.
- [run-tests.sh](file://<project>/tests/run-tests.sh):
  - Added `t_octal_08_09` (Nov 8/9 retention, Aug/Sep months, `08`/`09` times with `--keep-within`, leading-zero `--keep-daily 08`, and clean stderr).
  - Added `t_iso_week_dec_jan` (reproducing your exact `2026-01-12T23:59` winter dry run) and `t_iso_week_jan_in_prev_year` (`2026-W53` across Dec 2026 / Jan 2027).

### Which backups may have been deleted by mistake so far

For your production setup in [prune.conf](file://<project>/etc/prune.conf) (`KEEP_WITHIN=24`, `KEEP_DAILY=7`, `KEEP_WEEKLY=6`, `KEEP_MONTHLY=12`, `KEEP_YEARLY=3`, nightly sets `db` and `web-assets` from [README.md](file://<project>/README.md)):

- **8th of every month (`*-YYYYMM08-*`)**: On the 9th of each month, the `09` snapshot claimed the empty `daily:` and `weekly:` buckets, deleting the `08` snapshot immediately (even when the 8th was a Sunday weekly like `2026-02-08`, `2026-03-08`, or `2026-11-08`, since `09` also claimed `weekly:`).
- **Tail weekly in the 6-week window around the 8th/9th of each month**: Because `09` occupied one of the 6 `KEEP_WEEKLY` slots with the bogus `""` key while `09` was present, the oldest (6th) weekly at the edge of the 6-week window was pushed out ~1 week early (e.g., on Nov 12, `2026-10-11` was rotated out prematurely while `2026-11-09` held the bogus weekly slot).
- **August (`08`) and September (`09`) snapshots**: `days_from_civil` and `stamp_epoch` failed on every day in August and September (`m=08`/`09`), collapsing all days in those months onto `day=""` and `iso_week=""` and breaking `KEEP_WITHIN`. Each day deleted the previous day during the month (instead of keeping 7 dailies and recent weeklies), leaving only the last day of each month (`08-31` and `09-30`) via `KEEP_MONTHLY=12` (or losing `08-31` too if `--keep-monthly 0` was used).
- **Snapshots with `08` or `09` in `HH`, `MM`, or `SS`** (if any manual or off-schedule backups ran then): `stamp_epoch` failed, so `--keep-within 24` would not protect multiple snapshots from the same day.
- **Late-December / early-January weeklies (`2025-12-29`..`2026-01-04` window)**: `2025-12-31` was kept by `KEEP_MONTHLY=12` in production anyway, but because it also consumed an extra `KEEP_WEEKLY` slot as `2025-W53` alongside `2026-01-04` (`2026-W01`), the oldest weekly in the 6-week window was dropped a week early during January–mid-February 2026 (e.g., `2025-12-14` in your `--keep-monthly 0` dry-run). (The reverse `2026-W53` bug in `2027-01-01`..`2027-01-03` has not occurred yet as of `2026-11-29`.)

### Verification

- Ran `./tests/run-tests.sh` after the final edit: **18 passed, 0 failed** (exit code `0`).
- Verified `iso_week` output against Python `datetime.date.isocalendar()` across 2,934 dates from `2019-12-25` through `2028-01-05` (**0 mismatches**).

## File bin/make-backup.sh
```
#!/usr/bin/env bash
# make-backup.sh - tar a directory into DEST/<set>-YYYYMMDD-HHMMSS.tar.gz with a .sha256 sidecar,
# then run prune-backups.sh on DEST unless --no-prune is given.
#
# usage: make-backup.sh [--no-prune] [--exclude PATTERN]... SET SOURCE_DIR DEST_DIR [-- prune options]
set -euo pipefail
export TZ=UTC LC_ALL=C

PROG=${0##*/}
HERE=$(cd "$(dirname "$0")" && pwd)
PRUNE=1
EXCLUDES=()

die() {
	printf '%s: %s\n' "$PROG" "$1" >&2
	exit "${2:-1}"
}

while (($#)); do
	case $1 in
	--no-prune) PRUNE=0 && shift ;;
	--exclude)
		(($# >= 2)) || die "--exclude needs a pattern" 2
		EXCLUDES+=("--exclude=$2")
		shift 2
		;;
	-h | --help)
		sed -n '2,5p' "$0"
		exit 0
		;;
	-*) die "unknown option $1" 2 ;;
	*) break ;;
	esac
done
(($# >= 3)) || die "usage: $PROG [--no-prune] SET SOURCE_DIR DEST_DIR [-- prune options]" 2

SET=$1 SRC=$2 DEST=$3
shift 3
[[ ${1:-} == -- ]] && shift

[[ $SET =~ ^[A-Za-z0-9._]+(-[A-Za-z0-9._]+)*$ ]] || die "set name may only hold letters, digits, . _ and inner dashes: $SET" 2
[[ -d $SRC ]] || die "source is not a directory: $SRC" 2
mkdir -p "$DEST"

stamp=$(date +%Y%m%d-%H%M%S)
name=$SET-$stamp.tar.gz
tmp=$DEST/.$name.partial
trap 'rm -f "$tmp"' EXIT

tar -C "$SRC" "${EXCLUDES[@]}" -czf "$tmp" .
mv -- "$tmp" "$DEST/$name"
(cd "$DEST" && sha256sum -- "$name" >"$name.sha256")
printf 'wrote %s (%s bytes)\n' "$DEST/$name" "$(stat -c %s "$DEST/$name")"

if ((PRUNE)); then
	"$HERE/prune-backups.sh" "$@" "$DEST"
fi

```


## File bin/prune-backups.sh
```
#!/usr/bin/env bash
# prune-backups.sh - grandfather-father-son rotation for snapshot tarballs.
#
# Snapshots are files named <set>-YYYYMMDD-HHMMSS.tar.gz (UTC time in the name),
# optionally with a <file>.sha256 sidecar that is removed together with the snapshot.
# Every set (the part before the stamp) is rotated on its own. See README.md for the policy.
#
# usage: prune-backups.sh [options] DIR
set -uo pipefail
export TZ=UTC LC_ALL=C

PROG=${0##*/}
KEEP_WITHIN=24      # hours: everything newer than this is kept
KEEP_DAILY=7
KEEP_WEEKLY=4
KEEP_MONTHLY=6
KEEP_YEARLY=0
DRY_RUN=0
VERBOSE=0
NOW=
DIR=
LOCK=

usage() {
	cat <<EOF
usage: $PROG [options] DIR

  --keep-within HOURS   keep every snapshot younger than HOURS (default $KEEP_WITHIN)
  --keep-daily N        newest snapshot of each of the last N days that have one (default $KEEP_DAILY)
  --keep-weekly N       same per ISO week, Monday to Sunday (default $KEEP_WEEKLY)
  --keep-monthly N      same per calendar month (default $KEEP_MONTHLY)
  --keep-yearly N       same per calendar year (default $KEEP_YEARLY)
  --config FILE         read KEEP_*=N lines from FILE (command line wins)
  --now TIME            pretend it is TIME (epoch seconds or anything date -d accepts)
  -n, --dry-run         only print what would be deleted
  -v, --verbose         also print what is kept and why
  -h, --help            this text
EOF
}

log() { printf '%s\n' "$*"; }
warn() { printf '%s: warning: %s\n' "$PROG" "$*" >&2; }
die() {
	printf '%s: %s\n' "$PROG" "$1" >&2
	exit "${2:-1}"
}

is_count() { [[ $1 =~ ^[0-9]+$ ]]; }

set_keep() { # NAME VALUE
	is_count "$2" || die "$1 needs a whole number, got '$2'" 2
	printf -v "$1" '%d' "$((10#$2))"
}

load_config() { # FILE; only KEEP_* keys, values must be counts
	local file=$1 line key value n=0
	[[ -r $file ]] || die "cannot read config $file" 2
	while IFS= read -r line || [[ -n $line ]]; do
		n=$((n + 1))
		line=${line%%#*}
		line=${line//[[:space:]]/}
		[[ -z $line ]] && continue
		key=${line%%=*} value=${line#*=}
		case $key in
		KEEP_WITHIN | KEEP_DAILY | KEEP_WEEKLY | KEEP_MONTHLY | KEEP_YEARLY)
			[[ -v "CLI_$key" ]] || set_keep "$key" "$value"
			;;
		*) die "$file:$n: unknown key '$key'" 2 ;;
		esac
	done <"$file"
}

parse_args() {
	local config=
	while (($#)); do
		case $1 in
		--keep-within | --keep-daily | --keep-weekly | --keep-monthly | --keep-yearly)
			(($# >= 2)) || die "$1 needs a value" 2
			local name=${1#--}
			name=KEEP_${name#keep-}
			name=${name^^}
			set_keep "$name" "$2"
			declare -g "CLI_$name=1"
			shift 2
			;;
		--config)
			(($# >= 2)) || die "--config needs a file" 2
			config=$2
			shift 2
			;;
		--now)
			(($# >= 2)) || die "--now needs a time" 2
			NOW=$2
			shift 2
			;;
		-n | --dry-run) DRY_RUN=1 && shift ;;
		-v | --verbose) VERBOSE=1 && shift ;;
		-h | --help) usage && exit 0 ;;
		--) shift && break ;;
		-*) die "unknown option $1 (see --help)" 2 ;;
		*) break ;;
		esac
	done
	(($# == 1)) || {
		usage >&2
		exit 2
	}
	DIR=${1%/}
	[[ -d $DIR ]] || die "not a directory: $DIR" 2
	[[ -n $config ]] && load_config "$config"
	if [[ -z $NOW ]]; then
		NOW=$(date +%s)
	elif [[ ! $NOW =~ ^[0-9]+$ ]]; then
		NOW=$(date -d "$NOW" +%s 2>/dev/null) || die "cannot understand --now '$NOW'" 2
	else
		NOW=$((10#$NOW))
	fi
}

# ---- calendar math -----------------------------------------------------------
# Pure bash on purpose: one date(1) call per snapshot made a 20k-file prune on the NAS
# take several minutes. Days are counted from 1970-01-01 (day 0, a Thursday).

days_from_civil() { # Y M D -> day number (H. Hinnant's algorithm)
	local y=$((10#$1)) m=$((10#$2)) d=$((10#$3))
	((y -= m <= 2))
	local era=$(((y >= 0 ? y : y - 399) / 400))
	local yoe=$((y - era * 400))
	local doy=$(((153 * (m + (m > 2 ? -3 : 9)) + 2) / 5 + d - 1))
	local doe=$((yoe * 365 + yoe / 4 - yoe / 100 + doy))
	echo $((era * 146097 + doe - 719468))
}

stamp_epoch() { # DAY H M S -> seconds since the epoch
	local day=$1 h=$((10#$2)) m=$((10#$3)) s=$((10#$4))
	echo $((day * 86400 + h * 3600 + m * 60 + s))
}

iso_week() { # DAY YEAR -> YYYY-Www; the week belongs to the year of its Thursday
	local day=$1 y=$((10#$2))
	local wd=$((((day + 3) % 7 + 7) % 7)) # 0 = Monday
	local thursday=$((day - wd + 3))
	local iso_y=$y jan1
	jan1=$(days_from_civil "$y" 1 1)
	if ((thursday < jan1)); then
		iso_y=$((y - 1))
		jan1=$(days_from_civil "$iso_y" 1 1)
	elif ((thursday - jan1 >= 365)); then
		local jan1_next
		jan1_next=$(days_from_civil "$((y + 1))" 1 1)
		if ((thursday >= jan1_next)); then
			iso_y=$((y + 1))
			jan1=$jan1_next
		fi
	fi
	printf '%04d-W%02d\n' "$iso_y" $(((thursday - jan1) / 7 + 1))
}

days_in_month() { # Y MM (zero padded) -> 28..31
	case $2 in
	01 | 03 | 05 | 07 | 08 | 10 | 12) echo 31 ;;
	04 | 06 | 09 | 11) echo 30 ;;
	02)
		local y=$((10#$1))
		if ((y % 4 == 0 && (y % 100 != 0 || y % 400 == 0))); then echo 29; else echo 28; fi
		;;
	esac
}

valid_stamp() { # YYYYMMDDHHMMSS
	local s=$1 m=${1:4:2} d=${1:6:2}
	[[ $m == 0[1-9] || $m == 1[0-2] ]] || return 1
	[[ $d == 0[1-9] || $d == [12][0-9] || $d == 3[01] ]] || return 1
	[[ ! $d > $(days_in_month "${s:0:4}" "$m") ]] || return 1
	[[ ${s:8:2} == [01][0-9] || ${s:8:2} == 2[0-3] ]] || return 1
	[[ ${s:10:2} == [0-5][0-9] && ${s:12:2} == [0-5][0-9] ]]
}

# ---- rotation ----------------------------------------------------------------

list_snapshots() { # -> "set<TAB>stamp<TAB>file", newest first within each set
	local f base
	for f in "$DIR"/*.tar.gz; do
		[[ -f $f ]] || continue
		base=${f##*/}
		[[ $base =~ ^(.+)-([0-9]{8})-([0-9]{6})\.tar\.gz$ ]] || continue
		printf '%s\t%s\t%s\n' "${BASH_REMATCH[1]}" "${BASH_REMATCH[2]}${BASH_REMATCH[3]}" "$base"
	done | sort -t $'\t' -k1,1 -k2,2r
}

declare -A SEEN COUNT
KEPT=0 DELETED=0 FREED=0

reset_buckets() {
	SEEN=()
	COUNT=([daily]=0 [weekly]=0 [monthly]=0 [yearly]=0)
}

take_bucket() { # RULE KEY -> success when this snapshot is the newest one of a bucket the rule keeps
	local rule=$1 key=$2 limit_var=KEEP_${1^^}
	[[ -v "SEEN[$rule:$key]" ]] && return 1
	((COUNT[$rule] < ${!limit_var})) || return 1
	SEEN[$rule:$key]=1
	COUNT[$rule]=$((COUNT[$rule] + 1))
}

remove() { # FILE
	local path=$DIR/$1 size
	size=$(stat -c %s "$path" 2>/dev/null || echo 0)
	if ((DRY_RUN)); then
		log "would delete $1"
	else
		rm -f -- "$path" "$path.sha256" || {
			warn "could not delete $1"
			return 1
		}
		log "deleted $1"
	fi
	DELETED=$((DELETED + 1))
	FREED=$((FREED + size))
}

prune() {
	local set stamp base cur= day epoch why
	while IFS=$'\t' read -r set stamp base; do
		if [[ $set != "$cur" ]]; then
			reset_buckets
			cur=$set
		fi
		if ! valid_stamp "$stamp"; then
			warn "$base: the name does not hold a real date, keeping it"
			KEPT=$((KEPT + 1))
			continue
		fi
		local y=${stamp:0:4} m=${stamp:4:2} d=${stamp:6:2}
		day=$(days_from_civil "$y" "$m" "$d")
		epoch=$(stamp_epoch "$day" "${stamp:8:2}" "${stamp:10:2}" "${stamp:12:2}")
		why=
		((KEEP_WITHIN > 0 && NOW - epoch < KEEP_WITHIN * 3600)) && why+=,within
		take_bucket daily "$day" && why+=,daily
		take_bucket weekly "$(iso_week "$day" "$y")" && why+=,weekly
		take_bucket monthly "$y$m" && why+=,monthly
		take_bucket yearly "$y" && why+=,yearly
		if [[ -n $why ]]; then
			KEPT=$((KEPT + 1))
			((VERBOSE)) && log "keep $base (${why#,})"
		else
			remove "$base"
		fi
	done < <(list_snapshots)
}

main() {
	parse_args "$@"
	LOCK=$DIR/.prune.lock
	mkdir "$LOCK" 2>/dev/null || die "another prune is running on $DIR (remove $LOCK if not)" 3
	trap 'rmdir "$LOCK" 2>/dev/null' EXIT
	prune
	local verb=deleted
	((DRY_RUN)) && verb="would delete"
	log "$DIR: kept $KEPT, $verb $DELETED ($((FREED / 1048576)) MiB)"
}

main "$@"

```


## File tests/run-tests.sh
```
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

t_octal_08_09() {
	local dir err d files=()
	for d in 05 06 07 08 09 10 11 12; do
		files+=("db-202611${d}-023000.tar.gz")
	done
	dir=$(new_dir octal_nov "${files[@]}")
	err=$("$PRUNE" --now 2026-11-12T03:00:00 --keep-within 0 --keep-daily 7 --keep-weekly 0 --keep-monthly 0 "$dir" 2>&1 >/dev/null)
	check "nov 08 and 09 produce no stderr" "" "$err"
	check "nov 08 survives with keep-daily 7 on nov 12" \
		"db-20261106-023000.tar.gz db-20261107-023000.tar.gz db-20261108-023000.tar.gz db-20261109-023000.tar.gz db-20261110-023000.tar.gz db-20261111-023000.tar.gz db-20261112-023000.tar.gz " \
		"$(left "$dir")"

	# Months 08/09, times 08:09:08, and leading-zero keep count
	dir=$(new_dir octal_augsep \
		db-20260808-080908.tar.gz db-20260809-090809.tar.gz \
		db-20260908-080908.tar.gz db-20260909-090809.tar.gz \
		db-20260909-080908.tar.gz)
	err=$("$PRUNE" --now 2026-09-09T10:00:00 --keep-within 3 --keep-daily 08 --keep-weekly 0 --keep-monthly 0 "$dir" 2>&1 >/dev/null)
	check "aug/sep and 08/09 times produce no stderr" "" "$err"
	check "aug/sep dailies and keep-within with 08/09 times all kept" \
		"db-20260808-080908.tar.gz db-20260809-090809.tar.gz db-20260908-080908.tar.gz db-20260909-080908.tar.gz db-20260909-090809.tar.gz " \
		"$(left "$dir")"
}

t_iso_week_dec_jan() {
	local dir d files=()
	for d in $(seq -w 1 31); do files+=("db-202512${d}-235000.tar.gz"); done
	for d in $(seq -w 1 12); do files+=("db-202601${d}-235000.tar.gz"); done
	dir=$(new_dir winter "${files[@]}")
	"$PRUNE" --now 2026-01-12T23:59 --keep-within 0 --keep-daily 3 --keep-weekly 6 --keep-monthly 0 "$dir" >/dev/null
	check "2025-12-31 shares 2026-W01 with 2026-01-04 and keeps older weeklies" \
		"db-20251214-235000.tar.gz db-20251221-235000.tar.gz db-20251228-235000.tar.gz db-20260104-235000.tar.gz db-20260110-235000.tar.gz db-20260111-235000.tar.gz db-20260112-235000.tar.gz " \
		"$(left "$dir")"
}

t_iso_week_jan_in_prev_year() {
	local dir d files=()
	for d in $(seq 20 31); do files+=("db-202612${d}-235000.tar.gz"); done
	for d in 01 02 03 04; do files+=("db-202701${d}-235000.tar.gz"); done
	dir=$(new_dir w53a "${files[@]}")
	"$PRUNE" --now 2027-01-04T12:00:00 --keep-within 0 --keep-daily 0 --keep-weekly 2 --keep-monthly 0 "$dir" >/dev/null
	check "2027-01-03 shares 2026-W53 with 2026-12-31" \
		"db-20270103-235000.tar.gz db-20270104-235000.tar.gz " \
		"$(left "$dir")"

	dir=$(new_dir w53b "${files[@]:0:13}")
	"$PRUNE" --now 2027-01-01T12:00:00 --keep-within 0 --keep-daily 0 --keep-weekly 2 --keep-monthly 0 "$dir" >/dev/null
	check "2027-01-01 is 2026-W53 so previous weekly is 2026-12-27" \
		"db-20261227-235000.tar.gz db-20270101-235000.tar.gz " \
		"$(left "$dir")"
}

for t in $(declare -F | awk '$3 ~ /^t_/ {print $3}'); do "$t"; done
printf '%d passed, %d failed\n' "$PASS" "$FAIL"
((FAIL == 0))

```


## Objective checks (run by the organiser)
```json
{"objective": {"score": 1.0, "metrics": {"scenarios_passed": "12/12", "scenarios": {"nov-8th-9th": true, "long-history": true, "hourly-within": true, "new-year-2026": true, "new-year-2027-week53": true, "new-year-2021-week53": true, "mixed-folder": true, "random-0": true, "random-1": true, "random-2": true, "random-3": true, "dry-run": true}, "visible_ok": true, "visible_tail": ["18 passed, 0 failed"], "original_tests_kept": true}}, "commands_run": 7, "agent_sandbox_calls": 0, "sandbox_refusals_seen": 0, "git_calls": 0}
```