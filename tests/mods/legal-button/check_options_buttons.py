"""The Options buttons LEGAL, MODS and DEBUG: plates, texts, places (Lua 5.1 via lupa).

Usage: python -I -B check_options_buttons.py

Runs the whole patched LuaOptionsMenuWindow:created of several builds (the planner's mods, applied and registered the
build's way) on the strict mocks of the Mods page harness, in every language and with the Debug menu switch on and
off, and compares with numbers written down by hand:
  look      MODS and DEBUG have the plate, text options, shadow and text place of Backflip's own Legal button, in both looks
  places    LEGAL left, MODS in the column of SOUND, DEBUG below; equal gaps between the painted plates. With Our polish
            LEGAL, MODS and DEBUG under each other below MUSIC: one left edge (of the stone one sees, measured on the pictures), even gaps from MUSIC down to the score box
  right     Intro, Credits and Reset Game are lower with Our polish, only where Restore Purchases is hidden
  overlaps  nothing overlaps: every button (touch area), the endless score box and its caption, with endless mode on and off
  words     LEGAL in capitals per language = the game's own word (with and without text-fixes) in capitals; ko, ja, zh stay
  fonts     every letter is in the font file of its style; one style for the three words in a Latin language
  size      how much the max_width shrinks each word (printed)
  taps      each button opens its own page
Exit 0 when nothing fails.
"""
import json, os, pathlib, re, struct, sys, tempfile

sys.dont_write_bytecode = True
sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, next(str(d / 'tools') for d in pathlib.Path(__file__).resolve().parents if (d / 'tools' / 'paths.py').is_file()))
import paths  # noqa: E402
paths.need('lupa', 'scripts', 'fonts')
paths.use('mods-menu/harness')
import aodd_mods, aodd_page, aodd_tree, trailer_look  # noqa: E402,E401
import run_harness as harness  # noqa: E402
from paths import test_build  # noqa: E402

LATIN = ('en', 'fr', 'de', 'it', 'es', 'pt')
LANGS = LATIN + ('ko', 'ja', 'zh')          # as engine.m_language says it on Android (mods-menu/harness/run_harness.py)
# the word of the mod, by hand; text-fixes corrects fr "Legal" to "Légal" and es "Legale" to "Legal". German is not
# here: it keeps the game's own word, Rechtliches
CAPITALS = {'en': 'LEGAL', 'fr': 'LÉGAL', 'it': 'LEGALE', 'es': 'LEGAL', 'pt': 'LEGAL'}
PLAIN = dict(                               # Backflip's Legal button; places are Anchor_L offsets, 120 = the SOUND button's
    texture='/legal_button', plate=(98.4375, 29.53), legal=(0.0, 0.0), mods=(120.0, 0.0), debug=(0.0, -53.5),
    painted=(4.0, 3.0, 93.9, 26.5),         # the picture without the soft edge: left, top, right, bottom in the plate
    height=18.0, max_width=75.0, offset=5)
POLISHED = dict(PLAIN, legal=(1.65, 9.0), mods=(1.65, -28.5), debug=(1.65, -66.0))
MUSIC, MUSIC_Y = (3.3, 3.3, 119.1, 49.7), 58.0      # the painted part of MUSIC and SOUND (121.9 x 52.5), and their place
STONE = dict(legal_button=4.33, music_button=6.0, music_button_locale=6.0)     # where the stone one sees begins, right of the
                                            # black shadow that the pictures hold too (stone_left measures it, with the decode)
CAPTION_TOP = -91.5                         # the painted word ENDLESS on the score box
RIGHT, LOWER = (-18.0, -64.0, -112.0), 42.0 # the lower edges of Intro, Credits and Reset Game, and how much lower they are
FONTS = paths.FONTS

