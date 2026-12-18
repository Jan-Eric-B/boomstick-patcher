"""Offline checks of the mod trailer-look: the game's own scripts run with the patched diffs (Lua 5.1 via lupa), and the
pictures the converter makes (tools/trailer_look.py).

Usage (a Python with lupa, tools/paths.py): python -I -B check_trailer_look.py

Scripts, for the mod alone and inside the test build (tools/paths.py): with the switch off every engine call is the one of the build without the
mod; with it on, the number (value, place, movement), the padlocks, the bar, the banner and the book.
Pictures: the PNG reader on every row filter, the drawing of the letters, and with a DECODE the real pictures: what stays
untouched, the size the Lua asks for, the slots unused and found in all ten languages, and the refusal of a changed file.
"""
import os, pathlib, re, shutil, struct, subprocess, sys, tempfile, zlib

sys.path.insert(0, next(str(d / 'tools') for d in pathlib.Path(__file__).resolve().parents if (d / 'tools' / 'paths.py').is_file()))
import paths  # noqa: E402
paths.need('lupa', 'scripts')
from lupa import lua51  # noqa: E402
import aodd_tree  # noqa: E402
import engine_model  # noqa: E402
from paths import TEST_BUILD_ARGS  # noqa: E402
import old_sounds  # noqa: E402  (its reader of manifest.db)
import trailer_look as T  # noqa: E402

SRC, PATCHES = paths.SCRIPTS, paths.PATCHES
TOOL = os.path.join(paths.TOOLS, 'trailer_look.py')

MOD = 'trailer-look'
BANNER, BOOK = 'texture/UI/game/paused_locale', 'texture/UI/menu/upgrade/done_button'
RED_BOOK = 'texture/objects/units/evil_book_01'
UNITS = [('flying_book', 1), ('flying_book', 2), ('flying_book', 3), ('spear_skeleton', 1)]
fails = []


def check(ok, what):
    print('%s %s' % ('ok  ' if ok else 'FAIL', what))
    if not ok:
        fails.append(what)


# ---------------------------------------------------------------- scripts

