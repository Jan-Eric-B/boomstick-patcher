#!/usr/bin/env bash
# The one offline test command of the patcher and the mods: every check that needs no phone, one line per check
# (ok / FAIL / skip), then "N checks, M failed, K skipped" and exit 0 only when nothing failed. Add new offline checks here
# (not to check-combos.sh), with one check line below.
#
# A check that lacks something (the game's scripts, Python with lupa, ...: tools/paths.py) is a skip that names it; a check that
# ran without a part of its work stays "ok", with a line for each part left out, and the parts are counted too. Nothing is
# ever left out silently, and the end says how to get what is missing.
#
# Checks, in order (paths relative to the patcher; HARNESSES is the folder of the mods' harnesses, tests/mods/):
#   local-conf        tests/local_conf_test.py: the one reader of local.conf: how a path is written, a key that nobody reads stops every
#                     command, where the signing key and the save backups lie
#   paths             tests/paths_test.py: where the tests and the generators find the game's files: what is missing is named and ends
#                     in a skip; tools/dev_setup.py makes the scripts and the fonts from a decode
#   conf-validate     tests/test_conf_validate.py: mods.conf, presets.conf, switches.conf, live and mutated
#   version           tests/version_test.py: VERSION and releases.tsv: a released number keeps its content ids, work after
#                     it has a higher number with -dev; the rules themselves on changed copies
#   regen             tools/regen.py --check: every shipped lua/ and smali/ diff equals its generator's
#                     output (without the decode the smali diffs are left out)
#   regen-test        tests/regen_test.py: the drift check catches a hand edit, an orphan, --write restores
#   aodd-tree         tests/aodd_tree_test.py: the shared apply step of the harnesses (plain, compact diffs)
#   engine-model      tests/engine_model_test.py: the binding model the strict harness mocks are checked by
#   lua-runtime-fixtures  tests/check_lua_runtime_test.py: the runtime checker's fixtures
#   content-id        tests/test_content_id.py: the content id contract (inputs change it, non-inputs not)
#   safe-call         tests/safe_call_test.py: the safe call of the mods keeps the first error of each, works without the
#                     Mods page, and every mod that uses it carries its own copy; no mod has a pcall that hides an error
#   aodd-diff         tests/aodd_diff_test.py: compact and expand
#   engine-names      tests/engine_names_test.py: every engine, script, picture and sound name our added Lua lines use
#                     exists (lua-bindings.tsv, the 1.1.1 scripts, the asset index)
#   smali             tests/smali_test.py: the Java changes (stubs and the five smali mods) assemble, name only what
#                     exists, and do their work in a small interpreter (smali_vm.py)
#   real-build        tests/real_build_test.py: the base build and "full" really built into a temp folder with a
#                     throwaway key, every file of the APK compared
#   default-screens   tests/default_screens_test.py: main menu, Options, shop, info window, reminders and battle map of
#                     every build against 1.1.1 and a short list by hand (the store, menu and display fixes)
#   save-tools        tests/test_save_tools.py: save-backup.sh and decode-save.py against a stub adb
#   drivers           tests/driver_test.py: both entry points' name guards and --push-only, stub adb
#   aodd-build        tests/aodd_build_test.py: the one build pipeline (tools/aodd_build.py): name guards,
#                     Java lookup order, argument mapping, driver files, and one content id from all three entry points
#   check-combos      mods-menu/check-combos.sh: the Lua mod combinations (apply, registry, luacheck,
#                     check_lua_runtime per run), the Mods page harness, check_engine_calls, and the cut-sounds hooks
#                     and achievements harness on the whole result; counted as one check, its own run count shown
#   restorations-2    restorations-2/check_restorations2.py
#   arsenal           arsenal/check_arsenal.py, its balance table written to the temp folder and compared with the
#                     stored arsenal/balance.tsv (a difference fails: the stored table is stale)
#   debug-labels      debug-label/check_debug_labels.py
#   options-buttons   legal-button/check_options_buttons.py: LEGAL, MODS and DEBUG in Options: plate, text, place and
#                     page in every language, with Legal shown and hidden, capitals on and off, in seven builds
#   offline-pages     legal-button/check_offline_pages.py: the stored legal page and privacy policy: text unchanged,
#                     no script and nothing loaded, the notes, the text and the logos for the window of the game, the Legal
#                     and Privacy buttons, a build without the pages, and no text of Backflip's pages in the shared folders
#   text-window       legal-button/check_text_window.py: the window of Legal and Privacy in every language, width and
#                     look: places, order, colours, Back, one press arriving twice, the web page after an error
#   polished-look     polished-look/check_polished_look.py: the mods polished-look and leaderboards: both places of the trophy
#                     and the leaderboards button, both lists, both looks of the debug menu
#   damage-numbers    polished-look/check_numbers.py: both looks of the numbers, the gate with Magic Words, healing, burning
#   questions         polished-look/check_questions.py: the five questions on their stone plate (quit, the sale of downgrade,
#                     Reset Game, Demo start, DEFAULTS) in every language
#   page-back         legal-button/check_page_back.py: Back closes the Legal and Privacy pages once, also when one
#                     press arrives twice; the patched methods run in a small interpreter
#   original-lettering original-lettering/check_lettering.py: painted or typed words: the choice at start, after a flip
#                     and per language, Options off as without the mod, the ENDLESS caption clear of its neighbours
#   trailer-look      trailer-look/check_trailer_look.py: off as without the mod, on the numbers, padlocks, bar, banner and
#                     golden book (battle and preview), alone and in the test build; the converter's two pictures and the cells of the
#                     book (the real ones need the decode)
#   unidiff           tests/test_unidiff.py: tools/unidiff.py, the pure-Python diff applier, against GNU
#                     patch on every shipped diff
#   aspect-view       tests/aspect_view_test.py: viewport, world width and battle camera limits of the three
#                     aspect mods on nine screen sizes, against numbers worked out by hand
#   layout-fixes      tests/layout_fixes_test.py: loading-bars (the loading camera covers the display at the menu's
#                     scale), text-fit (quotes, the Options touch areas, the smithy label) and msaa (the background tiles are clamped)
#   audio-converters  tests/audio_converters_test.py: the pure steps of the audio converters (fade, ending class, WAV,
#                     Ogg, M4A and CAF headers, manifest.db and the signed file list) on synthetic data
#   font-kerning      tests/font_kerning_test.py: the four patched fonts of the decode have no kerning table, every other
#                     table and all checksums are right
#   text-fixes        tests/text_fixes_test.py: the converter of text-fixes on small string files (edits, refusals) and,
#                     with the decode, the real table: every edit matches once, ids and placeholders stay, characters in the fonts
# Further checks of your own: CHECKS=FILE in the environment names a shell file with more check lines, run after these.
#
# The checks run side by side (each has its own temp folder) and are printed in the order below.
# Usage: bash tests/check-all.sh           (about a minute; never touches the phone or the shipped files)
#        JOBS=1 bash tests/check-all.sh    one after another, when the PC is busy
# Needs bash (on Windows Git Bash), GNU patch and diff, Python 3 ($PYTHON, else python, else python3 on PATH); for the Lua 5.1 checks a Python with lupa, for most
# checks the scripts of your own copy of the game (tools/paths.py, tools/dev_setup.py).
set -uo pipefail
PYTHON="${PYTHON:-$(command -v python || command -v python3 || echo python)}"
VARS="$("$PYTHON" -I -B "$(cd "$(dirname "$0")/.." && pwd)/tools/paths.py" sh)" || { echo "FAIL tools/paths.py: $VARS"; exit 1; }
eval "$VARS"      # PATCHER TOOLS TESTS HARNESSES SCRIPTS PY
WORK="$(mktemp -d)"; trap 'rm -rf "$WORK"' EXIT
checks=0; fails=0; skips=0; start=$SECONDS
JOBS="${JOBS:-8}"
SKIP=77           # paths.py: a check that lacks something ends with this code
names=(); declare -A pids=()

