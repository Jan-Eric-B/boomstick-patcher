"""Tests of the mods loading-bars, text-fit and msaa, its Lua part (tools/mkluadiffs.py): the patched script parts run
on stand-ins for the engine, and the expected numbers are written down by hand.

Usage: python -I -B layout_fixes_test.py     (a Python with lupa, paths.py)
Exit code 1 if any case fails.

loading-bars   the whole patched loading_game.lua with the constants of the original and of each aspect mod, on five
               screens: the loading camera covers the display at the menu's scale, black sprite included
text-fit       the quote loop of the info and unlock windows (a text is lines x height high, measured on the device),
               the touch areas of Options, the colour of a text button after a press, and the width of the smithy
               label under the engine's scaling limit
msaa           the whole patched background_sgx.lua: every battle background tile that the engine would repeat (both
               sides a power of two) is set to clamp; the other pieces, the places and the sizes stay as in 1.1.1.
               The sprite_spawner of maingame.lua: the same for the walls in front (wall_mask_05 is 1024 x 128)
"""
import os, re, sys, tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools'))
import paths  # noqa: E402
paths.need('lupa', 'scripts')
from lupa import lua51  # noqa: E402
import aodd_tree  # noqa: E402

CONSTANTS = 'constants_yvkcw7pgvacbf5hgc4w2itjprkbqu2h7.lua'
fails = []
cases = 0


def check(ok, what):
    global cases
    cases += 1
    if not ok:
        fails.append(what)
        print('FAIL ' + what)


def read(tree, name):
    return open(os.path.join(tree, name), encoding='latin-1').read()


BASE = '''
function v2f(x, y) if y == nil then return {x = x.x, y = x.y} end return {x = x, y = y} end
function v3f(x, y, z) return {x = x, y = y, z = z} end
function colorf(r, g, b, a) return {r = r, g = g, b = b, a = a} end
function module() end
function print() end
pool = {get_v2f = v2f, get_v3f = v3f, get_colorf = colorf}
DeviceInfo = {get = function() return {query = function() return {x = SCREEN_W, y = SCREEN_H} end} end}
function require() return {spawn = function() end} end
function lstring(s) return s end
TextAlign, Anchor, InterpAction = {}, {}, {}
'''
LOADING = '''
local function actor(kind)
    local a = {kind = kind, actions = {}, spawned = {}}
    function a:spawn(k) local c = actor_new(k); table.insert(self.spawned, c); return c end
    function a:addAction(x) table.insert(self.actions, x) end
    return a
end
actor_new = actor
for _, n in ipairs({"OrthographicCamera", "ActorBase", "SpriteActor", "WindowGame"}) do _G[n] = function() return n end end
games = 0
engine = {m_default_language_used = true, m_root_game = {getNumOwned = function() return games end}}
engine.chunks = {pool = pool, util = {}, assets = {textures = {}, setTexture = function() end}}
engine.chunks.class = {new = function(t) return t end, spawner = function() end}
engine.platform = {constants = {main_menu_camera = main_menu_camera, loading_clear_color_on = loading_clear_color_on}}
engine.instance = engine
for _, n in ipairs({"LuaAction", "AlphaAction", "WaitFrameAction"}) do _G[n] = function() return n end end
'''


