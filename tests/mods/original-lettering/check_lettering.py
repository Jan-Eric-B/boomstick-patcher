"""The mod original-lettering: painted English lettering in every language, and the ENDLESS caption in Options
(Lua 5.1 via lupa).

Usage: python -I -B check_lettering.py [--dump FILE.json]

Runs the real patched engine.lua and the whole patched LuaOptionsMenuWindow:created of several builds (the planner's
mods, applied and registered the build's way) on the strict mocks of the Mods page harness:
  start     in every language, switch on and off: the save is asked only after the scripts are loaded, and the choice is
            made before the loading picture and the first menu; m_language never changes
  running   a flip changes nothing on the open screen, and everything from the next screen on (menu or Back); Reset
            Game turns it off; an error while the switch is read leaves the original choice
  readers   no script but engine.lua writes m_default_language_used, and no mod reads it in a new place (the places
            of 1.1.1 all choose between a painted and a typed word)
  off       Options is, actor by actor, what the same build shows without the mod
  on        Options has the painted words of English in every language; LEGAL, MODS and DEBUG stay exactly as they are
            with the switch off; the painted Legal word is never used
  caption   only with the switch on and endless mode unlocked; a picture that takes no touch; clear of DEBUG, of the
            score box and of every other button; the box and its score stay as they are (both states of endless-2011)
--dump writes the actor trees of Options for mockup_options.py. Exit 0 when nothing fails.
"""
import argparse, json, os, pathlib, re, sys, tempfile

sys.dont_write_bytecode = True
sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, next(str(d / 'tools') for d in pathlib.Path(__file__).resolve().parents if (d / 'tools' / 'paths.py').is_file()))
import paths  # noqa: E402
paths.use('legal-button', 'mods-menu/harness')
import check_options_buttons as buttons  # noqa: E402
import run_harness as harness  # noqa: E402
from paths import test_build  # noqa: E402

MOD, KEY = 'original-lettering', 'aodd_mod_original_lettering'
SRC = harness.LUA111
LANGS = buttons.LANGS + ('ru',)          # and one the game has no files for
CAPTION = 'texture/UI/menu/options/endless_options'
CAPTION_SIZE = (205 * 480 / 1024, 88 * 480 / 1024)      # the picture at the game's scale, world units
# what is painted in the pictures (alpha over 40 of 255), as left, top, right, bottom in units of the picture's size
CAPTION_INK = (2.3, 2.8, 93.8, 38.9)
BUILDS = {
    'test build': test_build(switch=buttons.DEBUG_ON),
    'full': dict(preset='full'),
    'alone': dict(want=[MOD]),
    'alone, no defaults': dict(no_defaults=True, want=[MOD]),
}
# the words Options types in every language: all others are painted in English
TYPED = {'legal', 'endless_score', 'MODS', 'DEBUG'} | set(buttons.CAPITALS.values())

