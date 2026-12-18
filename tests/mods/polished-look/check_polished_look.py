"""The mods polished-look and leaderboards, and the looks of the trophy (Lua 5.1 via lupa).

Usage: python -I -B check_polished_look.py

Runs the patched scripts of several builds on the strict mocks of the Mods page harness and compares with numbers worked
out by hand from Backflip's pictures and places:
  main menu   trophy and leaderboards button: Backflip's places with Our polish off; in the lower left corner with it on, on
              every menu width, with and without the Privacy button, never over another button; off = the menu without the mod
  list        the list of achievements, all nine pages on both menu widths: rows, bars, words, BACK in the corner, nothing over
              anything else
  records     the list: rows, the values of the save in groups of three, the 2011 row only with that mod; BACK, the Back
              key, a failed build; every letter is in its font
  German      every text of ours in both lists is German but the names of the achievements, and no text shrinks under 0.6 of its
              height, so this also finds a text that somebody adds later (the questions: check_questions.py)
  coin store  (free-coins) BACK at Backflip's place or in the corner
  debug menu  every button on the screen and clear of the others, what each word does in both looks, the Back key (its texts: debug-label/check_debug_labels.py)
The five questions: check_questions.py; the damage numbers: check_numbers.py. Both use the mocks and the helpers of this file.
Exit 0 when nothing fails.
"""
import os, pathlib, re, sys, tempfile

sys.dont_write_bytecode = True
sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, next(str(d / 'tools') for d in pathlib.Path(__file__).resolve().parents if (d / 'tools' / 'paths.py').is_file()))
import paths  # noqa: E402
paths.use('legal-button', 'mods-menu/harness')
import check_offline_pages as pages  # noqa: E402  (the main menu of a build on the mocks)
import check_options_buttons as buttons  # noqa: E402  (fonts)
import run_harness as harness  # noqa: E402
from paths import TEST_BUILD  # noqa: E402

to_py = pages.to_py
LANGS = buttons.LANGS
TROPHY, SIGN = 'texture/UI/menu/achievements_button', 'texture/UI/menu/leaderboards_button'
PLATE = 'texture/UI/menu/upgrade/buy_coins_button_locale'
TROPHY_W, SIGN_W = 103 * 480 / 1024 * 0.8, 103 * 480 / 1024
# what is painted (alpha over 200 of 255), as the share of the width that stays empty at the left and at the right
OPTIONS_EMPTY, TROPHY_EMPTY, PLATE_EMPTY = 15 / 328, 8 / 103, 0.06
# the empty strip below the plate one sees, as a part of the picture's height (measured)
OPTIONS_BELOW, PRIVACY_BELOW, TROPHY_BELOW, PLATE_BELOW = 15 / 138, 2 / 65, 7 / 103, 4 / 95
PRIVACY = 'texture/UI/menu/privacy_button'
PRIVACY_W, PRIVACY_H, OPTIONS_H = 170 * 480 / 1024, 83 * 480 / 1024, 138 * 480 / 1024
fails, checks = [], 0


def check(ok, what):
    global checks
    checks += 1
    if not ok:
        fails.append(what)
        if len(fails) <= 60:
            print('FAIL ' + what)


SETUP = r'''
function MoveOffsetAction(...) return {kind = "MoveOffsetAction", args = {...}} end
local function holder(kind) return function()
    return {kind = kind, list = {}, addAction = function(self, a) table.insert(self.list, a) end} end end
SequenceAction, SplitAction = holder("SequenceAction"), holder("SplitAction")
-- run the recorded actions of an actor: what Lua actions do, in order, without the waiting
function run_actions(a)
    local list = actions_of(a)
    local todo = {}
    for i = 1, #list do todo[i] = list[i]; list[i] = nil end
    local function run(x)
        if x.kind == "LuaAction" then x.fn(a) end
        for _, y in ipairs(x.list or {}) do run(y) end
    end
    for _, x in ipairs(todo) do run(x) end
end
GROUPS = 0
Resources = {get = function() return {addResourceGroup = function() GROUPS = GROUPS + 1 end,
                                      removeResourceGroup = function() GROUPS = GROUPS - 1 end} end}
AndroidEvent = {AndroidEvent_BackButton = 4, fast_cast = function(e) return e end}
function event_list(...)
    local l = {...}
    return {all = function() local i = 0; return function() i = i + 1; return l[i] end end}
end
BOXES, EXITS = {}, 0
GameService = {get = function() return {exitGame = function() EXITS = EXITS + 1 end} end}
function count_boxes() return #BOXES end
function answer(code) BOXES[#BOXES].fn(nil, {int32 = code}) end
'''
MENU = r'''
PlatformUIService = {get = function() return {showDialog = function(_, title, text, words, fn)
    table.insert(BOXES, {title = title.id, text = text.id, words = words[1].id .. " " .. (words[2] or words[1]).id, fn = fn}); return {} end,
    showWebView = function() return {} end, promptForApplicationUpdate = function() return {} end} end}
SingleTouchWindowGame = Window
-- the whole main menu: its window, the game it belongs to, and its Back key
function open_all(lang, save, width, endless, trophy)
    local e = engine.instance
    e.m_language, e.m_default_language_used, SAVE = lang, lang == "en", save
    e.platform.device = "android"
    e.platform.constants.main_menu_camera.window.world_size = v2f(width, 320)
    e.chunks.util.isEndlessModeUnlocked = function() return endless end
    e.chunks.util.loadObjectRenderDataFromStats = function() end
    e.chunks.achievements = trophy and {forgetScreen = function() end, showScreen = function() TROPHY_TAPS = (TROPHY_TAPS or 0) + 1 end,
                                        closeScreen = function() return false end} or {}
    local top, w, W = Window(), Window(), e.chunks.main_menu_window.LuaMainMenuWindow
    ROOT_WINDOW = top
    GAME = {lua = setmetatable({m_asset_group = "menu textures"}, {__index = e.chunks.main_menu.LuaMainMenuGame}), getWindow = function() return top end}
    e.m_root_game = {getOwned = function(_, i) assert(i == 0); return GAME end, getNumOwned = function() return 1 end}
    set_game(top, GAME)
    top:spawn(w)
    W.created(setmetatable({}, {__index = W}), w)
    BOXES, EXITS = {}, 0        -- without the box about purchases that every start of the menu shows here
    return w
end
function key(kind, times)
    local events = {}
    for i = 1, times or 1 do events[i] = {type = kind} end
    engine.instance.chunks.main_menu.LuaMainMenuGame.onInputEvents(GAME.lua, GAME, event_list(unpack(events)))
end
-- what LuaMainMenuGame:created does with a new main menu; true: something went to its window to wait for
function menu_created()
    local waits, e = {}, engine.instance
    local w = {spawn = function(_, x) return x end, addAction = function(_, a) table.insert(waits, a) end}
    OrthographicCamera, ResourceGroup = function() return {} end, function() return {} end
    local volume = function() return {} end
    Audio = {get = function() return {getSoundPoolGroup = volume, getPlaylistGroup = volume, restoreState = function() end} end}
    e.chunks.music = {checkOrPlaySong = function() end}
    e.chunks.assets.music = e.chunks.assets.music or {}
    local spawn = e.chunks.main_menu_window.spawn
    e.chunks.main_menu_window.spawn = function() return {} end
    Resources.get().unload = nil
    e.chunks.main_menu.LuaMainMenuGame.created(GAME.lua, {getWindow = function() return w end})
    e.chunks.main_menu_window.spawn = spawn
    return function() for _, a in ipairs(waits) do a.fn() end end
end
function popup_in(root) -- the newest live popup under a window: the plate of the list or of the question
    local found
    for _, c in ipairs(children_of(root)) do
        if not is_destroyed(c) and type(raw(c).lua) == "table" and raw(c).lua.transitionOut then found = c end
    end
    return found and raw(found).lua.m_popup
end
function settle(root) -- the waiting is over: transitions, pauses
    for _, a in ipairs(live(root)) do if #actions_of(a) > 0 then run_actions(a) end end
    run_actions(root)
end
function break_text(on) -- an error while a window is built
    REAL_TEXT = REAL_TEXT or Text
    Text = on and function() error("broken") end or REAL_TEXT
end
'''


