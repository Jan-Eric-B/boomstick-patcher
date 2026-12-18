#!/usr/bin/env python3
"""Fixture tests for tools/check_lua_runtime.py.

Usage: python -I check_lua_runtime_test.py [CHECKER]   (default: the checker of this repo; stdlib only)
Each case writes a tiny ORIG_DIR / PATCHED_DIR pair into a temp folder in the build's input shape (PATCHED_DIR holds
only the patched scripts; ORIG_DIR their unpatched copies plus the decode's chunks.lua, which both drivers copy in;
here the game's own chunks.lua), runs the checker as the build does (python -I CHECKER ORIG NEW) and compares the
exit code and output lines.
Exit code = number of failed cases.

Cases: C3 (chunks.lua is read from the input folders only: PATCHED_DIR's, else ORIG_DIR's, else exit 2), X1 (alias
safety from the chunks.lua load order, never from text in comments), M1 (calls into mod code in the explicit hook list
must go through pcall), T1 (Text.text gets an lstring, not
tostring(), a string literal, a number or a concatenation; which ended a screen in the middle on the phone), and the older
rules (createEffect, unit callbacks).
"""
import os, shutil, subprocess, sys, tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools'))
import paths  # noqa: E402

paths.need('scripts')
CHECKER = sys.argv[1] if len(sys.argv) > 1 else os.path.join(paths.TOOLS, 'check_lua_runtime.py')
CHUNKS = os.path.join(paths.SCRIPTS, 'chunks.lua')

HDR = 'module(...,package.seeall)\nlocal engine = engine.instance\nlocal chunks = engine.chunks\n'


