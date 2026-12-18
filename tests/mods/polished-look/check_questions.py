"""The five questions of our mods on their stone plate, with the mocks and the helpers of check_polished_look.py (Lua 5.1 via
lupa).

Usage: python -I -B check_questions.py

  quit        off = the Android box of 1.1.1, the same call; on = the stone plate in nine languages, Cancel, Quit, Back, one
              press that arrives twice, the Android box after an error and in a language without letters
  downgrade   off = a tap sells at once; on = the question with the item, the level and the refund in nine languages: Cancel,
              Back (also twice by one press), one sale per question, an error sells at once, nothing left behind in the shop
  options     Reset Game, Demo start and DEFAULTS in nine languages, opened from the real Options window: off = as before; on =
              the plate, both answers, Back, an error
Exit 0 when nothing fails.
"""
import os, pathlib, sys

sys.dont_write_bytecode = True
sys.path.insert(0, next(str(d / 'tools') for d in pathlib.Path(__file__).resolve().parents if (d / 'tools' / 'paths.py').is_file()))
import paths  # noqa: E402
paths.use('polished-look')
import check_polished_look as look  # noqa: E402
from paths import TEST_BUILD  # noqa: E402
from check_polished_look import (LANGS, FONT_SIZES, box, buttons, check, clear, harness, in_room, is_button, letters_ok, main_menu, natural, texts,  # noqa: E402
                                 to_py, wrapped_lines)


def shape(node, lang, what, words, low=-160):
    """The one shape of our questions: plate, gold title, text, answers on the lower edge. words: every text, the answers last."""
    found = texts(node)
    check([t['text'] for t in found] == words, what + 'the words %s' % [t['text'] for t in found])
    letters_ok(lang, [node], what)
    in_room([node], what)
    p, both = box(node), [n for n in node['children'] if is_button(n)]
    check(node['texture'] == 'texture/UI/menu/selection_box' and abs(node['w'] - 260) < 0.01, what + 'the stone plate, 260 wide: %.1f' % node['w'])
    check([texts(n)[0]['text'] for n in both] == words[-2:], what + 'the answers')
    for n, x in zip(both, (-65, 65)):
        check(n['texture'] == 'texture/UI/menu/options/music_button_locale' and
              buttons.near((n['w'], n['h'], n['x'] - node['x'], n['y'] - p[1]), (110, 47.4, x, 3)), what + 'the plate of "%s"' % texts(n)[0]['text'])
        check(box(n)[1] >= low, what + 'the answers are on the screen')
        t = texts(n)[0]
        check(t['h'] >= 12 and t['w'] <= 86.01, what + '"%s" is %.1f high' % (t['text'], t['h']))
    title = found[0]
    check(abs(p[3] - box(title)[3] - 19.5) < 0.01 and title['w'] <= 230.01 and title['h'] >= 12, what + 'the title: %.1f high' % title['h'])
    free = [t for t in found if not any(t in texts(n) for n in both)]
    top = max(box(n)[3] for n in both)
    for i, t in enumerate(free):
        b = box(t)
        check(b[0] >= p[0] + 12 and b[2] <= p[2] - 12 and b[3] <= p[3] and b[1] >= top + 2, what + '"%s" stands in the plate, over the answers: %s, %.1f'
              % (t['text'], [round(v, 1) for v in b], top))
        for o in free[:i]:
            check(clear(t, o), what + '"%s" over "%s"' % (t['text'], o['text']))


def check_quit(tmp):
    whole, _ = main_menu(tmp, 'quit test build', TEST_BUILD)
    alone, _ = main_menu(tmp, 'quit alone', dict(want=['polished-look']))
    original, _ = main_menu(tmp, 'quit original', None)
    for lua in (whole, alone):
        lua.execute(FONT_SIZES)
        lua.globals().natural_width, lua.globals().wrapped_lines = natural, wrapped_lines
    for name, lua in (('test build', whole), ('alone', alone)):
        for lang in LANGS + ('ru',):
            quit_question(lua, original, name, lang)