def main_menu(tmp, name, args, drop=()):
    """The main menu of a build: (Lua, names of its mods)."""
    lua, mods, _ = pages.menu(tmp, name, args, drop=drop)
    tree = os.path.join(tmp, ('menu ' + name).replace(' ', '-').replace(',', ''))
    lua.execute(SETUP + MENU)
    words = harness.lstrings({'options', 'endless', 'play', 'options_back', 'quit_dialog_title_android',
                              'quit_dialog_message_android', 'quit_dialog_quit_android', 'quit_dialog_cancel_android'})
    if 'text-fixes' in mods:        # it corrects the string files, not the scripts
        for line in open(os.path.join(paths.PATCHES, 'gen', 'text-fixes.tsv'), encoding='utf-8'):
            c = line.rstrip('\n').split('\t')
            if len(c) > 3 and c[1] in words.get(c[0], {}):
                words[c[0]][c[1]] = c[3]
    g = lua.globals()
    g.LSTRINGS = lua.table_from({l: lua.table_from(t) for l, t in words.items()})
    # the real class helper: the spawners of the scripts make real objects from here on
    for chunk, script in (('class', 'class'), ('events', 'events'), ('popup', 'popup'), ('main_menu_window', 'mainmenuwindow'),
                          ('main_menu', 'mainmenu')):
        g.load_module(chunk, harness.read(os.path.join(tree, script + '.lua')))
    return lua, mods


def is_button(n):
    return n['kind'] == 'Button'


def box(n):
    return n['x'] - n['w'] / 2, n['y'] - n['h'] / 2, n['x'] + n['w'] / 2, n['y'] + n['h'] / 2


def letters_ok(lang, nodes, what):
    for n in nodes:
        if n['kind'] == 'Text' and n['text']:
            file = buttons.files.get((lang, n['style']))
            missing = sorted(set(n['text']) - {' ', '\n'} - set(buttons.widths[file])) if file else 'the style'
            check(not missing, '%s: "%s" in %s lacks %s' % (what, n['text'], n['style'], missing))
        letters_ok(lang, n['children'], what)


def texts(node):
    return [n for c in node['children'] for n in ([c] if c['kind'] == 'Text' else []) + texts(c)]


def in_room(nodes, what):
    """No text shrinks under 0.6 of the height it asks for, none has more lines than it may (the engine stops at 0.5)."""
    for n in nodes:
        o = n.get('options') or {}
        if n['kind'] == 'Text' and n['text'] and o.get('height'):
            lines = round(n['h'] / o['height']) if o.get('wrapping') else 1
            check(n['h'] >= 0.6 * o['height'] - 0.01, '%s"%s" shrinks to %.1f of %.1f' % (what, n['text'], n['h'], o['height']))
            check(lines <= (o.get('max_lines') or lines), '%s"%s" needs %d lines of %s' % (what, n['text'], lines, o.get('max_lines')))
        in_room(n['children'], what)


def german(node, english, names, what):
    """Each text of ours is another one than in English, but for the names that stay, numbers and the painted BACK."""
    de, en = [[t['text'] for t in texts(n)] for n in (node, english)]
    de = [t for t in de if t != 'ZURÜCK']
    check(len(de) == len(en), what + 'as many texts as in English: %d, %d' % (len(de), len(en)))
    same = [a for a, b in zip(de, en) if a == b and a not in names and not a.replace(' ', '').isdigit()]
    check(not same, what + 'still English: %s' % same)


def natural(lang, text, height, style='Helvetica-Bold'):
    """The width of a text at a height, by the advances of its font."""
    widths = buttons.widths[buttons.files.get((lang, style)) or buttons.files['en', style]]
    return height * sum(widths.get(c, 0.25) for c in text)


def wrapped_lines(lang, text, height, style, width):
    """The lines of a wrapped text: breaks between words, in ja and zh between any two signs."""
    lines = 0
    for part in text.split('\n'):
        lines, line = lines + 1, ''
        for word in re.findall(r'[^\s\u3000-\u9fff]+|\s+|[\u3000-\u9fff]', part):
            if line and natural(lang, (line + word).rstrip(), height, style) > width:
                lines, line = lines + 1, word.lstrip()
            else:
                line += word
    return lines


