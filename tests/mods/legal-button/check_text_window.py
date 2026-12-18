"""The window of the game that shows Backflip's legal page (Options) and privacy policy (main menu): mods offline-legal and
privacy-button, template tools/aodd_text_window.py (Lua 5.1 via lupa).

Usage: python -I -B check_text_window.py [--dump FILE]
  --dump  also write the two windows as JSON, for a look at them (English and Japanese, both looks)

The real scripts of two builds run on the strict mocks, with the texts the converter makes from the saved pages:
  look      in every language, on every menu width, with and without Our polish: over the whole menu and nothing of it above;
            the word of the button as title, BACK in the upper right corner, reading field and scroll bar clear of each other and on the screen
  text      every entry in its order, under the one before it, inside the field, no word wider than a line; our note first, in
            its frame; the logos in their size on white; the scroll height is the height of the text; the drawn colours
  leaving   BACK, and the Back key also when one press arrives twice; the next press belongs to the menu again; open again at once
  fallback  an error early or late while the window is built, or no text: the web page, nothing left on the screen, Back is free
It prints the count of texts and an estimate of their memory. Exit 0 when nothing fails.
"""
import argparse, json, os, pathlib, sys, tempfile  # noqa: E401

sys.dont_write_bytecode = True
sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, next(str(d / 'tools') for d in pathlib.Path(__file__).resolve().parents if (d / 'tools' / 'paths.py').is_file()))
import paths  # noqa: E402
paths.need('lupa', 'scripts', 'fonts', 'decode', 'pages')
paths.use('legal-button', 'polished-look', 'mods-menu/harness')
import check_offline_pages as pages  # noqa: E402
import check_options_buttons as buttons  # noqa: E402
import check_polished_look as look  # noqa: E402  (a whole main menu with its Back key)
import check_questions as questions  # noqa: E402  (Options with its Back key)
import run_harness as harness  # noqa: E402
from paths import TEST_BUILD  # noqa: E402

near, box, to_py = buttons.near, look.box, pages.to_py
GOLD, CREAM, WHITE = (0.93, 0.72, 0.26), (1.0, 0.92, 0.55), (1.0, 1.0, 1.0)
COLORS = {'title': GOLD, 'head': GOLD, 'subhead': CREAM, 'text': WHITE, 'item': WHITE}
PIXELS = 3.375      # of a unit at a height of 1080 pixels; a text is one picture with a byte for each pixel
fails, checks = [], 0


def check(ok, what):
    global checks
    checks += 1
    if not ok:
        fails.append(what)
        if len(fails) <= 60:
            print('FAIL ' + what)


LUA = r'''
WEB = {}
local real_service = PlatformUIService.get
PlatformUIService.get = function()
    local service = real_service()
    service.showWebView = function(_, url, _, orientation) table.insert(WEB, {url, orientation}); return {} end
    return service
end
function node(a)
    local at, c, d = world_location(a), drawn_color(a), raw(a)
    -- what one sees of a text: the size leaves line_spacing out, the lines use it and begin at the top of the block, so the
    -- last ones stand below it
    local h = a.size.y * (kind_of(a) == "Text" and d.options and d.options.line_spacing or 1)
    local out = {kind = kind_of(a), texture = (tostring(d.texture or ""):gsub("^.-://", "")), w = a.size.x, h = h, x = at.x, y = at.y - (h - a.size.y) / 2, z = at.z,
                 text = kind_of(a) == "Text" and text_of(a) or "", style = tostring(d.style or ""), hidden = not_drawn(a), color = {c.r, c.g, c.b, c.a},
                 touch = d.receive_input and true or false, options = d.options or {}, children = {}}
    for _, k in ipairs(children_of(a)) do if not is_destroyed(k) then table.insert(out.children, node(k)) end end
    return out
end
-- the open window with a stored page under a root: its parts as nodes, or nil
function stored_page(root)
    local view = live(root, "ScrollView")[1]
    if view == nil then return nil end
    local region = parent_of(view)
    local frame = parent_of(region)
    local top = -1e9
    for _, a in ipairs(live(root)) do
        local p = a
        while p and p ~= parent_of(frame) do p = parent_of(p) end
        if p == nil then top = math.max(top, world_location(a).z) end
    end
    local v = raw(view)
    return {layer = node(parent_of(frame)), frame = node(frame), region = node(region), view = node(view), content = node(v.content_view),
            bar = node(v.vertical_scrollbar), scroll = v.scroll, sideways = v.allows_horizontal_movement, menu_top = top}
end
function back_button(root)
    for _, b in ipairs(live(parent_of(parent_of(live(root, "ScrollView")[1])), "Button")) do return b end
end
function breaks(name, after)    -- the next objects of this kind raise an error, the first ones do not
    local real, n = _G[name], 0
    _G[name] = function(...) n = n + 1; if n > after then error("broken " .. name) end; return real(...) end
    return function() _G[name] = real end
end
function errors_of(mod) local e = AODD_ERRORS[mod]; AODD_ERRORS[mod] = nil; SAVE["aodd_err_" .. mod:gsub("-", "_")] = nil; return e end
'''


