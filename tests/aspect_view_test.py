"""Tests of the view of the three aspect mods: which part of the display a camera draws
into (viewport, pixels) and how much of the world it shows (world units), on real screen sizes.

Usage: python -I -B aspect_view_test.py [LUA_DIFF_DIR]
  (a Python with lupa, paths.py; LUA_DIFF_DIR default: patches/lua)
Exit code 1 if any case fails.

The game's own constants file and the camera bounds block of maingame.lua run with the mod's shipped diff applied;
the only stand-ins are v2f, colorf, require and the display size. The expected numbers are written down by hand and
do not come from the generator (tools/mkluadiffs.py). How they follow from the aim of the mods:
  - the world is always 320 units high and the picture is not stretched, so one world unit is height / 320 pixels
    and a full-width world is 320 x width / height units wide: 3168x1440 is 11:5, 320 x 11 / 5 = 704.
  - menus (and the battle of aspect-16x9) show at most 16:9, 320 x 16 / 9 = 568.89 units, in the middle of the
    display: 1440 pixels high and 16:9 is 2560 wide, so 3168 leaves 608, 304 on each side.
  - a screen narrower than 3:2 keeps the original: 480 x 320 units on the whole display.
Besides the table, each drawn view is checked for: same pixels per unit in both directions (no stretch), equal bars
left and right (one pixel apart at most), nothing outside the display. The battle camera must stop where the
original view of 480 units stopped, on every screen: the map's path ends 240 units inside the art.
"""
import os, sys, tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools'))
import paths  # noqa: E402
paths.need('lupa', 'scripts')
from lupa import lua51  # noqa: E402
import aodd_tree  # noqa: E402

DIFFS = sys.argv[1] if len(sys.argv) > 1 else aodd_tree.LUA_DIFFS
CONSTANTS = 'constants_yvkcw7pgvacbf5hgc4w2itjprkbqu2h7.lua'   # the Android variant (the game has one for each platform)

# screen: (what it is, full view, view of at most 16:9); a view is (world width, viewport x, viewport width)
SCREENS = {
    (3168, 1440): ('a phone of 19.8:9', (704.0, 0, 3168), (568.889, 304, 2560)),
    (3120, 1440): ('a phone of 19.5:9', (693.333, 0, 3120), (568.889, 280, 2560)),
    (3440, 1440): ('21.5:9', (764.444, 0, 3440), (568.889, 440, 2560)),
    (2400, 1080): ('20:9', (711.111, 0, 2400), (568.889, 240, 1920)),
    (2301, 1080): ('odd number of spare pixels', (681.778, 0, 2301), (568.889, 190, 1920)),
    (2560, 1440): ('16:9', (568.889, 0, 2560), (568.889, 0, 2560)),
    (1920, 1200): ('16:10 tablet', (512.0, 0, 1920), (512.0, 0, 1920)),
    (2160, 1440): ('3:2, the shape of the original', (480.0, 0, 2160), (480.0, 0, 2160)),
    (2048, 1536): ('4:3 tablet, original stretch', (480.0, 0, 2048), (480.0, 0, 2048)),
}
# mod: does the battle / do the menus fill a wide display (full) or stop at 16:9 (wide)
MODS = {'aspect': ('full', 'full'), 'aspect-16x9': ('wide', 'wide'), 'aspect-hybrid': ('full', 'wide')}
PATH_START, PATH_END = 300.0, 1755.85   # camera path; the end is the map's, the start any value far from it

SETUP = '''
function v2f(x, y) if y == nil then return {x = x.x, y = x.y} end return {x = x, y = y} end
function colorf(...) return {...} end
function module() end
DeviceInfo = {get = function() return {query = function(_, key)
    assert(key == "display.size"); return {x = SCREEN_W, y = SCREEN_H} end} end}
function require(name) return {spawn = function() end} end
local art = {castle_front_background = {size = v2f(568, 320)}, castle_front_mask = {size = v2f(568 * 0.473, 320 * 0.54)}}
engine = {instance = {chunks = {assets = {textures = art}}}}
function art_after_overrides()
    if main_menu_overrides then main_menu_overrides() end
    local a, m = art.castle_front_background.size, art.castle_front_mask.size
    return a.x, a.y, m.x, m.y
end
'''
fails = []


def check(ok, what):
    if not ok:
        fails.append(what)
        print('FAIL ' + what)


def near(a, b, tolerance=0.001):
    return abs(a - b) <= tolerance