MOCKS = r'''
-- every engine object writes what is done to it into one log, so two builds can be compared line by line
log, next_id = {}, 0
local function say(s) log[#log + 1] = s end
local function show(v)
    if type(v) == "function" then return "function" end
    if type(v) ~= "table" then return tostring(v) end
    if rawget(v, "__id") then return rawget(v, "__id") end
    local keys, out = {}, {}
    for k in pairs(v) do keys[#keys + 1] = k end
    table.sort(keys, function(a, b) return tostring(a) < tostring(b) end)
    for _, k in ipairs(keys) do out[#out + 1] = tostring(k) .. "=" .. show(v[k]) end
    return "{" .. table.concat(out, ",") .. "}"
end
local vec = {}
vec.__mul = function(a, b)
    local out = setmetatable({}, vec)
    for k, v in pairs(a) do out[k] = v * (type(b) == "number" and b or b[k]) end
    return out
end
vec.__add = function(a, b) local out = setmetatable({}, vec); for k, v in pairs(a) do out[k] = v + b[k] end return out end
function v2f(x, y) return setmetatable({x = x, y = y}, vec) end
function v3f(x, y, z) if type(x) == "table" then return v3f(x.x, x.y, 0) end return setmetatable({x = x, y = y, z = z}, vec) end
function colorf(r, g, b, a) return {r = r, g = g, b = b, a = a} end

TEXT_WRITE = {"style", "options", "text", "location"}      -- what the mod's Text may set (checked against the engine)
local text_write = {}
for _, k in ipairs(TEXT_WRITE) do text_write[k] = true end
objects = {}
function actor(kind, fields)
    next_id = next_id + 1
    local data = fields or {}
    local o = {__id = kind .. next_id, kind = kind, data = data, children = {}, actions = {}}
    objects[#objects + 1] = o
    return setmetatable(o, {
        __index = function(_, k)
            if k == "spawn" then
                return function(self, c) say(self.__id .. " spawns " .. c.__id); table.insert(self.children, c); c.parent = self; return c end
            elseif k == "addAction" then
                return function(self, a) say(self.__id .. " action " .. show(a)); table.insert(self.actions, a) end
            end
            return data[k]
        end,
        __newindex = function(self, k, v)
            if k ~= "parent" then
                if kind == "Text" and not text_write[k] then error("Text." .. k .. " is not bound", 2) end
                if kind == "Text" and k == "text" and not (type(v) == "table" and v.lstring) then error("lstring expected", 2) end
                say(self.__id .. "." .. k .. "=" .. show(v))
            end
            data[k] = v
        end})
end
for _, k in ipairs({"SpriteActor", "Window", "Text", "BasicSkeletonActor", "ActorBase"}) do _G[k] = function() return actor(k, {size = v2f(10, 10)}) end end
local function action(kind)
    return function(...) return {act = kind, args = {...}, parts = {}, addAction = function(self, a) table.insert(self.parts, a) end} end
end
for _, k in ipairs({"MoveOffsetAction", "ScaleAction", "ScaleOffsetAction", "AlphaAction", "DestroyAction", "SplitAction",
                    "SequenceAction", "LoopAction", "FiniteLoopAction", "SleepAction"}) do _G[k] = action(k) end
function LuaAction(t) return {act = "LuaAction", args = {t}} end
function lstring(s) return {lstring = s, arg = function(self, i, v) self[i] = v end} end
InterpAction = {Fall = "Fall", Smooth = "Smooth", Lerp = "Lerp"}
TextAlign = {Center = "Center"}
Anchor = setmetatable({}, {__index = function(_, k) return k end})
PartInventory = {WEAPON_EQUIP_SLOT = "weapon"}
PartManager = {PART_RENDER = "render"}
Resources = {get = function() return {addResourceGroup = function() end, removeResourceGroup = function() end} end}
print = function() end
function clampi(v, a, b) return math.max(a, math.min(b, v)) end
UserData = {instance = function() return {getTypeLevel = function() return 1 end} end}

on, broken = false, false
function aodd_mod_on(name) return name == "trailer-look" and on end

chunks = {pool = {get_v3f = v3f, get_v2f = v2f, get_colorf = colorf}, globals = {max_selected_units = 5}}
engine = {instance = {chunks = chunks, m_default_language_used = true, platform = {constants = {}}}}
local function index(part) return function(object) return {get = function() return object and object[part] end} end end
PartInventoryIndex, PartWeaponIndex, PartRenderIndex = index("inventory"), index("weapon"), index("render")

-- one script file in a module table of its own
function load_module(name, source)
    local m = setmetatable({}, {__index = _G})
    chunks[name] = m
    local f = assert(loadstring(source, "@" .. name .. ".lua"))
    m.module = function() end
    setfenv(f, m)
    f()
    return m
end

-- a unit with a weapon, as the game makes it, and a buff by a flute or drummer skeleton
function buff(source, label, level)
    log, next_id, objects = {}, 0, {}
    local weapon_name = chunks.units[label].weapon
    local weapon_object = {get = function() return {label = weapon_name} end}
    local bonus = {}
    local item = {getObjectIndex = function() return setmetatable({weapon = {setDamageBuff = function(_, f) bonus.factor = f end}}, {__index = weapon_object}) end}
    local render = broken and {} or {render_actor = actor("unit")}
    local index_ = {inventory = {getEquippedItemAtSlot = function() return {get = function() return item end} end}, render = render}
    local target = {label = label, getObjectIndex = function() return index_ end, getLevel = function() return level end}
    local class = chunks.torch_sword_boy.LuaTorchSwordboy
    local self = setmetatable({owner = {label = source, getObjectIndex = function() return {} end}}, {__index = class})
    local ok, err = pcall(class.fluteSkeleton, self, target)
    return ok, err, render.render_actor, bonus.factor, table.concat(log, "\n")
end

-- the parts of other functions, cut out of the script and run as they are
function run_piece(source, locals)
    log, next_id, objects = {}, 0, {}
    local env = setmetatable(locals, {__index = _G})
    local f = assert(loadstring(source, "@piece"))
    setfenv(f, env)
    f()
    return table.concat(log, "\n")
end
'''


