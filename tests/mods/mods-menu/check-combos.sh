#!/usr/bin/env bash
# Combination check of the Lua mods, in the planner's real apply order (tools/aodd_mods.py plan), the build's way
# (patch -p1 --fuzz=0), then the Mods page registry (mods-registry) and a Lua 5.1 compile of all 96 scripts.
# Runs: the presets (fixes, full, full with every switch on, recommended), the test build of tools/paths.py ("whole": every
# script mod that can be together), alone, with the other aspect variants, with every switch off, with free-coins, full + --add
# variants, each switchable mod (switch or action line of switches.conf) alone on the defaults, the two default fixes of
# tools/mk_restorations_2.py on no defaults, its four switches together, endless-roster with endless-2011 in both orders, and
# all switchable mods in reverse order. Every build has the Mods page: its registry must hold one row per row of the catalogue.
# tools/check_lua_runtime.py looks at each result.
# Then the Mods page harness (harness/run_harness.py, with harness/cutui_tests.lua) runs on the results of fixes, full,
# recommended, whole and whole + free-coins, each with the expectations of its plan (--expect-plan: rows from the catalogue,
# switches and actions from the plan), and on the generated fixtures (--fixture all). At the end, on the whole result:
# harness/check_engine_calls.py (the engine members the page uses), tests/cut_sounds_hooks_test.py and the harness of the
# achievements. tests/check-all.sh runs this script and every other check.
# The runs go side by side (JOBS, 6 at a time) and are printed in their order.
# Usage: bash check-combos.sh   (needs a Python with lupa and the scripts of the game: tools/paths.py)
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
PYTHON="${PYTHON:-$(command -v python || command -v python3 || echo python)}"
VARS="$("$PYTHON" -I -B "$HERE/../../../tools/paths.py" sh)" || { echo "$VARS"; exit 1; }
eval "$VARS"      # PATCHES TOOLS TESTS HARNESSES SCRIPTS PY
"$PY" -I -B "$TOOLS/paths.py" need lupa scripts || exit
MODS_PY=("$PYTHON" -I "$TOOLS/aodd_mods.py")
WORK="$(mktemp -d)"; trap 'rm -rf "$WORK"' EXIT
fails=0; runs=0; skips=0
JOBS="${JOBS:-6}"; names=()

job() {     # job NAME COMMAND... : one run in the background; a line "FAIL" in its output is a failure
  local name="$1"; shift
  while [ "$(jobs -rp | wc -l)" -ge "$JOBS" ]; do wait -n; done
  runs=$((runs + 1)); names+=("$name")
  { "$@" || echo "FAIL $name: ended with code $?"; } > "$WORK/job-$name.out" 2>&1 &
}
results() { # wait for the runs started so far and print them in their order
  wait
  local name
  for name in "${names[@]}"; do
    cat "$WORK/job-$name.out"
    if grep -q '^FAIL' "$WORK/job-$name.out"; then fails=$((fails + 1))
    elif grep -q '^skip' "$WORK/job-$name.out"; then skips=$((skips + 1))
    elif ! grep -q '^ok' "$WORK/job-$name.out"; then echo "FAIL $name: no result"; fails=$((fails + 1)); fi
  done
  names=()
}