def bounds_block(text):
    """the block of LuaMainGame:setupMapData that sets min_camera_x and max_camera_x"""
    a = text.index('\t-- Camera Bounds\n')
    b = text.index('\n\tend\n', a) + len('\n\tend\n')
    return text[a:b]


def run(constants, bounds, w, h):
    """the game's constants for a display of w x h: (cameras, widescreen, min_camera_x, max_camera_x)"""
    lua = lua51.LuaRuntime(unpack_returned_tuples=True)
    g = lua.globals()
    g.SCREEN_W, g.SCREEN_H, g.PATH_START, g.PATH_END = w, h, PATH_START, PATH_END
    lua.execute(SETUP)
    lua.execute(constants)
    lua.execute('constants = {game_camera = game_camera}\n'
                'local map = {getCameraPath = function() return {values = {{x = PATH_START}, {x = PATH_END}}} end}\n'
                + bounds)
    return g


def check_view(name, cam, w, h, expected):
    world_w, x, width = expected
    vo, vs, ws, ss = cam.viewport_offset, cam.viewport_size, cam.world_size, cam.screen_size
    check(near(ws.x, world_w) and ws.y == 320, '%s: world %.3f x %.3f, expected %.3f x 320' % (name, ws.x, ws.y, world_w))
    check((vo.x, vo.y, vs.x, vs.y) == (x, 0, width, h), '%s: viewport at %s,%s size %s x %s, expected %s,0 size %s x %s' % (
        name, vo.x, vo.y, vs.x, vs.y, x, width, h))
    check((ss.x, ss.y) == (w, h), '%s: screen_size %s x %s' % (name, ss.x, ss.y))
    left, right = vo.x, w - vo.x - vs.x
    check(left >= 0 and right >= 0 and abs(left - right) <= 1, '%s: bars of %s and %s pixels' % (name, left, right))
    if 2 * w >= 3 * h:   # half a pixel of rounding in the width
        check(near(vs.x / ws.x, h / 320.0, 0.5 / ws.x + 1e-9), '%s: stretched, %.4f against %.4f pixels per unit' % (
            name, vs.x / ws.x, h / 320.0))


def check_menu_art(name, g):
    """The castle art (568 x 320 units, assets.lua) is fixed to the left edge of the select screens and the window
    behind it is white: what the art leaves free of the menu world shows as a white strip (display.md). After
    main_menu_overrides, which the game calls before the main menu, it must cover the world in its own shape."""
    art = g.art_after_overrides()
    world = g.main_menu_camera.window.world_size.x
    check(art[0] >= world - 1e-6, '%s: the menu art is %.3f wide, the menu world %.3f' % (name, art[0], world))
    check(near(art[0] / art[1], 1.775), '%s: the menu art is stretched, %.3f x %.3f' % (name, art[0], art[1]))
    check(near(art[2], art[0] * 0.473) and near(art[3], art[1] * 0.54), '%s: the gate mask does not follow the art' % name)


def main():
    cases = 0
    with tempfile.TemporaryDirectory(prefix='aodd-aspect-test-') as tmp:
        for mod, (battle, menus) in MODS.items():
            tree = aodd_tree.lua_tree(os.path.join(tmp, mod), [mod], diff_dir=DIFFS)
            constants = open(os.path.join(tree, CONSTANTS), encoding='latin-1').read()
            bounds = bounds_block(open(os.path.join(tree, 'maingame.lua'), encoding='latin-1').read())
            for (w, h), (what, full, wide) in SCREENS.items():
                before = len(fails)
                g = run(constants, bounds, w, h)
                view = {'full': full, 'wide': wide}
                for table, kind in (('game_camera', battle), ('main_menu_camera', menus)):
                    for part in ('scene', 'window'):
                        check_view('%s %dx%d %s.%s' % (mod, w, h, table, part), g[table][part], w, h, view[kind])
                check_menu_art('%s %dx%d' % (mod, w, h), g)
                world = view[battle][0]
                left, right = g.min_camera_x - world / 2, g.max_camera_x + world / 2
                check(near(left, PATH_START - 240) and near(right, 1995.85), '%s %dx%d: the battle shows x %.2f to %.2f, '
                      'expected %.2f to 1995.85' % (mod, w, h, left, right, PATH_START - 240))
                # the upgrade screen's layout of the iPhone 5: from 16:10 on (8:5)
                check(g.widescreen == (5 * w >= 8 * h), '%s %dx%d: widescreen is %s' % (mod, w, h, g.widescreen))
                cases += 1
                if len(fails) == before:
                    print('ok   %s %dx%d (%s)' % (mod, w, h, what))
    print('%d screens, %d failed checks' % (cases, len(fails)))
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
