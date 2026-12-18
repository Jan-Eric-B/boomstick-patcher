"""Desktop test of the Mods page v2: the util.lua core, the page in optionsmenuwindow.lua and the demo-start action (Lua 5.1
via lupa). With a DIR, also the cut-ui block (cutui_tests.lua): the
patched code of downgrade, fast-forward, enemy-catch-up, restart-button and free-coins, cut out of DIR's scripts and
run against the same mocks and the game's own data scripts (globals, units, spells, weapons, load).

Usage: python -I run_harness.py [--fixture NAME|FILE|all] [--expect "K=V ..." | --expect-plan PLAN] [--dump OUT.json]
                                [--lang LANG] [DIR]
  DIR        lua-1.1.1 with a build's Lua mods applied and the registry written (tools/aodd_mods.py mods-registry), e.g.
             apply-check.sh --keep DIR --plan --preset recommended, then mods-registry. The core, the page and the demo-start
             block come from DIR. Without DIR they come from tools/mk_mods_menu.py itself (lua-1.1.1 util.lua plus
             UTIL_CORE, PAGE; no demo-start block: the tests register a stand-in action), and --fixture is needed.
  --fixture  a registry written over the registry of util.lua: fixes, full, recommended (the registry of that preset's plan,
             made from the live catalogue patches/switches.conf with tools/aodd_page.py, as the build makes it; a
             made-up build id), empty-tab (full without its SOUND rows), all (each in turn), or a FILE (a registry
             block, optionally with a line "-- expect: K=V ..."). The generated ones carry their expectations.
  --expect   count expectations, e.g. "rows=37 switch=16 action=1 fixed=14 absent=6 first=BATTLE"; without one the
             tests check only what follows from the registry loaded.
  --expect-plan  the expectations of a build's plan file (aodd_mods.py plan): rows from the catalogue, switch and
             action from the plan's switch lines, fixed, absent and the first tab from its registry rows
             (check-combos.sh passes it for every real registry).
  --dump     write the page's actor tree for every tab as JSON (format at make_dump in tests.lua); one registry only.
  --lang     language of the dump (default en).
The game's textures.lua and assets.lua (real texture paths and sizes), the whole patched util.lua and the data scripts
run unchanged on top of mocks.lua, which offers only real engine bindings. lstring() returns the game's own translation
of the keys in LSTRING_KEYS (read from the lstrings files of the decode), else the key. Exit 0 when every check
passes.
"""
import argparse, json, os, pathlib, re, sys

sys.path.insert(0, next(str(d / 'tools') for d in pathlib.Path(__file__).resolve().parents if (d / 'tools' / 'paths.py').is_file()))
import paths  # noqa: E402
paths.need('lupa', 'scripts', 'fonts')
from lupa.lua51 import LuaRuntime  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
LUA111 = paths.SCRIPTS
import mk_mods_menu as gen  # noqa: E402
import aodd_mods  # noqa: E402
import aodd_page  # noqa: E402  (the registry format: rows, Lua text, where it sits in util.lua)
from aodd_gen import edited_text  # noqa: E402
from lupa.lua51 import LuaError  # noqa: E402
import engine_model  # noqa: E402

MEMBERS = engine_model.mock_members()       # what the engine binds, for the mocks
CORE_START = '-- aodd v4 mod mods-menu: run-time switches'
DEMO_START = 'local AODD_DEMO_KEY = '
# engine.m_language as the game sets it. Android's Locale.getLanguage() says "zh" for every Chinese; the engine then takes the
# files of zh-Hans. "zh-Hans" and "zh-Hant" never reach a script.
LANGS = ['en', 'fr', 'de', 'it', 'es', 'pt', 'ko', 'ja', 'zh']
# the game's scripts loaded into chunks, in chunks.lua's order (globals before util: util.lua keeps its header alias)
MODULES = ['globals', 'util', 'textures', 'assets', 'spells', 'weapons', 'units', 'load']
LSTRINGS_DIR = os.path.join(paths.DECODE, 'assets', 'assets.archondb')
LSTRING_KEYS = {'CANCEL', 'ok'}
PRELUDE = ('local engine = engine.instance; local chunks = engine.chunks; local constants = engine.platform.constants;'
           ' local assets = chunks.assets; local pool = chunks.pool; local util = chunks.util; local load = chunks.load;'
           ' local globals = chunks.globals\n')


def read(path):
    return open(path, encoding='latin-1').read()