def loading(tree, constants):
    for w, h in ((3168, 1440), (2400, 1080), (2560, 1440), (2160, 1440), (2048, 1536)):
        lua = lua51.LuaRuntime()
        g = lua.globals()
        g.SCREEN_W, g.SCREEN_H = w, h
        lua.execute(BASE)
        lua.execute(read(constants, CONSTANTS))
        lua.execute(LOADING)
        lua.execute(read(tree, 'loading_game.lua'))
        lua.execute('win = actor_new("window"); game = {getWindow = function() return win end}\n'
                    'l = setmetatable({}, {__index = LuaLoadingGame}); l:created(game); cam = l.m_window_camera\n'
                    'bg = l.m_loading_actor.spawned[1]; menu = main_menu_camera.window')
        c, menu, what = g.cam, g.menu, '%s %dx%d' % (os.path.basename(constants), w, h)
        check((c.viewport_offset.x, c.viewport_offset.y, c.viewport_size.x, c.viewport_size.y) == (0, 0, w, h),
              '%s: the loading camera covers the display' % what)
        for axis in 'xy':
            check(abs(c.viewport_size[axis] / c.world_size[axis] - menu.viewport_size[axis] / menu.world_size[axis]) < 0.001,
                  '%s: scale of the menu, %s' % (what, axis))
            check(g.bg.size[axis] == c.world_size[axis] == g.win.size[axis], '%s: the black sprite fills the view, %s' % (what, axis))
        check(c.clear_color_on is False, '%s: the loading camera still does not clear (it is drawn over the menus)' % what)
        lua.execute('l.m_loading_actor.color = nil; games = 1; l:fadeIn(); later = l.m_loading_actor.color\n'
                    'games = 0; l:fadeIn(); first = l.m_loading_actor.color')
        check(g.later is None and g.first.a == 1, '%s: opaque at once on the first start only' % what)


# window, description lines, must-buy lines, quote lines -> expected quote height (window 266.7, icon 56.7 high)
QUOTES = [
    ('infowindow.lua', 2, 0, 5, 14), ('infowindow.lua', 2, 0, 8, 14), ('infowindow.lua', 4, 0, 5, 14),   # fit: unchanged
    ('infowindow.lua', 4, 0, 6, 12),     # fr catapults
    ('infowindow.lua', 3, 0, 7, 13),     # fr and de pit
    ('unlockedmenuwindow.lua', 2, 0, 8, 14),
    ('unlockedmenuwindow.lua', 4, 1, 6, 10),   # fr catapults with "must buy"
    ('unlockedmenuwindow.lua', 3, 1, 7, 11), ('unlockedmenuwindow.lua', 3, 1, 6, 12), ('unlockedmenuwindow.lua', 2, 1, 8, 11),
]


def quotes(tree):
    for name, desc, buy, quote, want in QUOTES:
        block = re.search(r'\t\t\tlocal flavor_label = .*?\t\t\tflavor_label\.anchor = [^\n]*\n', read(tree, name), re.S).group(0)
        lua = lua51.LuaRuntime()
        g = lua.globals()
        lua.execute(BASE)
        g.desc, g.buy, g.quote = desc, buy, quote
        lua.execute('''alive = 0
            util = {createMultiLineLabel = function(_, text, format)
                alive = alive + 1
                return {size = {y = quote * format[2]}, height = format[2], destroy = function() alive = alive - 1 end} end}
            self = {m_upgrade_window = {size = {y = 266.7}}}; unlocked_window = self.m_upgrade_window
            icon = {size = {y = 56.7}}; padding_size, border_height, border_width = 7, 21, 7
            flavor_font, flavor_font_size = "f", 14; quotations, quoted_flavor_text = "q", "q"
            description_label = {size = {y = desc * 18}}; aodd_above = (desc + buy) * 18\n''' + block + 'result = flavor_label')
        what = '%s: %d + %d lines, quote of %d' % (name, desc, buy, quote)
        check(g.result.height == want, '%s: quote height %s, expected %s' % (what, g.result.height, want))
        check(g.alive == 1, '%s: %s quotes left' % (what, g.alive))
        gap = 266.7 - 56.7 - 35 - 21 - (desc + buy) * 18 - quote * want
        check(gap > 3.9 or want == 10 and gap > 3, '%s: gap %.1f' % (what, gap))


def options(tree):
    text = read(tree, 'optionsmenuwindow.lua')
    block = re.search(r'    for _, aodd_text in ipairs\(text_button_controls\) do .*?\n    end\n', text, re.S).group(0)
    tops = [float(y) for y in re.findall(r'Anchor\.Anchor_BR, Anchor\.Anchor_R, pool\.get_v3f\(-10\.0, (-[\d.]+), 1\.0 \)', text)]
    check(tops == [-18.0, -64.0, -112.0, -160.0], 'Options: the four buttons stand where they stood: %s' % tops)
    for was in (25, 18):   # a long text is scaled down, and its button with it
        lua = lua51.LuaRuntime()
        lua.execute(BASE)
        lua.execute('button = {size = v2f(120, %d)}; label = {getOwner = function() return button end}\n'
                    'text_button_controls = {label}\n' % was + block)
        g = lua.globals()
        height, centre = g.button.size.y, g.button.size.y / 2 + g.label.anchor[3].y
        check(g.button.size.x == 120, 'Options: the width stays')
        check(centre == was / 2 + 15, 'Options: the text of %d stays where it was' % was)
        check(0 <= centre - was / 2 and centre + was / 2 <= height, 'Options: the touch area covers the text of %d' % was)
    check(all(a - b >= height for a, b in zip(tops, tops[1:])), 'Options: the touch areas do not overlap')