def quit_question(lua, original, name, lang):
    what = 'quit, %s, %s: ' % (name, lang)
    want = {'title': 'quit_dialog_title_android', 'text': 'quit_dialog_message_android',
            'words': 'quit_dialog_quit_android quit_dialog_cancel_android'}
    g = lua.globals()

    def menu(polished):
        g.open_all(lang, lua.table_from({'aodd_mod_polished_look': polished}), 568.889, False, name == 'test build')
        return g.ROOT_WINDOW

    def boxes(l=lua):
        return [{k: v for k, v in b.items() if k != 'fn'} for b in l.globals().BOXES.values()]

    def press(root, word):
        for b in g.live(g.popup_in(root), 'Button').values():
            if word in [t['text'] for t in texts(to_py(g.actor(b)))]:
                b.on_release(b)
                return b
    root = menu('0')
    g.key(4)
    check(boxes() == [want] and g.popup_in(root) is None, what + 'off: the Android box')
    original.globals().open_all(lang, original.table_from({}), 568.889, False, False)
    original.globals().key(4)
    check(boxes(original) == [want], what + 'the Android box is that of 1.1.1')
    g.answer(1)
    check(g.EXITS == 0, what + 'off: Cancel stays')
    g.key(4)
    g.answer(0)
    check(g.EXITS == 1, what + 'off: Quit leaves')

    root = menu('1')
    g.key(4)
    if lang == 'ru':
        check(boxes() == [want], what + 'on: no letters in the fonts, so the Android box')
        return
    plate = g.popup_in(root)
    check(plate is not None and boxes() == [], what + 'on: the stone plate, no Android box')
    if plate is None:
        return
    node = to_py(g.actor(plate))
    table = g.LSTRINGS[lang]
    quit_word, cancel = table['quit_dialog_quit_android'], table['quit_dialog_cancel_android']
    title = quit_word if lang == 'zh' else table['quit_dialog_title_android']
    shape(node, lang, what, [title, table['quit_dialog_message_android'], cancel, quit_word])
    g.key(4)
    check(g.popup_in(root) is not None, what + 'the echo of the same press changes nothing')
    g.settle(root)
    g.key(4, 2)
    g.settle(root)
    check(g.popup_in(root) is None and boxes() == [] and g.EXITS == 0, what + 'Back closes the question, its echo does not open it')
    g.key(4)
    g.settle(root)
    press(root, cancel)
    g.settle(root)
    check(g.popup_in(root) is None and g.EXITS == 0, what + 'Cancel stays in the game')
    g.key(4)
    g.settle(root)
    b = press(root, quit_word)
    if b is not None:
        b.on_release(b)     # a second tap while it closes
    g.settle(root)
    check(g.EXITS == 1, what + 'Quit leaves the game once: %s' % g.EXITS)
    check(g.GROUPS == 0, what + 'resource groups are balanced')
    root = menu('1')    # Options closed with Back: the echo reaches the new main menu
    waited = g.menu_created()
    g.key(4)
    check(g.popup_in(root) is None and boxes() == [], what + 'the echo of the press that closed Options asks nothing')
    waited()
    g.key(4)
    check(g.popup_in(root) is not None, what + 'and the next press asks')
    root = menu('1')
    g.break_text(True)
    g.key(4)
    g.break_text(False)
    check(boxes() == [want] and g.popup_in(root) is None and g.GROUPS == 0, what + 'an error: the Android box')


SHOP = r'''
package.preload["common.class"] = function() return {new = function(t) return t end} end
-- the real info window inside a shop: SHOP_GAME is the game whose Back key asks m_dismissable
function open_item(lang, save, name, chunk, must_be_bought)
    local e = engine.instance
    e.m_language, e.m_default_language_used, SAVE, SOLD = lang, lang == "en", save, 0
    e.platform.device = "android"
    e.chunks.explosive_arrow_ammo = {aoddShopNote = function() end}
    SHOP_ROOT = Window()
    SHOP_GAME = {lua = setmetatable({}, {__index = e.chunks.upgradeunitmenu.LuaUpgradeUnitMenuGame})}
    set_game(SHOP_ROOT, SHOP_GAME)
    INFO = e.chunks.infowindow.spawn()
    SHOP_ROOT:spawn(INFO)
    raw(INFO).lua:setNameAndChunkName(name, chunk, function() end, function() SOLD = SOLD + 1 end, must_be_bought)
end
function shop_back(times)
    PREVIOUS = 0
    engine.instance.goToPreviousGame = function() PREVIOUS = PREVIOUS + 1 end
    for _ = 1, times or 1 do
        engine.instance.chunks.upgradeunitmenu.LuaUpgradeUnitMenuGame.onInputEvents(SHOP_GAME.lua, SHOP_GAME, event_list({type = 4}))
    end
end
function back_goes_to_info() return SHOP_GAME.lua.m_dismissable == INFO end
function info_open() return not is_destroyed(INFO) and not info_closing() end
function info_closing()
    for _, a in ipairs(actions_of(INFO)) do if a.kind == "DestroyAction" then return true end end
    return false
end
function close_info() raw(INFO).lua:destroy(INFO) return SHOP_GAME.lua.m_dismissable == nil end
'''


