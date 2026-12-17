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
