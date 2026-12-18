#!/usr/bin/env bash
# Apply Lua mods in the given order the build's way (tools/aodd_tree.py: patch -p1 --fuzz=0) to a scratch copy of lua-1.1.1,
# then Lua-check (Lua 5.1 compile, tests/luacheck.py) every script.
# Usage: bash apply-check.sh [--keep DIR] MOD...   (MOD = a patches/lua/MOD.diff; mods without one are skipped)
#        bash apply-check.sh --plan [PLAN ARGS]     (the Lua mods of a build plan, e.g. --plan --preset recommended)
# Exit 0 when everything applies and compiles. Needs a Python with lupa and the scripts (tools/paths.py).
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
PYTHON="${PYTHON:-$(command -v python || command -v python3 || echo python)}"
VARS="$("$PYTHON" -I -B "$HERE/../../../tools/paths.py" sh)" || { echo "$VARS"; exit 1; }
eval "$VARS"      # PATCHES TOOLS TESTS HARNESSES SCRIPTS PY
"$PY" -I -B "$TOOLS/paths.py" need lupa scripts || exit
keep=""
if [ "${1:-}" = --keep ]; then keep="$2"; shift 2; fi
if [ "${1:-}" = --plan ]; then
  shift
  mapfile -t mods < <("$PYTHON" -I "$TOOLS/aodd_mods.py" plan "$PATCHES" "$@" \
    | awk -F'\t' '$1 == "patch" && $3 == "lua" { print $2 }')
  set -- "${mods[@]}"
fi
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp" "$tmp.log"' EXIT
# a copy of lua-1.1.1 with the diffs applied in order (a compact diff gets its removed lines from lua-1.1.1)
"$PYTHON" -I -B "$TOOLS/aodd_tree.py" lua-tree "$tmp" --skip-missing "$@" 2> "$tmp.log" \
  || { cat "$tmp.log"; echo "(order: $*)"; exit 1; }
"$PY" -I "$TESTS/luacheck.py" "$tmp" > "$tmp.log" 2>&1 || { echo "FAIL luacheck (order: $*)"; grep -i fail "$tmp.log"; exit 1; }
# run-time traps that compile (nil module aliases, engine members 1.1.1 does not bind): tools/check_lua_runtime.py
"$PYTHON" -I "$TOOLS/check_lua_runtime.py" "$SCRIPTS" "$tmp" > "$tmp.log" 2>&1 || { echo "FAIL check_lua_runtime (order: $*)"; grep FAIL "$tmp.log"; exit 1; }
if [ -n "$keep" ]; then rm -rf "$keep"; cp -r "$tmp" "$keep"; fi
echo "OK: $* ($(ls "$tmp"/*.lua | wc -l) scripts compile)"