def text_of(tree, name):
    with open(os.path.join(tree, name), encoding='latin-1') as f:
        return f.read()


def cut(text, first, last):
    a = text.index(first)
    return text[a:text.index(last, a) + len(last)]


def runtime(tree):
    """The scripts of one build: data, textures, the skeleton script whole, the other places as pieces."""
    lua = lua51.LuaRuntime(unpack_returned_tuples=True)
    lua.execute(MOCKS)
    g = lua.globals()
    g.chunks['class'] = lua.eval('{inherit = function() return function(t) t.super = {} return t end end, gameObjectBinder = function() end,'
                                 ' new = function(t) return t end, spawner = function() end}')
    g.chunks.baseunit = lua.eval('{LuaBaseUnit = {}}')
    for name in ('textures', 'units', 'weapons', 'ammo'):
        g.load_module(name, text_of(tree, name + '.lua'))
    assets = text_of(tree, 'assets.lua')
    g.load_module('assets', assets[:assets.index('-- Menus\n')])
    util = text_of(tree, 'util.lua')
    g.load_module('util', 'local engine = engine.instance\nlocal assets = engine.chunks.assets\nlocal pool = engine.chunks.pool\n'
                  + ''.join(cut(util, 'function %s(' % f, '\nend\n') for f in ('setLocaleTexture', 'splitString', 'fileHasExtension', 'loadObjectRenderDataFromStats'))
                  + 'function createButtonWithTexture(p, t) local b = p:spawn(Window()); assets.setTexture(b, t); return b end\n'
                    'function playRandomSoundFromTable() end\nfunction createText() end\n')
    load = text_of(tree, 'load.lua')
    load = load[:load.index('local function loadMovementPart')]
    g.load_module('load', load.replace('local function loadRenderPart', 'function loadRenderPart'))
    g.chunks.achievements = lua.table()
    g.load_module('torch_sword_boy', text_of(tree, 'torch_sword_boy.lua'))
    return lua, g