def check_places(tmp):
    both = ['offline-achievements', 'leaderboards', 'polished-look']
    builds = {'test build': TEST_BUILD, 'full': dict(preset='full'), 'all three': dict(want=both),
              'all three, no defaults': dict(no_defaults=True, want=both),
              'no trophy': dict(want=['leaderboards', 'polished-look']),
              'trophy only': dict(want=['offline-achievements', 'polished-look']),
              'privacy': dict(want=['privacy-button', 'polished-look'], roles=TEST_BUILD['roles']),
              'privacy, Backflip\'s own': dict(no_defaults=True, want=['privacy-button', 'polished-look'], roles=TEST_BUILD['roles'])}
    for name, args in builds.items():
        lua, mods = main_menu(tmp, name, args)
        bare, _ = main_menu(tmp, name + ' without', args, drop=('leaderboards', 'polished-look'))
        trophy = 'offline-achievements' in mods

        def show(l, lang, width, privacy, endless, board, polished):
            save = {'aodd_mod_leaderboards': board, 'aodd_mod_polished_look': polished, 'aodd_mod_privacy_button': privacy}
            g = l.globals()
            return to_py(g.actor(g.open_all(lang, l.table_from(save), width, endless, trophy)))
        for lang in ('en', 'de', 'ja'):
            for privacy in ('0', '1') if 'privacy-button' in mods else ('0',):
                for endless in (True, False):
                    for width in pages.WORLDS:
                        what = 'main menu, %s, %s, privacy %s, endless %s, %.0f wide: ' % (name, lang, privacy, endless, width)
                        check(show(lua, lang, width, privacy, endless, '0', '0') == show(bare, lang, width, privacy, endless, '0', '0'),
                              what + 'both off is the build without them')
                        for board in ('0', '1') if 'leaderboards' in mods else ('0',):
                            for polished in ('0', '1'):
                                menu = show(lua, lang, width, privacy, endless, board, polished)
                                places(menu, what + 'leaderboards %s, polished %s: ' % (board, polished), width, trophy,
                                       board == '1', polished == '1', privacy == '1' and 'privacy-button' in mods, 'hide-dead-links' in mods)


def unseen(node, where):
    """The engine fills a button without a picture with its colour, and a new button is white: a touch area needs alpha 0.
    It must not be hidden: the engine leaves a hidden window out when it looks for the one under a touch
    (CandidateVisitor::enter, 0x500860), and does not look at the colour there."""
    if is_button(node) and not node['texture']:
        check(node['alpha'] == 0 and not node['hidden'], where + 'a touch area %.0f x %.0f at %.0f, %.0f: alpha %s, hidden %s'
              % tuple(node[k] for k in ('w', 'h', 'x', 'y', 'alpha', 'hidden')))
    for c in node['children']:
        unseen(c, where)


def places(menu, where, width, trophy, board, polished, privacy, hidden):
    plates = [n for n in menu['children'] if is_button(n) and n['texture']]
    strips = [n for n in menu['children'] if is_button(n) and not n['texture']]     # touch areas without a picture
    options = next(n for n in plates if 'options_button' in n['texture'])
    cups = [n for n in plates if n['texture'] == TROPHY]
    signs = [n for n in plates if n['texture'] in (SIGN, PLATE)]
    check((len(cups), len(signs)) == (int(trophy), int(board)), where + 'buttons %s %s' % (len(cups), len(signs)))
    if len(cups) != int(trophy) or len(signs) != int(board):
        return
    links = [n for n in plates if n['texture'] == PRIVACY]
    check(len(links) == int(privacy or not hidden), where + '%d Privacy buttons' % len(links))
    # with Our polish OPTIONS stands in the corner and Privacy beside it; else Privacy lifts it, as in 1.1.1
    corner = -160 + 5 + options['h'] / 2
    lifted = corner + PRIVACY_H - 6
    play = next(n for n in plates if 'play_button' in n['texture'] or 'endless_button' in n['texture'])
    check(buttons.near((options['x'] + options['w'] / 2, options['y']), (width / 2 + 1, lifted if links and not (privacy and polished) else corner)),
          where + 'OPTIONS at %.1f, %.1f' % (options['x'], options['y']))
    check(buttons.near((play['x'] + play['w'] / 2, box(play)[1]), (width / 2 + 1, box(options)[3] - 6)), where + 'PLAY over OPTIONS')
    if privacy and polished:
        check(buttons.near((box(links[0])[2], links[0]['w'], links[0]['h']), (box(options)[0] + 2, PRIVACY_W, PRIVACY_H)),
              where + 'Privacy left of OPTIONS: %s' % (box(links[0]),))
    check(polished or not strips, where + 'no touch areas of ours')
    unseen(menu, where)
    if not polished:        # Backflip's places: the left edge 45 and 0 right of the middle
        for n, left, w, sign in [(c, 45, TROPHY_W, TROPHY) for c in cups] + [(s, 0, SIGN_W, SIGN) for s in signs]:
            check(buttons.near((n['x'], n['y'], n['w'], n['h']), (left + w / 2, -137, w, w)) and n['texture'] == sign,
                  where + "Backflip's place: %s" % [round(v, 2) for v in (n['x'], n['y'], n['w'], n['h'])])
        return
    # the plates one sees stand on one line, whichever of them is there; the pictures have different empty strips below
    row = [(options, OPTIONS_BELOW)] + [(n, PRIVACY_BELOW) for n in links if privacy] + [(c, TROPHY_BELOW) for c in cups] + [(s, PLATE_BELOW) for s in signs]
    if hidden or privacy:
        edges = [box(n)[1] + n['h'] * below for n, below in row]
        check(max(edges) - min(edges) < 0.5, where + 'lower edges of the plates one sees: %s' % [round(e, 2) for e in edges])
    edge = -width / 2       # the lower left corner: the trophy, then the leaderboards; alone each takes the corner
    for n, empty in [(c, TROPHY_EMPTY) for c in cups] + [(s, PLATE_EMPTY) for s in signs]:
        gap = box(n)[0] + n['w'] * empty - edge
        check(3 < gap < 9, where + '%s: %.1f units to its left neighbour' % (n['texture'], gap))
        check(42 < n['w'] < 47, where + 'as large as the other')
        edge = box(n)[2] - n['w'] * empty
    for i, n in enumerate(plates):      # no touch area over another; OPTIONS lies 6 under PLAY (1.1.1), and 2 over Privacy
        for o in plates[i + 1:]:
            a, b = box(n), box(o)
            over = min(a[2] - b[0], b[2] - a[0], a[3] - b[1], b[3] - a[1])
            allowed = 6.01 if options in (n, o) and (play in (n, o) or not privacy) else 2.01 if options in (n, o) else 0
            check(over <= allowed, where + '%s over %s by %.1f' % (n['texture'], o['texture'], over))
    # each lower button answers down to the edge of the screen, the one in a corner also into the corner
    low = [n for n, _ in row] if hidden or privacy else cups + signs
    check(len(strips) == len(low), where + '%d touch areas below %d buttons' % (len(strips), len(low)))
    for n in low:
        mine = [s for s in strips if abs(box(s)[3] - box(n)[1]) < 0.01 and box(s)[0] <= n['x'] <= box(s)[2]]
        check(len(mine) == 1 and abs(box(mine[0])[1] + 160) < 0.01, where + '%s answers down to the edge' % n['texture'])
        if len(mine) == 1:
            left, right = box(mine[0])[0], box(mine[0])[2]
            check(left <= max(box(n)[0] + 2.01, -width / 2) and right >= min(box(n)[2] - 2.01, width / 2), where + '%s over its whole width' % n['texture'])
            if n is options or n is (cups + signs + [None])[0]:
                check(right == width / 2 if n is options else left == -width / 2, where + '%s into the corner' % n['texture'])
    for i, s in enumerate(strips):
        for o in plates + strips[i + 1:]:
            a, b = box(s), box(o)
            check(min(a[2] - b[0], b[2] - a[0], a[3] - b[1], b[3] - a[1]) < 0.01, where + 'a touch area over %s' % (o['texture'] or 'another'))
    if signs:
        check([c['texture'] for c in signs[0]['children']] == ['texture/UI/game/enemy_progress_danger'], where + 'the sign on the plate')


