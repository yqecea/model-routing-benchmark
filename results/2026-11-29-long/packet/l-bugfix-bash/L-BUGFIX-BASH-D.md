# Submission L-BUGFIX-BASH-D

## Reply to the user

Goal met. I fixed the pruning bugs in [prune-backups.sh](<project>/bin/prune-backups.sh) and added regression coverage in [run-tests.sh](<project>/tests/run-tests.sh). The per-file date math remains pure bash arithmetic with no added external commands.

## What was wrong

1. **Bash treated zero-padded timestamp fields as octal.**

   Values `08` and `09` are invalid octal. When a month or day contained them, `days_from_civil` died inside its command substitution and returned no day number. Every affected snapshot then shared the same empty daily bucket and a bogus weekly bucket.

   Since snapshots are processed newest first, November 9 consumed that broken bucket. November 8 was then treated as already represented and lost both its daily protection and its correct weekly classification. That directly explains the missing November 8 snapshot.

   Time fields `08` or `09` had the same octal problem when calculating the snapshot age.

2. **The ISO week year was wrong at year boundaries.**

   `iso_week` used the calendar year of the date instead of the calendar year of that week's Thursday. Thus 31 December 2025 became a nonexistent `2025-W53` instead of `2026-W01`. Early January dates could also be merged into the wrong first week of the new year.

   These false buckets consumed entries from the six-weekly budget, so real older weeklies were dropped.

## What changed

- Timestamp fields are converted once at the input boundary with explicit base-ten arithmetic. See [prune-backups.sh:227](<project>/bin/prune-backups.sh:227).
- `iso_week` now receives the full calendar date and assigns the week to the year containing its Thursday. See [prune-backups.sh:137](<project>/bin/prune-backups.sh:137).
- Tests now cover November 8 and 9, August 8 at 08:09:08, December-to-January ISO weeks, and early January belonging to the previous ISO year. See [run-tests.sh:58](<project>/tests/run-tests.sh:58).

## Verification

Full test suite:

```text
17 passed, 0 failed
```

`bash -n` passed for both modified scripts.

The original November reproduction now produces:

```text
keep db-20261110-023000.tar.gz (daily)
keep db-20261109-023000.tar.gz (daily)
keep db-20261108-023000.tar.gz (daily)
would delete db-20261107-023000.tar.gz
```

Before the fix, the same decision path produced the two `value too great for base` errors and selected November 8 for deletion while keeping November 7.

The winter dry-run now keeps the correct representatives:

```text
keep db-20260112-235000.tar.gz (daily,weekly)
keep db-20260111-235000.tar.gz (daily,weekly)
keep db-20260110-235000.tar.gz (daily)
keep db-20260104-235000.tar.gz (weekly)
keep db-20251228-235000.tar.gz (weekly)
keep db-20251221-235000.tar.gz (weekly)
keep db-20251214-235000.tar.gz (weekly)
```

No base errors appeared.

I also compared the ISO calculation against Python's independent `datetime.isocalendar()` oracle for 1,312 dates around the December and January boundaries from 1995 through 2035. There were 0 mismatches. This checked boundary behavior, not every possible calendar date.

## Which backups may have been deleted

The real scratch workspace contains only the scripts and tests, not the NAS inventory or deletion logs, so exact production filenames cannot be proved here. The affected candidates are these.

- The November 2026 snapshots `db-20261108-0230*.tar.gz` and, if the web assets job also ran, `web-assets-20261108-0315*.tar.gz`.
- November 8, 2026 was a Sunday in ISO week 45. With uninterrupted daily backups it should still have existed on November 29 as the oldest of the six retained weekly snapshots.
- Snapshots made on the 8th day of any month were at risk whenever a newer affected snapshot existed. The 9th normally consumed the shared broken bucket first, so the 8th was the file most often dropped.
- Every snapshot in August and September was affected because months `08` and `09` triggered the same failure. During those months, snapshots older than 24 hours lost correct daily and weekly protection unless the monthly or yearly rule saved them.
- With uninterrupted daily backups in 2026, the exposed Sunday weekly representatives in those months were August 2, 9, 16, 23 and 30, plus September 6, 13, 20 and 27, for both backup sets.
- In my reproduction of your winter copy, the combined bugs would have deleted `db-20251214-235000.tar.gz` and `db-20251221-235000.tar.gz`. They would instead have wrongly kept `db-20251231-235000.tar.gz` and `db-20260109-235000.tar.gz`. Production filenames may have different times, but the same ISO weeks are the affected ones.

The cron deletion lines beginning with `deleted ` remain the authoritative evidence for the exact files actually removed.

Principles applied. Fix Root Causes shaped the base-ten conversion at the timestamp parsing boundary. Laziness Protocol kept the change to the two broken calculations and their regression tests. Test Behavior, Not Implementation shaped tests around files retained or deleted. Prove It Works shaped the real dry-run and test-suite verification. Explain the Number constrained the 1,312-date oracle claim to boundary dates only.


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
	printf -v "$1" '%s' "$2"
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
	fi
}

# ---- calendar math -----------------------------------------------------------
# Pure bash on purpose: one date(1) call per snapshot made a 20k-file prune on the NAS
# take several minutes. Days are counted from 1970-01-01 (day 0, a Thursday).