def check_downgrade(tmp):
    whole, _ = main_menu(tmp, 'sell test build', TEST_BUILD)
    alone, _ = main_menu(tmp, 'sell alone', dict(want=['downgrade']))
    for name, lua in (('sell test build', whole), ('sell alone', alone)):
        tree = os.path.join(tmp, 'menu-' + name.replace(' ', '-'))
        lua.execute(FONT_SIZES + SHOP)
        g = lua.globals()
        g.natural_width, g.wrapped_lines = natural, wrapped_lines
        for script in ('infowindow', 'upgradeunitmenu'):
            g.load_module(script, harness.read(os.path.join(tree, script + '.lua')))
        ids = {'CANCEL', 'ok', 'ash_title', 'the_pit_title', 'inner_wall_archer_title'}
        g.LSTRINGS = lua.table_from({l: lua.table_from(t) for l, t in harness.lstrings(ids).items()})
        for lang in LANGS:
            sell_question(lua, name, lang)


def sell_question(lua, name, lang):
    what = 'downgrade, %s, %s: ' % (name, lang)
    g, table = lua.globals(), lua.globals().LSTRINGS[lang]

    def shop(polished, item='ash', must=None, **save):
        g.open_item(lang, lua.table_from({'wave': '100', 'gold': '0', 'aodd_mod_downgrade': '1', 'aodd_mod_polished_look': polished,
                                          **(save or {'level_ash': '5'})}), item, 'units', must)

    def tap(root, word):
        for b in g.live(root, 'Button').values():
            if word in [t['text'] for t in texts(to_py(g.actor(b)))]:
                b.on_release(b)
                return b

    def refund(root):       # a plus and the yellow of the player's gold, in a style that has the sign in every language
        out = [t for t in g.live(root, 'Text').values() if g.text_of(t).startswith('+')]
        for t in out:
            c, style = t.color, g.raw(t).style
            check(buttons.near((c.r, c.g, c.b), (1.0, 0.89, 0.28)), what + 'colour of the refund: %s' % buttons.plain(c))
            check(style == 'Debug Font' and set(g.text_of(t)) <= set(buttons.widths[buttons.files[lang, style]]), what + 'style of the refund')
        return [g.text_of(t) for t in out]
    if name == 'sell alone':        # without the mod polished-look there is no question
        shop('1')
        tap(g.INFO, 'DOWNGRADE')
        check(g.SOLD == 1 and g.popup_in(g.SHOP_ROOT) is None, what + 'no Our polish in the build: sold at once')
        return
    shop('0')
    b = tap(g.INFO, 'DOWNGRADE')
    check(g.SOLD == 1 and g.popup_in(g.SHOP_ROOT) is None and g.info_closing(), what + 'off: sold at once')
    b.on_release(b)
    check(g.SOLD == 1, what + 'off: a second tap sells nothing')

    shop('1')
    plate_refund = refund(g.INFO)
    b = tap(g.INFO, 'DOWNGRADE')
    plate = g.popup_in(g.SHOP_ROOT)
    check(plate is not None and g.SOLD == 0 and g.info_open(), what + 'on: the question, nothing sold yet')
    if plate is None:
        return
    b.on_release(b)
    check(len([1 for c in g.children_of(g.SHOP_ROOT).values()]) == 2, what + 'a second tap opens no second question')
    node = to_py(g.actor(plate))
    says = 'Du verkaufst Stufe 5 und kehrst zu Stufe 4 zurück.' if lang == 'de' else 'Sell level 5 and go back to level 4.'
    shape(node, lang, what, [table['ash_title'], says, *plate_refund, table['CANCEL'], table['ok']])
    check(len(plate_refund) == 1 and plate_refund[0][1:].isdigit() and refund(plate) == plate_refund,
          what + 'the refund of the plate: %s' % plate_refund)
    g.settle(g.SHOP_ROOT)

    g.shop_back(2)
    check(g.SOLD == 0 and g.info_open() and g.PREVIOUS == 0, what + 'Back closes only the question, also when one press arrives twice')
    g.settle(g.SHOP_ROOT)
    check(g.popup_in(g.SHOP_ROOT) is None and g.back_goes_to_info(), what + 'then Back belongs to the info window again')
    tap(g.INFO, 'DOWNGRADE')
    g.settle(g.SHOP_ROOT)
    tap(g.popup_in(g.SHOP_ROOT), table['CANCEL'])
    g.settle(g.SHOP_ROOT)
    check(g.SOLD == 0 and g.info_open() and g.popup_in(g.SHOP_ROOT) is None and g.back_goes_to_info(), what + 'CANCEL sells nothing')
    g.shop_back()
    check(g.info_closing() and g.PREVIOUS == 0, what + 'the next Back closes the info window')

    shop('1')
    tap(g.INFO, 'DOWNGRADE')
    g.settle(g.SHOP_ROOT)
    plate = g.popup_in(g.SHOP_ROOT)
    b = tap(plate, table['ok'])
    b.on_release(b)
    tap(plate, table['CANCEL'])
    g.shop_back()
    check(len(list(g.actions_of(plate).values())) == 1, what + 'the question closes once')
    g.settle(g.SHOP_ROOT)
    check(g.SOLD == 1 and g.popup_in(g.SHOP_ROOT) is None, what + 'OK sells once: %s' % g.SOLD)
    check(g.PREVIOUS == 0 and g.close_info(), what + 'Back during the sale does nothing and is free afterwards')

    shop('1')
    tap(g.INFO, 'DOWNGRADE')
    g.settle(g.SHOP_ROOT)
    g.shop_back()
    check(g.close_info(), what + 'the info window closed in the pause after Back: Back is free in the shop')

    shop('1', 'the_pit', True, locked_the_pit='0')
    tap(g.INFO, 'DOWNGRADE')
    node = to_py(g.actor(g.popup_in(g.SHOP_ROOT)))
    words = [t['text'] for t in texts(node)]
    says = 'Du verkaufst sie, kannst sie später aber wieder kaufen.' if lang == 'de' else 'Sell it. You can buy it again later.'
    shape(node, lang, what + 'the pit: ', [table['the_pit_title'], says, words[2], table['CANCEL'], table['ok']])

    shop('1')
    g.break_text(True)
    tap(g.INFO, 'DOWNGRADE')
    g.break_text(False)
    check(g.SOLD == 1 and g.popup_in(g.SHOP_ROOT) is None, what + 'an error while the question is built: sold at once')