run_check() {   # in the background: the result lines of one check go to NAME.out, its exit code says ok, skip or not
  local name="$1" t=$SECONDS rc; shift
  "$@" > "$WORK/$name.log" 2>&1; rc=$?
  if [ "$rc" = 0 ]; then
    echo "ok   $name ($(tail -n 1 "$WORK/$name.log" | tr -d '\r'), $((SECONDS - t)) s)"
    grep '^ *skip' "$WORK/$name.log" | tr -d '\r' | sort -u | sed 's/^ */     /'
    return 0
  elif [ "$rc" = "$SKIP" ]; then
    echo "skip $name ($(grep '^skip: ' "$WORK/$name.log" | tail -n 1 | tr -d '\r' | sed 's/^skip: //'))"
  else
    echo "FAIL $name ($((SECONDS - t)) s)"
    { grep -i 'fail\|error\|differ\|mismatch' "$WORK/$name.log" || tail -n 20 "$WORK/$name.log"; } | head -20 | sed 's/^/     /'
  fi
  return "$rc"
}
check() {   # check NAME COMMAND... : start one check as soon as a place is free
  local name="$1"
  while [ "$(jobs -rp | wc -l)" -ge "$JOBS" ]; do wait -n; done
  checks=$((checks + 1)); names+=("$name")
  run_check "$@" > "$WORK/$name.out" 2>&1 &
  pids[$name]=$!
}
results() { # every check in its order, as soon as it is done
  local name rc
  for name in "${names[@]}"; do
    wait "${pids[$name]}"; rc=$?
    if [ "$rc" = "$SKIP" ]; then skips=$((skips + 1)); elif [ "$rc" != 0 ]; then fails=$((fails + 1)); fi
    cat "$WORK/$name.out"
  done
}