SETUP = r'''
print = function() end      -- the engine script reports every step
package.preload["common.BigNum"] = nil
function load_bignum(source) assert(loadstring(source, "=BigNum.lua"))(); package.loaded["common.BigNum"] = true end
package.preload["common.class"] = function() return {new = function(t) return t end} end

-- the engine script on recorded screens: SCREENS = {name, painted} for the loading picture and each game spawned
function load_engine(source)
    load_module("engine", source)
    LuaEngine = engine.instance.chunks.engine.LuaEngine
    ENGINE_ENV = engine.instance.chunks.engine
end
function start_game(lang)
    SCREENS, READY = {}, false
    local self = setmetatable({}, {__index = LuaEngine})
    local function screen(name) return function()
        table.insert(SCREENS, {name, self.m_default_language_used, self.m_language})
        return {destroy = function() end}
    end end
    DeviceInfo = {get = function() return {query = function(_, k) return ({["platform.type"] = "android", ["platform.language"] = lang})[k] end} end}
    NotificationService = {get = function() end}
    Resources = {get = function() return {unload = function() end} end}
    Game = function() return "game" end
    local real_mod_on = REAL_MOD_ON or aodd_mod_on
    REAL_MOD_ON = real_mod_on
    aodd_mod_on = function(name) assert(READY, "a switch was read before util.lua was loaded"); return real_mod_on(name) end
    package.loaded["chunks"] = nil
    package.preload["platform.android.constants"] = function() return {delta_time_cap = 0.05} end
    package.preload["chunks"] = function()
        READY = true
        self.chunks = {loading_game = {spawn = screen("loading")}, main_menu = {spawn = screen("main menu")},
                       options_menu = {spawn = screen("options")}, main_game = {spawn = screen("battle")},
                       analytics = {flush = function() end}, util = {tryToAutoSelectObjects = function() end}}
        return true
    end
    local owned = {}
    local root = {spawn = function(_, g) owned[1] = g; return g end, getNumOwned = function() return #owned end,
                  getOwned = function() return owned[1] end}
    local loading = {spawn = function() return root end,
                     lua = {fadeIn = function(_, ...) for _, f in ipairs({...}) do f() end end, fadeOut = function() end}}
    self.owner = {getRoot = function() return {spawn = function() return loading end} end}
    LuaEngine.created(self, self.owner)
    GAME = self
    return self
end
function last_screen() return unpack(SCREENS[#SCREENS]) end

-- Options in a language with a save, the art chosen by the engine script; ENDLESS = endless mode unlocked
function open_options(lang, save)
    local e = engine.instance
    SAVE, e.m_language, e.m_default_language_used = save, lang, lang == "en"
    if LuaEngine.aoddLettering then LuaEngine.aoddLettering(e) end
    e.chunks.util.isEndlessModeUnlocked = function() return ENDLESS end
    local w = Window()
    options_created(w)
    return w
end
function actor(a, parent)
    local d, at = raw(a), world_location(a)
    local out = {kind = kind_of(a), texture = tostring(d.texture or ""), size = a.size, x = at.x, y = at.y, z = at.z, anchor = d.anchor,
                 color = d.color, hidden = not_drawn(a), force_color = d.force_color, location = d.location,
                 touch = d.receive_input and kind_of(a) ~= "Text", children = {}}
    if out.kind == "Text" then
        out.text, out.id, out.style, out.options, out.fx = text_of(a), localized_id(a), d.style, d.options, d.fx
    end
    for _, c in ipairs(children_of(a)) do if not is_destroyed(c) then table.insert(out.children, actor(c)) end end
    return out
end
'''
fails, checks = [], 0


def check(ok, what):
    global checks
    checks += 1
    if not ok:
        fails.append(what)
        print('FAIL ' + what)


def to_py(v):
    if not hasattr(v, 'items'):
        return v
    keys = list(v.keys())
    if keys == list(range(1, len(keys) + 1)):       # a Lua list, also the empty table
        return [to_py(v[k]) for k in keys]
    return {k: to_py(v[k]) for k in keys}


def flat(tree):
    out = [tree]
    for c in tree['children']:
        out += flat(c)
    return out


def words(tree):
    """The typed words: the game's string id, or the literal word."""
    return sorted(n.get('id') or n['text'] for n in flat(tree) if n['kind'] == 'Text')


def build(tmp, name, args, drop=()):
    lua, _, mods = buttons.build(tmp, name, args, drop)
    tree = os.path.join(tmp, name.replace(' ', '-').replace(',', ''))
    lua.execute(SETUP)
    g = lua.globals()
    g.load_bignum(harness.read(os.path.join(SRC, 'BigNum.lua')))
    g.load_engine(harness.read(os.path.join(tree, 'engine.lua')))
    return lua, mods, tree


def options(lua, lang, save, endless=True):
    g = lua.globals()
    g.ENDLESS = endless
    out = to_py(g.actor(g.open_options(lang, lua.table_from(save))))
    lua.execute('aodd_back_clear()') if g.aodd_back_clear else None
    return out