PRESS = '''
-- the engine copies a colour when it is set; pool.get_colorf hands out one shared table, as pool.lua does
local shared = {}
pool.get_colorf = function(r, g, b, a) shared.r, shared.g, shared.b, shared.a = r, g, b, a; return shared end
Text, Button = function() return "text" end, function() return "button" end
chunks = {assets = {setTexture = function() end}}
local function spawn() return setmetatable({spawn = spawn_it}, {__newindex = function(t, k, v)
    if k == "color" then t.own = colorf(v.r, v.g, v.b, v.a) else rawset(t, k, v) end end,
    __index = function(t, k) if k == "color" then return rawget(t, "own") end end}) end
spawn_it = spawn
'''


def pressed(tree):
    """A text button (Options outside English) has its colour again after each press, whatever colour the pool holds."""
    block = re.search(r'function createButtonWithTextAndTexture\(.*?\n\treturn button, label\nend\n', read(tree, 'util.lua'), re.S).group(0)
    lua = lua51.LuaRuntime()
    lua.execute(BASE + PRESS + block + '''
        button, label = createButtonWithTextAndTexture({spawn = spawn_it}, "t", {"f", 25, pool.get_colorf(1, 0.5, 0.25, 1)}, nil)
        seen = {}
        for i = 1, 3 do
            button.on_enter(button); table.insert(seen, label.color)
            pool.get_colorf(0, 0, 0, 1)   -- the window that opens draws its own texts
            button.on_exit(button); table.insert(seen, label.color)
        end''')
    for i, c in enumerate(lua.globals().seen.values()):
        want = (1, 0.5, 0.25, 1) if i % 2 else (0.7, 0.35, 0.175, 1)
        got = (c.r, c.g, c.b, c.a)
        check(all(abs(a - b) < 0.001 for a, b in zip(got, want)), 'text button, press %d: colour %s, expected %s' % (i // 2 + 1, got, want))


def smithy(tree):
    text = read(tree, 'maingamewindow.lua')
    width = float(re.search(r'1\.0\), ([\d.]+), TextAlign\.Right, -13\.0', text).group(1))
    limit = float(re.search(r'format\.localization_scaling_limit = ([\d.]+) -- the default', text).group(1))
    for lang, natural in (('fr', 128), ('de', 135), ('it', 145), ('es', 82), ('pt', 120)):   # width at height 18
        drawn = natural * max(limit, min(1.0, width / natural))   # calculateLocaleScale (libgame 0x4a9350)
        check(drawn <= 60.01, 'smithy %s: %.1f units wide' % (lang, drawn))


# the tiles that repeat unless told otherwise: the engine's rule is "both sides of the texture a power of two". The sprite
# of bg_part2_top_middle is 256 x 32 too, but its texture is 256 x 28, so the engine clamps it by itself.
REPEATING = {'bg_part%d_%s' % (p, n) for p in (1, 2) for n in ('bottom', 'middle', 'middle_alpha')}
BACKGROUND = '''
local mt = {}
local function v(x, y, z) return setmetatable({x = x, y = y, z = z}, mt) end
local function both(a, b, f) if type(b) == "number" then return v(f(a.x, b), f(a.y, b)) end return v(f(a.x, b.x), f(a.y, b.y)) end
mt.__mul = function(a, b) return both(a, b, function(i, k) return i * k end) end
mt.__div = function(a, b) return both(a, b, function(i, k) return i / k end) end
function v2f(x, y) return v(x, y) end
function v3f(x, y, z) return v(x, y, z) end
package = {seeall = function() end}; function module() end
Material = {default_opaque = "opaque"}; SpriteActor = function() return "sprite" end
TextureResource = {Filter_Nearest = "nearest", Wrap_ClampToEdge = "clamp", Wrap_Repeat = "repeat"}
sprites = {}
-- a sprite: the texture is a name when written and a resource when read, as in the engine
scene = {spawn = function()
    local own = {}
    local s = setmetatable({}, {__index = own, __newindex = function(_, k, value)
        if k == "texture" then value = {name = string.gsub(value, ".*/", "")} end
        own[k] = value end})
    table.insert(sprites, s)
    return s end}
game = {getScene = function() return scene end}
'''


def background(tree):
    """{tile: (x, y, width, height, filter, wrap)} of both map halves, at one texture pixel = half a unit."""
    lua = lua51.LuaRuntime()
    lua.execute(BACKGROUND)
    lua.execute(read(tree, 'background_sgx.lua'))
    lua.execute('for _, n in ipairs({"bg_part1", "bg_part2"}) do spawn(nil, nil, game, {size = v2f(1024, 512),\n'
                '    info = {location = v3f(0, 0, 0), texture = "?://texture/objects/world/" .. n}}) end')
    return {s.texture.name: (s.location.x, s.location.y, s.size.x, s.size.y, s.texture.filter, s.texture.wrap)
            for s in lua.globals().sprites.values()}


def tiles(tree, original):
    got, old = background(tree), background(original)
    power = {n for n, t in old.items() if all(int(2 * s) & (int(2 * s) - 1) == 0 for s in t[2:4])}
    check(power == REPEATING | {'bg_part2_top_middle'}, 'msaa: the tiles with power of two sides: %s' % sorted(power))
    for name in sorted(old):
        check(got[name][:5] == old[name][:5], 'msaa: %s keeps its place, size and filter' % name)
        want = 'clamp' if name in REPEATING else None
        check(got[name][5] == want, 'msaa: %s has wrap %s, expected %s' % (name, got[name][5], want))


def walls(tree):
    block = re.search(r'\tlocal sprite_spawner = function\(spawn_data\)\n.*?\n\tend\n', read(tree, 'maingame.lua'), re.S).group(0)
    lua = lua51.LuaRuntime()
    lua.execute(BACKGROUND + 'ActorBase = SpriteActor\n' + block.replace('local sprite_spawner', 'sprite_spawner', 1) + '''
        local spawn = scene.spawn
        scene.spawn = function(self, kind, info) local s = spawn(self, kind); s.texture = info.texture; return s end
        local info = {texture = "?://texture/objects/world/wall_mask_05"}
        wall = sprite_spawner({attrs = {}, size = v2f(512, 64), info = info})
        mesh = sprite_spawner({attrs = {mesh = "m"}, size = v2f(512, 64), info = info})''')
    wall, mesh = lua.globals().wall, lua.globals().mesh
    check((wall.size.x, wall.size.y, wall.texture.filter) == (512, 64, 'nearest'), 'msaa: a front wall keeps its size and filter')
    check(wall.texture.wrap == 'clamp', 'msaa: a front wall has wrap %s, expected clamp' % wall.texture.wrap)
    check(mesh.texture.wrap is None, 'msaa: a mesh piece keeps the wrap of the engine')


def main():
    with tempfile.TemporaryDirectory(prefix='aodd-layout-test-') as tmp:
        tree = aodd_tree.lua_tree(os.path.join(tmp, 'mods'), ['loading-bars', 'text-fit'])
        loading(tree, aodd_tree.lua_tree(os.path.join(tmp, 'original'), []))
        for mod in ('aspect', 'aspect-16x9', 'aspect-hybrid'):
            loading(tree, aodd_tree.lua_tree(os.path.join(tmp, mod), [mod]))
        quotes(tree)
        options(tree)
        pressed(tree)
        smithy(tree)
        msaa = aodd_tree.lua_tree(os.path.join(tmp, 'msaa'), ['msaa'])
        tiles(msaa, os.path.join(tmp, 'original'))
        walls(msaa)
    print('%d checks, %d failed' % (cases, len(fails)))
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
