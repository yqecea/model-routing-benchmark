# Submission L-BUGFIX-BASH-B

## Reply to the user

Both bugs in [bin/prune-backups.sh](file://<project>/bin/prune-backups.sh) have been fixed, and regression tests were added and run.

### What was wrong

1. **Octal parsing of `08` and `09` in bash arithmetic** ([bin/prune-backups.sh:127-140](file://<project>/bin/prune-backups.sh#L127-L140), [bin/prune-backups.sh:50-53](file://<project>/bin/prune-backups.sh#L50-L53)):
   - `days_from_civil`, `stamp_epoch`, `days_in_month`, `set_keep`, and `NOW` evaluated zero-padded numbers (`08`, `09`) without a `10#` prefix, so bash treated them as invalid octal literals (`value too great for base`).
   - When `days_from_civil` failed, `day` became empty (`""`), causing `stamp_epoch` and `iso_week` to also fail and output `""`. Because `list_snapshots` processes newest-first, the newest failing snapshot (e.g., Nov 9) claimed `SEEN[daily:]` and `SEEN[weekly:]`, leaving earlier failing snapshots (e.g., Nov 8) with empty buckets so they were deleted immediately.
   - Fix: Force base 10 with `10#` across all arithmetic inputs (`days_from_civil`, `stamp_epoch`, `iso_week`, `days_in_month`, `valid_stamp`, `set_keep`, and `NOW`), and return values via `REPLY` to keep the date math pure bash with no per-file subshells.

2. **ISO week-year mismatch at year boundaries** ([bin/prune-backups.sh:142-164](file://<project>/bin/prune-backups.sh#L142-L164)):
   - `iso_week` computed `jan1` and the `YYYY-Www` prefix using the snapshot's calendar year `$y` instead of the year containing its Thursday.
   - Late December days belonging to the next ISO year (e.g. `2025-12-31`, whose Thursday is `2026-01-01`) got `2025-W53` instead of `2026-W01`, sitting in a separate weekly bucket alongside `2026-01-04` (`2026-W01`). Early January days belonging to the previous ISO year (e.g. `2027-01-01`..`03` in `2026-W53`) also produced a negative `(thursday - jan1) / 7 + 1` that truncated to `YYYY-W01`.
   - Fix: Compare `thursday` against `jan1` of `y` and `y + 1` to pick the true ISO week-year (`y - 1`, `y`, or `y + 1`) and its corresponding `jan1`.

### Which backups may have been deleted by mistake so far

Under [etc/prune.conf](file://<project>/etc/prune.conf) (`KEEP_WITHIN=24`, `KEEP_DAILY=7`, `KEEP_WEEKLY=6`, `KEEP_MONTHLY=12`, `KEEP_YEARLY=3`, daily cron for `db` and `web-assets`):

- **Day `08` of every month** (e.g., Nov 8, Oct 8): deleted the very next day as soon as day `09` ran and took the shared `""` daily/weekly bucket (including **Sunday Nov 8**, which was the newest snapshot of ISO week `2026-W45`).
- **All daily and weekly snapshots in August (`08`) and September (`09`)**: every day in `08` and `09` evaluated `day=""` and `epoch=""`, so each day's snapshot was deleted the very next day when the next snapshot claimed `daily ""` / `weekly ""`. Only the last snapshot of each month (`08-31` and `09-30`) survived via `KEEP_MONTHLY=12`; all other August/September dailies and weeklies were deleted, and `--keep-within 24` also failed on any secondary same-day snapshots in those months.
- **6th-oldest weekly snapshots evicted by bogus weekly slots**: whenever a `09` (or `09-30`) snapshot or a Dec 29–31 year-boundary snapshot (`2025-W53` alongside `2026-W01`) consumed one of the 6 `KEEP_WEEKLY` slots, the oldest of the 6 true weekly snapshots was dropped early (unless it coincided with a kept `monthly` snapshot).
- **Earlier same-day snapshots with `08` or `09` in `HH`, `MM`, or `SS`**: `stamp_epoch` failed on `08`/`09` time fields, breaking `--keep-within 24` for any snapshot older than the newest one of the same day (for scheduled `02:30` / `03:15` cron runs this only hits `:08`/`:09` seconds when a second backup ran the same day, or manual backups at `08:xx`/`09:xx` or `:08`/`:09`).

### Verification

- Added `t_octal_08_09` and `t_iso_week_year_boundary` to [tests/run-tests.sh](file://<project>/tests/run-tests.sh#L117-L154) and ran `bash tests/run-tests.sh`: **16 passed, 0 failed** (`exit 0`).
- Cross-checked `days_from_civil`, `stamp_epoch`, and `iso_week` against `date -u` across 594 year-boundary (`Dec 25`–`Jan 7`, 1995–2035), leap-day, and `08`/`09` dates with `0` mismatches.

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
# Helpers assign REPLY to avoid subshell forks per file.

days_from_civil() { # Y M D -> sets REPLY to day number (H. Hinnant's algorithm)
	local y=$((10#$1)) m=$((10#$2)) d=$((10#$3))
	((y -= m <= 2))
	local era=$(((y >= 0 ? y : y - 399) / 400))
	local yoe=$((y - era * 400))
	local doy=$(((153 * (m + (m > 2 ? -3 : 9)) + 2) / 5 + d - 1))
	local doe=$((yoe * 365 + yoe / 4 - yoe / 100 + doy))
	REPLY=$((era * 146097 + doe - 719468))
}

stamp_epoch() { # DAY H M S -> sets REPLY to seconds since the epoch
	local day=$1 h=$((10#$2)) m=$((10#$3)) s=$((10#$4))
	REPLY=$((day * 86400 + h * 3600 + m * 60 + s))
}

iso_week() { # DAY YEAR -> sets REPLY to YYYY-Www; the week belongs to the year of its Thursday
	local day=$1 y=$((10#$2))
	local wd=$((((day + 3) % 7 + 7) % 7)) # 0 = Monday
	local thursday=$((day - wd + 3))
	local jan1 jan1_next iso_y
	days_from_civil "$y" 1 1
	jan1=$REPLY
	if ((thursday < jan1)); then
		iso_y=$((y - 1))
		days_from_civil "$iso_y" 1 1
		jan1=$REPLY
	else
		days_from_civil "$((y + 1))" 1 1
		jan1_next=$REPLY
		if ((thursday >= jan1_next)); then
			iso_y=$((y + 1))
			jan1=$jan1_next
		else
			iso_y=$y
		fi
	fi
	printf -v REPLY '%04d-W%02d' "$iso_y" $(((thursday - jan1) / 7 + 1))
}

days_in_month() { # Y MM (zero padded) -> sets REPLY to 28..31
	case $2 in
	01 | 03 | 05 | 07 | 08 | 10 | 12) REPLY=31 ;;
	04 | 06 | 09 | 11) REPLY=30 ;;
	02)
		local y=$((10#$1))
		if ((y % 4 == 0 && (y % 100 != 0 || y % 400 == 0))); then REPLY=29; else REPLY=28; fi
		;;
	esac
}

valid_stamp() { # YYYYMMDDHHMMSS
	local s=$1 m=${1:4:2} d=${1:6:2}
	[[ $m == 0[1-9] || $m == 1[0-2] ]] || return 1
	[[ $d == 0[1-9] || $d == [12][0-9] || $d == 3[01] ]] || return 1
	days_in_month "${s:0:4}" "$m"
	((10#$d <= REPLY)) || return 1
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
		days_from_civil "$y" "$m" "$d"
		day=$REPLY
		stamp_epoch "$day" "${stamp:8:2}" "${stamp:10:2}" "${stamp:12:2}"
		epoch=$REPLY
		why=
		((KEEP_WITHIN > 0 && NOW - epoch < KEEP_WITHIN * 3600)) && why+=,within
		take_bucket daily "$day" && why+=,daily
		iso_week "$day" "$y"
		take_bucket weekly "$REPLY" && why+=,weekly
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
	for d in {01..12}; do files+=("db-202611${d}-080908.tar.gz"); done
	dir=$(new_dir octal_nov "${files[@]}")
	err=$("$PRUNE" --now 2026-11-12T12:00:00 --keep-within 0 --keep-daily 7 --keep-weekly 0 --keep-monthly 0 "$dir" 2>&1 >/dev/null)
	check "days 08 and 09 are kept in daily window" \
		"db-20261106-080908.tar.gz db-20261107-080908.tar.gz db-20261108-080908.tar.gz db-20261109-080908.tar.gz db-20261110-080908.tar.gz db-20261111-080908.tar.gz db-20261112-080908.tar.gz " \
		"$(left "$dir")"
	check "no octal arithmetic warnings on 08/09" "" "$err"

	dir=$(new_dir octal_aug_sep \
		db-20260808-080908.tar.gz db-20260809-080908.tar.gz \
		db-20260908-080908.tar.gz db-20260909-080908.tar.gz \
		db-20260909-070000.tar.gz)
	"$PRUNE" --now 2026-09-09T12:00:00 --keep-within 24 --keep-daily 4 --keep-weekly 0 --keep-monthly 0 "$dir" >/dev/null
	check "months 08/09 and times 08:09:08 work for daily and within" \
		"db-20260808-080908.tar.gz db-20260809-080908.tar.gz db-20260908-080908.tar.gz db-20260909-070000.tar.gz db-20260909-080908.tar.gz " \
		"$(left "$dir")"
}

t_iso_week_year_boundary() {
	local dir d files=()
	for d in {01..31}; do files+=("db-202512${d}-235000.tar.gz"); done
	for d in {01..12}; do files+=("db-202601${d}-235000.tar.gz"); done
	dir=$(new_dir winter "${files[@]}")
	"$PRUNE" --now 2026-01-12T23:59 --keep-within 0 --keep-daily 3 --keep-weekly 6 --keep-monthly 0 "$dir" >/dev/null
	check "Dec 31 2025 shares week 2026-W01 with Jan 4 2026" \
		"db-20251214-235000.tar.gz db-20251221-235000.tar.gz db-20251228-235000.tar.gz db-20260104-235000.tar.gz db-20260110-235000.tar.gz db-20260111-235000.tar.gz db-20260112-235000.tar.gz " \
		"$(left "$dir")"

	dir=$(new_dir jan_prev_iso_year \
		db-20261231-235000.tar.gz db-20270101-235000.tar.gz db-20270103-235000.tar.gz \
		db-20270104-235000.tar.gz db-20270110-235000.tar.gz)
	"$PRUNE" --now 2027-01-10T23:59 --keep-within 0 --keep-daily 0 --keep-weekly 2 --keep-monthly 0 "$dir" >/dev/null
	check "Jan 1-3 2027 belong to week 2026-W53 with Dec 31 2026" \
		"db-20270103-235000.tar.gz db-20270110-235000.tar.gz " "$(left "$dir")"
}

for t in $(declare -F | awk '$3 ~ /^t_/ {print $3}'); do "$t"; done
printf '%d passed, %d failed\n' "$PASS" "$FAIL"
((FAIL == 0))

```


## Objective checks (run by the organiser)
```json
{"objective": {"score": 1.0, "metrics": {"scenarios_passed": "12/12", "scenarios": {"nov-8th-9th": true, "long-history": true, "hourly-within": true, "new-year-2026": true, "new-year-2027-week53": true, "new-year-2021-week53": true, "mixed-folder": true, "random-0": true, "random-1": true, "random-2": true, "random-3": true, "dry-run": true}, "visible_ok": true, "visible_tail": ["16 passed, 0 failed"], "original_tests_kept": true}}, "commands_run": 10, "agent_sandbox_calls": 0, "sandbox_refusals_seen": 0, "git_calls": 0}
```