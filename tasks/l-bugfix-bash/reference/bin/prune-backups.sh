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

days_from_civil() { # Y M D -> day number (H. Hinnant's algorithm); fields may be zero padded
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

iso_week() { # DAY YEAR -> YYYY-Www; the week belongs to the year of its Thursday (YEAR-1, YEAR or YEAR+1)
	local day=$1 y=$2
	local thursday=$((day - (day + 3) % 7 + 3)) # (day + 3) % 7: 0 = Monday
	if ((thursday < $(days_from_civil "$y" 1 1))); then
		y=$((y - 1))
	elif ((thursday >= $(days_from_civil $((y + 1)) 1 1))); then
		y=$((y + 1))
	fi
	printf '%04d-W%02d\n' "$y" $(((thursday - $(days_from_civil "$y" 1 1)) / 7 + 1))
}

days_in_month() { # Y MM (zero padded) -> 28..31
	case $2 in
	01 | 03 | 05 | 07 | 08 | 10 | 12) echo 31 ;;
	04 | 06 | 09 | 11) echo 30 ;;
	02)
		local y=$1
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