def run_case(tmp, files, chunks=('orig',)):
    """chunks: the folders that get chunks.lua (default: ORIG_DIR only, as the drivers copy it); a str replaces
    the real chunks.lua with that text in PATCHED_DIR (a mod that patches it)."""
    o, n = os.path.join(tmp, 'orig'), os.path.join(tmp, 'new')
    for d in (o, n):
        os.makedirs(d)
    if isinstance(chunks, str):
        shutil.copy(CHUNKS, o)
        with open(os.path.join(n, 'chunks.lua'), 'w', newline='\n') as f:
            f.write(chunks)
    else:
        for d in chunks:
            shutil.copy(CHUNKS, os.path.join(tmp, d))
    for name, (orig, new) in files.items():
        with open(os.path.join(o, name), 'w', newline='\n') as f:
            f.write(orig)
        with open(os.path.join(n, name), 'w', newline='\n') as f:
            f.write(new)
    r = subprocess.run([sys.executable, '-I', CHECKER, o, n], capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


CASES = []


def case(name, files, exit_code, has=(), lacks=(), chunks=('orig',)):
    CASES.append((name, files, exit_code, has, lacks, chunks))


# ---- X1: alias safety from the load order
BASEUNIT_ORIG = HDR + 'local load = chunks.load\n\n--[[ dead code of Backflip\nlocal h = load.getHeight("units", "x")\n]]\n' \
    'function LuaBaseUnit:show()\n\treturn 1\nend\n'
case('X1 alias used only in a --[[ ]] block of the original, new use in a file loaded before its target: FAIL',
     {'baseunit.lua': (BASEUNIT_ORIG, BASEUNIT_ORIG.replace(
         '\treturn 1\n', '\tlocal h = load.getHeight("units", self.owner.label)\n\treturn 1\n'))},
     1, has=['FAIL baseunit.lua:', 'alias load (= chunks.load)'])

INFOWINDOW_ORIG = HDR + 'local globals\t= chunks.globals\n\nfunction LuaInfoWindow:refund()\n\t--[[\n' \
    '\tlocal x = globals.downgrade_gold_return\n\t]]\n\treturn 0\nend\n'
case('X1 downgrade: globals proven only by dead code, but chunks.globals loads before infowindow: PASS',
     {'infowindow.lua': (INFOWINDOW_ORIG, INFOWINDOW_ORIG.replace(
         '\treturn 0\n', '\treturn globals.downgrade_gold_return -- aodd downgrade\n'))},
     0, lacks=['FAIL'])

case('X1 alias used live by the original but unsafe by load order (cannot happen in 1.1.1): FAIL on the new use',
     {'baseunit.lua': (HDR + 'local load = chunks.load\nfunction LuaBaseUnit:a()\n\treturn load.x\nend\n',
                       HDR + 'local load = chunks.load\nfunction LuaBaseUnit:a()\n\treturn load.x\nend\n'
                       'function LuaBaseUnit:b()\n\treturn load.y\nend\n')},
     1, has=['FAIL baseunit.lua:9:'], lacks=['baseunit.lua:6:'])

case('X1 use inside a --[[ ]] block the mod adds is not a use: PASS',
     {'baseunit.lua': (BASEUNIT_ORIG, BASEUNIT_ORIG.replace(
         '\treturn 1\n', '\t--[[ aodd note:\n\tlocal h = load.getHeight("units", self.owner.label)\n\t]]\n\treturn 1\n'))},
     0, lacks=['FAIL'])

case('X1 use inside a string is not a use: PASS',
     {'baseunit.lua': (BASEUNIT_ORIG, BASEUNIT_ORIG.replace('\treturn 1\n', '\tprint("load.getHeight")\n\treturn 1\n'))},
     0, lacks=['FAIL'])

# ---- C3: the load order comes from the input folders only (a build has no unpacked scripts next to it)
case('C3 no chunks.lua in either folder: exit 2, never a chunks.lua from outside the input',
     {'baseunit.lua': (BASEUNIT_ORIG, BASEUNIT_ORIG.replace(
         '\treturn 1\n', '\tlocal h = load.getHeight("units", self.owner.label)\n\treturn 1\n'))},
     2, has=['chunks.lua not found'], lacks=['FAIL'], chunks=())

case('C3 chunks.lua in PATCHED_DIR only: read from there (the baseunit alias rule fires): FAIL',
     {'baseunit.lua': (BASEUNIT_ORIG, BASEUNIT_ORIG.replace(
         '\treturn 1\n', '\tlocal h = load.getHeight("units", self.owner.label)\n\treturn 1\n'))},
     1, has=['FAIL baseunit.lua:', 'alias load (= chunks.load)'], chunks=('new',))

case('C3 a patched chunks.lua wins over the original: load before baseunit makes the alias safe: PASS',
     {'baseunit.lua': (BASEUNIT_ORIG, BASEUNIT_ORIG.replace(
         '\treturn 1\n', '\tlocal h = load.getHeight("units", self.owner.label)\n\treturn 1\n'))},
     0, lacks=['FAIL'],
     chunks='chunks.load = require("load")\nchunks.baseunit = require("baseunit")\n')

case('X1 alias added by the mod to a file loaded after its target (pit after util): PASS',
     {'pit.lua': (HDR + 'function LuaPit:a()\n\treturn 1\nend\n',
                  HDR + 'local util = chunks.util\nfunction LuaPit:a()\n\treturn util.x()\nend\n')},
     0, lacks=['FAIL'])

case('X1 alias in a file chunks.lua does not load (constants.lua runs before chunks exists): FAIL',
     {'constants.lua': ('a = 1\n', 'local util = chunks.util\na = util.x\n')},
     1, has=['FAIL constants.lua:2:'])

case('X1 file that loads before its own module is assigned (load.lua aliasing chunks.load): FAIL',
     {'load.lua': (HDR + 'function f()\n\treturn 1\nend\n',
                   HDR + 'local load = chunks.load\nfunction f()\n\treturn load.x\nend\n')},
     1, has=['FAIL load.lua:6:'])

# ---- M1: calls into mod code inside the explicit hook list
MGW = HDR + 'function LuaMainGameWindow:gameOver(team, award)\n\tlocal a = 1\nend\n\n' \
    'function LuaMainGameWindow:created(window)\n\tlocal b = 2\nend\n'
case('M1 unwrapped aodd call added in LuaMainGameWindow:gameOver: FAIL',
     {'maingamewindow.lua': (MGW, MGW.replace('\tlocal a = 1\n', '\tlocal a = 1\n\tself:aoddFoo(1)\n'))},
     1, has=['FAIL maingamewindow.lua:6:', 'aoddFoo', 'LuaMainGameWindow:gameOver'])

case('M1 the same call under pcall: PASS',
     {'maingamewindow.lua': (MGW, MGW.replace('\tlocal a = 1\n', '\tlocal a = 1\n\tpcall(self.aoddFoo, self, 1)\n'))},
     0, lacks=['FAIL'])

case('M1 a multi-line pcall(function() ... end) block: PASS',
     {'maingamewindow.lua': (MGW, MGW.replace('\tlocal a = 1\n',
                                              '\tlocal a = 1\n\tlocal ok = pcall(function()\n\t\tself:aoddFoo(1)\n\tend)\n'))},
     0, lacks=['FAIL'])

case('M1 a call before a pcall on the same line is not wrapped: FAIL',
     {'maingamewindow.lua': (MGW, MGW.replace('\tlocal a = 1\n', '\tself:aoddFoo(1); pcall(print, 1)\n'))},
     1, has=['FAIL maingamewindow.lua:', 'aoddFoo'])

case('M1 a "--" inside a string does not hide the rest of the line: FAIL',
     {'maingamewindow.lua': (MGW, MGW.replace('\tlocal a = 1\n', '\tprint("x -- y"); self:aoddFoo(1)\n'))},
     1, has=['FAIL maingamewindow.lua:', 'aoddFoo'])

case('M1 a call inside a --[[ ]] block is not a call: PASS',
     {'maingamewindow.lua': (MGW, MGW.replace('\tlocal a = 1\n', '\t--[[\n\tself:aoddFoo(1)\n\t]]\n'))},
     0, lacks=['FAIL'])

case('M1 the safe call of the mods (aodd_try) wraps too: PASS',
     {'maingamewindow.lua': (MGW, MGW.replace('\tlocal a = 1\n', '\taodd_try("foo", function() self:aoddFoo(1) end)\n'))},
     0, lacks=['FAIL'])

case('M1 xpcall wraps too: PASS',
     {'maingamewindow.lua': (MGW, MGW.replace('\tlocal a = 1\n', '\txpcall(function() self:aoddFoo(1) end, print)\n'))},
     0, lacks=['FAIL'])

case('M1 the switch read aodd_mod_on stays allowed: PASS',
     {'maingamewindow.lua': (MGW, MGW.replace('\tlocal a = 1\n', '\tif aodd_mod_on("x") then a = 2 end\n'))},
     0, lacks=['FAIL'])

case('M1 fast-forward\'s calls before they got the safe call (aoddSetSpeed in gameOver, aoddCreateSpeedButton in created): FAIL',
     {'maingamewindow.lua': (MGW, MGW.replace('\tlocal a = 1\n', '\tself:aoddSetSpeed(1)\n')
                             .replace('\tlocal b = 2\n', '\tself:aoddCreateSpeedButton(window)\n'))},
     1, has=['FAIL maingamewindow.lua:'], lacks=['KNOWN'])

case('M1 aoddSetSpeed in delayedGameOver: FAIL',
     {'maingamewindow.lua': (HDR + 'function LuaMainGameWindow:delayedGameOver(team, award)\n\tlocal a = 1\nend\n',
                             HDR + 'function LuaMainGameWindow:delayedGameOver(team, award)\n\tself:aoddSetSpeed(1)\nend\n')},
     1, has=['FAIL maingamewindow.lua:5:'])

case('M1 a new mod function (not a hook) may call mod code directly: PASS',
     {'maingamewindow.lua': (MGW, MGW + '\nfunction LuaMainGameWindow:aoddFoo(x)\n\tself:aoddBar(x)\nend\n')},
     0, lacks=['FAIL'])

case('M1 created of a menu window (Mods core, not in the hook list): PASS',
     {'optionsmenuwindow.lua': (HDR + 'function LuaOptionsMenuWindow:created(window)\n\tlocal a = 1\nend\n',
                                HDR + 'function LuaOptionsMenuWindow:created(window)\n\taodd_open_page()\nend\n')},
     0, lacks=['FAIL'])

case('M1 a local function defined inside a hook is not a call: PASS',
     {'maingamewindow.lua': (MGW, MGW.replace('\tlocal a = 1\n', '\tlocal function aodd_helper(x)\n\t\treturn x\n\tend\n'))},
     0, lacks=['FAIL'])

MG = HDR + 'function LuaMainGame:onCastSpell(caster, spell_type, location)\n\tlocal s = 1\nend\n' \
    'function LuaMainGame:gameOver(team)\n\tlocal t = 1\nend\n'
case('M1 cut-sounds: chunks.load.aoddCutSounds unwrapped in onCastSpell: FAIL',
     {'maingame.lua': (MG, MG.replace('\tlocal s = 1\n', '\tlocal s = chunks.load.aoddCutSounds(spell_type, s)\n'))},
     1, has=['FAIL maingame.lua:5:', 'aoddCutSounds'])
case('M1 cut-sounds: pcall(chunks.load.aoddCutSounds, ...): PASS',
     {'maingame.lua': (MG, MG.replace('\tlocal s = 1\n',
                                      '\tlocal aodd_ok, aodd_s = pcall(chunks.load.aoddCutSounds, spell_type, s)\n'))},
     0, lacks=['FAIL'])
case('M1 unwrapped call in LuaMainGame:gameOver: FAIL',
     {'maingame.lua': (MG, MG.replace('\tlocal t = 1\n', '\taoddEndWave(team)\n'))},
     1, has=['FAIL maingame.lua:8:'])

case('M1 playNextSpawnSound (a global function of load.lua): FAIL unwrapped',
     {'load.lua': (HDR + 'function playNextSpawnSound(type_name, game)\n\tlocal a = 1\nend\n',
                   HDR + 'function playNextSpawnSound(type_name, game)\n\taoddCutSpawnSound(type_name, game)\nend\n')},
     1, has=['FAIL load.lua:5:'])

case('M1 LuaPit:throwIntoPit: FAIL unwrapped',
     {'pit.lua': (HDR + 'function LuaPit:throwIntoPit(object)\n\tlocal a = 1\nend\n',
                  HDR + 'function LuaPit:throwIntoPit(object)\n\tself:aoddPitLine()\nend\n')},
     1, has=['FAIL pit.lua:5:'])

ACH = HDR + 'local function pushAchievementData(achievement_id, progress)\n\tlocal gc = 1\nend\n' \
    'function unitDied(name, team, x_location, weapon_name)\n\tlocal a = 1\nend\n'
case('M1 achievements: aodd_report unwrapped in pushAchievementData: FAIL',
     {'achievements.lua': (ACH, ACH.replace('\tlocal gc = 1\n', '\taodd_report(achievement_id, progress, false)\n'))},
     1, has=['FAIL achievements.lua:5:', 'aodd_report'])
case('M1 achievements: pcall(aodd_report, ...): PASS',
     {'achievements.lua': (ACH, ACH.replace('\tlocal gc = 1\n', '\tpcall(aodd_report, achievement_id, progress, false)\n'))},
     0, lacks=['FAIL'])
case('M1 achievements: a function the mod adds is not an entry point: PASS',
     {'achievements.lua': (ACH, ACH + 'local function aodd_flush()\n\taodd_toast(1)\nend\n')},
     0, lacks=['FAIL'])

# ---- T1: Text.text takes an lstring only
CELL = HDR + 'function LuaCell:refresh(label, gold)\n\tlocal a = 1\nend\n'


def cell(lines):
    return {'coinstore.lua': (CELL, CELL.replace('\tlocal a = 1\n', lines))}


case('T1 battle-gold before the fix: gold_label.text = tostring(gold): FAIL',
     cell('\tgold_label.text = tostring(gold)\n'), 1,
     has=['FAIL coinstore.lua:5:', '.text set to tostring(...)', 'lstring("stat")'])
case('T1 a string literal: FAIL', cell('\tlabel.text = "DOWNGRADE"\n'), 1,
     has=['FAIL coinstore.lua:5:', 'a string literal'])
case("T1 a single-quoted literal: FAIL", cell("\tlabel.text = 'x'\n"), 1, has=['a string literal'])
case('T1 a [[ ]] literal: FAIL', cell('\tlabel.text = [[x]]\n'), 1, has=['a string literal'])
case('T1 a concatenation: FAIL', cell('\tself.m_label.text = "Wave " .. n\n'), 1, has=['FAIL coinstore.lua:5:'])
case('T1 a concatenation of two names: FAIL', cell('\tlabel.text = a .. b\n'), 1, has=['a concatenation (..)'])
case('T1 a fallback to "": FAIL', cell('\tlabel.text = t or ""\n'), 1, has=['a string literal'])
case('T1 a number: FAIL', cell('\tlabel.text = 1234\n'), 1, has=['a number'])
case('T1 the second assignment on a line: FAIL', cell('\ta.text = t; b.text = tostring(n)\n'), 1,
     has=['tostring(...)'])
case('T1 not only in hooks: inside a local refresh closure: FAIL',
     cell('\tlocal refresh = function()\n\t\tlabel.text = tostring(gold)\n\tend\n'), 1,
     has=['FAIL coinstore.lua:6:'])
case('T1 the fix: local t = lstring("stat"); t:arg(1, tostring(gold)); label.text = t: PASS',
     cell('\tlocal t = lstring("stat")\n\tt:arg(1, tostring(gold))\n\tgold_label.text = t\n'), 0, lacks=['FAIL'])
case('T1 inside a call: lstring(name .. "_title"), aodd_string(tostring(x)), lstring("BUY"): PASS',
     cell('\ta.text = lstring(name .. "_title")\n\tb.text = aodd_string(tostring(x))\n\tc.text = lstring("BUY")\n'),
     0, lacks=['FAIL'])
case('T1 a choice of lstrings: PASS', cell('\tlabel.text = unbought and lstring("BUY") or lstring("UPGRADE")\n'), 0,
     lacks=['FAIL'])
case('T1 a name ending in a digit, a field, an index: PASS',
     cell('\ta.text = t2\n\tb.text = self.m_text\n\tc.text = texts[1]\n'), 0, lacks=['FAIL'])
case('T1 a comparison is not an assignment: PASS', cell('\tif label.text == "x" then a = 2 end\n'), 0, lacks=['FAIL'])
case('T1 comments: -- label.text = "x", --[[ ]] block, a trailing comment with "..", [[ ]]: PASS',
     cell('\t-- label.text = "x"\n\t--[[\n\tlabel.text = tostring(x)\n\t]]\n'
          '\tlabel.text = t -- was "x" .. y, see [[notes]]\n'), 0, lacks=['FAIL'])
case('T1 a text field of a table (options, data rows) is not Text.text: PASS',
     cell('\tlocal row = {text = "Complete 25 waves", name = "x"}\n\tlabel.options = {text = "y"}\n'), 0,
     lacks=['FAIL'])
case("T1 only added lines: Backflip's own dead Label line stays unflagged: PASS",
     {'infowindow.lua': (CELL.replace('\tlocal a = 1\n', '\tdowngrade_label.text = "DOWNGRADE"\n\tlocal a = 1\n'),
                         CELL.replace('\tlocal a = 1\n', '\tdowngrade_label.text = "DOWNGRADE"\n\tlocal a = 2\n'))},
     0, lacks=['FAIL'])

# ---- older rules stay
ENEMY = HDR + 'function LuaEnemyUnit:onTakeDamage(damage_packet, died)\n\tlocal a = 1\nend\n'
case('unit callback onTakeDamage: FAIL unwrapped (the rule stays)',
     {'enemyunit.lua': (ENEMY, ENEMY.replace('\tlocal a = 1\n', '\tself:aoddBlood(damage_packet)\n'))},
     1, has=['FAIL enemyunit.lua:5:'])
case('createEffect: FAIL (bf9299 regression class)',
     {'util.lua': (HDR + 'function f()\n\treturn 1\nend\n',
                   HDR + 'function f()\n\tgame:createEffect("boom.pyro")\n\treturn 1\nend\n')},
     1, has=['FAIL util.lua:5:', 'createEffect'])


def main():
    failed = 0
    root = tempfile.mkdtemp(prefix='fg1-')
    try:
        for i, (name, files, exit_code, has, lacks, chunks) in enumerate(CASES):
            tmp = os.path.join(root, str(i))
            os.makedirs(tmp)
            code, out = run_case(tmp, files, chunks)
            bad = []
            if code != exit_code:
                bad.append('exit %d, expected %d' % (code, exit_code))
            bad += ['missing %r' % h for h in has if h not in out]
            bad += ['unexpected %r' % l for l in lacks if l in out]
            if bad:
                failed += 1
                print('FAIL %s: %s\n     output: %s' % (name, '; '.join(bad), out.strip().replace('\n', '\n             ')))
            else:
                print('ok   %s' % name)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print('%d cases, %d failed' % (len(CASES), failed))
    return failed


if __name__ == '__main__':
    sys.exit(main())