check local-conf "$PYTHON" -I -B "$TESTS/local_conf_test.py"
check paths "$PYTHON" -I -B "$TESTS/paths_test.py"
check conf-validate "$PYTHON" -I -B "$TESTS/test_conf_validate.py"
check version "$PYTHON" -I -B "$TESTS/version_test.py"
check regen "$PYTHON" -I -B "$TOOLS/regen.py" --check
check regen-test "$PYTHON" -I -B "$TESTS/regen_test.py"
check aodd-tree "$PYTHON" -I -B "$TESTS/aodd_tree_test.py"
check engine-model "$PYTHON" -I -B "$TESTS/engine_model_test.py"
check lua-runtime-fixtures "$PYTHON" -I -B "$TESTS/check_lua_runtime_test.py"
check content-id "$PYTHON" -I -B "$TESTS/test_content_id.py"
check safe-call "$PY" -I -B "$TESTS/safe_call_test.py"
check aodd-diff "$PYTHON" -I -B "$TESTS/aodd_diff_test.py"
check engine-names "$PYTHON" -I -B "$TESTS/engine_names_test.py"
check smali "$PYTHON" -I -B "$TESTS/smali_test.py"
check real-build "$PYTHON" -I -B "$TESTS/real_build_test.py"
check default-screens "$PY" -I -B "$TESTS/default_screens_test.py"
check save-tools "$PYTHON" -I -B "$TESTS/test_save_tools.py"
check drivers "$PYTHON" -I -B "$TESTS/driver_test.py"
check aodd-build "$PYTHON" -I -B "$TESTS/aodd_build_test.py"
check check-combos bash "$HARNESSES/mods-menu/check-combos.sh"
check restorations-2 "$PY" -I -B "$HARNESSES/restorations-2/check_restorations2.py"
arsenal() {   # the harness, then its fresh balance table against the stored one
  "$PY" -I -B "$HARNESSES/arsenal/check_arsenal.py" --balance "$WORK/balance.tsv" || return
  if cmp -s "$WORK/balance.tsv" "$HARNESSES/arsenal/balance.tsv"; then echo "balance.tsv up to date"
  else echo "FAIL balance.tsv differs from the fresh table (stale, or the arsenal data changed)"; return 1; fi
}
check arsenal arsenal
check debug-labels "$PY" -I -B "$HARNESSES/debug-label/check_debug_labels.py"
check options-buttons "$PY" -I -B "$HARNESSES/legal-button/check_options_buttons.py"
check offline-pages "$PY" -I -B "$HARNESSES/legal-button/check_offline_pages.py"
check text-window "$PY" -I -B "$HARNESSES/legal-button/check_text_window.py"
check page-back "$PYTHON" -I -B "$HARNESSES/legal-button/check_page_back.py"
check polished-look "$PY" -I -B "$HARNESSES/polished-look/check_polished_look.py"
check damage-numbers "$PY" -I -B "$HARNESSES/polished-look/check_numbers.py"
check questions "$PY" -I -B "$HARNESSES/polished-look/check_questions.py"
check original-lettering "$PY" -I -B "$HARNESSES/original-lettering/check_lettering.py"
check trailer-look "$PY" -I -B "$HARNESSES/trailer-look/check_trailer_look.py"
check unidiff "$PYTHON" -I -B "$TESTS/test_unidiff.py"
check aspect-view "$PY" -I -B "$TESTS/aspect_view_test.py"
check layout-fixes "$PY" -I -B "$TESTS/layout_fixes_test.py"
check audio-converters "$PYTHON" -I -B "$TESTS/audio_converters_test.py"
check font-kerning "$PYTHON" -I -B "$TESTS/font_kerning_test.py"
check text-fixes "$PYTHON" -I -B "$TESTS/text_fixes_test.py"
if [ -n "${CHECKS:-}" ]; then . "$CHECKS"; fi

results
parts="$(cat "$WORK"/*.out | grep -c '^     skip: ')"
echo "$checks checks, $fails failed, $skips skipped$([ "$parts" = 0 ] || echo ", $parts parts of others left out") ($((SECONDS - start)) s)"
if [ "$skips$parts" != 00 ]; then echo "What is missing here, and how to get it:"; "$PY" -I -B "$TOOLS/paths.py" help | sed 's/^/  /'; fi
[ "$fails" = 0 ]