apply() {   # apply NAME PLAN_FILE MOD... : apply the Lua diffs in order, write the registry, Lua-check
  local name="$1" planf="$2"; shift 2
  local dir="$WORK/$name"
  rm -rf "$dir"
  # a copy of the scripts with the Lua diffs applied in order (tools/aodd_tree.py; mods without one skipped)
  if ! out="$("$PYTHON" -I -B "$TOOLS/aodd_tree.py" lua-tree "$dir" --skip-missing "$@" 2>&1)"; then
    m="$(sed -n '1s/^FAIL apply \([^:]*\):.*/\1/p' <<< "$out")"
    echo "FAIL apply ${m:-?} ($name: $*)"; sed 's/^/     /' <<< "$out"; return 0
  fi
  if grep -q $'^switchconf\t' "$planf"; then
    "${MODS_PY[@]}" mods-registry "$PATCHES" "$planf" "$dir/util.lua" >/dev/null || { echo "FAIL registry ($name)"; return 0; }
    local rows; rows="$(grep -c '^    {name = ' "$dir/util.lua")"
    [ "$rows" = "$NROWS" ] || { echo "FAIL registry rows ($name): $rows, expected $NROWS"; return 0; }
  elif grep -q $'^mod\tmods-menu$' "$planf"; then
    echo "FAIL plan ($name): mods-menu without switchconf"; return 0
  fi
  if ! "$PY" -I "$TESTS/luacheck.py" "$dir" > "$dir.log" 2>&1; then
    echo "FAIL luacheck ($name)"; grep -i fail "$dir.log"; return 0
  fi
  if ! "$PYTHON" -I "$TOOLS/check_lua_runtime.py" "$SCRIPTS" "$dir" > "$dir.rt.log" 2>&1; then
    echo "FAIL check_lua_runtime ($name)"; grep FAIL "$dir.rt.log"; return 0
  fi
  echo "ok   $name"
}
plan() {    # plan NAME PLAN_ARGS... : the planner's Lua order for these arguments
  local name="$1"; shift
  "${MODS_PY[@]}" plan "$PATCHES" "$@" > "$WORK/$name.tsv" 2> "$WORK/$name.err" || { echo "FAIL plan ($name): $(cat "$WORK/$name.err")"; return 1; }
  mapfile -t ORDER < <(awk -F'\t' '$1 == "patch" && $3 == "lua" { print $2 }' "$WORK/$name.tsv")
}
planned() { local name="$1"; shift; if plan "$name" "$@"; then apply "$name" "$WORK/$name.tsv" "${ORDER[@]}"; fi; }
run() { job "$1" planned "$@"; }
combo() { job "$1" apply "$@"; }    # combo NAME PLAN_FILE MOD... : an order of its own

# page rows: one per catalogue line outside a group plus one per group or shared row (counted here on purpose, apart from
# tools/aodd_page.py page_rows: an independent count of what the registry must hold)
NROWS="$(grep -v '^#' "$PATCHES/switches.conf" | grep . | awk -F'|' '$3 == "-" { n++ } $3 != "-" && !g[$3]++ { n++ } END { print n }')"
mapfile -t WHOLE < <("$PYTHON" -I -B "$TOOLS/paths.py" test-build)
run fixes --preset fixes
run full --preset full
run full-all-on --preset full --switch all on
run full-add-aspect --preset full --add aspect
run recommended --preset recommended
run whole "${WHOLE[@]}"
run extras-off "${WHOLE[@]}" --switch all off
run whole-aspect "${WHOLE[@]}" --mod aspect
run whole-aspect-16x9 "${WHOLE[@]}" --mod aspect-16x9
run whole-free-coins "${WHOLE[@]}" --mod free-coins
# the default fixes alone, the switches together, endless-roster x endless-2011 both orders
run alone-boss-music --no-default-mods --mod boss-music
run alone-no-rating-prompt --no-default-mods --mod no-rating-prompt
run restored-switches --mod endless-roster --mod tablet-hud --mod battle-gold --mod flying-books
if plan endless-both --mod endless-2011 --mod endless-roster; then
  combo endless-2011-then-roster "$WORK/endless-both.tsv" "${ORDER[@]}"
  rev=(); for m in "${ORDER[@]}"; do case "$m" in endless-2011|endless-roster) ;; *) rev+=("$m") ;; esac; done
  combo endless-roster-then-2011 "$WORK/endless-both.tsv" "${rev[@]/mods-menu}" endless-roster endless-2011 mods-menu