PATCHES = paths.PATCHES
# the generated fixtures: the registry of a preset's plan from the live catalogue (patches/switches.conf), with a
# made-up build id ('' = unknown, the version too); empty-tab is full without its SOUND rows (the "No mods in this tab." case)
FIXTURES = {'fixes': ('fixes', 'd4e5f6'), 'full': ('full', 'a1b2c3'), 'recommended': ('recommended', ''),
            'empty-tab': ('full', 'a1b2c3')}


def replace_registry(util, registry):
    """util.lua with its registry (the placeholder line or the block the build wrote) replaced by `registry`."""
    span = aodd_page.registry_span(util)
    if span is None:
        sys.exit('no Mods page registry in util.lua')
    return util[:span[0]] + registry.rstrip('\n') + '\n' + util[span[1]:]


def plan_expect(plan_file):
    """The --expect of a build's plan file (aodd_mods.py plan): rows from the catalogue's page rows, switch and
    action from the plan's switch lines (on/off and -), fixed, absent and the first tab from the plan's registry
    rows."""
    switches = aodd_page.load_switches(PATCHES, aodd_mods.load(PATCHES))
    sel, starts = [], {}
    for line in open(plan_file, encoding='utf-8'):
        f = line.rstrip('\n').split('\t')
        if f[0] == 'mod':
            sel.append(f[1])
        elif f[0] == 'switch':
            starts[f[1]] = f[2]
    c = aodd_page.page_counts(aodd_page.registry_rows(switches, sel, starts))
    return 'rows=%d switch=%d action=%d fixed=%d absent=%d first=%s' % (
        len(aodd_page.page_rows(switches)), sum(v != '-' for v in starts.values()),
        sum(v == '-' for v in starts.values()), c['fixed'], c['absent'], c['first'])


def make_fixture(name):
    """(registry text, expect, label) of a generated fixture (FIXTURES)."""
    preset, build = FIXTURES[name]
    switches = aodd_page.load_switches(PATCHES, aodd_mods.load(PATCHES))
    r = aodd_mods.plan(PATCHES, preset=preset)
    starts = dict(r.switches)
    rows = aodd_page.registry_rows(switches, [m.name for m in r.sel], starts)
    n_rows = len(aodd_page.page_rows(switches))
    if name == 'empty-tab':
        rows = [x for x in rows if x['tab'] != 'SOUND']
        n_rows = len(rows)
    c = aodd_page.page_counts(rows)
    live = {x['name'] for x in rows if x['state'] in ('switch', 'action')}
    expect = 'rows=%d switch=%d action=%d fixed=%d absent=%d first=%s' % (
        n_rows, sum(v != '-' for n, v in starts.items() if n in live), sum(v == '-' for n, v in starts.items() if n in live),
        c['fixed'], c['absent'], c['first'])
    return aodd_page.registry_block(rows, build, r.version if build else ''), expect, name


def catch_up_plans():
    """Planner checks of the Enemy catch-up switch: its own key, start ON (the
    original game) from the catalogue, kept by full through the one documented exception "all=off
    enemy-catch-up=on" (presets.conf), and all=off / all=on on the command line apply to it like to every switch.
    Returns the FAIL lines."""
    switches = aodd_page.load_switches(PATCHES, aodd_mods.load(PATCHES))
    w = switches['enemy-catch-up']
    fails = []
    if not (w.kind == 'switch' and w.key == 'aodd_mod_enemy_catch_up' and w.start):
        fails.append('enemy-catch-up: switch, key aodd_mod_enemy_catch_up, start on; got %s %s %s' % (w.kind, w.key, w.start))
    for args, want in ((dict(preset='full'), 'on'), (dict(preset='recommended'), 'on'), (dict(want=['enemy-catch-up']), 'on'),
                       (dict(preset='full', switch=[('all', False)]), 'off'),
                       (dict(preset='recommended', switch=[('all', False)]), 'off'),
                       (dict(preset='full', switch=[('all', True)]), 'on'),
                       (dict(preset='full', switch=[('all', False), ('enemy-catch-up', True)]), 'on')):
        got = dict(aodd_mods.plan(PATCHES, **args).switches).get('enemy-catch-up')
        if got != want:
            fails.append('enemy-catch-up start with %s: %s, expected %s' % (args, got, want))
    return fails


