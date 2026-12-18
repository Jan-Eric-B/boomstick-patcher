#!/usr/bin/env bash
# save-backup.sh - back up, list and restore the AoDD save data on the phone (Armbat guest data folder).
#
#   bash save-backup.sh [global options] backup  [--label NAME] [--stop]
#   bash save-backup.sh [global options] restore BACKUP_FOLDER [--save-only] [--force]
#   bash save-backup.sh list
#
# Global options: -s SERIAL (or env ANDROID_SERIAL), --dry-run (print the adb commands, run none),
#   --libgame FILE, -h.
# adb: env ADB, else the key adb in local.conf (next to this script), else adb on PATH.
# python: env PYTHON, else python or python3 on PATH.
# --libgame FILE: your own libgame.so (or the 1.1.1 APK) for the save checksum key of decode-save.py.
#   Without it decode-save.py uses env AODD_LIBGAME, else the key apk111 in local.conf.
# <backups>, where the backups lie: the key backups in local.conf (the folder must be there), else the folder backups beside the
#   signing key of your user (build-armbat-apk.sh --help-all), so that a new copy of the patcher finds them. Every command prints it.
#
# backup: pulls the guest folder to "<backups>/<YYYY-MM-DD-HHMMSS>[-label]/
#   android/data/<package>/" and compares the sha256 of every file on the phone and on the PC
#   (phone.sha256, local.sha256: "<sha256>  <path>", sorted). backup.info is written only when they
#   match (VERIFIED); a backup that did not finish keeps a backup.incomplete marker.
# restore: checks the backup before it touches the phone: backup.info present, no backup.incomplete,
#   every file still matches local.sha256, the save (files/userdata/defaultuser) present and
#   decode-save.py exit 0. Then it stops Armbat, takes a verified pre-restore backup, pushes the
#   files over the existing ones and checks their sha256 on the phone (VERIFIED). It never uninstalls
#   Armbat and never deletes on the phone: phone files missing from the backup are kept and listed.
#   --save-only restores only files/userdata, shared_prefs and databases.
#   --force also accepts a backup without backup.info or local.sha256 (as older tools made them) and a save that does not decode with exit 0. It never skips
#   the local.sha256 check when that file exists, the Armbat stop, the pre-restore backup or the
#   final verify.
# --label NAME: letters, digits, . _ - (anything else becomes -), at most 40 characters (and fewer when the
#   backups folder path is long): the longest path in a backup must stay under 260 characters or adb pull fails.
# list: shows the save backups (folders with backup.info, backup.incomplete or the guest data folder);
#   other folders there are not listed.
# Exit codes: 0 done, 1 error (nothing is reported as VERIFIED), 2 no command given.
set -u
set -o pipefail

export MSYS_NO_PATHCONV=1          # keep /storage/... paths intact in Git Bash
export MSYS2_ARG_CONV_EXCL='*'

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKUP_ROOT=""                     # find_backups

ARMBAT_PKG="dev.armbat"            # the guest process is dev.armbat:guest
GAME_PKG="com.backflipstudios.android.aodd"
GUEST_DIR="/storage/emulated/0/armbat/android/data/$GAME_PKG"
SAVE_REL="files/userdata/defaultuser"
SAVE_ONLY_RE='^(files/userdata|shared_prefs|databases)/'
END_MARK="__save_backup_end__"

ADB_BIN="${ADB:-}"
LIBGAME=""
SERIAL="${ANDROID_SERIAL:-}"
DRY_RUN=0
FORCE=0

die() { echo "save-backup: error: $*" >&2; exit 1; }
say() { echo "$*"; }

usage() { awk 'NR == 1 { next } !/^#/ { exit } { sub(/^# ?/, ""); print }' "${BASH_SOURCE[0]}"; }

# ---------------------------------------------------------------- helpers
# conf_get VAR KEY: put KEY of local.conf in VAR, as the build reads it (tools/aodd_conf.py; $PYTHON must be set). Dies when
# local.conf cannot be used (the reader says why on stderr). Not called in $(...): die must stop the script.
conf_get() {
  local _v
  _v="$("$PYTHON" -I -B "$(winpath "$SCRIPT_DIR/tools/aodd_mods.py")" conf "$(winpath "$SCRIPT_DIR")" "$2" | tr -d '\r')" || die "cannot use local.conf"
  printf -v "$1" '%s' "$_v"
}