else fails=$((fails + 1)); fi
mapfile -t SW < <(grep -v '^#' "$PATCHES/switches.conf" | awk -F'|' '($4 == "switch" || $4 == "action") && ($3 == "-" || $3 ~ /^row:/) { print $1 }')
mapfile -t ROLES < <(printf '%s\n' "${WHOLE[@]}" | sed -n '/^--src$/,$p')     # the stand-ins for the two stored pages
for m in "${SW[@]}"; do run "alone-$m" --mod "$m" "${ROLES[@]}"; done
# every switchable mod in reverse order after the test build's other Lua mods (mods-menu last, as the planner does)
if plan whole-rev "${WHOLE[@]}"; then
  rest=(); rev=()
  for m in "${ORDER[@]}"; do
    if printf '%s\n' "${SW[@]}" mods-menu | grep -qx "$m"; then rev=("$m" "${rev[@]}"); else rest+=("$m"); fi
  done
  rev=("${rev[@]/mods-menu}")
  combo whole-reversed "$WORK/whole-rev.tsv" "${rest[@]}" ${rev[@]} mods-menu
else fails=$((fails + 1)); fi
results
ended() {       # ended NAME CODE LOG : the line of a run that is not ok: a skip (77, paths.py), or a failure with its lines
  if [ "$2" = 77 ]; then echo "skip $1 ($(grep '^skip: ' "$3" | tail -n 1 | tr -d '\r' | sed 's/^skip: //'))"
  else echo "FAIL $1"; grep -i fail "$3" | head -20; fi
}
harness() {     # harness NAME: the Mods page and the cut-ui block on that result, with the expectations of its plan
  local rc=0
  "$PY" -I "$HERE/harness/run_harness.py" --expect-plan "$WORK/$1.tsv" "$WORK/$1" > "$WORK/harness-$1.log" 2>&1 || rc=$?
  if [ "$rc" = 0 ]; then echo "ok   harness ($1: $(grep 'checks, ' "$WORK/harness-$1.log" | sed 's/ (.*//' | paste -sd ';' -))"
  else ended "harness ($1)" "$rc" "$WORK/harness-$1.log"; fi
}
fixtures() {
  local rc=0
  "$PY" -I "$HERE/harness/run_harness.py" --fixture all > "$WORK/harness-fixtures.log" 2>&1 || rc=$?
  if [ "$rc" = 0 ]; then echo "ok   harness (generated fixtures: $(tail -n 1 "$WORK/harness-fixtures.log"))"
  else ended "harness (generated fixtures)" "$rc" "$WORK/harness-fixtures.log"; fi
}
engine_calls() {
  local rc=0
  "$PYTHON" -I "$HERE/harness/check_engine_calls.py" "$WORK/whole" > "$WORK/engine-calls.log" 2>&1 || rc=$?
  if [ "$rc" = 0 ]; then echo "ok   check_engine_calls ($(head -n 1 "$WORK/engine-calls.log" | sed 's/.*: //'))"
  else ended "check_engine_calls (whole)" "$rc" "$WORK/engine-calls.log"; fi
}
# the tests that need this script's whole result (each prints its own detail; the log's last line is shown)
test_run() {   # test_run NAME COMMAND... : FAIL when the command exits non-zero
  local name="$1" rc=0; shift
  "$@" > "$WORK/test-$name.log" 2>&1 || rc=$?
  if [ "$rc" = 0 ]; then echo "ok   $name ($(tail -n 1 "$WORK/test-$name.log"))"
  else ended "$name" "$rc" "$WORK/test-$name.log"; fi
}
for h in fixes full recommended whole whole-free-coins; do
  if [ -d "$WORK/$h" ]; then job "harness-$h" harness "$h"; fi
done
job harness-fixtures fixtures
if [ -d "$WORK/whole" ]; then
  job engine-calls engine_calls
  job cut-sounds-hooks test_run cut-sounds-hooks "$PY" -I "$TESTS/cut_sounds_hooks_test.py" "$WORK/whole"
  job achievements-harness test_run achievements-harness "$PY" -I "$HARNESSES/achievements/harness/run_harness.py" "$WORK/whole"
fi
results
sed -n '/^skip: /p' "$WORK"/*.log | sort -u     # parts that the runs left out
echo "$runs runs, $fails failed$([ "$skips" = 0 ] || echo ", $skips skipped")"
[ "$fails" = 0 ]