def load_fixture(arg):
    """A generated fixture (a FIXTURES name) or a registry file (a block as the build writes it, optionally with a
    line "-- expect: K=V ...")."""
    if arg in FIXTURES:
        return make_fixture(arg)
    text = open(arg, encoding='utf-8').read()
    expect = ''
    m = re.search(r'^-- expect: (.*)$', text, re.M)
    if m:
        expect = m.group(1)
    start = text.index('local AODD_MODS = ')
    return text[start:], expect, os.path.splitext(os.path.basename(arg))[0]


def glyph_sets():
    """({language: {style: ASCII glyphs without the space}}, the same with every glyph) of styles.tsv, the pre-rendered atlases.
    In the first a serif style has what any list of its font file has (mk_mods_menu.py, GLYPHS)."""
    sets, whole, serif = {}, {}, []
    for line in open(os.path.join(paths.FONTS, 'styles.tsv'), encoding='utf-8'):
        lang, style, _, font, _, _, glyphs = line.rstrip('\n').split('\t')
        if lang == 'language':
            continue
        whole.setdefault(lang, {})[style] = glyphs
        sets.setdefault(lang, {})[style] = ''.join(sorted({c for c in glyphs if ' ' < c < '\x7f'}))
        if font == 'DroidSerif-Bold.ttf':
            serif.append((lang, style))
    in_file = ''.join(sorted({c for lang, style in serif for c in sets[lang][style]}))
    for lang, style in serif:
        sets[lang][style] = in_file
    for s in (sets, whole):
        s['zh'] = s['zh-Hans']
    return sets, whole


def glyph_faults(sets):
    """What the letters stored in mk_mods_menu.py (GLYPHS, SAFE_GLYPHS) have other than the game's fonts."""
    out = ['GLYPHS %s %s' % (style, lang) for style, langs in gen.GLYPHS.items() for lang, stored in langs.items() if stored != sets[lang][style]]
    safe = set.intersection(*(set(sets[lang]['Debug Font']) for langs in gen.GLYPHS.values() for lang in langs))
    return out + ['SAFE_GLYPHS'] * (safe != set(gen.SAFE_GLYPHS))


def _varint(b, i):
    n = shift = 0
    while True:
        c = b[i]
        i += 1
        n |= (c & 0x7f) << shift
        shift += 7
        if c < 0x80:
            return n, i


def lstrings(keys):
    """{language: {key: text}} for `keys`, from the game's lstrings files (protobuf: 1 = language, 3 = entries of
    1 = key, 2 = one varint per code point). {} when the decoded assets are not there."""
    out = {}
    if not os.path.isdir(LSTRINGS_DIR):
        return out
    for fn in sorted(os.listdir(LSTRINGS_DIR)):
        if not fn.startswith('lstrings-'):
            continue
        b, i, lang, table = open(os.path.join(LSTRINGS_DIR, fn), 'rb').read(), 0, None, {}
        while i < len(b):
            tag, i = _varint(b, i)
            ln, i = _varint(b, i) if tag & 7 == 2 else (0, i)
            body, i = b[i:i + ln], i + ln
            if tag >> 3 == 1:
                lang = body.decode('utf-8')
            elif tag >> 3 == 3:
                j, key, chars = 0, None, []
                while j < len(body):
                    t, j = _varint(body, j)
                    if t & 7 == 2:
                        n, j = _varint(body, j)
                        key, j = body[j:j + n].decode('utf-8', 'replace'), j + n
                    else:
                        v, j = _varint(body, j)
                        chars.append(chr(v))
                if key in keys:
                    table[key] = ''.join(chars)
        if lang:
            out[lang] = table
    if 'zh-Hans' in out:
        out['zh'] = out['zh-Hans']
    return out


def page_function(options):
    """The page's module-level function (mk_mods_menu.PAGE_FUNCTION) of a patched optionsmenuwindow.lua: from its
    `local function` line to its closing `end` at the start of a line."""
    head = 'local function %s(window)\n' % gen.PAGE_FUNCTION
    if head not in options:
        sys.exit('optionsmenuwindow.lua has no %s' % gen.PAGE_FUNCTION)
    a = options.index(head)
    return options[a:options.index('\nend\n', a) + 5]


def _cut(text, start, end, end_inclusive=True):
    """text from the line holding `start` to the end of `end` (or to its start); None when `start` is not there."""
    a = text.find(start)
    if a < 0:
        return None
    a = text.rfind('\n', 0, a) + 1
    b = text.index(end, a)
    return text[a:b + len(end)] if end_inclusive else text[a:b]