class Menu:
    """One of the two menus of a build: open it, tap its button, press Back."""

    def __init__(self, lua, mod):
        self.lua, self.g, self.mod = lua, lua.globals(), mod

    def open(self, lang, width, polished, **more):
        save = self.lua.table_from({'aodd_mod_' + self.mod.replace('-', '_'): '1', 'aodd_mod_polished_look': polished, **more})
        self.g.WEB = self.lua.table()
        if self.mod == 'offline-legal':
            self.g.open_options(lang, save, width)
            self.g.aodd_back_clear()
            self.root = self.g.ROOT
        else:
            self.g.open_all(lang, save, width, False, True)
            self.root = self.g.ROOT_WINDOW
        others = 'MODS DEBUG options_music options_sound'
        self.button = self.g.find(self.root, pages.LEGAL_PLATE if self.mod == 'offline-legal' else pages.PRIVACY_PLATE, others)

    def word(self):
        """What the button says; the word on the Privacy button is a painted picture."""
        return 'PRIVACY' if self.mod == 'privacy-button' else self.g.text_of(self.g.children_of(self.button)[1])

    def tap(self, b=None):
        b = b or self.button
        for event in (b.on_enter, b.on_release, b.on_exit):
            if event is not None:
                event(b)

    def back(self, times=1):
        """Press Back; True: the menu did not react to it (Options left, the question before leaving the game)."""
        if self.mod == 'offline-legal':
            return self.g.options_back(times)
        self.g.key(4, times)
        return self.g.popup_in(self.root) is None and self.g.count_boxes() == 0

    def page(self):
        return to_py(self.g.stored_page(self.root))

    def web(self):
        return [tuple(w.values()) for w in self.g.WEB.values()]


def build(tmp, name, args, lines):
    lua, _ = look.main_menu(tmp, 'text ' + name, args)
    g = lua.globals()
    lua.execute(look.FONT_SIZES + questions.OPTIONS + LUA)
    g.natural_width, g.wrapped_lines = look.natural, look.wrapped_lines
    g.LSTRINGS = lua.table_from({k: lua.table_from(t) for k, t in harness.lstrings({'legal', 'options_back', 'options', 'play'}).items()})
    tree = os.path.join(tmp, ('menu text ' + name).replace(' ', '-'))
    for script in ('optionsmenu', 'optionsmenuwindow'):
        g.load_module(script, harness.read(os.path.join(tree, script + '.lua')))
    for _, line in lines.values():
        lua.execute(line)
    return lua


def entries_of(lua, mod):
    name = pages.PAGES[mod][1].split('_')[1]
    note = to_py(lua.eval('aodd_%s_text.note' % name))
    return note, to_py(lua.eval('{unpack(aodd_%s_text)}' % name))


def inside(a, b, edge=0.0):
    a, b = box(a), box(b)
    return a[0] >= b[0] + edge - 0.01 and a[1] >= b[1] + edge - 0.01 and a[2] <= b[2] - edge + 0.01 and a[3] <= b[3] - edge + 0.01