def box(n, ink=None):
    """left, bottom, right, top of an actor, or of the painted part of its picture."""
    w, h = n['size']['x'], n['size']['y']
    left, top = n['x'] - w / 2, n['y'] + h / 2
    if ink:
        return left + ink[0], top - ink[3], left + ink[2], top - ink[1]
    return left, top - h, left + w, top


def gap(a, b):
    """The distance of two boxes across or down, negative when they overlap."""
    return max(a[0] - b[2], b[0] - a[2], a[1] - b[3], b[1] - a[3])


def check_start(lua, name):
    g = lua.globals()
    for lang in LANGS:
        for value in (None, '0', '1'):
            g.SAVE = lua.table_from({KEY: value} if value else {})
            game = g.start_game(lang)
            painted = lang == 'en' or value == '1'
            what = '%s, %s, switch %s: ' % (name, lang, value)
            check([tuple(s.values()) for s in g.SCREENS.values()] == [('loading', painted, lang), ('main menu', painted, lang)],
                  what + 'loading picture and main menu painted = %s: %s' % (painted, [tuple(s.values()) for s in g.SCREENS.values()]))
            # a flip on the open Options screen, the Mods page's way (the save key)
            game.spawnOptionsMenu(game)
            before = game.m_default_language_used
            flipped = '0' if value == '1' else '1'
            g.SAVE[KEY] = flipped
            check(game.m_default_language_used == before, what + 'a flip leaves the open screen alone')
            after = lang == 'en' or flipped == '1'
            game.goToPreviousGame(game)
            check(g.last_screen() == ('main menu', after, lang), what + 'after a flip, Back opens the main menu painted = %s' % after)
            game.spawnMainGame(game)
            check(g.last_screen() == ('battle', after, lang), what + 'after a flip, a battle is painted = %s' % after)
            g.SAVE = lua.table_from({})         # Reset Game clears the save's own keys, then opens the main menu
            game.resetToMainMenu(game)
            check(g.last_screen() == ('main menu', lang == 'en', lang), what + 'Reset Game: the original choice again')
    lua.execute('SAVED_MOD_ON = REAL_MOD_ON; REAL_MOD_ON = function() error("no save (test)") end')
    for lang in ('en', 'de'):
        g.start_game(lang)
        check(g.last_screen() == ('main menu', lang == 'en', lang), '%s, %s: an error in the switch leaves the original choice' % (name, lang))
    lua.execute('REAL_MOD_ON = SAVED_MOD_ON; aodd_mod_on = REAL_MOD_ON')


FLAG = re.compile(r'm_default_language_used')


def code(path):
    return [re.sub(r'--.*', '', line) for line in open(path, encoding='latin-1')]


def check_readers(name, tree):
    for f in sorted(os.listdir(SRC)):
        if not f.endswith('.lua') or f == 'engine.lua':
            continue
        new, old = code(os.path.join(tree, f)), code(os.path.join(SRC, f))
        pick = lambda lines: [line.strip() for line in lines if FLAG.search(line)]
        check(pick(new) == pick(old), '%s: %s uses m_default_language_used as 1.1.1 does: %s' % (name, f, pick(new)))
        check(not [x for x in new if re.search(r'm_default_language_used\s*=[^=]', x)], '%s: %s does not write it' % (name, f))