# name -> planner arguments; DEBUG is in the test build, but starts off there
DEBUG_ON = [('debug-menu', True)]
BUILDS = {
    'test build': test_build(switch=DEBUG_ON),
    'test build, plain look': test_build(switch=DEBUG_ON + [('polished-look', False)]),
    'fixes': dict(preset='fixes'),
    'without legal-capitals': dict(unwant=['legal-capitals']),
    'test build, without legal-capitals': test_build(switch=DEBUG_ON, unwant=['legal-capitals']),
    'test build, without hide-restore-purchases': test_build(switch=DEBUG_ON, unwant=['hide-restore-purchases']),
    'no defaults, 480 stretched': dict(no_defaults=True, want=['legal-capitals', 'debug-menu']),
    'no defaults, polished': dict(no_defaults=True, want=['legal-capitals', 'debug-menu', 'hide-restore-purchases', 'polished-look']),
}
SETUP = '''
OPENED = {}
PlatformUIService = {get = function() return {showWebView = function(_, url) table.insert(OPENED, "web") end} end}
UIOrientation = {Any = 0}
engine.instance.spawnDebugOptionsMenu = function() table.insert(OPENED, "debug") end
-- Options opened in a language: {x, y, w, h (from the window's left edge and centre), texture, words, style ...}
function open_in(lang, save, endless)
    engine.instance.m_language, engine.instance.m_default_language_used = lang, lang == "en" or save.aodd_mod_original_lettering == "1"
    engine.instance.chunks.util.isEndlessModeUnlocked = function() return endless end
    SAVE, OPENED = save, {}
    local w = Window()
    options_created(w)
    local out = {}
    for _, b in ipairs(live(w, "Button")) do
        local at, row = world_location(b), {button = b, size = b.size, texture = raw(b).texture, parent = parent_of(b) == w}
        row.x, row.y = at.x + w.size.x / 2 - row.size.x / 2, at.y
        local label = children_of(b)[1]
        if label and kind_of(label) == "Text" then
            local o = raw(label)
            row.word, row.style, row.options, row.fx, row.anchor, row.color = text_of(label), o.style, o.options, o.fx, o.anchor, o.color
        end
        table.insert(out, row)
    end
    for _, b in ipairs(live(w, "Window")) do        -- the score box and its caption
        if string.find(tostring(raw(b).texture), "coin_box", 1, true) or string.find(tostring(raw(b).texture), "endless_options", 1, true) then
            local at = world_location(b)
            table.insert(out, {size = b.size, texture = raw(b).texture, x = at.x + w.size.x / 2 - b.size.x / 2, y = at.y, box = true})
        end
    end
    return out, w
end
function tap(b, w)
    local n = #live(w)
    if b.on_enter then b.on_enter(b) end
    b.on_release(b)
    if b.on_exit then b.on_exit(b) end
    return OPENED[1] or (#live(w) > n + 50 and "mods" or "nothing")
end
'''
fails, checks = [], 0


def check(ok, what):
    global checks
    checks += 1
    if not ok:
        fails.append(what)
        print('FAIL ' + what)


def font_widths(path):
    """{character: advance / em} of a TrueType file (cmap format 4, hmtx)."""
    b = open(path, 'rb').read()
    tables = {b[12 + 16 * i:16 + 16 * i]: struct.unpack_from('>I', b, 20 + 16 * i)[0] for i in range(struct.unpack_from('>H', b, 4)[0])}
    em, n_h = struct.unpack_from('>H', b, tables[b'head'] + 18)[0], struct.unpack_from('>H', b, tables[b'hhea'] + 34)[0]
    cmap, out = tables[b'cmap'], {}
    for i in range(struct.unpack_from('>H', b, cmap + 2)[0]):
        sub = cmap + struct.unpack_from('>I', b, cmap + 8 + 8 * i)[0]
        if struct.unpack_from('>H', b, sub)[0] != 4:
            continue
        n = struct.unpack_from('>H', b, sub + 6)[0] // 2
        col = [struct.unpack_from('>%dH' % n, b, sub + 14 + 2 * n * k + (2 if k else 0)) for k in range(4)]
        for s, (end, start, delta, offset) in enumerate(zip(*col)):
            for c in range(start, min(end, 0xfffe) + 1):
                g = c if not offset else struct.unpack_from('>H', b, sub + 16 + 6 * n + 2 * s + offset + 2 * (c - start))[0]
                g = (g + delta) & 0xffff if g else 0
                if g:
                    out[chr(c)] = struct.unpack_from('>H', b, tables[b'hmtx'] + 4 * min(g, n_h - 1))[0] / em
    return out