def cut_ui_parts(lua, src_dir):
    """The cut-ui mods' patched code from src_dir, as Lua functions (None for a mod that is not applied)."""
    def rd(name):
        p = os.path.join(src_dir, name)
        return read(p) if os.path.exists(p) else ''

    def ex(code):
        return lua.execute(PRELUDE + code)

    parts = {}
    info = rd('infowindow.lua')
    block = _cut(info, '\t--Downgrade button\n', '\nend\n\nfunction LuaInfoWindow:dismiss()', False) \
        if 'aodd v4 mod downgrade' in info else None
    if block:
        parts['downgrade'] = ex('return function(self, name, chunk_name, unpurchase_fn, must_be_bought, level, locked,'
                                ' unbought, upgrade_scale, upgrade_font, upgrade_font_size, upgrade_cost_font,'
                                ' upgrade_cost_font_size)\n' + block + '\nend')
        for cell in ('troopcell', 'spellcell', 'ashcell', 'castlecell'):
            fn = _cut(rd(cell + '.lua'), '\tlocal function unpurchase()\n', '\n\tend\n')
            lua.globals().load_module(cell, rd(cell + '.lua'))
            parts[cell] = ex('return function(self, name, achievements, playRootSound)\n' + fn + '\treturn unpurchase\nend')
    mgw = rd('maingamewindow.lua')
    if 'aodd v4 mod fast-forward' in mgw:
        consts = ''.join(l + '\n' for l in mgw.split('\n') if l.startswith('local AODD_SPEED_'))
        ex('LuaMainGameWindow = LuaMainGameWindow or {}\n' + consts
           + _cut(mgw, 'function LuaMainGameWindow:aoddCreateSpeedButton(', '\nend\n')
           + _cut(mgw, 'function LuaMainGameWindow:aoddSetSpeed(', '\nend\n')
           + _cut(mgw, 'function LuaMainGameWindow:aoddApplySpeed(', '\nend\n'))
        parts['ff_created'] = ex('return function(self, window)\n'
                                 + _cut(mgw, '\tif aodd_mod_on("fast-forward") then', '\n\tend\n') + 'end')
        parts['ff_gameover'] = ex('return function(self)\n'
                                  + _cut(mgw, '-- aodd v4 mod fast-forward: back to 1x', '\n\tend\n') + 'end')
        parts['ff_pause'] = ex('return function(self)\n'
                               + _cut(mgw, '-- aodd v4 mod fast-forward: the pause window runs at 1x', '\n') + 'end')
        parts['ff_resume'] = ex('return function(self)\n'
                                + _cut(mgw, '-- aodd v4 mod fast-forward: back to the chosen speed', '\n') + 'end')
        parts['ff_destroy'] = ex('return function(self)\n'
                                 + _cut(mgw, '-- aodd v4 mod fast-forward: the engine cap', '\n\tend\n') + 'end')
    if 'aodd v4 mod restart-button' in mgw:
        ex('LuaMainGameWindow = LuaMainGameWindow or {}\n'
           + _cut(mgw, 'function LuaMainGameWindow:aoddAddRestartButton(', '\nend\n'))
        parts['restart'] = ex('return function(self, team, game_over_window)\n'
                              + _cut(mgw, '\tif team == GameObject.TEAM_ENEMY and aodd_mod_on("restart-button")',
                                     '\n\tend\n') + 'end')
    mg = rd('maingame.lua')
    if 'aodd v4 mod enemy-catch-up' in mg:
        consts = ''.join(l + '\n' for l in mg.split('\n')[:40]
                         if re.match(r'local (enable_wave_difficulty_scaling|wave_difficulty_curve|difficulty_dt_)', l))
        parts['cu_start'] = ex(consts + 'local M = {}\n'
                               + _cut(mg, 'function LuaMainGame:startDifficultyTracking(', '\nend\n')
                               .replace('function LuaMainGame:', 'function M:', 1)
                               + 'return function(self) return M.startDifficultyTracking(self) end')
        parts['cu_spawn'] = ex(consts + 'return function(self, front_line, far_left, total_length, wave_action_actor)\n'
                               + _cut(mg, '\t\tlocal front_line_ratio = (front_line - far_left) / total_length\n',
                                      '\t\twave_action_actor.delta_time_factor = dt_factor\n') + 'end')
    iap = rd('iap.lua')
    if 'aodd v4 mod free-coins' in iap:
        parts['offline_purchase'] = ex('local M = {}\n' + _cut(iap, 'function offlinePurchase(', '\nend\n')
                                       .replace('function offlinePurchase(', 'function M.offlinePurchase(', 1)
                                       + 'return M.offlinePurchase')
    return parts