find_python() {   # env PYTHON, else python, else python3 on PATH
  local c
  for c in ${PYTHON:+"$PYTHON"} python python3; do
    if "$c" -I -c '' >/dev/null 2>&1; then PYTHON="$c"; return; fi
    [ -z "${PYTHON:-}" ] || die "env PYTHON is not usable: $PYTHON"
  done
  die "python not found on PATH: install it or set the environment variable PYTHON"
}

find_adb() {
  if [ -z "$ADB_BIN" ]; then conf_get ADB_BIN adb; fi
  # type -P: the program on PATH only; command -v would name the adb() wrapper below, which then calls itself
  if [ -z "$ADB_BIN" ]; then ADB_BIN="$(type -P adb 2>/dev/null || true)"; fi
  if [ -z "$ADB_BIN" ]; then ADB_BIN="adb"; fi     # not found: check_device reports it
}

find_backups() {
  conf_get BACKUP_ROOT backups
  say "backups folder: $BACKUP_ROOT"
}

# Local path in the form adb.exe and python.exe understand (C:/...), unchanged elsewhere.
winpath() {
  if command -v cygpath >/dev/null 2>&1; then cygpath -m "$1"; else printf '%s' "$1"; fi
}

DECODER="$(winpath "$SCRIPT_DIR/decode-save.py")"

# decode [--oneline] FILE (FILE as winpath): exit 0 = checksum OK, 1 = mismatch, 2 = unreadable.
decode() { "$PYTHON" -I "$DECODER" ${LIBGAME:+--libgame "$(winpath "$LIBGAME")"} "$@"; }

# adb wrapper: in dry-run only prints. Returns the adb exit code otherwise.
adb() {
  if [ "$DRY_RUN" = 1 ]; then
    local a shown="adb -s ${SERIAL:-<serial>}"
    for a in "$@"; do shown="$shown \"$a\""; done
    echo "DRY-RUN: $shown" >&2
    return 0
  fi
  "$ADB_BIN" ${SERIAL:+-s "$SERIAL"} "$@"
}

# phone_sh VAR CMD: run CMD on the phone, put its output (no CRs) in VAR and return CMD's exit
# status. Dies when adb fails or the end marker is missing (output cut short), so a caller never
# mistakes a lost answer for "no output".
phone_sh() {
  [ "$DRY_RUN" = 1 ] && die "internal: phone_sh called in dry-run"
  local _out _last
  _out="$(adb shell "$2; printf '\n$END_MARK%d\n' \$?" | tr -d '\r')" || die "adb shell failed: $2"
  _last="${_out##*$'\n'}"
  [[ "$_last" =~ ^${END_MARK}([0-9]+)$ ]] || die "phone output cut short (no end marker): $2"
  _out="${_out%$'\n'*}"
  printf -v "$1" '%s' "${_out%$'\n'}"
  return "${BASH_REMATCH[1]}"
}

check_device() {
  if [ "$DRY_RUN" = 1 ]; then say "[dry-run] skipping device check (no adb call is made)"; return; fi
  [ -x "$ADB_BIN" ] || type -P "$ADB_BIN" >/dev/null 2>&1 || die "adb not found: $ADB_BIN"
  local out line serial state listed="" n=0 found="" found_state=""
  # stdout only: daemon start messages and other noise are not device lines (no tab)
  out="$("$ADB_BIN" devices | tr -d '\r')" || die "adb devices failed"
  while IFS= read -r line; do
    case "$line" in *$'\t'*) ;; *) continue ;; esac
    serial="${line%%$'\t'*}"; state="${line#*$'\t'}"; state="${state%%[[:space:]]*}"
    listed="$listed $serial($state)"
    if [ -n "$SERIAL" ] && [ "$serial" != "$SERIAL" ]; then continue; fi
    n=$((n + 1)); found="$serial"; found_state="$state"
  done <<<"$out"
  if [ "$n" -eq 0 ]; then
    [ -n "$SERIAL" ] && die "device '$SERIAL' not found (adb devices lists:${listed:- nothing})"
    die "no device connected (check the USB cable and USB debugging)"
  fi
  [ "$n" -eq 1 ] || die "more than one device connected ($listed ); pass -s SERIAL"
  case "$found_state" in
    device) ;;
    unauthorized) die "device $found is unauthorized: accept the USB debugging prompt on the phone" ;;
    *) die "device $found state is '$found_state', expected 'device'" ;;
  esac
  SERIAL="$found"
  say "device: $SERIAL"
}

