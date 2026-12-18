#!/usr/bin/env bash
# Rebuilds the Armbat-compatible AoD Defense 1.1.1 APK from the original APK (bash; Git Bash on Windows).
#
# A thin wrapper of the build pipeline tools/aodd_build.py: every option but the two
# below goes to it unchanged, as from boomstick.py, the command line for players: one build. Options and details: bash build-armbat-apk.sh --help (or --help-all).
#   --push             after the build, copy the APK to the phone's Armbat folder via adb (Armbat is stopped
#                      first) and compare the phone copy's sha256 with the built file
#   --push-only APK    no build: push an existing APK as --push does
# Python is $PYTHON, else python, else python3 on PATH (it reads local.conf, so local.conf cannot name it for this script).
# adb is $ADB, else adb in local.conf, else adb on PATH.
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
PYTHON="${PYTHON:-$(command -v python || command -v python3 || echo python)}"
PY="$PYTHON"
command -v cygpath > /dev/null || cygpath() { shift; printf '%s\n' "$1"; }   # not Git Bash: paths as they are
PHONE_APK=/storage/emulated/0/armbat/com.backflipstudios.android.aodd-1.1.1.apk
die() { echo "build-armbat-apk: ERROR: $*" >&2; exit 1; }

need_adb() {
  ADB="${ADB:-$("$PY" -I -B "$HERE/tools/aodd_mods.py" conf "$HERE" adb)}" || exit 1
  [ -z "$ADB" ] || ADB="$(cygpath -u "$ADB")"
  ADB="${ADB:-$(command -v adb || true)}"
  [ -n "$ADB" ] && [ -f "$ADB" ] || die "--push: adb not found (set ADB, adb in local.conf, or PATH)"
}

# push_apk APK: stop Armbat, push APK to the phone's Armbat folder, compare the phone copy's sha256 with APK's.
# adb on Windows fails on local paths of 260 characters or more and in the C: root: it pushes a copy in $WORK.
push_apk() {
  local want got
  want="$(sha256sum "$1" | cut -d' ' -f1)"
  cp "$1" "$WORK/push.apk"
  MSYS_NO_PATHCONV=1 "$ADB" shell am force-stop dev.armbat || die "--push: adb could not stop Armbat"
  MSYS_NO_PATHCONV=1 "$ADB" push "$(cygpath -w "$WORK/push.apk")" "$PHONE_APK" || die "--push: adb push failed"
  got="$(MSYS_NO_PATHCONV=1 "$ADB" shell sha256sum "$PHONE_APK" | tr -d '\r' | cut -d' ' -f1)" \
    || die "--push: no sha256 of the phone copy ($PHONE_APK)"
  [ "$got" = "$want" ] || die "--push: the phone copy differs (sha256 ${got:-none}, PC file $want): $PHONE_APK"
  echo "Pushed: $PHONE_APK (sha256 verified: $want)"
}

args=(); push=0; push_only=""
while [ $# -gt 0 ]; do
  case "$1" in
    --push) push=1; shift ;;
    --push-only) [ $# -ge 2 ] && [ -f "$2" ] || die "--push-only needs an existing APK"; push_only="$2"; shift 2 ;;
    *) args+=("$1"); shift ;;
  esac
done
build=("$PY" -I -B "$HERE/tools/aodd_build.py" ${args[@]+"${args[@]}"})
[ "$push" = 1 ] || [ -n "$push_only" ] || exec "${build[@]}"

need_adb   # before the slow build
WORK="$(mktemp -d)"; trap 'rm -rf "$WORK"' EXIT
if [ -n "$push_only" ]; then push_apk "$push_only"; exit 0; fi
"${build[@]}" | tee "$WORK/build.log"
built="$(sed -n 's/^Built: //p' "$WORK/build.log" | tr -d '\r')"
[ -n "$built" ] && [ -f "$built" ] || die "--push: no built APK (a --plan or --list-mods run builds nothing)"
push_apk "$built"
