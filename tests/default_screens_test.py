"""The screens every player gets: the store, menu and display fixes of the preset "fixes" (and full, recommended), Lua 5.1 via
lupa.

Usage: python -I -B default_screens_test.py

Opens the real patched screens on the strict mocks of the Mods page harness, and the same screens of 1.1.1 itself. The
reference is always 1.1.1 plus a short list written here by hand: which buttons are gone, which are new, which moved.
  main menu     no Privacy button (hide-dead-links) and OPTIONS in its row, no warning about purchases (no-iap-warning)
  Options       no Restore Purchases (hide-restore-purchases), the Mods page button, the 3:2 window (native-backgrounds)
  shop          no Buy coins (hide-buy-coins), no Free coins when a video is ready (no-free-coins-ad), the 480 x 320
                window with the places of the old iPhones, not those of the iPhone 5 (native-backgrounds)
  info window   too little gold: no Buy coins; enough gold: the upgrade button as in 1.1.1
  suspend       no reminder about a free coins video, the three others stay
  battle map    the tower top is drawn as a picture, every other piece goes to Backflip's own loader (tower-top)
Exit 0 when nothing fails.
"""
import os, sys, tempfile

sys.dont_write_bytecode = True
sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools'))
import paths  # noqa: E402
paths.use('legal-button', 'mods-menu/harness')
import check_offline_pages as pages  # noqa: E402  (a build on the mocks, its main menu)
import check_options_buttons as buttons  # noqa: E402
import run_harness as harness  # noqa: E402

SRC = harness.LUA111
CONSTANTS = 'constants_yvkcw7pgvacbf5hgc4w2itjprkbqu2h7.lua'
MODS = {'no-free-coins-ad', 'hide-buy-coins', 'hide-restore-purchases', 'no-iap-warning', 'hide-dead-links',
        'native-backgrounds', 'tower-top'}
BUILDS = {'fixes': dict(preset='fixes'), 'full': dict(preset='full'), 'recommended': dict(preset='recommended')}
WIDE = 568.9            # the menu world of a 16:9 phone
fails, checks = [], 0

SCREENS = r'''
package.preload["common.class"] = function() return {new = function(t) return t end} end
package.preload["common.BigNum"] = function() return {} end
BOXES = 0
PlatformUIService = {get = function() return {showDialog = function() BOXES = BOXES + 1 return {} end,
    promptForApplicationUpdate = function() return {} end, showWebView = function() return {} end} end}
GameService = {get = function() return {shouldDisplayIncentAd = function() return true end, registerForNotifications = function() end,
    getTimeToIncentAd = function() return 600 end} end}
function menu_world(width, wide)
    local c = engine.instance.platform.constants
    c.main_menu_camera.window.world_size, c.widescreen = v2f(width, 320), wide
end
function language(lang) engine.instance.m_language, engine.instance.m_default_language_used = lang, lang == "en" end
-- the shop without its lists (their cells are not touched by these mods); every video is ready at once
function open_shop(lang, save)
    language(lang)
    SAVE = save
    local e = engine.instance
    e.setUpgradeUnitMenuWindow = function() end
    e.chunks.incent_ads = {preloadAd = function(_, ready) ready() end}
    local W = e.chunks.upgradeunitmenuwindow.LuaUpgradeUnitMenuWindow
    for _, f in ipairs({"createAshScrollView", "createTroopsScrollView", "createCastleScrollView", "inactiveTabClicked"}) do W[f] = function() end end
    local w = Window()
    W.created(setmetatable({owner = w}, {__index = W}), w)
    return w
end
function open_info(lang, save, name, chunk)
    language(lang)
    SAVE = save
    engine.instance.chunks.explosive_arrow_ammo = {aoddShopNote = function() end}       -- tests/mods/arsenal/check_arsenal.py
    local W, top, w = engine.instance.chunks.infowindow.LuaInfoWindow, Window(), Window()
    set_game(top, {lua = {}})
    top:spawn(w)
    local self = setmetatable({owner = w}, {__index = W})
    W.created(self, w)
    W.setNameAndChunkName(self, name, chunk, function() end, function() end)
    return w
end
function suspend()
    local said = {}
    NotificationService = {get = function() return {scheduleLocalNotificationIn = function(_, seconds, _, body)
        table.insert(said, body.id .. " " .. seconds) end} end}
    DeviceInfo = {get = function() return {query = function(_, k) return k == "display.size" and v2f(1920, 1080) or "android" end} end}
    local L = engine.instance.chunks.engine.LuaEngine
    L.suspend(setmetatable({}, {__index = L}), {})
    return table.concat(said, ", ")
end
function load_map(source)       -- the constants script: which loader draws which piece of the battle
    PIECES = {}
    package.preload["objects.background_sgx"] = function() return {spawn = function(_, _, _, d) table.insert(PIECES, "Backflip " .. d.info.texture) end} end
    TextureResource = {Filter_Nearest = "nearest"}
    local env = setmetatable({}, {__index = _G})
    source = source:gsub("module%s*%(.-%)", "", 1)
    setfenv(assert(loadstring(source, "=constants.lua")), env)()
    env.SpriteActor = function()        -- a picture: the engine keeps a resource for the name written to .texture
        local d = {}
        return setmetatable({}, {__index = d, __newindex = function(_, k, v) d[k] = k == "texture" and {uri = v} or v end})
    end
    local drawn = {}
    for i = 1, 3 do
        local scene = {spawn = function(_, a) table.insert(drawn, a) return a end}
        env.background_loader.spawn(nil, nil, {getScene = function() return scene end},
            {size = v2f(183, 183), info = {texture = "?://texture/objects/world/bg_part" .. i, location = v3f(2010, 250, -5)}}, nil)
    end
    for _, d in ipairs(drawn) do
        table.insert(PIECES, string.format("picture %s at %d %d %d, %d x %d", d.texture.uri, d.location.x, d.location.y, d.location.z, d.size.x, d.size.y))
    end
    return table.concat(PIECES, "; ")
end
'''