def scenes(tree, on):
    """What the changed places do in this build: {scene: log}, and the runtime."""
    lua, g = runtime(tree)
    g.on = on
    out = {}
    for label in ('sword_skeleton', 'spear_skeleton', 'crossbow_skeleton', 'shield_skeleton', 'witch'):
        ok, err, _, factor, log = g.buff('flute_skeleton', label, 1)
        out['buff ' + label] = '%s %s %s\n%s' % (ok, err, round(factor or 0, 4), log)
    select = text_of(tree, 'selectunitwindow.lua')
    a = select.index('\tdo -- Load selected units') if '\tdo -- Load selected units' in select else len(select)
    start = select.rindex('\t-- aodd v4 mod trailer-look' if 'aodd_empty' in select else '\tfor i=1,globals.max_selected_units', 0, a)
    piece = lua.eval('function(s) return run_piece(s, {assets = chunks.assets, util = chunks.util, globals = chunks.globals, pool = chunks.pool,'
                     ' self = {m_container_window = actor("container")}}) end')
    out['chosen troops'] = piece(select[start:select.index('\tend\n', start) + 5])
    window = text_of(tree, 'maingamewindow.lua')
    piece = lua.eval('function(s) return run_piece(s, {assets = chunks.assets, pool = chunks.pool, self = {m_enemy_progress_bar = actor("bar"),'
                     ' m_enemy_progress_bar_container = actor("back")}}) end')
    out['wave bar'] = piece(cut(window, '\t\tself.m_enemy_progress_bar_container.anchor =', 'pool.get_v3f(0.0, 1.0, 1.0)\n'))
    g.load_module('maingamewindow', 'local engine = engine.instance\nlocal chunks = engine.chunks\nlocal assets = chunks.assets\n'
                  'local util = chunks.util\nlocal pool = chunks.pool\nassets.sounds = {}\nLuaMainGameWindow = {}\n'
                  + cut(window, 'function LuaMainGameWindow:showWavePushEffect', '\nend\n'))
    push = lua.eval('function(english) engine.instance.m_default_language_used = english\n log, next_id = {}, 0\n'
                    'local self = {m_main_game = {lua = {}}, owner = actor("window"), m_danger_icons = {actor("icon")}}\n'
                    'chunks.maingamewindow.LuaMainGameWindow.showWavePushEffect(self, 1)\n return table.concat(log, "\\n") end')
    out['banner, painted'], out['banner, typed'] = push(True), push(False)
    render = lua.eval('function(label, level) log, next_id = {}, 0\n local scene = actor("scene")\n'
                      'local part = {setRenderActor = function() end}\n'
                      'rawset(_G, "scene_", scene)\n'
                      'local obj = {getGame = function() return {getScene = function() return scene end} end, addPart = function() return {get = function() return part end} end}\n'
                      'BasicSkeletonActor = function() return actor("BasicSkeletonActor", {enableExtraZOffset = function() end, setSkeleton = function() end, attach = function() end}) end\n'
                      'chunks.load.loadRenderPart({get = function() return obj end}, chunks.units[label], chunks.units[label].level_stat[level])\n'
                      'return table.concat(log, "\\n") end')
    preview = lua.eval('function(label, level) log, next_id = {}, 0\n'
                       'chunks.util.loadObjectRenderDataFromStats(actor("window"), "units", label, level)\n'
                       'return table.concat(log, "\\n") end')
    for label, level in UNITS:    # after render: it makes the skeleton actor both use
        out['%s level %d' % (label, level)] = render(label, level)
        out['preview of %s level %d' % (label, level)] = preview(label, level)
    return out, lua, g


def number_checks(lua, g):
    """The trailer shows +1 over swords, +3 over spears, +5 over crossbows and +13 over the second spear level."""
    for source, label, level, want in (
            ('flute_skeleton', 'sword_skeleton', 1, '+1'), ('flute_skeleton', 'spear_skeleton', 1, '+3'),
            ('flute_skeleton', 'crossbow_skeleton', 1, '+5'), ('flute_skeleton', 'spear_skeleton', 3, '+13'),
            ('drummer_skeleton', 'drummer_skeleton', 1, '+2'), ('flute_skeleton', 'witch', 1, '+5'),
            ('flute_skeleton', 'shield_skeleton', 1, None), ('flute_skeleton', 'flying_book', 1, None)):
        ok, err, unit, factor, _ = g.buff(source, label, level)
        texts = [c for c in unit.children.values() if c.kind == 'Text']
        got = texts[0].data.text[1] if texts else None
        check(ok and got == want and len(list(unit.children)) == (1 if want else 0) and factor > 1,
              'on: %s beside %s, level %d: %s and no sword%s' % (label, source, level, got, '' if ok else ': %s' % err))
    _, _, unit, _, _ = g.buff('flute_skeleton', 'spear_skeleton', 1)
    t = unit.children[1]
    acts = list(t.actions.values())
    check([a.act for a in acts] == ['MoveOffsetAction', 'SplitAction', 'DestroyAction'] and acts[0].args[3].y == 100
          and [p.act for p in acts[1].parts.values()] == ['AlphaAction', 'SequenceAction']
          and [p.args[3].x for p in acts[1].parts[2].parts.values()] == [2, 1],
          'on: the number rises 100 units, then grows to twice its size while it fades, then it is gone')
    c = t.data.options.font_color
    check((c.r, c.g, c.b, c.a) == (1, 0, 0, 1) and t.data.options.height == 20, 'on: red, as high as in the script of Backflip')
    g.broken = True
    ok, _, _, factor, _ = g.buff('flute_skeleton', 'spear_skeleton', 1)
    g.broken = False
    check(factor > 1, 'on: an error in the number leaves the stronger weapon')


