"""Every label of the mod debug-menu in its two looks must be drawable in its style, in every language (Lua 5.1 via lupa).

Usage: python -I check_debug_labels.py [LUA_DIFF_DIR]
  LUA_DIFF_DIR  the folder of debug-menu.diff
                (default: patches/lua)
Needs lupa: tools/paths.py names the Python that has it.

For each look (plain, and with the switch polished-look), the diff is applied the build's way (tools/aodd_diff.py expand, patch -p1 --fuzz=0) to a scratch
copy of lua-1.1.1. Then, for each language of the game (the codes of styles.tsv: en fr de it es
pt ko ja zh), the Options DEBUG entry (the "-- Debug Options Button" block of optionsmenuwindow.lua) and
the debug window (created() and updateUI() of debugoptionsmenuwindow.lua, over God Mode on/off, Iron Fist and
Chainsaw locked/unlocked and waves with every digit) run against mocks.lua, with Backflip's own
util.createButtonWithText, createButtonWithTexture, createWindowWithTexture and createButtonWithTextAndTexture. Every Text actor built must have, for each text it was
given, a glyph for every character in its style's pre-rendered set for that language (styles.tsv); a style drawn from
DroidSerif-Bold in a Latin language counts every letter any list of that file has (the engine keeps them by file). A space
counts as drawable in every style (Backflip's Debug Font labels have spaces; the set lists none).

Exception (reported as NOTE, not failure): a character that Debug Font (the fallback, Roboto Bold, the same
set in every language) lacks too, in a text Backflip wrote himself (a string literal of the original script):
no fallback can draw it, and it is missing in English as well. Today: the "*" of "**Debug Options**" and
"***RESET ALL DATA***".
English must keep the intended styles (EN_STYLES), so a fix cannot pass by drawing everything in Debug Font.
Exit 0 when nothing fails.
"""
import os, pathlib, re, shutil, sys, tempfile

sys.path.insert(0, next(str(d / 'tools') for d in pathlib.Path(__file__).resolve().parents if (d / 'tools' / 'paths.py').is_file()))
import paths  # noqa: E402
paths.need('lupa', 'scripts', 'fonts')
from lupa.lua51 import LuaRuntime  # noqa: E402
import aodd_tree  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ORIG = paths.SCRIPTS
STYLES_TSV = os.path.join(paths.FONTS, 'styles.tsv')
LOOKS = ['plain', 'polished']
# English keeps the look the mods were drawn for (a fix must not just switch every label to Debug Font)
EN_STYLES = {'plain': {'DEBUG': 'Gothic_Large', 'PLAY NOW': 'Debug Font'},
             'polished': {'DEBUG': 'Gothic_Large', 'DEBUG OPTIONS': 'Gothic_Large', 'PLAY NOW': 'Georgia Bold',
                          'GOD MODE': 'Georgia Bold', 'CHAINSAW': 'Georgia Bold',
                          'WAVE 23': 'Georgia Bold', '+': 'Debug Font'}}
STATES = [(god, locked, wave) for god in (False, True) for locked in (True, False) for wave in (1, 23, 45, 67, 89, 10)]


def load_glyphs():
    glyphs, langs, serif = {}, [], []
    with open(STYLES_TSV, encoding='utf-8') as f:
        next(f)
        for line in f:
            cols = line.rstrip('\n').split('\t')
            if len(cols) < 7:
                continue
            lang, style, chars = cols[0], cols[1], cols[6]
            glyphs[(lang, style)] = set(chars) | {' '}
            if cols[3] == 'DroidSerif-Bold.ttf' and lang != 'zh-Hant':
                serif.append((lang, style))
            if lang not in langs:
                langs.append(lang)
    in_file = set().union(*(glyphs[k] for k in serif))
    glyphs.update((k, in_file) for k in serif)
    glyphs.update({('zh', style): g for (lang, style), g in glyphs.items() if lang == 'zh-Hans'})   # what Android says for both
    return glyphs, [lang for lang in langs if not lang.startswith('zh-')] + ['zh']


def apply_variant(diff_dir, mod, dest):
    aodd_tree.lua_tree(dest, [mod], diff_dir=diff_dir, lua_src=ORIG)


def read(path):
    with open(path, encoding='latin-1') as f:
        return f.read()


def function_src(text, name):
    a = text.index('function %s(' % name)
    return text[a:text.index('\nend\n', a) + 5]


def lua_str(s):
    return '"' + s.replace('\\', '\\\\').replace('"', '\\"') + '"'