OPTIONS = r'''
RESETS, OPENED_MENU = 0, 0
engine.instance.resetData = function() RESETS = RESETS + 1 end
engine.instance.chunks.analytics = {sendGameDataReset = function() end}
local real_data = UserData.instance
UserData.instance = function()
    local data = real_data()
    data.getGoldFromIAP, data.setGoldFromIAP = function() return 0 end, function() end
    return data
end
-- the real Options window inside its game: ROOT, OPTIONS_WINDOW
function open_options(lang, save, width)
    local e = engine.instance
    e.m_language, e.m_default_language_used, SAVE, RESETS = lang, lang == "en", save, 0
    e.platform.device = "android"
    e.platform.constants.main_menu_camera.window.world_size = v2f(width or 568.889, 320)
    ROOT = Window()
    OPTIONS_GAME = {lua = setmetatable({}, {__index = e.chunks.optionsmenu.LuaOptionsMenuGame}), getWindow = function() return ROOT end}
    set_game(ROOT, OPTIONS_GAME)
    OPTIONS_WINDOW, LEFT = Window(), 0
    e.goToPreviousGame = function() LEFT = LEFT + 1 end
    ROOT:spawn(OPTIONS_WINDOW)
    options_created(OPTIONS_WINDOW)
end
function tap(b)
    if b.on_enter then b.on_enter(b) end
    b.on_release(b)
    if b.on_exit then b.on_exit(b) end
end
-- the live button with this picture, or with this word or string id on it
function button_with(root, sign)
    for _, b in ipairs(live(root, "Button")) do
        if tostring(raw(b).texture):find(sign, 1, true) then return b end
        for _, c in ipairs(children_of(b)) do
            if kind_of(c) == "Text" and (text_of(c) == sign or localized_id(c) == sign) then return b end
        end
    end
end
function stone_plate(root)      -- the newest live question
    local found
    for _, w in ipairs(live(root, "Window")) do if picture(w) == "texture/UI/menu/selection_box" then found = w end end
    return found
end
function action_button(root, title)         -- START in the row of an action on the Mods page
    for _, w in ipairs(live(root, "Window")) do
        for _, c in ipairs(children_of(w)) do
            if kind_of(c) == "Text" and text_of(c) == title then return button_with(w, "START") end
        end
    end
end
function page_open() return action_button(ROOT, "Demo start") ~= nil end      -- the Mods page
-- the Back key as the phone sends it: one press can arrive twice; true: Options is still there
function options_back(times)
    for _ = 1, times or 1 do
        engine.instance.chunks.optionsmenu.LuaOptionsMenuGame.onInputEvents(OPTIONS_GAME.lua, OPTIONS_GAME, event_list({type = 4}))
    end
    return LEFT == 0
end
'''
RESET_WORDS = {'en': 'Reset', 'de': 'Zurücksetzen', 'fr': 'Réinitialisation', 'it': 'Azzera', 'es': 'Reiniciar', 'pt': 'Reiniciar'}
NOTE = {'en': ('Achievements start again.\n', 'Choices on the Mods page stay.'),
        'de': ('Die Erfolge beginnen von vorn.\n', 'Die Mods-Seite bleibt, wie sie ist.')}