def check_touch(tmp):
    """A touch on the strip below a button does what a touch on the button does: it dims, undims and opens."""
    lua, _ = main_menu(tmp, 'touch', TEST_BUILD)
    g = lua.globals()
    found = lua.eval('''function()
        local out, all = {}, live(ROOT_WINDOW, "Button")
        for _, s in ipairs(all) do
            if (raw(s).texture or "") == "" then
                for _, b in ipairs(all) do
                    local a, c = world_location(s), world_location(b)
                    if b ~= s and parent_of(b) == parent_of(s) and math.abs(a.x - c.x) <= b.size.x / 2
                       and math.abs(a.y + s.size.y / 2 - c.y + b.size.y / 2) < 0.01 then
                        local log = {}
                        for _, k in ipairs({"on_enter", "on_exit", "on_release"}) do
                            b[k] = function(owner) table.insert(log, owner == b and k or "another owner") end
                        end
                        s.on_enter(s); s.on_exit(s); s.on_enter(s); s.on_release(s); s.on_exit(s)
                        table.insert(out, table.concat(log, " "))
                    end
                end
            end
        end
        return out
    end''')
    g.open_all('en', lua.table_from({'aodd_mod_leaderboards': '1', 'aodd_mod_polished_look': '1', 'aodd_mod_privacy_button': '1'}), 568.889, True, True)
    got = list(found().values())
    check(got == 4 * ['on_enter on_exit on_enter on_release on_exit'], 'the touch areas pass each event on to their buttons: %s' % got)


def check_records(tmp):
    for name, args, old in (('test build', TEST_BUILD, True), ('alone', dict(want=['leaderboards']), False),
                            ('alone, no defaults', dict(no_defaults=True, want=['leaderboards']), False)):
        lua, mods = main_menu(tmp, 'records ' + name, args)
        lua.globals().natural_width = natural
        lua.execute(FONT_SIZES)
        g = lua.globals()
        for lang in LANGS:
            for polished in ('0', '1') if 'polished-look' in mods else ('0',):
                for gold, score, score_2011, shown in (
                        (0, '0', None, ['0', '0', '0']), (999, '999', '12', ['999', '999', '12']),
                        (1234567, '1002003', '1000', ['1 234 567', '1 002 003', '1 000']),
                        (123456789012, '9876543210', '0', ['123 456 789 012', '9 876 543 210', '0'])):
                    what = 'records, %s, %s, polished %s, %s: ' % (name, lang, polished, gold)
                    save = {'aodd_mod_leaderboards': '1', 'aodd_mod_polished_look': polished, 'endless_wave_score': score, 'total_gold': '%d' % gold}
                    if score_2011 is not None:
                        save['aodd_endless_2011_score'] = score_2011
                    records(lua, what, lang, save, shown, old, 'offline-achievements' in mods)