def check_look(page, heading, lang, width, polished, note, entries, what):
    layer, frame, region, view, content, bar = (page[k] for k in ('layer', 'frame', 'region', 'view', 'content', 'bar'))
    check(near((layer['x'], layer['y'], layer['w'], layer['h']), (0, 0, width, 320)) and layer['color'] == [0, 0, 0, 1] and layer['touch']
          and not layer['hidden'], what + 'the layer covers the menu and takes every touch')
    z = []

    def walk(n):
        z.append(n['z'])
        for c in n['children']:
            walk(c)
    walk(layer)
    check(min(z) > page['menu_top'] and max(z) < 500, what + 'it lies over the menu (%.0f) and is drawn (%.0f to %.0f)' % (page['menu_top'], min(z), max(z)))
    check(near((frame['x'], frame['y'], frame['w'], frame['h']), (0, 0, 480, 320)), what + 'the page stands in the middle')
    picture, title, back = frame['children'][:3]
    check((picture['texture'], picture['color'][:3]) == (('texture/UI/menu/upgrade/upgrade_background_locale', [0.62, 0.42, 1.0]) if polished else
                                                       ('texture/UI/menu/options/options_screen_bg_locale', [1, 1, 1])), what + 'the picture of the Mods page')
    check(title['text'] == heading and title['style'] == 'Georgia Bold' and title['color'] == [1, 1, 1, 1] and title['h'] >= 20,
          what + 'the title: "%s" in %s, the button says "%s"' % (title['text'], title['style'], heading))
    look.letters_ok(lang if lang in buttons.LANGS else 'en', [title], what + 'the title')
    b = box(back)
    check(back['kind'] == 'Button' and near((b[2], b[3]), (240, 160)) and back['texture'].endswith(('back_button', 'blank_button_locale')), what + 'BACK in the corner')
    check(b[1] >= box(region)[3] and look.clear(title, back) and box(title)[1] >= box(region)[3], what + 'title, BACK and the field stand clear')
    check(inside(region, frame) and inside(view, region) and inside(bar, region) and box(view)[2] <= box(bar)[0] + 0.01, what + 'the field, the text in it, the bar beside it')
    check(region['color'][:3] == [0, 0, 0] and region['color'][3] >= 0.7 and not bar['touch'] and bar['color'] == [1, 1, 1, 1] and not page['sideways'], what + 'a dark field, a bar that only shows')
    check(page['scroll'] == 0 and near((box(view)[3],), (box(content)[3],)), what + 'it begins at the top')

    page_window = content['children'][0]
    parts = page_window['children']
    check(near((content['w'], content['h'], page_window['w'], page_window['h']), (view['w'], content['h'], view['w'], content['h'])), what + 'the width of the text')
    texts = [n for n in parts if n['kind'] == 'Text']
    shown = [(e[0], e[1]) for e in entries if e[0] != 'logo']
    check([t['text'] for t in texts] == note + [t for _, t in shown], what + 'every entry in its order')
    check(all(t['style'] == 'Debug Font' and t['options']['height'] >= 11.5 and not t['hidden'] for t in texts), what + 'the font that has the letters in every language')
    for i, (t, c) in enumerate(zip(texts, [GOLD, CREAM] + [COLORS[k] for k, _ in shown])):
        if not (near(t['color'][:3], c) and t['color'][3] == 1):
            check(False, what + 'the colour of text %d: %s' % (i, t['color']))
    for i, t in enumerate(texts):
        widest = max((look.natural('en', word, t['options']['height'], 'Debug Font') for word in t['text'].split()), default=0)
        check(widest <= t['options']['wrapping'] and t['options']['max_width'] >= t['options']['wrapping'], what + 'a word of text %d is wider than a line' % i)
        check(inside(t, content, 2), what + 'text %d stands in the field' % i)
    frames = [n for n in parts if n['kind'] == 'Window' and not n['texture']]
    logos = [n for n in parts if n['kind'] == 'Window' and n['texture']]
    gold, dark, fields = frames[0], frames[1], frames[2:]
    check(near(gold['color'][:3], GOLD) and inside(dark, gold, 1) and dark['color'][3] == 1 and gold['z'] < dark['z'] < texts[0]['z'], what + 'the frame of our note')
    check(all(inside(t, dark, 4) for t in texts[:2]) and not any(inside(t, gold) for t in texts[2:]), what + 'our note alone stands in its frame')
    check([(n['texture'], n['w'], n['h']) for n in logos] == [(t, w / 2, h / 2) for _, t, w, h in (e for e in entries if e[0] == 'logo')], what + 'the logos')
    for logo, field in zip(logos, fields):
        check(inside(logo, field, 4) and field['color'] == logo['color'] == [1, 1, 1, 1] and field['z'] < logo['z'], what + 'a logo on white')
    # from top to bottom, nothing over anything else
    blocks, rest_t, rest_l = [(gold, None)], texts[2:], list(fields)
    for e in entries:
        blocks.append((rest_l.pop(0), 'logo') if e[0] == 'logo' else (rest_t.pop(0), e[0]))
    for i, ((a, _), (b, kind)) in enumerate(zip(blocks, blocks[1:])):
        gap = box(a)[1] - box(b)[3]
        check(gap >= {'head': 14, 'subhead': 10}.get(kind, 3.9), what + '%.1f over entry %d, a %s' % (gap, i, kind))
    check(near((box(blocks[-1][0])[1] - box(content)[1],), (14,)) and content['h'] > 4 * view['h'], what + 'the text ends where the scrolling ends')
    tallest = max(t['h'] for t in texts)
    check(tallest * 4.5 <= 2048, what + 'a text of %.0f units is too tall for one picture at 1440 pixels' % tallest)
    return len(texts), content['h'], sum(t['w'] * t['h'] for t in texts) * PIXELS ** 2 / 1e6, tallest