def check(ok, what):
    global checks
    checks += 1
    if not ok:
        fails.append(what)
        if len(fails) <= 40:
            print('FAIL ' + what)


def build(tmp, name, args):
    """(lua, mods) of a build; args None: the scripts of 1.1.1 itself."""
    lua, mods, _ = pages.menu(tmp, name, args)
    tree = SRC if args is None else os.path.join(tmp, 'menu-' + name)
    read = lambda script: harness.read(os.path.join(tree, script))  # noqa: E731
    lua.execute(pages.OPTIONS_SETUP + SCREENS)
    g = lua.globals()
    for script in ('optionsmenuwindow', 'upgradeunitmenuwindow', 'infowindow', 'engine'):
        g.load_module(script, read(script + '.lua'))
    return lua, set(mods), read


def shown(lua, window):
    """{button: (x, y)}, the name of its picture or its word; and the window's own size."""
    tree = pages.to_py(lua.globals().actor(window))
    out = {}

    def walk(n):
        for c in n['children']:
            if c['kind'] == 'Button':
                words = [t['text'] for t in c['children'] if t['kind'] == 'Text']
                name = c['texture'].split('/')[-1] if c['texture'] not in ('', 'nil') else words[0]
                if name in ('legal_button', 'blank_button_locale', 'legal_button_locale') and words:
                    name = words[0]
                while name in out:
                    name += "'"
                out[name] = (round(c['x'], 1), round(c['y'], 1))
            walk(c)
    walk(tree)
    return out, (round(tree['w'], 1), round(tree['h'], 1))


def same(got, want, what):
    check(got == want, what + ': ' + ', '.join('%s %s instead of %s' % (k, got.get(k), want.get(k))
                                               for k in sorted(set(got) | set(want)) if got.get(k) != want.get(k)))


def without(places, *names):
    """1.1.1 without some buttons; each of them must have been there."""
    missing = [n for n in names if n not in places]
    check(not missing, '1.1.1 has no button %s: %s' % (missing, sorted(places)))
    return {k: v for k, v in places.items() if k not in names}


def main():
    with tempfile.TemporaryDirectory(prefix='default-screens-') as tmp:
        old, _, read_old = build(tmp, '1.1.1', None)
        o = old.globals()
        for name, args in BUILDS.items():
            lua, mods, read = build(tmp, name, args)
            g = lua.globals()
            check(MODS <= mods, '%s has the fixes: %s missing' % (name, sorted(MODS - mods)))
            for lang in ('en', 'de', 'ja'):
                what = '%s, %s: ' % (name, lang)
                main_menu(old, lua, what, lang, mods)
                options(old, lua, what, lang)
                shop(old, lua, what, lang)
                info(old, lua, what, lang)
            reminders = 'come_back_1 86400, come_back_3 259200, come_back_7 604800'
            check(o.suspend() == 'ash_needs_upgrades 600, ' + reminders, '1.1.1: the reminders: ' + o.suspend())
            check(g.suspend() == reminders, '%s: the reminders: %s' % (name, g.suspend()))
            pieces = ['Backflip ?://texture/objects/world/bg_part%d' % i for i in (1, 2, 3)]
            check(o.load_map(read_old(CONSTANTS)) == '; '.join(pieces), '1.1.1: every piece goes to its own loader')
            got = g.load_map(read(CONSTANTS))
            check(got == '; '.join(pieces[:2] + ['picture ?://texture/objects/world/bg_part3 at 2010 250 -5, 183 x 183']),
                  '%s: the pieces of the battle map: %s' % (name, got))
    print('%d checks, %d failed' % (checks, len(fails)))
    return 1 if fails else 0