def records(lua, what, lang, save, shown, old, trophy):
    g = lua.globals()
    menu = g.open_all(lang, lua.table_from(save), 568.889, False, trophy)

    def sign(m):
        return g.find(m, SIGN) or g.find(m, PLATE)
    button = sign(menu)
    check(button is not None, what + 'the button')
    if button is None:
        return
    g.tap(button)
    g.tap(button)       # a second tap changes nothing
    plate = g.popup_in(menu)
    check(plate is not None, what + 'a tap opens the list')
    if plate is None:
        return
    node = to_py(g.actor(plate))
    words = [t['text'] for t in texts(node)]
    names = ['Gesammeltes Gold', 'Endlosmodus', 'Endlos 2011'] if lang == 'de' else ['Most Gold Ever', 'Endless Mode Survivor', 'Endless 2011']
    names = names[:2 + old]
    check([w for w in words if w in names] == names, what + 'the rows %s' % words)
    check([w for w in words if w.replace(' ', '').isdigit()] == shown[:len(names)], what + 'the values %s' % words)
    letters_ok(lang, [node], what)
    in_room([node], what)
    if lang == 'de':
        other = g.open_all('en', lua.table_from(save), 568.889, False, trophy)
        g.tap(sign(other))
        german(node, to_py(g.actor(g.popup_in(other))), (), what)
        menu = g.open_all(lang, lua.table_from(save), 568.889, False, trophy)
        button = sign(menu)
        g.tap(button)
    inside = box(node)
    check(buttons.near((node['w'], node['h']), (350, 44 + 44 * len(names))), what + 'the size of the window')
    corner_back(node, lang, 480.0, what)        # the narrowest menu
    rows = [n for n in node['children'] if n['kind'] == 'Window' and n['children']]
    check(len(rows) == len(names), what + '%d rows' % len(rows))
    for i, row in enumerate(rows):
        r = box(row)
        check(buttons.near((r[2] - r[0], r[3] - r[1], inside[3] - r[3]), (328, 41, 25 + 44 * i)) and r[1] >= inside[1] + 9, what + 'row %d: %s' % (i, r))
        for n in row['children']:
            b = box(n)
            check(b[0] >= r[0] and b[2] <= r[2] and b[1] >= r[1] and b[3] <= r[3], what + 'inside the row: %s' % (n['texture'] or n['text']))
        name, text, value = sorted((n for n in row['children'] if n['kind'] == 'Text'), key=lambda n: (n['text'].replace(' ', '').isdigit(), -n['y']))
        check(clear(name, value, 4) and clear(text, value, 4) and clear(name, text), what + 'the labels of %s' % name['text'])
    g.settle(menu)
    g.key(99)
    check(g.popup_in(menu) is not None, what + 'another key does nothing')
    g.key(4)
    g.key(4)            # one press arrives twice on some phones, the second time when the key goes up
    check(g.popup_in(g.ROOT_WINDOW) is None and g.count_boxes() == 0, what + 'the echo of that press asks nothing')
    g.settle(menu)
    check(g.popup_in(menu) is None and g.count_boxes() == 0 and g.EXITS == 0, what + 'Back closes the list and asks nothing')
    g.key(4)
    check(g.popup_in(g.ROOT_WINDOW) is not None or g.count_boxes() == 1, what + 'the next press asks')
    g.settle(g.ROOT_WINDOW)
    g.key(4)
    g.settle(g.ROOT_WINDOW)
    check(g.GROUPS == 0, what + 'resource groups are balanced')
    g.tap(button)
    back = g.find(g.popup_in(menu), 'texture/UI/menu/%s' % ('back_button' if lang == 'en' else 'blank_button_locale'))
    check(back is not None, what + 'the BACK button')
    if back is not None:
        g.tap(back)
        g.settle(menu)
        check(g.popup_in(menu) is None, what + 'BACK closes the list')
    g.tap(button)       # the menu goes while the list is open: the next menu opens its own
    menu = g.open_all(lang, lua.table_from(save), 568.889, False, trophy)
    button = sign(menu)
    g.tap(button)
    check(g.popup_in(menu) is not None, what + 'a new main menu opens its own list')
    g.key(4)
    g.settle(menu)
    before = g.GROUPS
    g.break_text(True)
    g.tap(button)
    g.break_text(False)
    check(g.popup_in(menu) is None and g.GROUPS == before, what + 'a list that fails leaves nothing')
    g.tap(button)
    check(g.popup_in(menu) is not None, what + 'and can be opened again')
    g.GROUPS = 0


def corner_back(node, lang, width, what):
    """BACK of a list: the place and size of the shop's info window, on the screen, over no other label."""
    plates = [n for n in node['children'] if is_button(n) and ('back_button' in n['texture'] or
              n['texture'].endswith('blank_button_locale') and not {'Prev', 'Next', 'Vorige', 'Nächste'} & {t['text'] for t in texts(n)})]
    check(len(plates) == 1, what + 'one BACK')
    if len(plates) != 1:
        return
    back, b, p = plates[0], box(plates[0]), box(node)
    check(buttons.near((b[2] - p[2], b[3] - p[3], back['w'], back['h']), (16, 6, 139 * 480 / 1024, 75 * 480 / 1024)), what + 'the corner: %s' % [round(v, 1) for v in b])
    check(b[2] <= width / 2 and b[3] <= 160, what + 'BACK is on the screen')
    inside = texts(back)
    for t in texts(node):
        check(t in inside or clear(t, back), what + 'BACK over "%s"' % t['text'])
    for t in inside:
        wide = natural(lang, t['text'], 15, t['style'])     # the engine stops shrinking at half; French stands a little over it, as in the shop
        check(t['w'] <= 45.01 and wide <= (93 if lang == 'fr' else 90), what + 'the word fits: %s, %.1f wide' % (t['text'], wide))


def clear(a, b, gap=0.0):
    a, b = box(a), box(b)
    return a[2] + gap <= b[0] or b[2] + gap <= a[0] or a[3] <= b[1] or b[3] <= a[1]


LIST = r'''
function open_list(lang, save, width, page)
    open_all(lang, save, width, false, true)
    local C = engine.instance.chunks
    C.achievements = LIST_MODULE
    C.achievements.forgetScreen()
    local w = Window()
    set_game(w, GAME)
    C.achievements.showScreen(w)
    local screen = raw(children_of(w)[1]).lua
    screen.m_page = page
    screen:buildPage()
    return screen.m_popup
end
'''