def script_checks(tmp):
    faults = engine_model.declared_faults({'Text': {'read': ['addAction'], 'write': ['style', 'options', 'text', 'location']}})
    check(not faults, 'the Text of the mock has bound members only %s' % faults)
    whole = aodd_tree.planned_lua_mods(TEST_BUILD_ARGS)
    check(MOD in whole, 'the test build holds the mod')
    for name, mods in (('alone', [MOD]), ('in the test build', whole)):
        with_, without = os.path.join(tmp, 'with'), os.path.join(tmp, 'without')
        for tree, list_ in ((with_, mods), (without, [m for m in mods if m != MOD])):
            aodd_tree.lua_tree(tree, list_, skip_missing=True)
        base, _, _ = scenes(without, False)
        off, _, _ = scenes(with_, False)
        for k in base:
            check(len(base[k]) > 80 and not base[k].startswith('False') and off[k] == base[k], '%s, off: %s as without the mod' % (name, k))
        on, lua, g = scenes(with_, True)
        same = sorted(k for k in base if on[k] == base[k])
        check(same == ['banner, typed', 'flying_book level 2', 'preview of flying_book level 2',
                       'preview of spear_skeleton level 1', 'spear_skeleton level 1'],
              '%s, on: unchanged are only the typed banner, the grey book and other units: %s' % (name, same))
        check(on['chosen troops'].count('units/locked_icon') == 5 and 'icon_blank' not in on['chosen troops'],
              '%s, on: five padlocks' % name)
        check('builtin://white' in on['wave bar'].split('texture=')[-1] and 'color={a=1,b=1,g=0.427,r=0.835}' in on['wave bar'],
              '%s, on: the bar is one plain purple' % name)
        check('?://' + BANNER in on['banner, painted'] and 'size={x=277.5,y=82.5}' in on['banner, painted']
              and 'danger_popup' not in on['banner, painted'], '%s, on: the new banner, in the scale of the old one' % name)
        check('danger_popup_locale' in on['banner, typed'], '%s, on: the typed banner stays in other languages' % name)
        for where in ('', 'preview of '):
            check(all('?://' + BOOK in on['%sflying_book level %d' % (where, n)] for n in (1, 3)),
                  '%s, on: the red books are golden%s' % (name, where and ' in the preview of the coming enemies'))
        drawn = lambda scene: re.findall(r'\.texture=(\S+)', scene)
        for state, seen in (('off', off), ('on', on)):
            check(all(drawn(seen['%s level %d' % u]) and drawn(seen['%s level %d' % u])[0] == drawn(seen['preview of %s level %d' % u])[0]
                      for u in UNITS), '%s, %s: the preview shows the same picture as the battle' % (name, state))
        number_checks(lua, g)
        for tree in (with_, without):
            shutil.rmtree(tree)


# ---------------------------------------------------------------- pictures