def check_options_questions(tmp):
    """Reset Game, Demo start and DEFAULTS in every language, opened from the real Options window; off: as before."""
    ids = {'RESET', 'CANCEL', 'RESET_GAME', 'RESET_MESSAGE', 'ok', 'legal'}
    for name, args in {'test build': TEST_BUILD, 'reset alone': dict(want=['polished-look']),
                       'demo alone': dict(want=['demo-start']), 'demo and polish': dict(want=['demo-start', 'polished-look'])}.items():
        lua, mods = main_menu(tmp, 'ask ' + name, args)
        original, _ = main_menu(tmp, 'ask original ' + name, None)
        for l in (lua, original):
            g = l.globals()
            l.execute(FONT_SIZES + OPTIONS)
            g.natural_width, g.wrapped_lines = natural, wrapped_lines
            g.LSTRINGS = l.table_from({k: l.table_from(t) for k, t in harness.lstrings(ids).items()})
            l.execute('engine.instance.chunks.achievements = {%s}' % ('showScreen = function() end' if 'offline-achievements' in mods else ''))
        tree = os.path.join(tmp, ('menu ask ' + name).replace(' ', '-'))
        lua.globals().load_module('optionsmenu', harness.read(os.path.join(tree, 'optionsmenu.lua')))
        original.globals().load_module('optionsmenu', harness.read(os.path.join(harness.LUA111, 'optionsmenu.lua')))
        lua.globals().load_module('options_reset_popup', harness.read(os.path.join(tree, 'optionsresetpopup.lua')))
        original.globals().load_module('options_reset_popup', harness.read(os.path.join(harness.LUA111, 'optionsresetpopup.lua')))
        lua.globals().load_module('optionsmenuwindow', harness.read(os.path.join(tree, 'optionsmenuwindow.lua')))       # again: analytics is there now
        original.globals().load_module('optionsmenuwindow', harness.read(os.path.join(harness.LUA111, 'optionsmenuwindow.lua')))
        for lang in LANGS:
            for polished in ('0', '1') if 'polished-look' in mods else ('0',):
                what = '%s, %s, polished %s, ' % (name, lang, polished)
                reset_question(lua, original, lang, polished == '1', 'offline-achievements' in mods, what + 'Reset Game: ')
                if 'demo-start' in mods:
                    page_question(lua, lang, polished == '1', 'demo', what + 'Demo start: ')
                if {'demo-start', 'polished-look'} <= set(mods):
                    page_question(lua, lang, polished == '1', 'defaults', what + 'DEFAULTS: ')