def check_list(tmp):
    """The list of achievements: 52 rows on both widths of the menu, nothing over anything else."""
    lua, _ = main_menu(tmp, 'list', TEST_BUILD)
    lua.globals().natural_width = natural
    lua.execute(FONT_SIZES + LIST + 'GameCenterService = {get = function() end}')
    g = lua.globals()
    for script in ('globals', 'achievements'):
        g.load_module(script, harness.read(os.path.join(tmp, 'menu-list', script + '.lua')))
    lua.execute('LIST_MODULE = engine.instance.chunks.achievements')
    ids = set(re.findall(r'"(ach_\w+)"', harness.read(os.path.join(tmp, 'menu-list', 'achievements.lua'))))
    saves = {'new': {'wave': '1'}, 'half way': {'wave': '22', 'ach_skull_crusher': '99', 'ach_plenty_for_everybody': '249', 'gold': '9999'},
             'all': {'wave': '51', **{'aodd_ach_' + i: '100' for i in ids}}}
    for lang in LANGS:
        for width in (480.0, 568.889):
            for state, save in saves.items():
                names = []
                for page in range(1, 10):
                    what = 'list, %s, %s, %.0f wide, page %d: ' % (lang, state, width, page)
                    node = to_py(g.actor(g.open_list(lang, lua.table_from(save), width, page)))
                    check(buttons.near((node['w'], node['h']), (min(width - 40, 460), 306)), what + 'the size of the window')
                    letters_ok(lang, [node], what)
                    in_room([node], what)
                    corner_back(node, lang, width, what)
                    here = list_page(node, what, state, 'Geschafft' if lang == 'de' else 'Done')
                    names += here
                    if lang == 'de':
                        english = to_py(g.actor(g.open_list('en', lua.table_from(save), width, page)))
                        german(node, english, here, what)
                        # an apostrophe is not in every German style, so the name has none there
                        plain = [n.replace("'", '').replace('!', '').replace('?', '') for n in list_page(english, what, state, 'Done')]
                        check([n.replace("'", '').replace('!', '').replace('?', '') for n in here] == plain, what + 'the names stay English: %s' % here)
                check(len(names) == 52 == len(set(names)), 'list, %s, %s, %.0f wide: %d rows' % (lang, state, width, len(names)))


def check_coin_store(tmp):
    """BACK of the coin store (free-coins): Backflip's place with the switch off, the upper right corner with it on."""
    lua, _ = main_menu(tmp, 'coins', dict(want=['free-coins', 'polished-look']))
    g = lua.globals()
    g.natural_width = natural
    lua.execute(FONT_SIZES + COINS)
    for script in ('iap', 'coinstore'):
        g.load_module(script, harness.read(os.path.join(tmp, 'menu-coins', script + '.lua')))
    g.LSTRINGS = lua.table_from({l: lua.table_from(t) for l, t in harness.lstrings({'coins_store', 'options_back'}).items()})
    for lang in LANGS:
        for look in ('0', '1'):
            what = 'coin store, %s, polished %s: ' % (lang, look)
            node = to_py(g.actor(g.open_coins(lang, lua.table_from({'aodd_mod_polished_look': look}))))
            store = next(n for n in node['children'] if n['kind'] == 'Window')
            back = next(n for n in store['children'] if is_button(n) and 'coinstore' not in n['texture'])
            b, p = box(back), box(store)
            if look == '0':
                check(abs(back['x'] - store['x']) < 0.01 and abs(b[1] - p[1] - 9) < 0.01, what + "Backflip's place")
                continue
            check(buttons.near((b[2] - p[2], b[3] - p[3]), (26, 0)) and b[2] <= 240 and b[3] <= 160, what + 'the corner, on the screen')
            for n in store['children']:
                a = box(n)      # the plate ends 0.16 under the upper edge of the first offer, in its soft border
                check(n is back or clear(n, back) or a[3] - b[1] < 0.2, what + 'BACK clear of %s' % (n['text'] or n['texture']))


COINS = r'''
package.preload["common.class"] = function() return {new = function(t) return t end} end
InAppPurchaseService = {get = function() return nil end}
ResourceGroup = function() return {} end
lstring_call, lstring = lstring, setmetatable({format = function(s) local t = lstring("stat"); t:arg(1, s); return t end}, {__call = function(_, id) return lstring_call(id) end})
function open_coins(lang, save)
    local e = engine.instance
    e.m_language, e.m_default_language_used, SAVE = lang, lang == "en", save
    e.platform.constants.main_menu_camera.window.world_size = v2f(480, 320)
    local root = Window()
    set_game(root, {lua = {}})
    local store = e.chunks.coinstore.spawn()
    root:spawn(store)
    return store
end
'''


def list_page(node, what, state, done):
    names, inside = [], box(node)
    page = next(n for n in node['children'] if n['kind'] == 'Window' and n['children'])
    rows = [n for n in page['children'] if n['kind'] == 'Window']
    free = [n for n in page['children'] if n['kind'] == 'Text'] + [n for n in node['children'] if n is not page]
    for i, row in enumerate(rows):
        r = box(row)
        check(buttons.near((r[2] - r[0], r[3] - r[1], inside[3] - r[3]), (node['w'] - 24, 36.5, 32 + 38.5 * i)), what + 'row %d' % i)
        name, text, status = [n for n in row['children'] if n['kind'] == 'Text']
        names.append(name['text'])
        for n in row['children']:
            b = box(n)
            check(b[0] >= r[0] - 0.01 and b[2] <= r[2] + 0.01 and b[1] >= r[1] - 0.01 and b[3] <= r[3] + 0.01, what + 'inside the row: %s' % (n['text'] or n['texture']))
        right = [n for n in row['children'] if n is status or 'check' in n['texture'] or n['kind'] == 'Window' and abs(n['w'] - 70) < 0.01]
        for n in (name, text):
            check(all(clear(n, o, 4) for o in right), what + '"%s" ends before the right column' % n['text'])
        check(clear(name, text) and all(clear(a, b) for a in right for b in right if a is not b), what + 'the labels of %s' % name['text'])
        check(text['h'] >= 7.9, what + '"%s" shrinks to %.1f' % (text['text'], text['h']))
        check((status['text'] == done) == (len(right) == 2 and 'check' in str(right)) and (state != 'all' or status['text'] == done), what + status['text'])
        for n in free:
            check('back' in n['texture'] or n['texture'].endswith('blank_button_locale') and n['y'] > 0 or clear(n, row), what + 'row %d clear of %s' % (i, n['text'] or n['texture']))
    for i, a in enumerate(free):
        for b in free[:i]:
            check(clear(a, b), what + '%s over %s' % (a['text'] or a['texture'], b['text'] or b['texture']))
    return names