def to_py(v):
    if hasattr(v, 'items') and not isinstance(v, dict):
        d = dict(v.items())
        if d and all(isinstance(k, int) for k in d) and sorted(d) == list(range(1, len(d) + 1)):
            return [to_py(d[k]) for k in sorted(d)]
        return {str(k): to_py(x) for k, x in d.items()}
    if isinstance(v, bytes):
        return v.decode('latin-1')
    return v


def run_lua(lua, name):
    """Run a test file of this folder; a Lua error in the tests themselves (e.g. a registry row of a format the
    tests do not expect) is one FAIL line, not a crash of the run."""
    try:
        ok = lua.execute(open(os.path.join(HERE, name), encoding='utf-8').read())
    except LuaError as e:
        ok = False
        print('FAIL %s stopped with a Lua error: %s' % (name, str(e).replace('\n', ' | ')))
    lua.execute('io.stdout:flush()')
    return bool(ok)


def game_runtime(base, util, keys):
    """A Lua with the mocks and the game's scripts of the folder `base` (util.lua: the text `util`) loaded, and the
    game's translations of `keys`. Also used by legal-button/check_options_buttons.py."""
    lua = LuaRuntime(unpack_returned_tuples=True)
    lua.globals().MEMBERS = lua.table_from({
        kind: lua.table_from({k: lua.table_from(sorted(v)) for k, v in rw.items()}) for kind, rw in MEMBERS.items()})
    lua.execute(open(os.path.join(HERE, 'mocks.lua'), encoding='utf-8').read())
    g = lua.globals()
    for name in MODULES:
        g.load_module(name, util if name == 'util' else read(os.path.join(base, name + '.lua')))
    g.LSTRINGS = lua.table_from({lang: lua.table_from(t) for lang, t in lstrings(keys).items()})
    return lua


# the mods cutui_tests.lua has tests for: the ones in the plan of a build must all have run
CUT_UI = ('downgrade', 'fast-forward', 'restart-button', 'enemy-catch-up', 'free-coins', 'demo-start')


def plan_cut_ui(path):
    """The mods of a plan file that cutui_tests.lua must have tested, in its order."""
    with open(path, encoding='utf-8') as f:
        mods = {line.rstrip('\n').split('\t')[1] for line in f if line.startswith('mod\t')}
    return [m for m in CUT_UI if m in mods]