def reset_question(lua, original, lang, polished, trophies, what):
    g, table = lua.globals(), lua.globals().LSTRINGS[lang]

    def ask(l=lua, look='1' if polished else '0'):
        l.globals().open_options(lang, l.table_from({'aodd_mod_polished_look': look}))
        sign = 'reset_game_button' if lang == 'en' else 'options_reset_game'
        l.globals().tap(l.globals().button_with(l.globals().ROOT, sign))
        return l.globals().stone_plate(l.globals().ROOT)
    plate = ask()
    if not polished:
        check(to_py(g.actor(plate)) == to_py(original.globals().actor(ask(original))), what + "Backflip's window")
        g.tap(g.button_with(plate, 'RESET'))
        g.settle(g.ROOT)
        check(g.RESETS == 1, what + 'RESET resets')
        return
    node = to_py(g.actor(plate))
    word = RESET_WORDS.get(lang, table['RESET'])
    again, stay = NOTE['de' if lang == 'de' else 'en']
    note = again * trophies + stay
    shape(node, lang, what, [table['RESET_GAME'], table['RESET_MESSAGE'], note, table['CANCEL'], word])
    check(180 <= node['h'] <= 200, what + 'the plate is %.1f high' % node['h'])
    cancel, yes = g.button_with(plate, 'CANCEL'), [b for b in g.live(plate, 'Button').values()][1]
    g.settle(g.ROOT)
    check(g.options_back(2), what + 'Back closes only the question, also when one press arrives twice')
    g.tap(yes)
    g.settle(g.ROOT)
    check(g.RESETS == 0 and g.stone_plate(g.ROOT) is None and not g.options_back(), what + 'Back closes it, nothing is reset, the next one leaves Options')
    plate = ask()
    cancel = g.button_with(plate, 'CANCEL')
    g.settle(g.ROOT)
    g.tap(cancel)
    g.settle(g.ROOT)
    check(g.RESETS == 0 and g.stone_plate(g.ROOT) is None and not g.options_back(), what + 'Cancel resets nothing')
    plate = ask()
    g.settle(g.ROOT)
    yes = list(g.live(plate, 'Button').values())[1]
    g.tap(yes)
    g.tap(yes)
    check(g.options_back(2), what + 'Back while it closes does not leave Options before the reset')
    g.settle(g.ROOT)
    check(g.RESETS == 1 and g.stone_plate(g.ROOT) is None, what + '"%s" resets once: %s' % (word, g.RESETS))
    # an error while the answers are built, after the texts: Backflip's window, whole
    g.open_options(lang, lua.table_from({'aodd_mod_polished_look': '1'}))
    lua.execute('REAL_PLATE, engine.instance.chunks.assets.textures.music_button_locale = engine.instance.chunks.assets.textures.music_button_locale, nil')
    g.tap(g.button_with(g.ROOT, 'reset_game_button' if lang == 'en' else 'options_reset_game'))
    lua.execute('engine.instance.chunks.assets.textures.music_button_locale = REAL_PLATE')
    check([t['text'] for t in texts(to_py(g.actor(g.stone_plate(g.ROOT))))] == [table['RESET_GAME'], table['RESET_MESSAGE'], table['RESET'], table['CANCEL']],
          what + "an error: Backflip's window")


def page_question(lua, lang, polished, kind, what):
    g, table = lua.globals(), lua.globals().LSTRINGS[lang]
    g.open_options(lang, lua.table_from({'aodd_mod_polished_look': '1' if polished else '0'}))
    g.tap(g.button_with(g.ROOT, 'MODS'))
    g.tap(g.action_button(g.ROOT, 'Demo start') if kind == 'demo' else g.button_with(g.ROOT, 'DEFAULTS'))
    plate = g.stone_plate(g.ROOT)
    node = to_py(g.actor(plate))
    if not polished:            # the look without Our polish
        want = (250, 190) if kind == 'demo' else (230, 140)
        check(buttons.near((node['w'], node['h']), want) and len([n for n in node['children'] if is_button(n) and 'upgrade_button_blank' in n['texture']]) == 2,
              what + 'off: the panel as it was')
    elif kind == 'demo':
        shape(node, lang, what, ['Demo start', 'Jumps to wave 20 with 10000 gold, Iron Fist, Chainsaw, and Ash, all troops and all skills at level 4. '
                                 'Troops and skills unlock at half their wave.', 'Higher values stay.\nThis cannot be undone.', table['CANCEL'], 'Start'])
        check(180 <= node['h'] <= 200, what + 'the plate is %.1f high' % node['h'])
    else:
        shape(node, lang, what, ['Default switches', 'Sets every switch of this page back to its default. Gold, upgrades, achievements and records stay.',
                                 table['CANCEL'], table['ok']])
    letters_ok(lang, [node], what)
    check(g.options_back(2) and g.page_open(), what + 'Back closes only the question, also when one press arrives twice')
    g.settle(g.ROOT)
    check(g.stone_plate(g.ROOT) is None, what + 'and it is gone')
    check(g.options_back(2) and not g.page_open(), what + 'the next press closes the page and stays in Options')
    g.settle(g.ROOT)
    check(not g.options_back(2) and g.LEFT == 1, what + 'then Back leaves Options, once also when one press arrives twice')


if __name__ == '__main__':
    sys.exit(look.main((check_quit, check_downgrade, check_options_questions)))