FONT_SIZES = r'''
local guess, known = text_size, {}
wrapped_lines = nil             -- (language, text, height, style, width) -> lines; without it a wrapped text is the guess
function text_size(a)           -- one line by the advances of its font, not by the guess of the mocks
    local d, o = raw(a), raw(a).options or {}
    if d.style and o.wrapping and wrapped_lines and type(text_of(a)) == "string" then
        local lines = wrapped_lines(engine.instance.m_language, text_of(a), o.height, d.style, o.wrapping)
        return v2f(o.wrapping, lines * o.height)
    end
    if not d.style or o.wrapping then return guess(a) end
    local key = engine.instance.m_language .. "|" .. d.style .. "|" .. text_of(a)
    known[key] = known[key] or natural_width(engine.instance.m_language, text_of(a), 1, d.style)
    local w, h = known[key] * (o.height or 24), o.height or 24
    local k = (o.max_width or 0) > 0 and w > o.max_width and o.max_width / w or 1
    return v2f(w * k, h * k)
end
'''
DEBUG = r'''
DebugEngine = engine.instance
for _, f in ipairs({"goToPreviousGame", "spawnUpgradeMenu", "spawnMainGame", "spawnUpgradeUnitMenu", "resetData"}) do
    DebugEngine[f] = function() table.insert(CALLS, f) end
end
GameService = {get = function() return {throwException = function() table.insert(CALLS, "crash") end} end}
function open_debug(save, width)
    SAVE, CALLS = save, {}
    engine.instance.chunks.util.setEndlessModeUnlocked = function() table.insert(CALLS, "endless") end
    engine.instance.g_god_mode = false
    engine.instance.platform.constants.main_menu_camera.window.world_size = v2f(width, 320)
    local w, W = Window(), engine.instance.chunks.debugoptionsmenuwindow.LuaDebugOptionsMenuWindow
    local self = setmetatable({owner = w}, {__index = W})
    DEBUG_WINDOW = self
    W.created(self, w)
    return w
end
function press_all(w)
    local out, words = {}, {}        -- the words before the first press: a press writes the labels anew
    for i, b in ipairs(live(w, "Button")) do
        local label = children_of(b)[1]
        words[i] = label and text_of(label) or picture(b)
    end
    for n, b in ipairs(live(w, "Button")) do
        CALLS = {}
        local before = {SAVE.wave or "1", SAVE.gold or "0", SAVE.locked_iron_fist or "1", SAVE.locked_chainsaw or "1"}
        b.on_release(b)
        local after = {SAVE.wave or "1", SAVE.gold or "0", SAVE.locked_iron_fist or "1", SAVE.locked_chainsaw or "1"}
        local changed = {}
        for i, what in ipairs({"wave", "gold", "iron fist", "chainsaw"}) do
            if after[i] ~= before[i] then table.insert(changed, what .. " " .. before[i] .. " to " .. after[i]) end
        end
        table.insert(out, {word = words[n], calls = table.concat(CALLS, "+"), changed = table.concat(changed, "+"),
                           god = engine.instance.g_god_mode})
        SAVE.locked_iron_fist, SAVE.locked_chainsaw, SAVE.wave, SAVE.gold = nil, nil, "7", "0"
        engine.instance.g_god_mode = false
    end
    return out
end
function debug_state(w, on)      -- cheat mode, Iron Fist and Chainsaw on or off: the check marks that are drawn
    local self, marks = DEBUG_WINDOW, {}
    engine.instance.g_god_mode = on
    SAVE.locked_iron_fist, SAVE.locked_chainsaw = on and "0" or "1", on and "0" or "1"
    self:updateUI()
    for _, b in ipairs(live(w, "Button")) do
        for _, c in ipairs(children_of(b)) do
            if string.find(picture(c), "options/check", 1, true) then marks[text_of(children_of(b)[1])] = not raw(c).hidden end
        end
    end
    SAVE.locked_iron_fist, SAVE.locked_chainsaw, engine.instance.g_god_mode = nil, nil, false
    self:updateUI()
    return {marks = marks}
end
function debug_wave(w, wave)
    local before = SAVE.wave
    SAVE.wave = wave
    DEBUG_WINDOW:updateUI()
    local node = actor(w)
    SAVE.wave = before
    DEBUG_WINDOW:updateUI()
    return node
end
function debug_key(kind)        -- the Back key in the debug menu
    CALLS = {}
    local G = engine.instance.chunks.debugoptionsmenu.LuaDebugOptionsMenuGame
    G.onInputEvents(setmetatable({}, {__index = G}), {}, event_list({type = kind}))
    return table.concat(CALLS, "+")
end
'''


# what each button of the debug menu does: its word, the call to the game, the change of the save (wave 7, no gold, both locked),
# cheat mode after it. Worked out by hand from Backflip's debugoptionsmenuwindow.lua.
DEBUG_BUTTONS = {
    'BACK': ('goToPreviousGame', '', False),
    'UPGRADE UNITS': ('spawnUpgradeMenu', '', False),
    '+': ('', 'wave 7 to 8', False),
    '-': ('', 'wave 7 to 6', False),
    'GOD MODE: OFF': ('', 'gold 0 to 25000', True),
    'PLAY NOW': ('spawnMainGame', '', False),
    'IRON FIST: LOCKED': ('', 'iron fist 1 to 0', False),
    'CHAINSAW: LOCKED': ('', 'chainsaw 1 to 0', False),
    'CRASH': ('crash', '', False),
    'ENDLESS WAVE': ('endless+spawnUpgradeUnitMenu', 'wave 7 to 51', False),
    'RESET ALL DATA': ('resetData', '', False)}
# With our polish a check mark shows the state, so the words of the three are the same in both states.
DEBUG_CHECKS = ('GOD MODE', 'IRON FIST', 'CHAINSAW')
DEBUG_POLISHED = {next((c for c in DEBUG_CHECKS if word.startswith(c)), word): does for word, does in DEBUG_BUTTONS.items()}
DEBUG_PLACES = {'PLAY NOW': (-147, 84), 'UPGRADE UNITS': (0, 84), 'ENDLESS WAVE': (147, 84), '-': (-75, 31), '+': (75, 31),
                'GOD MODE': (-147, -24), 'IRON FIST': (0, -24), 'CHAINSAW': (147, -24), 'CRASH': (-147, -120), 'RESET ALL DATA': (147, -120)}