def png(w, h, rows, filters):
    """A picture written with the given row filters, by the rules of the PNG standard, apart from the tool's own code."""
    raw, prev = b'', bytes(4 * w)
    for y in range(h):
        row, kind, line = rows[y], filters[y % len(filters)], bytearray()
        for x in range(4 * w):
            a, b, c = row[x - 4] if x > 3 else 0, prev[x], prev[x - 4] if x > 3 else 0
            p = a + b - c
            paeth = min((abs(p - a), 0, a), (abs(p - b), 1, b), (abs(p - c), 2, c))[2]
            line.append(row[x] - (0, a, b, (a + b) // 2, paeth)[kind] & 255)
        raw, prev = raw + bytes([kind]) + bytes(line), row
    part = lambda k, d: struct.pack('>I', len(d)) + k + d + struct.pack('>I', zlib.crc32(k + d))
    return (b'\x89PNG\r\n\x1a\n' + part(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 6, 0, 0, 0)) + part(b'tEXt', b'a\0b')
            + part(b'IDAT', zlib.compress(raw)) + part(b'IEND', b''))


def logical_names(db):
    """{(quality, language): {path in the game: file name}} of a manifest.db"""
    ms = old_sounds.messages(open(db, 'rb').read())
    strings = lambda fields, n: {old_sounds.kv(v)[1]: old_sounds.kv(v)[2].decode() for f, t, v in fields if f == n}
    top, out = strings(old_sounds.fields(ms[0]), 3), {}
    for head, body in zip(ms[1::2], ms[2::2]):
        fields = old_sounds.fields(body)
        names = {**top, **strings(fields, 1)}
        out[tuple(v.decode() for _, _, v in old_sounds.fields(head))] = {
            names[old_sounds.kv(v)[1]]: names[old_sounds.kv(v)[2]] for f, t, v in fields if f == 4}
    return out


def converter(assets, table, out):
    return subprocess.run([sys.executable, '-I', '-B', TOOL, '--ipa', '-', '--assets', assets, '--tested', table, '--out', out],
                          capture_output=True, text=True)


def picture_checks(tmp, dec):
    rows = [bytes((x * 37 + y * 91 + x * y * 5) & 255 for x in range(4 * 7)) for y in range(10)]
    data = png(7, 10, rows, (0, 1, 2, 3, 4))
    check(T.read_png(data) == (7, 10, bytearray(b''.join(rows))), 'PNG: every row filter is read')
    check(T.read_png(T.write_png(*T.read_png(data))) == T.read_png(data), 'PNG: what is written reads back the same')
    gold = T.book((2, 1, bytearray([200, 45, 21, 255, 0, 0, 0, 9])))[2]
    check(gold[0] > gold[1] > gold[2] and gold[3] == 255 and bytes(gold[4:]) == b'\0\0\0\x09', 'book: red becomes gold, black and alpha stay')
    for name, path, holes in (('U', T.U, 0), ('A', T.A, 1)):
        cover = {}
        T.paint(cover, path)
        check(max(cover.values()) <= 1.0001 and len(T.outline(path)) == holes + 1, '%s: drawn once, %d hole' % (name, holes))
    if not dec:
        paths.left_out('the converter on the real pictures', 'decode')
        return
    folder, table = os.path.join(dec, *T.TARGET.split('/')), os.path.join(PATCHES, 'gen', MOD + '.tsv')
    out = os.path.join(tmp, 'out')
    r = converter(folder, table, out)
    check(r.returncode == 0, 'the converter runs on the decode: %s' % r.stdout.split('\n')[:2] + r.stderr)
    files, made = T.read_files(table, folder), os.path.join(out, *T.TARGET.split('/'))
    check(sorted(os.listdir(made)) == sorted([f['slot'][0] for f in files.values()] + ['manifest.db']),
          'it writes the two slots and manifest.db, nothing else')
    read = lambda name: T.read_png(open(os.path.join(made, name), 'rb').read())
    w0, h0, old = T.read_png(files['banner']['source'][1])
    w, h, new = read(files['banner']['slot'][0])
    check((w, h) == (592, 176) and w - w0 == T.LEFT, 'banner: %d x %d, the size the Lua asks for' % (w, h))
    def at(px, width, x, y):
        i = (y * width + x) * 4
        return bytes(px[i:i + 4]) if px[i + 3] else bytes(4)    # the colour of an empty pixel does not count

    check(all(at(new, w, x + T.LEFT, y) == at(old, w0, x, y) for y in range(h) for x in range(252, w0)),
          'banner: skull and HORDE are the source, pixel by pixel')
    check(all(at(new, w, x + T.LEFT, y)[:3] == at(old, w0, x, y)[:3] for y in range(h) for x in range(w0)
              if not T.ROWS[0] <= y < T.ROWS[1] and at(old, w0, x, y)[3]), 'banner: INCOMING is the source')
    edge = max([at(new, w, x, y)[3] for x in range(w) for y in (0, h - 1)] + [at(new, w, x, y)[3] for x in (0, w - 1) for y in range(h)])
    check(edge <= 4, 'banner: the black ends before the edge of the picture (alpha at most %d of 255)' % edge)
    red = [x for x in range(w) if any(at(new, w, x, y)[0] > 127 and at(new, w, x, y)[1] < 40 for y in range(*T.ROWS))]
    check(red[0] in (25, 26, 27) and red[-1] == 540 + T.LEFT, 'banner: UNDEAD HORDE from column %d to %d' % (red[0], red[-1]))
    _, _, red_book = T.read_png(files['book']['source'][1])
    bw, bh, gold_book = read(files['book']['slot'][0])
    check((bw, bh) == (276, 600) and gold_book[3::4] == red_book[3::4], 'book: size and outline of the red one')

    # the slots: no script but ours names them, and every language of the high set finds the replaced file there
    scripts = {f: text_of(SRC, f) for f in os.listdir(SRC) if f.endswith('.lua')}
    diffs = {f: text_of(os.path.join(PATCHES, 'lua'), f) for f in os.listdir(os.path.join(PATCHES, 'lua')) if f != MOD + '.diff'}
    users = [f for f, t in {**scripts, **diffs}.items() if 'paused_locale' in t or 'upgrade/done_button' in t]
    check(not users, 'no script of the game and no other mod names a slot %s' % users)
    langs = {BANNER: set(), BOOK: set()}
    for (quality, lang), names in logical_names(os.path.join(folder, 'manifest.db')).items():
        for path, picture in ((BANNER, 'banner'), (BOOK, 'book')):
            if quality == 'high-quality' and files[picture]['slot'][0] in text_of(folder, names[path + '.texture']):
                langs[path].add(lang)
    check(all(len(v) == 10 for v in langs.values()), 'the two names lead to the slots in all ten languages')

    # a sheet of poses needs its cells: the engine looks for TEXTURE.animation beside TEXTURE.texture, under the same name
    before, after = (logical_names(os.path.join(d, 'manifest.db')) for d in (folder, made))
    cells = lambda names, path: names.get(path + '.animation')
    for slot, source in ((BANNER, 'texture/UI/game/danger_popup'), (BOOK, RED_BOOK)):
        check(all(cells(names, slot) == cells(names, source) for names in after.values()),
              '%s has the cells of the picture it is made from (%s)' % (slot, cells(after['high-quality', 'en'], source)))
    check(len(after) == 20 and all({k: v for k, v in after[n].items() if k != BOOK + '.animation'} == before[n] for n in before),
          'every other name leads to its file as before, in all 20 variants')

    bad = os.path.join(tmp, 'changed')
    os.makedirs(bad)
    for f in files.values():
        for name, data in f.values():
            with open(os.path.join(bad, name), 'wb') as h_:
                h_.write(data + (b' ' if name == files['banner']['source'][0] else b''))
    shutil.copy(os.path.join(folder, 'manifest.db'), bad)
    r = converter(bad, table, os.path.join(tmp, 'out2'))
    check(r.returncode != 0 and 'not the file of the original' in r.stderr and not os.path.exists(os.path.join(tmp, 'out2')),
          'a changed source stops the build before anything is written')


def main():
    tmp = tempfile.mkdtemp(prefix='trailer-look-')
    try:
        script_checks(tmp)
        picture_checks(tmp, paths.DECODE if paths.have('decode') else None)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print('%d failed' % len(fails))
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