require_guest_dir() {
  [ "$DRY_RUN" = 1 ] && return 0
  local out
  phone_sh out "[ -d '$GUEST_DIR' ]" || die "guest data folder not found on the phone: $GUEST_DIR (start the game once first)"
}

# True when a process named dev.armbat or dev.armbat:<name> runs. Dies (fails closed) when the
# process list cannot be read or does not look like toybox ps output (last column NAME).
armbat_running() {
  local out names
  phone_sh out "ps -A" || die "cannot list processes on the phone (ps failed); refusing to continue"
  names="$(awk '{ print $NF }' <<<"$out")"
  [ "$(head -n 1 <<<"$names")" = "NAME" ] && [ "$(wc -l <<<"$names")" -gt 1 ] \
    || die "unexpected process list from the phone; refusing to continue"
  grep -Eq '^dev\.armbat(:|$)' <<<"$names"
}

stop_armbat() {
  say "stopping Armbat ($ARMBAT_PKG)"
  adb shell am force-stop "$ARMBAT_PKG" >/dev/null || die "force-stop failed"
  if [ "$DRY_RUN" = 1 ]; then say "[dry-run] would check that no $ARMBAT_PKG process is left"; return; fi
  local i
  for i in 1 2 3 4 5 6 7 8; do
    if ! armbat_running; then say "Armbat is stopped"; return; fi
    sleep 1
    adb shell am force-stop "$ARMBAT_PKG" >/dev/null || die "force-stop failed"
  done
  die "Armbat still has a running process after force-stop; refusing to continue"
}