def main_menu(old, lua, what, lang, mods):
    screens = []
    for l in (old, lua):
        g = l.globals()
        g.BOXES = 0
        window = g.open_menu(lang, l.table_from({'aodd_mod_leaderboards': '0', 'aodd_mod_polished_look': '0'}), True, WIDE)
        screens.append((shown(l, window)[0], g.BOXES))
    (before, warned), (now, warns) = screens
    check((warned, warns) == (1, 0), what + 'purchase warnings at the first start: %d in 1.1.1, %d now' % (warned, warns))
    now.pop('achievements_button', None)        # offline-achievements: tests/mods/polished-look/check_polished_look.py
    want = without(before, 'privacy_button')
    plate = next(k for k in want if 'options_button' in k)
    down = want[plate][1] - now.get(plate, (0, 0))[1]
    check(20 < down < 45, what + 'OPTIONS moves down into the row of Privacy: %.1f' % down)
    for n in [k for k in want if 'options_button' in k or 'endless_button' in k or 'play_button' in k]:    # the column closes up
        want[n] = (want[n][0], round(want[n][1] - down, 1))
    same(now, want, what + 'main menu')


def options(old, lua, what, lang):
    screens = []
    for l, width, wide in ((old, 480, False), (lua, WIDE, True)):
        l.globals().menu_world(width, wide)
        l.execute('engine.instance.chunks.util.isEndlessModeUnlocked = function() return false end')
        screens.append(shown(l, l.globals().open_options(lang, l.table_from({'aodd_mod_debug_menu': '0', 'aodd_mod_polished_look': '0'}))))
        if l is lua:
            l.execute('aodd_back_clear()')
    (before, size), (now, now_size) = screens
    check(size == now_size == (480, 320), what + 'Options is 480 x 320: %s' % (now_size,))
    restore = next((k for k in before if 'restore_purchases' in k), 'restore_purchases')
    want = without(before, restore)
    for places in (want, now):                  # its word: tests/mods/legal-button/check_options_buttons.py
        places['LEGAL'] = places.pop('legal', places.get('LEGAL'))
    want['MODS'] = (round(want['LEGAL'][0] + 120, 1), want['LEGAL'][1])
    for k, (x, y) in want.items():              # text-fit: the touch area of a typed word covers it, 7.5 higher
        if k in ('options_intro', 'options_credits', 'options_reset_game'):
            want[k] = (x, y + 7.5)
    same(now, want, what + 'Options')


def shop(old, lua, what, lang):
    screens = []
    for l, width, wide in ((old, 480, False), (lua, WIDE, True)):
        l.globals().menu_world(width, wide)
        screens.append(shown(l, l.globals().open_shop(lang, l.table_from({'wave': '12', 'gold': '700'}))))
    (before, size), (now, now_size) = screens
    check(size == now_size == (480, 320), what + 'the shop is 480 x 320: %s' % (now_size,))
    check(len(before) == 7, what + 'the shop of 1.1.1 has 7 buttons: %s' % sorted(before))
    same(now, without(before, next((k for k in before if 'buy_coins' in k), 'buy_coins'), 'watch_ad_button'), what + 'shop')


def info(old, lua, what, lang):
    for gold in ('0', '90000'):
        screens = []
        for l in (old, lua):
            l.globals().menu_world(WIDE, True)
            save = {'wave': '12', 'gold': gold, 'aodd_mod_downgrade': '0'}
            screens.append(shown(l, l.globals().open_info(lang, l.table_from(save), 'ash', 'units'))[0])
        before, now = screens
        button = next((k for k in before if ('buy_coins' if gold == '0' else 'upgrade_button') in k), 'the button')
        check(len(before) == 2 and button in before, what + 'the info window of 1.1.1 with %s gold: %s' % (gold, sorted(before)))
        same(now, without(before, button) if gold == '0' else before, what + 'info window with %s gold' % gold)


if __name__ == '__main__':
    sys.exit(main())