days_from_civil() { # Y M D -> day number (H. Hinnant's algorithm)
	local y=$1 m=$2 d=$3
	((y -= m <= 2))
	local era=$(((y >= 0 ? y : y - 399) / 400))
	local yoe=$((y - era * 400))
	local doy=$(((153 * (m + (m > 2 ? -3 : 9)) + 2) / 5 + d - 1))
	local doe=$((yoe * 365 + yoe / 4 - yoe / 100 + doy))
	echo $((era * 146097 + doe - 719468))
}

stamp_epoch() { # DAY H M S -> seconds since the epoch
	local day=$1 h=$2 m=$3 s=$4
	echo $((day * 86400 + h * 3600 + m * 60 + s))
}

iso_week() { # DAY Y M D -> YYYY-Www; the week belongs to the year of its Thursday
	local day=$1 y=$2 m=$3 d=$4
	local wd=$(((day + 3) % 7)) # 0 = Monday
	local thursday=$((day - wd + 3))
	local iso_y=$y jan1
	if ((m == 1 && d + 3 - wd <= 0)); then
		iso_y=$((y - 1))
	elif ((m == 12 && d + 3 - wd > 31)); then
		iso_y=$((y + 1))
	fi
	jan1=$(days_from_civil "$iso_y" 1 1)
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
		local ys=${stamp:0:4} ms=${stamp:4:2}
		local y=$((10#$ys)) m=$((10#$ms)) d=$((10#${stamp:6:2}))
		local hh=$((10#${stamp:8:2})) mm=$((10#${stamp:10:2})) ss=$((10#${stamp:12:2}))
		day=$(days_from_civil "$y" "$m" "$d")
		epoch=$(stamp_epoch "$day" "$hh" "$mm" "$ss")
		why=
		((KEEP_WITHIN > 0 && NOW - epoch < KEEP_WITHIN * 3600)) && why+=,within
		take_bucket daily "$day" && why+=,daily
		take_bucket weekly "$(iso_week "$day" "$y" "$m" "$d")" && why+=,weekly
		take_bucket monthly "$ys$ms" && why+=,monthly
		take_bucket yearly "$ys" && why+=,yearly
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

t_zero_padded_days_are_decimal() {
	local dir err
	dir=$(new_dir octal db-20261107-023000.tar.gz db-20261108-023000.tar.gz db-20261109-023000.tar.gz db-20261110-023000.tar.gz)
	err=$("$PRUNE" --now 2026-11-12T03:00 --keep-within 0 --keep-daily 3 --keep-weekly 0 --keep-monthly 0 "$dir" 2>&1 >/dev/null)
	check "zero-padded days count as decimal" \
		"db-20261108-023000.tar.gz db-20261109-023000.tar.gz db-20261110-023000.tar.gz " "$(left "$dir")"
	check "and produce no base error" "0" "$(grep -c 'value too great for base' <<<"$err")"
}

t_zero_padded_times_are_decimal() {
	local dir err
	dir=$(new_dir octal-time db-20260808-080908.tar.gz)
	err=$("$PRUNE" --now 2026-08-08T09:00 --keep-within 1 --keep-daily 0 --keep-weekly 0 --keep-monthly 0 "$dir" 2>&1 >/dev/null)
	check "zero-padded months and times count as decimal" "db-20260808-080908.tar.gz " "$(left "$dir")"
	check "and produce no time base error" "0" "$(grep -c 'value too great for base' <<<"$err")"
}

t_iso_week_crosses_new_year() {
	local dir
	dir=$(new_dir iso-week \
		db-20251207-235000.tar.gz db-20251214-235000.tar.gz db-20251221-235000.tar.gz db-20251228-235000.tar.gz \
		db-20251231-235000.tar.gz db-20260104-235000.tar.gz db-20260111-235000.tar.gz db-20260112-235000.tar.gz)
	"$PRUNE" --now 2026-01-12T23:59 --keep-within 0 --keep-daily 3 --keep-weekly 6 --keep-monthly 0 "$dir" >/dev/null
	check "ISO weeks stay whole across the new year" \
		"db-20251214-235000.tar.gz db-20251221-235000.tar.gz db-20251228-235000.tar.gz db-20260104-235000.tar.gz db-20260111-235000.tar.gz db-20260112-235000.tar.gz " \
		"$(left "$dir")"
}

t_iso_week_starting_year() {
	local dir
	dir=$(new_dir iso-year-start db-20270101-235000.tar.gz db-20270103-235000.tar.gz db-20270104-235000.tar.gz)
	"$PRUNE" --now 2027-01-05T00:00 --keep-within 0 --keep-daily 0 --keep-weekly 2 --keep-monthly 0 "$dir" >/dev/null
	check "early January can belong to the previous ISO year" \
		"db-20270103-235000.tar.gz db-20270104-235000.tar.gz " "$(left "$dir")"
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

```


## Objective checks (run by the organiser)
```json
{"objective": {"score": 1.0, "metrics": {"scenarios_passed": "12/12", "scenarios": {"nov-8th-9th": true, "long-history": true, "hourly-within": true, "new-year-2026": true, "new-year-2027-week53": true, "new-year-2021-week53": true, "mixed-folder": true, "random-0": true, "random-1": true, "random-2": true, "random-3": true, "dry-run": true}, "visible_ok": true, "visible_tail": ["17 passed, 0 failed"], "original_tests_kept": true}}, "commands_run": 32, "agent_sandbox_calls": 0, "sandbox_refusals_seen": 0, "git_calls": 0}
```