def debug_plates(g, w, node, what):
    """The debug menu with our polish: the places, the words on their plates, the check marks and the wave number."""
    found = {}
    for n in node['children']:
        if is_button(n) and texts(n):
            t, word = texts(n)[0], texts(n)[0]['text']
            found[word] = (round(n['x'] - node['x']), round(n['y'] - node['y']))
            step, marks = word in '-+', [c for c in n['children'] if c['texture'].endswith('/options/check')]
            check(buttons.near((n['w'], n['h']), (71.7, 38.7) if step else (144, 52.5)), what + 'the plate of "%s"' % word)
            check(n['texture'].endswith('/blank_button_locale' if step else '/options/music_button_locale'), what + 'the picture of "%s"' % word)
            b, p = box(t), box(n)
            check(b[0] >= p[0] + 8 and b[2] <= p[2] - 8 and t['h'] >= 12, what + '"%s" on its plate, %.1f high' % (word, t['h']))
            check(len(marks) == (word in DEBUG_CHECKS) and all(box(m)[0] >= b[2] and box(m)[2] <= p[2] for m in marks),
                  what + 'the check mark of "%s" is right of the word' % word)
    check(found == DEBUG_PLACES, what + 'the places: %s' % sorted(set(found.items()) ^ set(DEBUG_PLACES.items())))
    for state in ('on', 'off', 'on'):
        words = to_py(g.debug_state(w, state == 'on'))
        check(words['marks'] == {c: state == 'on' for c in DEBUG_CHECKS}, what + 'check marks, all three %s: %s' % (state, words['marks']))
    for wave in ('1', '38', '1000'):
        root = to_py(g.debug_wave(w, wave))
        label = [t for t in root['children'] if t['kind'] == 'Text' and t['text'].startswith('WAVE')]
        check([t['text'] for t in label] == ['WAVE ' + wave], what + 'the wave: %s' % [t['text'] for t in label])
        for n in root['children']:
            if is_button(n) and label:
                check(clear(label[0], n), what + '"%s" over a plate' % label[0]['text'])


def check_debug_looks(tmp):
    """Both looks of the debug menu: the same actions, and every button on the screen on each menu width."""
    for name, args in (('test build', TEST_BUILD), ('alone', dict(want=['debug-menu', 'polished-look'])),
                       ('alone, no defaults', dict(no_defaults=True, want=['debug-menu', 'polished-look']))):
        lua, _, _ = buttons.build(tmp, 'debug ' + name, args)
        lua.globals().natural_width = natural
        lua.execute(pages.SETUP + SETUP + 'SpriteActor, SingleTouchWindowGame = Window, Window\n' + FONT_SIZES + DEBUG)
        g = lua.globals()
        tree = os.path.join(tmp, ('debug ' + name).replace(' ', '-').replace(',', ''))
        g.load_module('debugoptionsmenuwindow', harness.read(os.path.join(tree, 'debugoptionsmenuwindow.lua')))
        for lang in LANGS:
            lua.execute('engine.instance.m_language = "%s"' % lang)
            for width in pages.WORLDS:
                pressed = {}
                for look in ('0', '1'):
                    what = 'debug menu, %s, %s, polished %s, %.0f wide: ' % (name, lang, look, width)
                    w = g.open_debug(lua.table_from({'aodd_mod_polished_look': look, 'wave': '7'}), width)
                    node = to_py(g.actor(w))
                    check(('texture/UI/menu/options/music_button_locale' in str(node)) == (look == '1'), what + 'the look')
                    on_screen(node, width / 2, what)
                    apart(node, what)
                    if look == '1':
                        letters_ok(lang, [node], what)
                        debug_plates(g, w, node, what)
                    pressed = to_py(g.press_all(w))
                    want = DEBUG_POLISHED if look == '1' else DEBUG_BUTTONS
                    does = {'BACK' if 'back_button' in p['word'] else ' '.join(p['word'].upper().split()): (p['calls'], p['changed'], p['god'])
                            for p in pressed}
                    check(does == want and len(pressed) == len(want), what + 'each word does what it says: %s'
                          % sorted(set(does.items()) ^ set(want.items())))
        g.load_module('debugoptionsmenu', harness.read(os.path.join(tree, 'debugoptionsmenu.lua')))
        lua.execute('engine.instance.platform.device = "android"')
        check(g.debug_key(4) == 'goToPreviousGame' and g.debug_key(1) == '', 'debug menu, %s: Back leaves it, another key does not' % name)


def on_screen(node, half, what):
    for c in node['children']:
        if is_button(c):
            b = box(c)
            check(b[0] >= -half - 0.1 and b[2] <= half + 0.1 and b[1] >= -160.1 and b[3] <= 160.1,
                  what + '%s is on the screen: %s' % (([t['text'] for t in texts(c)] or [c['texture']])[0], [round(v) for v in b]))
        on_screen(c, half, what)


def apart(node, what):
    """No button lies on another one."""
    found = []

    def walk(n):
        for c in n['children']:
            if is_button(c):
                found.append(c)
            walk(c)
    walk(node)
    for i, n in enumerate(found):
        for o in found[:i]:
            a, b = box(n), box(o)
            check(a[2] <= b[0] + 0.1 or b[2] <= a[0] + 0.1 or a[3] <= b[1] + 0.1 or b[3] <= a[1] + 0.1, what + '%s lies on %s'
                  % tuple(([t['text'] for t in texts(x)] or [x['texture']], [round(v) for v in box(x)]) for x in (n, o)))


def main(parts=(check_places, check_list, check_touch, check_records, check_coin_store, check_debug_looks)):
    with tempfile.TemporaryDirectory(prefix='polished-look-') as tmp:
        for part in parts:
            before = checks
            part(tmp)
            print('%s: %d checks' % (part.__name__[6:], checks - before), flush=True)
    print('%d checks, %d failed' % (checks, len(fails)))
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