def run(src_dir, registry, expect, label, dump=None, lang='en', must_run=()):
    if src_dir:
        util = read(os.path.join(src_dir, 'util.lua'))
        options = read(os.path.join(src_dir, 'optionsmenuwindow.lua'))
        engine_lua = read(os.path.join(src_dir, 'engine.lua'))
        reset = read(os.path.join(src_dir, 'optionsresetpopup.lua'))
        demo = reset[reset.index(DEMO_START):] if DEMO_START in reset else ''
        base = src_dir
    else:
        util, demo, base = read(os.path.join(LUA111, 'util.lua')) + gen.UTIL_CORE, '', LUA111
        options = edited_text(read(os.path.join(LUA111, 'optionsmenuwindow.lua')), gen.MOD['optionsmenuwindow.lua'],
                              'optionsmenuwindow.lua')
        engine_lua = edited_text(read(os.path.join(LUA111, 'engine.lua')), gen.MOD['engine.lua'], 'engine.lua')
    if CORE_START not in util:
        sys.exit('%s: util.lua has no mods-menu core' % label)
    if registry is not None:
        util = replace_registry(util, registry)
    lua = game_runtime(base, util, LSTRING_KEYS)
    g = lua.globals()
    mock_faults = engine_model.script_member_faults()
    for f in mock_faults:
        print('FAIL engine_model.py SCRIPT_MEMBERS: %s, but lua-1.1.1 never does' % f)
    # game logic the demo-start action calls but these tests do not cover (units, spells, auto-select)
    lua.execute('local u = engine.instance.chunks.util; u.tryToAutoSelectObjects = function() end')
    prelude = ('local engine = engine.instance; local chunks = engine.chunks; local constants = engine.platform.constants;'
               ' local assets = chunks.assets; local pool = chunks.pool; local util = chunks.util\n')
    if demo:
        lua.execute('local engine = engine.instance; local chunks = engine.chunks; local pool = chunks.pool;'
                    ' local util = chunks.util\n' + demo)
    # the page function on its own (errors reach the tests), and the whole patched optionsmenuwindow.lua (its
    # created, with the page called under pcall as the build has it)
    lua.execute(prelude + page_function(options) + '\nfunction open_options(window)\n    aodd_back_clear()\n'
                '    legal_button = {}   -- Backflip\'s global: created makes the Legal plate just before, the page function moves it\n'
                '    %s(window)\nend' % gen.PAGE_FUNCTION)
    g.load_module('optionsmenuwindow', options)
    lua.execute('function options_created(window)\n'
                '    local W = engine.instance.chunks.optionsmenuwindow.LuaOptionsMenuWindow\n'
                '    W.created(setmetatable({}, {__index = W}), window)\nend')
    # the game's own reset, and the two places that call it
    lua.execute('local LuaEngine = {}\n' + _cut(engine_lua, 'function LuaEngine:resetData(', '\nend\n') + 'RESET_DATA = LuaEngine.resetData')
    if 'engine:resetData(nil, true)' not in options:
        sys.exit('optionsmenuwindow.lua: Reset Game does not ask to keep the choices')
    g.HAVE_DEMO = bool(demo)
    lua.execute('UNLOCK_111 = {units = {}, spells = {}}; for chunk, t in pairs(UNLOCK_111) do '
                'for name, d in pairs(engine.instance.chunks[chunk]) do if type(d) == "table" then t[name] = d.unlock_wave end end end')
    g.HARNESS_LABEL = label
    g.EXPECT = lua.table_from({k: (int(v) if v.isdigit() else v) for k, v in
                               (kv.split('=', 1) for kv in expect.split())}) if expect else None
    sets, whole = glyph_sets()
    g.GLYPH_SETS = lua.table_from({l: lua.table_from(s) for l, s in sets.items()})
    g.GLYPH_SETS_ALL = lua.table_from({l: lua.table_from(s) for l, s in whole.items()})
    g.LANGS = lua.table_from(LANGS)
    g.SAFE = gen.SAFE_GLYPHS
    print('== %s (%s registry, %s demo-start block)' % (label, 'fixture' if registry else 'build',
                                                       'real' if demo else 'stand-in'), flush=True)
    ok = run_lua(lua, 'tests.lua') and not mock_faults
    if src_dir and registry is None and not dump:
        g.CUT = lua.table_from(cut_ui_parts(lua, src_dir))
        g.MUST_RUN = lua.table_from(must_run)
        ok = run_lua(lua, 'cutui_tests.lua') and ok
    if dump:
        data = to_py(g.make_dump(lang))
        with open(dump, 'w', encoding='utf-8', newline='\n') as f:
            json.dump(data, f, indent=1)
        print('wrote %s' % dump)
    return bool(ok)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('dir', nargs='?')
    ap.add_argument('--fixture')
    ap.add_argument('--expect', default=None)
    ap.add_argument('--expect-plan')
    ap.add_argument('--dump')
    ap.add_argument('--lang', default='en')
    a = ap.parse_args()
    if not a.dir and not a.fixture:
        ap.error('give a patched Lua DIR, a --fixture, or both')
    if a.fixture == 'all':
        if a.dump:
            ap.error('--dump needs one registry')
        names = list(FIXTURES)
        results = []
        plan_fails = catch_up_plans()
        for f in plan_fails:
            print('FAIL planner: ' + f)
        print('planner: Enemy catch-up start states, %d failed' % len(plan_fails))
        results.append(not plan_fails)
        faults = glyph_faults(glyph_sets()[0])
        for f in faults:
            print('FAIL letters: %s of mk_mods_menu.py is not what the fonts of the game have' % f)
        results.append(not faults)
        for n in names:
            reg, exp, label = load_fixture(n)
            results.append(run(a.dir, reg, a.expect or exp, label))
        print('fixtures and planner: %d of %d passed' % (sum(results), len(results)))
        return 0 if all(results) else 1
    if a.fixture:
        reg, exp, label = load_fixture(a.fixture)
    else:
        reg, exp, label = None, '', os.path.basename(os.path.normpath(a.dir))
    if a.expect_plan:
        exp = plan_expect(a.expect_plan)
    must_run = plan_cut_ui(a.expect_plan) if a.expect_plan else ()
    return 0 if run(a.dir, reg, a.expect if a.expect is not None else exp, label, a.dump, a.lang, must_run) else 1


if __name__ == '__main__':
    sys.exit(main())