def check_options(lua, plain, name, mods, dumps):
    """plain: the same build without the mod."""
    english = options(lua, 'en', {KEY: '1'})
    painted = sorted(n['texture'] for n in flat(english) if n['texture'])
    debug_keys = (None, '0') if {'debug-menu'} & set(mods) else (None,)
    for lang in LANGS:
        for debug in debug_keys:
            for old_endless in (None, '0', '1'):
                for endless in (True, False):
                    save = {k: v for k, v in (('aodd_mod_debug_menu', debug), ('aodd_endless_2011', old_endless),
                                              ('aodd_endless_2011_score', '123456')) if v}
                    what = '%s, %s, %s, endless %s: ' % (name, lang, save, endless)
                    off, on = options(lua, lang, dict(save, **{KEY: '0'}), endless), options(lua, lang, dict(save, **{KEY: '1'}), endless)
                    check(off == options(plain, lang, save, endless), what + 'off is the build without the mod')
                    check(options(lua, lang, save, endless) == off, what + 'the switch starts off')
                    check(set(words(on)) <= TYPED, what + 'on: typed words left: %s' % sorted(set(words(on)) - TYPED))
                    if not debug and endless:
                        check(sorted(n['texture'] for n in flat(on) if n['texture']) == painted, what + 'on: the pictures of English')
                        if not old_endless:
                            dumps['%s|%s|off' % (name, lang)], dumps['%s|%s|on' % (name, lang)] = off, on
                    plates = [[n for n in t['children'] if n['children'] and n['children'][0].get('options', {}).get('max_width') in (75, 100)]
                              for t in (off, on)]                   # 65: MUSIC and SOUND
                    check(plates[0] == plates[1] and len(plates[1]) >= 2, what + 'LEGAL, MODS and DEBUG keep their look')
                    check(not [n for n in flat(on) if 'legal_button_text' in n['texture']], what + 'no painted Legal word')
                    check_caption(off, on, endless, what)


def check_caption(off, on, endless, what):
    captions = [n for n in flat(on) if CAPTION in n['texture']]
    check(not [n for n in flat(off) if CAPTION in n['texture']], what + 'off: no caption')
    check(len(captions) == (1 if endless else 0), what + 'on: %d captions' % len(captions))
    if len(captions) != 1 or not endless:
        return
    caption = captions[0]
    scores = [next(n for n in t['children'] if 'coin_box' in n['texture']) for t in (off, on)]
    check(caption in scores[1]['children'], what + 'the caption belongs to the score box')
    scores[1]['children'] = [n for n in scores[1]['children'] if n is not caption]
    check(scores[0] == scores[1], what + 'the score box and its text stay as they are')
    scores[1]['children'].append(caption)
    check(caption['kind'] == 'Window' and not caption['touch'] and not caption['children'], what + 'the caption is a picture without a touch')
    check(buttons.near((caption['size']['x'], caption['size']['y']), CAPTION_SIZE), what + 'the caption has its own shape: %s' % caption['size'])
    ink = box(caption, CAPTION_INK)
    g = gap(ink, box(scores[1]))
    check(0 < g < 8, what + 'the caption stands %.1f units above the score box' % g)
    for n in on['children']:
        if n['kind'] == 'Button':
            check(gap(box(caption), box(n)) > 0, what + 'the caption touches %s' % (n['texture'] or n['children'][0]['text']))
    debug = [n for n in on['children'] if n['children'] and n['children'][0].get('text') == 'DEBUG']
    for n in debug:
        g = gap(ink, box(n, buttons.PLAIN['painted']))
        check(g > 13, what + 'only %.1f units between DEBUG and the caption' % g)
    check(ink[0] >= box(on)[0] and ink[1] >= box(on)[1], what + 'the caption is on the screen')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dump')
    args = ap.parse_args()
    dumps = {}
    with tempfile.TemporaryDirectory(prefix='lettering-') as tmp:
        for name, plan in BUILDS.items():
            lua, mods, tree = build(tmp, name, plan)
            plain = build(tmp, name + ' without', plan, drop=(MOD,))[0]
            check(MOD in mods, '%s has the mod' % name)
            check_readers(name, tree)
            check_start(lua, name)
            check_options(lua, plain, name, mods, dumps)
    if args.dump:
        with open(args.dump, 'w', encoding='utf-8') as f:
            json.dump(dumps, f, ensure_ascii=False)
    print('%d checks, %d failed' % (checks, len(fails)))
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