def check_leaving(menu, what, url):
    g = menu.g
    fallback = [(url, 'landscape' if menu.mod == 'privacy-button' else 'any')]
    menu.open('en', 568.889, '0')
    before = len(g.live(menu.root))
    menu.tap()
    check(menu.page() is not None and menu.web() == [], what + 'a tap opens the window')
    button = g.back_button(menu.root)
    menu.tap(button)
    check(menu.page() is None and len(g.live(menu.root)) == before, what + 'BACK closes it, nothing is left')
    button.on_release(button)       # a second tap on the button that is gone
    g.settle(menu.root)
    check(not menu.back(), what + 'then the Back key belongs to the menu')

    menu.open('en', 568.889, '0')
    menu.tap()
    check(menu.back(2) and menu.page() is None and len(g.live(menu.root)) == before, what + 'Back closes only the window, also when one press arrives twice')
    menu.tap()
    check(menu.page() is not None, what + 'it opens again at once')
    g.settle(menu.root)             # the pause of the first press ends while the second window is open
    check(menu.back(2) and menu.page() is None, what + 'and Back closes it again')
    g.settle(menu.root)
    check(not menu.back(), what + 'the next press belongs to the menu')

    menu.open('en', 568.889, '0')
    menu.tap()
    menu.open('en', 568.889, '0')   # the menu was replaced while the window was open
    check(not menu.back(), what + 'a new menu has its Back key')

    for kind, after in (('Text', 0), ('ScrollView', 0), ('Scrollbar', 0), ('Text', 20)):
        menu.open('en', 568.889, '0')
        mend = g.breaks(kind, after)
        menu.tap()
        mend()
        check(menu.page() is None and menu.web() == fallback and len(g.live(menu.root)) == before, what + 'no %s after %d: the stored web page, nothing left' % (kind, after))
        check('broken ' + kind in (g.errors_of(menu.mod) or '') and g.GROUPS == 0, what + 'the error is kept, the resource groups are balanced')
        g.settle(menu.root)
        check(not menu.back(), what + 'no %s after %d: Back belongs to the menu' % (kind, after))
    name = 'aodd_%s_text' % pages.PAGES[menu.mod][1].split('_')[1]
    text, g[name] = g[name], None
    menu.open('en', 568.889, '0')
    menu.tap()
    check(menu.page() is None and menu.web() == fallback, what + 'no text: the stored web page')
    g[name] = text
    g.errors_of(menu.mod)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dump')
    args = ap.parse_args()
    dump = {}
    with tempfile.TemporaryDirectory(prefix='text-window-') as tmp:
        lines = pages.make_pages(tmp)
        for name, plan in (('test build', TEST_BUILD), ('alone', dict(want=list(pages.PAGES), unwant=['legal-capitals']))):
            lua = build(tmp, name, plan, lines)
            g = lua.globals()
            for mod in pages.PAGES:
                menu = Menu(lua, mod)
                note, entries = entries_of(lua, mod)
                for lang in buttons.LANGS + ('ru',):
                    for width in pages.WORLDS:
                        for polished in ('0', '1') if name == 'test build' else ('0',):
                            what = '%s, %s, %s, %.0f wide, polished %s: ' % (mod, name, lang, width, polished)
                            menu.open(lang, width, polished)
                            menu.tap()
                            page = menu.page()
                            check(page is not None and g.GROUPS == 0, what + 'the window opens')
                            if page is None:
                                continue
                            size = check_look(page, menu.word(), lang, width, polished == '1', note, entries, what)
                            if name == 'test build' and lang in ('en', 'ja') and 568 < width < 569:
                                dump['%s-%s-%s' % (mod, lang, polished)] = page['layer']
                print('%s, %s: %d texts, %.0f units high, about %.0f MB at 1080 pixels, the tallest text %.0f units' % ((mod, name) + size))
                check_leaving(menu, '%s, %s: ' % (mod, name), lines[mod][0])
    if args.dump:
        with open(args.dump, 'w', encoding='utf-8') as f:
            json.dump(dump, f)
    for module in (pages, look):        # their own checks on the way
        fails.extend(module.fails)
    print('%d checks, %d failed' % (checks, len(fails)))
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