def font_files():
    out = {}
    for line in open(os.path.join(FONTS, 'styles.tsv'), encoding='utf-8'):
        c = line.rstrip('\n').split('\t')
        if c[0] != 'language' and len(c) >= 7:
            out[c[0], c[1]] = c[3]
    out.update({('zh', style): f for (lang, style), f in out.items() if lang == 'zh-Hans'})
    return out


def stone_left(name, width):
    """Where the stone of a plate begins, in units from the left edge of its picture: the first column that is bright (in the
    middle rows), with the part of the column before it that is. Left of it lies only the soft black shadow."""
    folder = os.path.join(paths.DECODE, 'assets', 'assets.archondb')
    best = None
    for f in os.listdir(folder):
        if re.fullmatch(re.escape(name) + r'-[a-z0-9]{32}\.texture', f):
            picture = json.load(open(os.path.join(folder, f), encoding='utf-8'))['diffuse'].rsplit('/', 1)[1]
            w, h, px = trailer_look.read_png(open(os.path.join(folder, picture), 'rb').read())
            if best is None or w > best[0]:
                best = w, h, px
    w, h, px = best
    rows = range(h * 3 // 10, h * 7 // 10)
    at = lambda x, y: px[4 * (y * w + x):4 * (y * w + x) + 4]        # red, green, blue, alpha; the clear part can be white
    light = [sum(sum(at(x, y)[:3]) / 3 * at(x, y)[3] / 255 for y in rows) / len(rows) for x in range(w // 4)]
    first = next(x for x, v in enumerate(light) if v > 40)
    return (first - light[first - 1] / light[first]) * width / w


def build(tmp, name, args, drop=()):
    """The Options screen of a build; drop: mods of its plan to leave out (tests/mods/original-lettering/check_lettering.py)."""
    plan = aodd_mods.plan(aodd_tree.PATCHES, **args)
    mods = [m.name for m in plan.sel if m.name not in drop]
    tree = aodd_tree.lua_tree(os.path.join(tmp, name.replace(' ', '-').replace(',', '')), mods, skip_missing=True)
    switches = aodd_page.load_switches(aodd_tree.PATCHES, aodd_mods.load(aodd_tree.PATCHES))
    registry = aodd_page.registry_block(aodd_page.registry_rows(switches, mods, dict(plan.switches)), 'a1b2c3', plan.version)
    util = harness.replace_registry(harness.read(os.path.join(tree, 'util.lua')), registry)
    lua = harness.game_runtime(tree, util, {'legal'})
    g = lua.globals()
    for lang, fixed in (('fr', 'Légal'), ('es', 'Legal')):     # text-fixes corrects the string files, not the scripts
        if 'text-fixes' in mods:
            g.LSTRINGS[lang]['legal'] = fixed
    lua.execute('package.preload["common.BigNum"] = nil; function load_bignum(source) assert(loadstring(source, "=BigNum.lua"))(); package.loaded["common.BigNum"] = true end')
    g.load_bignum(harness.read(os.path.join(harness.LUA111, 'BigNum.lua')))      # the score box
    g.load_module('optionsmenuwindow', harness.read(os.path.join(tree, 'optionsmenuwindow.lua')))
    lua.execute('function options_created(window)\n'
                '    local W = engine.instance.chunks.optionsmenuwindow.LuaOptionsMenuWindow\n'
                '    W.created(setmetatable({}, {__index = W}), window)\nend' + SETUP)
    return lua, name, mods


def plain(v):
    """A Lua value as a comparable Python value (None entries left out)."""
    return {k: plain(x) for k, x in v.items()} if hasattr(v, 'items') else v


def near(a, b, limit=0.01):
    return all(abs(x - y) <= limit for x, y in zip(a, b))


def apart(a, b):
    return a[3] <= b[1] + 0.01 or b[3] <= a[1] + 0.01 or a[4] <= b[2] + 0.01 or b[4] <= a[2] + 0.01


def options(lua, what, lang, save, has, endless=False):
    """Open Options once and check it; has: 'CAPITALS' (LEGAL in capitals), 'DEBUG' (the DEBUG button), 'POLISH' (Our
    polish), 'RIGHT' (Restore Purchases is hidden)."""
    g = lua.globals()
    game_word = g.LSTRINGS[lang]['legal']
    rows, window = g.open_in(lang, lua.table_from(save), endless)
    rows = list(rows.values())
    what = '%s, %s, endless %s, %s' % (what, lang, endless, ' '.join('%s=%s' % (k[9:], v) for k, v in sorted(save.items())) or 'start states')
    word = CAPITALS.get(lang, game_word) if 'CAPITALS' in has else game_word
    look_of = {'MODS': POLISHED if 'POLISH' in has else PLAIN}
    look_of['DEBUG'] = look_of[word] = look_of['MODS']
    want = {word: look_of[word]['legal'], 'MODS': look_of['MODS']['mods']}
    if 'DEBUG' in has:
        want['DEBUG'] = look_of['DEBUG']['debug']
    plates = {r.word: r for r in rows if str(r.texture).endswith(('/legal_button', '/music_button_locale'))
              and (r.options is None or r.options.max_width != 65)}         # 65: MUSIC and SOUND
    check(sorted(plates) == sorted(want), '%s: the plates are %s, expected %s' % (what, sorted(plates), sorted(want)))
    for text, at in want.items():
        r = plates.get(text)
        if r is None:
            continue
        L = look_of[text]
        check(str(r.texture).endswith(L['texture']), '%s: the plate of %s is %s' % (what, text, r.texture))
        check(near((r.x, r.y), at), '%s: %s stands at %.1f, %.1f, expected %s' % (what, text, r.x, r.y, at))
        check(near((r.size.x, r.size.y), L['plate']), '%s: %s has the size of its plate' % (what, text))
        look = [plain(r.options), plain(r.fx), plain(r.anchor), plain(r.color)]
        check(look[0] == {'height': L['height'], 'max_width': L['max_width'], 'align': 1, 'char_spacing': 0} and look[2][3]['y'] == L['offset']
              and look[1]['drop_shadow'] and look[3] == {'r': 1, 'g': 1, 'b': 1, 'a': 1}, '%s: look of %s: %s' % (what, text, look))
        file = files.get((lang, r.style))
        missing = sorted(set(text) - {' '} - set(widths[file])) if file else 'the style'
        check(not missing, '%s: %s in %s lacks %s' % (what, text, r.style, missing))
        if lang in LATIN:
            check(r.style == 'Gothic_Large', '%s: %s is drawn in %s, not in the style of Legal' % (what, text, r.style))
        if file and not missing:
            natural = L['height'] * sum(widths[file][c] for c in text)
            sizes[lang, text] = min(1.0, L['max_width'] / natural)
            check(L['max_width'] / natural > 0.5, '%s: %s is %.0f units wide, the engine stops shrinking at half' % (what, text, natural))
    # the painted plates, not the soft edges of the picture
    left, top, right, bottom = PLAIN['painted']
    painted = {t: (r.x + left, r.y + r.size.y / 2 - top, r.y + r.size.y / 2 - bottom) for t, r in plates.items()}
    if len(want) == 3 and set(want) <= set(painted) and 'POLISH' not in has:
        across, down = plates['MODS'].x + left - right, painted[word][2] - painted['DEBUG'][1]
        check(abs(across - down) < 0.2, '%s: equal gaps: %.1f across, %.1f down' % (what, across, down))
    if 'POLISH' in has and set(want) <= set(painted):
        column = [painted[t] for t in (word, 'MODS', 'DEBUG') if t in want]
        music = [r for r in rows if r.parent and near((r.y,), (MUSIC_Y,)) and near((r.x,), (0,))]
        check(len(music) == 1, '%s: MUSIC stands at the left edge' % what)
        edges = [r.x + STONE[str(r.texture).rsplit('/', 1)[1]] for r in music + [plates[t] for t in want]]
        check(max(edges) - min(edges) < 0.5, '%s: the stone of LEGAL, MODS and DEBUG begins below that of MUSIC: %s' % (what, edges))
        floor = [CAPTION_TOP] if 'DEBUG' in want else []
        gaps = [a - b for a, b in zip([MUSIC_Y + 52.5 / 2 - MUSIC[3]] + [c[2] for c in column], [c[1] for c in column] + floor)]
        check(max(gaps) - min(gaps) < 0.5 and min(gaps) > 10, '%s: even gaps down the column: %s' % (what, [round(x, 1) for x in gaps]))
    # nothing overlaps: the buttons with their touch areas, the score box and its caption. A plate counts without the soft
    # edge of its picture (Backflip's MUSIC and SOUND are 121.9 wide, 120 apart)
    boxes = []
    for r in rows:
        if r.parent or r.box:
            left, top, right, bottom = 0, 0, r.size.x, r.size.y
            if str(r.texture).endswith(('/music_button_locale', '/music_button', '/sound_button')):
                left, top, right, bottom = MUSIC
            boxes.append((r.word or r.texture, r.x + left, r.y + r.size.y / 2 - bottom, r.x + right, r.y + r.size.y / 2 - top))
    check(len([r for r in rows if r.box]) == endless * (1 + ('aodd_mod_original_lettering' in save)), what + ': the score box and its caption')
    for i, a in enumerate(boxes):
        for b in boxes[i + 1:]:
            if not str(b[0]).endswith('/restore_purchases_button'):     # Backflip's, over Reset Game since 1.1.1
                check(apart(a, b), '%s: %s overlaps %s' % (what, a, b))
    # the column on the right
    column = sorted((r.y - r.size.y / 2 for r in rows if r.parent and near((r.x + r.size.x,), (window.size.x - 10,), 0.02)), reverse=True)
    expected = [y - (LOWER if {'RIGHT', 'POLISH'} <= has else 0) for y in RIGHT] + ([] if 'RIGHT' in has else [-160.0])
    check(near(column, expected) and len(column) == len(expected), '%s: lower edges of the column on the right: %s, expected %s' % (what, column, expected))
    for text, page in ((word, 'web'), ('MODS', 'mods'), ('DEBUG', 'debug')):
        if text in plates and text in want and not endless:
            g.OPENED = lua.table()
            got = g.tap(plates[text].button, window)
            check(got == page, '%s: a tap on %s opens %s, expected %s' % (what, text, got, page))
    lua.execute('aodd_back_clear()')


def run(lua, name, mods):
    debug, polished = {'debug-menu'} & set(mods), 'polished-look' in mods and 'plain look' not in name
    for lang in LANGS:
        for old in (None, 'old'):   # a save of a build that still had the switches Hide Legal and Legal in capitals
            for dbg in (None, '0') if debug else (None,):
                save = {k: v for k, v in (('aodd_mod_hide_legal', old and '1'), ('aodd_mod_legal_capitals', old and '0'),
                                          ('aodd_mod_debug_menu', dbg)) if v}
                has = {'CAPITALS'} if 'legal-capitals' in mods else set()
                if debug and dbg != '0':
                    has.add('DEBUG')
                if 'hide-restore-purchases' in mods:
                    has.add('RIGHT')
                for polish in (None, '0') if polished else (None,):
                    if polish:
                        save['aodd_mod_polished_look'] = polish
                    elif polished:
                        has.add('POLISH')
                    for endless in (False, True):
                        options(lua, name, lang, save, has - ({'POLISH'} if polish else set()), endless)
                    if 'original-lettering' in mods:
                        painted = dict(save, aodd_mod_original_lettering='1')
                        options(lua, name, lang, painted, has - ({'POLISH'} if polish else set()), True)


files = font_files()
widths = {f: font_widths(os.path.join(FONTS, f)) for f in set(files.values())}
sizes = {}


def main():
    if paths.have('decode'):
        for name, at in STONE.items():
            got = stone_left(name, PLAIN['plate'][0] if name == 'legal_button' else 121.875)
            check(abs(got - at) < 0.1, 'the stone of %s begins at %.2f, not at %.2f' % (name, got, at))
    else:
        paths.left_out('where the stone of the plates begins', 'decode')
    with tempfile.TemporaryDirectory(prefix='options-buttons-') as tmp:
        for name, args in BUILDS.items():
            run(*build(tmp, name, args))
    for lang in LATIN:
        print('%-3s %s' % (lang, ', '.join('%s %.0f%%' % (t, 100 * k) for (l, t), k in sorted(sizes.items()) if l == lang)))
    print('%d checks, %d failed' % (checks, len(fails)))
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