# ---------------------------------------------------------------- hash lists
# Read sha256sum output (GNU "<hash> *path", toybox "<hash>  ./path", older lists "<hash> path") and print "<hash>  <path>" without "./", sorted as whole lines (what comm needs).
# Fails on a "\"-escaped line (a name with a backslash or newline) and on any non-hash line.
normalise_sums() {
  awk '
    NF == 0 { next }
    /^\\/ { print "save-backup: error: escaped file name in a sha256 list: " $0 > "/dev/stderr"; exit 3 }
    !/^[0-9a-f]{64} / { print "save-backup: error: not a sha256 line: " $0 > "/dev/stderr"; exit 3 }
    { p = substr($0, 66); sub(/^[ *]/, "", p); sub(/^\.\//, "", p); print substr($0, 1, 64) "  " p }
  ' | LC_ALL=C sort
}

# hashes DIR: the normalised hash list of every file below a local folder.
hashes() {
  (cd "$1" && find . -type f -print0 | xargs -0 -r sha256sum --) | normalise_sums
}

# phone_hashes FILE: the normalised hash list of the guest folder on the phone, written to FILE.
phone_hashes() {
  local out
  phone_sh out "cd '$GUEST_DIR' && find . -type f -exec sha256sum {} +" || die "cannot hash the guest folder on the phone"
  printf '%s\n' "$out" | normalise_sums >"$1" || die "unusable sha256 list from the phone"
}

# read_manifest FILE: a backup's local.sha256, normalised, paths relative to the data root
# (the lists of older tools start every path with data/<package>/).
read_manifest() {
  normalise_sums <"$1" | awk -v pre="data/$GAME_PKG/" '
    { p = substr($0, 67); if (index(p, pre) == 1) p = substr(p, length(pre) + 1); print substr($0, 1, 66) p }
  ' | LC_ALL=C sort
}

paths() { cut -c67- "$@"; }        # the path column of a normalised hash list

# Locate the data root inside a backup folder: android/data/<pkg> or armbat-android/data/<pkg>
# (an older tool).
find_data_root() {
  local b="${1%/}" c
  for c in "$b/android/data/$GAME_PKG" "$b/armbat-android/data/$GAME_PKG"; do
    if [ -d "$c" ]; then printf '%s' "$c"; return 0; fi
  done
  return 1
}

# ---------------------------------------------------------------- backup
# The longest path of a backup is <backups>\<stamp>[-label]\android\data\<package>\<file>. adb pull fails
# from 260 characters. The longest file seen in a guest folder is 69 characters
# (files/.YFlurrySenderIndex.info.AnalyticsData_...); a longer one fails closed (backup.incomplete stays).
STAMP_LEN=17            # YYYY-MM-DD-HHMMSS
LABEL_MAX=40
PATH_LIMIT=259
LONGEST_FILE=69
PRE_RESTORE_LEN=11      # the label of the safety backup

# label_budget: the longest label a backup name may carry (at most LABEL_MAX); dies when even the
# safety backup label of a restore does not fit under this backups folder.
label_budget() {
  local root fixed room
  root="$(winpath "$BACKUP_ROOT")"
  fixed=$(( ${#root} + 1 + STAMP_LEN + 1 + 7 + 1 + 4 + 1 + ${#GAME_PKG} + 1 + LONGEST_FILE ))
  room=$(( PATH_LIMIT - fixed - 1 ))   # the "-" before the label
  [ "$room" -ge "$PRE_RESTORE_LEN" ] || die "the backups folder path is too long ($root, ${#root} characters): backup paths would pass $PATH_LIMIT characters"
  [ "$room" -le "$LABEL_MAX" ] && LABEL_ROOM="$room" || LABEL_ROOM="$LABEL_MAX"
}

new_backup_dir() { printf '%s' "$BACKUP_ROOT/$(date +%Y-%m-%d-%H%M%S)${1:+-$1}"; }  # new_backup_dir LABEL

# do_backup DEST LABEL: pull the guest folder into DEST and verify the copy; dies unless VERIFIED.
# The caller has checked the device and the guest folder (and stopped Armbat when wanted).
do_backup() {
  local dest="$1" label="$2" root="$1/android/data" running nlocal bytes save rc
  [ -e "$dest" ] && die "backup folder already exists: $dest"
  if [ "$DRY_RUN" = 1 ]; then
    say "[dry-run] would create $dest"
    adb pull "$GUEST_DIR" "$(winpath "$root")/"
    say "[dry-run] would hash the phone folder and the copy, compare them, write phone.sha256,"
    say "[dry-run] local.sha256 and backup.info, then print the decoded save from $SAVE_REL"
    return 0
  fi
  if armbat_running; then
    running=yes; say "WARNING: Armbat is running; the save may be mid-write. Use --stop for a consistent copy."
  else running=no; fi
  mkdir -p "$root" && : >"$dest/backup.incomplete" || die "cannot create $root"
  say "pulling $GUEST_DIR -> $root/"
  adb pull "$GUEST_DIR" "$(winpath "$root")/" || die "adb pull failed; incomplete backup left in $dest"
  phone_hashes "$dest/phone.sha256"
  hashes "$root/$GAME_PKG" >"$dest/local.sha256" || die "cannot hash the copy in $dest"
  [ -s "$dest/phone.sha256" ] || die "phone file listing is empty; backup NOT verified: $dest"
  nlocal=$(wc -l <"$dest/local.sha256")
  if ! cmp -s "$dest/phone.sha256" "$dest/local.sha256"; then
    diff "$dest/phone.sha256" "$dest/local.sha256" | head -20 >&2
    die "VERIFY FAILED: phone has $(wc -l <"$dest/phone.sha256") files, copy has $nlocal; hashes differ. Backup kept for inspection: $dest"
  fi
  bytes=$(find "$root/$GAME_PKG" -type f -printf '%s\n' | awk '{ s += $1 } END { print s + 0 }')
  {
    echo "created: $(date '+%Y-%m-%d %H:%M:%S %z')"
    echo "label: $label"
    echo "source: $GUEST_DIR"
    echo "serial: $SERIAL"
    echo "files: $nlocal"
    echo "bytes: $bytes"
    echo "armbat_running_at_backup: $running"
  } >"$dest/backup.info" && rm -f "$dest/backup.incomplete" || die "cannot write $dest/backup.info"
  say "VERIFIED: $nlocal files, $bytes bytes, sha256 identical on phone and PC"
  say "backup: $dest"
  save="$root/$GAME_PKG/$SAVE_REL"
  if [ -f "$save" ]; then
    say "---- decoded save ($SAVE_REL) ----"
    decode "$(winpath "$save")"; rc=$?
    [ "$rc" -eq 0 ] || say "WARNING: decode-save.py exit $rc (1 = checksum mismatch, 2 = unreadable); restore will refuse this save without --force"
  else
    say "WARNING: no save file at $SAVE_REL in this backup; restore will refuse it"
  fi
}

cmd_backup() { # cmd_backup LABEL STOP
  check_device
  require_guest_dir
  [ "$2" = 1 ] && stop_armbat
  do_backup "$(new_backup_dir "$1")" "$1"
}

# ---------------------------------------------------------------- restore
# check_backup SRC ROOT WANT: check the backup folder on the PC (no adb) and write the hash list of
# the files to restore to WANT.
check_backup() {
  local src="$1" root="$2" want="$3" now="$TMPD/now" manifest="$TMPD/manifest" rc
  [ ! -e "$src/backup.incomplete" ] || die "this backup did not finish ($src/backup.incomplete); refusing"
  if [ ! -f "$src/backup.info" ]; then
    [ "$FORCE" = 1 ] || die "no backup.info in $src: this backup was never verified (it failed, or another tool made it); use --force to restore it anyway"
    say "WARNING: no backup.info (unverified backup); continuing because of --force"
  fi
  hashes "$root" >"$now" || die "cannot hash the files in $root"
  if [ -f "$src/local.sha256" ]; then
    read_manifest "$src/local.sha256" >"$manifest" || die "unreadable $src/local.sha256"
    if ! cmp -s "$manifest" "$now"; then
      diff "$manifest" "$now" | head -20 >&2
      die "the files in $src differ from its local.sha256 (changed or damaged since the backup); refusing"
    fi
    say "backup check: $(wc -l <"$now") files match local.sha256"
  else
    [ "$FORCE" = 1 ] || die "no local.sha256 in $src, the files cannot be checked; use --force to restore it anyway"
    say "WARNING: no local.sha256, the files are not checked against a record; continuing because of --force"
    cp "$now" "$manifest"
  fi
  if [ "$SAVE_ONLY" = 1 ]; then
    awk -v re="$SAVE_ONLY_RE" 'substr($0, 67) ~ re' "$manifest" >"$want"
  else cp "$manifest" "$want"; fi
  paths "$want" | grep -qxF "$SAVE_REL" || die "the backup has no save file ($SAVE_REL); refusing"
  ! paths "$want" | grep -qF "'" || die "a file name contains a single quote, not supported"
  say "---- save in this backup ----"
  decode --oneline "$(winpath "$root/$SAVE_REL")"; rc=$?
  if [ "$rc" -ne 0 ]; then
    [ "$FORCE" = 1 ] || die "the save in this backup does not decode cleanly (decode-save.py exit $rc: 1 = checksum mismatch, 2 = unreadable); use --force to restore it anyway"
    say "WARNING: decode-save.py exit $rc; continuing because of --force"
  fi
}

do_restore() { # do_restore BACKUP_FOLDER
  local src="${1%/}" root want="$TMPD/want" have="$TMPD/have" safety f d n=0 fail=0 missing kept rc
  [ -n "$src" ] || die "restore needs a backup folder (see: list)"
  [ -d "$src" ] || src="$BACKUP_ROOT/$src"
  [ -d "$src" ] || die "backup folder not found: $1"
  root="$(find_data_root "$src")" || die "no android/data/$GAME_PKG or armbat-android/data/$GAME_PKG folder in $src"
  check_backup "$src" "$root" "$want"
  say "restore source: $root ($(wc -l <"$want") files$([ "$SAVE_ONLY" = 1 ] && echo ', save-only'))"

  check_device
  require_guest_dir
  stop_armbat
  say "taking safety backup first"
  safety="$(new_backup_dir pre-restore)"
  do_backup "$safety" pre-restore
  if [ "$DRY_RUN" = 0 ] && armbat_running; then
    die "Armbat started again during the safety backup; nothing was changed on the phone"
  fi

  while IFS= read -r d; do
    adb shell "mkdir -p '$GUEST_DIR/$d'" >/dev/null || die "mkdir on phone failed: $d"
  done < <(paths "$want" | grep / | sed 's#/[^/]*$##' | LC_ALL=C sort -u)
  while IFS= read -r f; do
    adb push "$(winpath "$root/$f")" "$GUEST_DIR/$f" >/dev/null || { echo "push failed: $f" >&2; fail=$((fail + 1)); }
    n=$((n + 1))
  done < <(paths "$want")
  [ "$fail" -eq 0 ] || die "$fail of $n pushes failed; safety backup: $safety"

  if [ "$DRY_RUN" = 1 ]; then
    say "[dry-run] would verify that every restored file has the same sha256 on the phone"
    return 0
  fi
  phone_hashes "$have"
  missing="$(LC_ALL=C comm -23 "$want" "$have")"
  if [ -n "$missing" ]; then
    printf '%s\n' "$missing" | paths | sed 's/^/  differs on phone: /' >&2
    die "VERIFY FAILED: $(printf '%s\n' "$missing" | wc -l) restored file(s) differ on the phone. Safety backup: $safety"
  fi
  kept="$(LC_ALL=C comm -13 <(paths "$want" | LC_ALL=C sort) \
          <(paths "$have" | { if [ "$SAVE_ONLY" = 1 ]; then grep -E "$SAVE_ONLY_RE"; else cat; fi; } | LC_ALL=C sort))"
  if [ -n "$kept" ]; then
    say "kept on phone (not in the backup, left unchanged):"
    printf '%s\n' "$kept" | sed 's/^/  /'
  fi
  say "VERIFIED: $n files restored, sha256 identical. Safety backup: $safety"
  say "---- decoded save on the phone now ----"
  adb pull "$GUEST_DIR/$SAVE_REL" "$(winpath "$TMPD/save")" >/dev/null || die "cannot pull the restored save for display (the restore itself is VERIFIED)"
  decode "$(winpath "$TMPD/save")"; rc=$?
  [ "$rc" -eq 0 ] || say "WARNING: decode-save.py exit $rc on the restored save"
}

# ---------------------------------------------------------------- list
do_list() {
  [ -d "$BACKUP_ROOT" ] || die "no backups folder: $BACKUP_ROOT"
  local b root name n=0 other=0
  printf '%-48s %s\n' "BACKUP" "SAVE (decoded)"
  for b in "$BACKUP_ROOT"/*/; do
    [ -d "$b" ] || continue
    name="$(basename "$b")"
    root=""
    root="$(find_data_root "$b")" || root=""
    # only save backups: a folder with backup.info, a backup.incomplete marker or the guest data folder
    if [ ! -f "$b/backup.info" ] && [ ! -e "$b/backup.incomplete" ] && [ -z "$root" ]; then
      other=$((other + 1)); continue
    fi
    n=$((n + 1))
    if [ -e "$b/backup.incomplete" ]; then
      printf '%-48s %s\n' "$name" "(INCOMPLETE backup, restore refuses it)"
    elif [ -n "$root" ] && [ -f "$root/$SAVE_REL" ]; then
      printf '%-48s %s\n' "$name" "$(decode --oneline "$(winpath "$root/$SAVE_REL")" 2>&1)"
    else
      printf '%-48s %s\n' "$name" "(no save file)"
    fi
  done
  say "$n save backup(s); $other other folder(s) there, not listed"
}

# ---------------------------------------------------------------- main
CMD=""; LABEL=""; STOP=0; SAVE_ONLY=0; ARG=""
while [ $# -gt 0 ]; do
  case "$1" in
    -s) [ $# -ge 2 ] || die "-s needs a serial"; SERIAL="$2"; shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    -h|--help) usage; exit 0 ;;
    --label) [ $# -ge 2 ] || die "--label needs a name"; LABEL="$2"; shift 2 ;;
    --stop) STOP=1; shift ;;
    --save-only) SAVE_ONLY=1; shift ;;
    --force) FORCE=1; shift ;;
    --libgame) [ $# -ge 2 ] || die "--libgame needs a file"; LIBGAME="$2"; shift 2 ;;
    backup|restore|list) [ -z "$CMD" ] || die "only one command allowed"; CMD="$1"; shift ;;
    -*) die "unknown option: $1" ;;
    *) [ -z "$ARG" ] || die "unexpected argument: $1"; ARG="$1"; shift ;;
  esac
done
[ -n "$CMD" ] || { usage; exit 2; }
LABEL="$(printf '%s' "$LABEL" | tr -c 'A-Za-z0-9._-' '-')"
find_python
find_backups
find_adb
case "$CMD" in
  backup|restore)
    label_budget
    [ "${#LABEL}" -le "$LABEL_ROOM" ] || die "--label is ${#LABEL} characters; at most $LABEL_ROOM here (backup paths must stay under 260 characters)" ;;
esac
TMPD="$(mktemp -d)" || die "mktemp failed"
trap 'rm -rf "$TMPD"' EXIT
[ "$DRY_RUN" = 1 ] && say "[dry-run] no adb command will be executed"

case "$CMD" in
  backup)  [ -z "$ARG" ] || die "backup takes no folder argument"; cmd_backup "$LABEL" "$STOP" ;;
  restore) do_restore "$ARG" ;;
  list)    do_list ;;
esac