def run_variant(src, lang, look):
    """The (where, style, texts) of every Text the variant builds in this language."""
    lua = LuaRuntime(unpack_returned_tuples=True)
    lua.execute(read(os.path.join(HERE, 'mocks.lua')))
    lua.execute('set_language(%s)' % lua_str(lang))
    lua.execute('function aodd_mod_on(name) return name == "debug-menu" or name == "polished-look" and %s end' % str(look == 'polished').lower())
    util_src = read(os.path.join(src, 'util.lua'))
    lua.execute('local chunks = ENGINE.chunks\nlocal pool = chunks.pool\n'
                + function_src(util_src, 'createButtonWithText')
                + function_src(util_src, 'createButtonWithTexture')
                + function_src(util_src, 'createWindowWithTexture')
                + function_src(util_src, 'createButtonWithTextAndTexture')
                + 'ENGINE.chunks.util.createButtonWithText = createButtonWithText\n'
                  'ENGINE.chunks.util.createButtonWithTexture = createButtonWithTexture\n'
                  'ENGINE.chunks.util.createWindowWithTexture = createWindowWithTexture\n'
                  'ENGINE.chunks.util.createButtonWithTextAndTexture = createButtonWithTextAndTexture\n')
    opts = read(os.path.join(src, 'optionsmenuwindow.lua'))
    a = opts.index('    -- Debug Options Button\n')
    block = opts[a:opts.index('    -- Display "OPTIONS" text', a)]
    entry = lua.execute(
        'local engine = engine.instance\nlocal chunks = engine.chunks\nlocal constants = engine.platform.constants\n'
        'local assets = chunks.assets\nlocal pool = chunks.pool\nlocal util = chunks.util\n'
        'local DEBUG_RELEASE_ENABLED = false\n'
        'return function(window)\n' + block + 'end\n')
    options_window = lua.eval('Window()')
    entry(options_window)

    win = read(os.path.join(src, 'debugoptionsmenuwindow.lua')).replace('module(...,package.seeall)', '', 1)
    lua.execute(win)
    debug_window = lua.eval('Window()')
    run = lua.eval('''function(window, states)
        local self = setmetatable({owner = window}, {__index = LuaDebugOptionsMenuWindow})
        LuaDebugOptionsMenuWindow.created(self, window)
        for _, s in ipairs(states) do
            ENGINE.g_god_mode = s[1]
            STATE.locked.iron_fist = s[2]; STATE.locked.chainsaw = s[2]
            STATE.wave = s[3]
            self:updateUI()
        end
    end''')
    states = lua.table_from([lua.table_from(list(s)) for s in STATES])
    run(debug_window, states)

    out = []
    for where, root in (('Options entry', options_window), ('debug window', debug_window)):
        for t in lua.eval('collect_texts')(root).values():
            texts = [x for x in t.texts.values()]
            out.append((where, t.style, sorted(set(texts))))
    return out


def main(argv):
    diff_dir = argv[1] if len(argv) > 1 else aodd_tree.LUA_DIFFS
    glyphs, langs = load_glyphs()
    originals = read(os.path.join(ORIG, 'optionsmenuwindow.lua')) + read(os.path.join(ORIG, 'debugoptionsmenuwindow.lua'))
    fails = checked = notes = 0
    # the Text mock takes only an lstring for .text, as libgame 1.1.1 binds it (Text::setText(lstring const&))
    lua = LuaRuntime(unpack_returned_tuples=True)
    lua.execute(read(os.path.join(HERE, 'mocks.lua')))
    assign = lua.eval('function(v) local t = Text(); return (pcall(function() t.text = v end)) end')
    if assign('1234') or assign(1234) or not assign(lua.eval('lstring("stat")')):
        fails += 1
        print('FAIL mocks.lua: the Text mock must reject a plain string and a number for .text and take an lstring')
    for mod in LOOKS:
        work = tempfile.mkdtemp(prefix='debug-label-')
        try:
            apply_variant(diff_dir, 'debug-menu', work)
            for lang in langs:
                bad = []
                labels = run_variant(work, lang, mod)
                if lang == 'en':
                    for text, want in EN_STYLES.get(mod, {}).items():
                        got = [style for _w, style, texts in labels if text in texts]
                        if got != [want]:
                            bad.append('English: %r drawn in %s, expected %s' % (text, got, want))
                for where, style, texts in labels:
                    have = glyphs.get((lang, style))
                    safe = glyphs[(lang, 'Debug Font')]
                    for text in texts:
                        checked += 1
                        if have is None:
                            bad.append('%s: %r in unknown style %r' % (where, text, style))
                            continue
                        missing = sorted({c for c in text if c not in have})
                        if not missing:
                            continue
                        if all(c not in safe for c in missing) and lua_str(text) in originals:
                            notes += 1
                            if lang == 'en':
                                print('NOTE %-20s %s: Backflip\'s %r in %s lacks %s in every language, '
                                      'Debug Font too (left as Backflip wrote it)'
                                      % (mod, where, text, style, ''.join(missing)))
                            continue
                        bad.append('%s: %r in %s lacks %s' % (where, text, style, ''.join(missing)))
                if bad:
                    fails += len(bad)
                    print('FAIL %-20s %-8s %d label text(s):' % (mod, lang, len(bad)))
                    for b in bad:
                        print('       ' + b)
                else:
                    print('ok   %-20s %s' % (mod, lang))
        finally:
            shutil.rmtree(work, ignore_errors=True)
    print('%d label texts checked (%d looks x %d languages), %d failed, %d noted' %
          (checked, len(LOOKS), len(langs), fails, notes))
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
