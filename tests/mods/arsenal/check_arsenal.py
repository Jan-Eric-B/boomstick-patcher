"""Offline check of the arsenal mod: applies patches/lua/arsenal.diff to a scratch copy of lua-1.1.1, loads
the real units/weapons/ammo/load/explosive_arrow_ammo/infowindow modules in Lua 5.1 (lupa) with small mocks,
and checks what the game will read: per-level weapon and ammo, shop dps, ammo levels that exist, the shop
note, Torch-boy's "flaming_" lookup. Then writes the balance table: balance.tsv beside this script, or the
file given with --balance PATH (a check run can then leave the checked-in table untouched).

Shop note through the real info window: LuaInfoWindow:setNameAndChunkName (the patched infowindow.lua, the
seam where the hook's arguments are passed) is opened for archer and catapults; the note must be one child of
the upgrade window with the expected text, and the UPGRADE button must still be spawned after it. A note
function that raises must cost only the note (pcall), never the button.

Mocks: engine objects are strict. Each offers only the members listed for its class, and any other read or
write raises, as the engine's bindings do ("attempted to access non-readable property"). Every member listed
is in the engine table lua-bindings.tsv or used on that class by Backflip's live code (load.lua's unit build,
infowindow.lua, util.lua); see the comment at each list. A mock that offers more than the device proves
nothing (MainGame.createEffect in a mock hid a device bug). Lua modules of the game (pool, assets, class) are
plain stand-ins.

Run-time switch (Mods page): a stub aodd_mod_on("arsenal") returns the global arsenal_on. Switch on: the
checks above. Switch off: every level read of the extended tables equals pristine 1.1.1 (loaded side by side
in a second Lua state), no shop note, and a saved level 12 archer / level 6 catapults is built (load.unit,
the battle's path) as level 10 / 5 with the 1.1.1 weapon; its price still reads the bought level.

Usage (a Python with lupa, tools/paths.py): python -I -B check_arsenal.py [--balance PATH]
"""
import argparse, os, pathlib, shutil, sys, tempfile

sys.path.insert(0, next(str(d / 'tools') for d in pathlib.Path(__file__).resolve().parents if (d / 'tools' / 'paths.py').is_file()))
import paths  # noqa: E402
paths.need('lupa', 'scripts')
from lupa.lua51 import LuaRuntime  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = paths.SCRIPTS
DIFF = os.path.join(paths.PATCHES, 'lua', 'arsenal.diff')
import aodd_tree  # noqa: E402
import engine_model  # noqa: E402
FILES = ['util.lua', 'units.lua', 'weapons.lua', 'ammo.lua', 'load.lua', 'explosive_arrow_ammo.lua', 'waves.lua',
         'infowindow.lua']
# the tables the mod extends: name -> (data file, 1.1.1 level count)
EXTENDED = {'archer': ('units', 10), 'catapults': ('units', 5), 'explosive_bow': ('weapons', 10),
            'catapults_weapon': ('weapons', 5), 'explosive_arrows': ('ammo', 8), 'explosive_rocks': ('ammo', 5)}


def load_lua(folder):
    lua = LuaRuntime()
    lua.execute(MOCKS)
    for f in FILES:
        lua.globals().load_module(f[:-4], open(os.path.join(folder, f), 'rb').read())
    return lua


def mock_faults(g):
    """The members the strict mocks declare (TEXT_PROPS ... USERDATA_METHODS in MOCKS) that the engine does not bind
    (tests/engine_model.py): [declared count, fault strings]."""
    def keys(name):
        return sorted(g[name].keys())
    declared = {}
    for kind in ('Text', 'Window', 'Button'):
        props, methods = keys(kind.upper() + '_PROPS'), keys(kind.upper() + '_METHODS')
        write_only = keys(kind.upper() + '_WRITE_ONLY') if g[kind.upper() + '_WRITE_ONLY'] else []
        declared[kind] = {'read': [k for k in props if k not in write_only] + methods, 'write': props}
    declared['game::UserData'] = {'read': keys('USERDATA_METHODS'), 'write': []}
    count = sum(len(set(v['read']) | set(v['write'])) for v in declared.values())
    return count, engine_model.declared_faults(declared)


def flat(lua, t):
    """A level table as a Python dict (scalar fields only), for comparison across the two Lua states."""
    if t is None:
        return None
    return {k: v for k, v in t.items() if not lua_type_is_table(v)}


def lua_type_is_table(v):
    return hasattr(v, 'items')

MOCKS = r'''
chunks = {}
engine = {instance = {chunks = chunks, platform = {constants = {}}}}
v2f = function(x, y) return {x = x, y = y} end
v3f = function(x, y, z) return {x = x, y = y, z = z} end
colorf = function(r, g, b, a) return {r = r, g = g, b = b, a = a} end
clampi = function(v, a, b) if v < a then return a elseif v > b then return b end return v end

-- Strict engine objects. props: name -> true or a validator of the written value (read and write);
-- methods: name -> function (read only); write_only: the props a script may write but not read (the engine binds
-- only a setter). Anything else raises, like the engine's bindings.
local function deny(class, k, what)
  error("attempted to " .. what .. " property '" .. class .. "." .. tostring(k) .. "'", 3)
end
function strict(class, props, methods, init, write_only)
  local o = {_class = class, _p = init or {}, _children = {}}
  return setmetatable(o, {
    __index = function(t, k)
      if props[k] and not (write_only and write_only[k]) then return rawget(t, "_p")[k] end
      if methods[k] then return methods[k] end
      deny(class, k, "access non-readable")
    end,
    __newindex = function(t, k, v)
      local p = props[k]
      if not p then deny(class, k, "write non-writable") end
      if p ~= true then p(v, class .. "." .. k) end
      rawget(t, "_p")[k] = v
    end})
end
function consts(class, t) -- an engine enum table: only its known names
  return setmetatable(t, {__index = function(_, k) deny(class, k, "access non-readable") end,
                          __newindex = function(_, k) deny(class, k, "write non-writable") end})
end
function prop(o, k) return rawget(o, "_p")[k] end -- the test reads what the code wrote

-- enums: the names Backflip's infowindow.lua / util.lua (Anchor, TextAlign) and load.lua (the rest) use
Anchor = consts("Anchor", {Anchor_B = "B", Anchor_BL = "BL", Anchor_C = "C", Anchor_L = "L", Anchor_R = "R",
  Anchor_T = "T", Anchor_TL = "TL", Anchor_TR = "TR"})
TextAlign = consts("TextAlign", {Center = "Center", Left = "Left", Right = "Right"})
PartManager = consts("PartManager", {PART_RENDER = "render", PART_MOVEMENT = "movement", PART_HEALTH = "health",
  PART_WEAPON = "weapon", PART_AMMO = "ammo", PART_ITEM = "item", PART_INVENTORY = "inventory", PART_ORDERS = "orders"})
PartInventory = consts("PartInventory", {WEAPON_EQUIP_SLOT = 1, SECONDARY_WEAPON_EQUIP_SLOT = 2,
  HELMET_EQUIP_SLOT = 3, SHIELD_EQUIP_SLOT = 4})
PartAmmo = consts("PartAmmo", {ARCHING = "arching", STRAIGHT = "straight"})
GameObject = consts("GameObject", {TEAM_ALLY = 1, TEAM_ENEMY = 2})
DamageInfo = setmetatable({PHYSICAL_DAMAGE = 0}, {__call = function(_, damage, kind, splash, flame)
  return {damage = damage, splash = splash, flame = flame} end})
URI = function(kind, path) return {kind = kind, path = path} end
EffectInfo = function(uri, scale) return {uri = uri, scale = scale} end

-- value checks of the UI properties: the option keys and anchors Backflip's info window writes
local OPTION_KEYS = {height = 1, max_width = 1, align = 1, wrapping = 1} -- infowindow.lua:109-387, util.lua:1267
local ALIGN = {Center = 1, Left = 1, Right = 1}
local ANCHOR = {B = 1, BL = 1, C = 1, L = 1, R = 1, T = 1, TL = 1, TR = 1}
local function check_options(v, where)
  assert(type(v) == "table", where .. ": not a table")
  for k, x in pairs(v) do
    assert(OPTION_KEYS[k], where .. ": unknown option " .. tostring(k))
    assert(k ~= "align" or ALIGN[x], where .. ": align is not a TextAlign")
  end
end
local function check_anchor(v, where)
  assert(type(v) == "table" and ANCHOR[v[1]] and ANCHOR[v[2]] and type(v[3]) == "table"
         and type(v[3][1] or v[3].x) == "number", where .. ": not {Anchor, Anchor, v3f}")
end
local function check_color(v, where)
  assert(type(v) == "table" and type(v.r or v[1]) == "number", where .. ": not a colour")
end
local function spawn(self, child)
  table.insert(rawget(self, "_children"), child)
  return child
end
local function destroy(self) rawset(self, "_destroyed", true) end
local function noop() end

-- engine::Text, as infowindow.lua and util.createMultiLineLabel use it: style (tsv Text setStyle), color
-- (tsv ActorBase setColor), text (tsv Text setText), scale (tsv ActorBase scale), destroy (tsv ActorBase),
-- options / anchor / size / spawn (infowindow.lua:109, 111, 126, 139)
TEXT_PROPS = {style = true, options = check_options, color = check_color, anchor = check_anchor,
  text = true, size = true, scale = true, force_color = true} -- force_color: tsv ActorBase setForceColor
TEXT_METHODS = {spawn = spawn, destroy = destroy}
-- text: write only (lua-bindings.tsv has only setText; Backflip's scripts only assign it; engine_model
-- SCRIPT_MEMBERS); the tests read what the code wrote with prop()
TEXT_WRITE_ONLY = {text = true}
Text = function() return strict("Text", TEXT_PROPS, TEXT_METHODS,
  {size = v2f(80, 20), scale = v3f(1, 1, 1)}, TEXT_WRITE_ONLY) end
-- engine::Window: hidden, force_color, receive_input, location, color, scale, addAction, destroy (tsv
-- Window / ActorBase); size, anchor, spawn (infowindow.lua:341-343, 409)
WINDOW_PROPS = {size = true, anchor = check_anchor, hidden = true, scale = true, color = check_color,
  force_color = true, receive_input = true, location = true}
WINDOW_METHODS = {spawn = spawn, destroy = destroy, addAction = noop}
Window = function() return strict("Window", WINDOW_PROPS, WINDOW_METHODS,
  {size = v2f(64, 64), scale = v3f(1, 1, 1)}) end
-- engine::Button (util.createButtonWithTexture, infowindow.lua:374-377): on_release / on_enter / on_exit
-- (tsv Window), on_enable / on_disable (util.lua:206-210), anchor, scale, color, size, spawn
BUTTON_PROPS = {size = true, anchor = check_anchor, scale = true, color = check_color, on_release = true,
  on_enter = true, on_exit = true, on_enable = true, on_disable = true}
BUTTON_METHODS = {spawn = spawn, destroy = destroy, addAction = noop}
Button = function() return strict("Button", BUTTON_PROPS, BUTTON_METHODS,
  {size = v2f(64, 32), scale = v3f(1, 1, 1)}) end
-- engine::localization::lstring: arg (infowindow.lua:112)
lstring = function(key)
  local s = strict("lstring", {}, {arg = function(self, i, v) rawget(self, "_p")[i] = v end})
  rawset(s, "key", key)
  return s
end

-- game::UserData: getTypeLevel, getCurrentWave, getLocked, getGold (tsv)
the_level = 1
user_gold = 1000000000
USERDATA_METHODS = {
  getTypeLevel = function(self, n) return the_level end,
  getCurrentWave = function(self) return 50 end,
  getLocked = function(self, n) return false end,
  getGold = function(self) return user_gold end}
local user_data = strict("UserData", {}, USERDATA_METHODS)
UserData = consts("UserData", {instance = function() return user_data end})

-- Lua modules of the game (not engine bindings): plain stand-ins
chunks.class = {new = function(t) return t end, gameObjectBinder = function(c) return function() end end,
                spawner = function() return function() end end}
chunks.assets = {textures = setmetatable({}, {__index = function(_, k) return {path = k} end}),
                 findTextureByPathName = function(name) return {path = name} end,
                 setTexture = function(actor, t) rawget(actor, "_p").size = v2f(64, 64) end}
chunks.pool = {get_colorf = colorf, get_v3f = v3f, get_v2f = v2f}
arsenal_on = true
switch_reads = 0
function aodd_mod_on(name)
  assert(name == "arsenal", "unexpected switch " .. tostring(name))
  switch_reads = switch_reads + 1
  return arsenal_on
end
clock = 1000
os.time = function() return clock end

-- The battle's unit build (load.unit). Parts by kind, with the members load.lua sets on them (all in the tsv
-- as game::PartX setters, except PartWeapon.ammo, which load.lua:240 sets in live code)
local PART_PROPS = {
  render = {render_actor = true},
  movement = {speed = true, rotation_speed = true},
  health = {health = true, can_be_knocked_back = true, on_take_damage_sound = true},
  weapon = {ammo = true, range = true, min_range = true, reload_delay = true, on_fire_effect = true,
            min_knockback = true, max_knockback = true, on_deal_damage_sound = true, on_animation_start_sound = true},
  item = {equip_slot = true},
  ammo = {min_knockback = true, max_knockback = true, hit_ground = true, trajectory = true, on_fired_sound = true,
          on_deal_damage_sound = true},
  inventory = {},
  orders = {},
}
local function no_object() return nil end
local PART_METHODS = {
  render = {setRenderActor = function(self, a) rawget(self, "_p").render_actor = a end},
  weapon = {setDamageInfo = function(self, d) rawget(self, "_p").damage_info = d end},
  ammo = {setDamageInfo = function(self, d) rawget(self, "_p").damage_info = d end},
  inventory = {addItem = noop, equipItem = noop,
               getEquippedItemAtSlot = function() return strict("Index", {}, {get = no_object}) end},
}
local function index(class, x) return strict(class, {}, {get = function() return x end}) end
-- actors of the render part (load.lua:129-160): texture, scale (tsv ActorBase); enableExtraZOffset,
-- setSkeleton (load.lua:130-131); SpriteActor location, addAction (explosive_arrow_ammo.lua:27-32)
BasicSkeletonActor = function() return strict("BasicSkeletonActor", {texture = true, scale = true},
  {enableExtraZOffset = noop, setSkeleton = noop}) end
SpriteActor = function() return strict("SpriteActor", {texture = true, scale = true, location = true, size = true},
  {addAction = noop}) end
local scene = strict("Scene", {}, {spawn = function(self, actor) return actor end})
local game = strict("Game", {}, {getScene = function() return scene end}) -- tsv BasicGame getScene
built = {}
local main_game = strict("MainGame", {}, {createGameObject = function(self, kind, name, lv) -- load.lua:330
  table.insert(built, {kind = kind, name = name, level = lv}); return index("Index", nil) end})
function make_object(level)
  local parts = {}
  -- game::GameObject: getLevel, addPart, getMainGame, on_death_sound (tsv); getGame, label, team (load.lua)
  local o = strict("GameObject", {label = true, team = true, on_death_sound = true}, {
    getLevel = function() return level end,
    addPart = function(self, kind)
      assert(PART_PROPS[kind], "unknown part kind " .. tostring(kind))
      local part = strict("Part_" .. kind, PART_PROPS[kind], PART_METHODS[kind] or {})
      table.insert(parts, part)
      return index("PartIndex", part)
    end,
    getMainGame = function() return main_game end,
    getGame = function() return game end})
  rawset(o, "_parts", parts)
  return index("GameObjectIndex", o), o
end

-- the info window of the shop, opened as troopcell / castlecell do (infowindow.lua:65)
function open_info_window(name, level, must_be_bought)
  the_level = level
  local window = Window()
  rawget(window, "_p").size = v2f(320, 240)
  local info = setmetatable({m_upgrade_window = window}, {__index = chunks.infowindow.LuaInfoWindow})
  info:setNameAndChunkName(name, "units", noop, noop, must_be_bought)
  the_level = 1
  return window
end
-- the upgrade window's direct children, in spawn order: "note:<text>" for the shop note (Debug Font),
-- "button:<label key>" for a button, else the class
function note_in(actor) -- the shop note (Debug Font) anywhere below actor, or nil
  for _, c in ipairs(rawget(actor, "_children")) do
    if rawget(c, "_class") == "Text" and prop(c, "style") == "Debug Font" then return c end
    local found = note_in(c)
    if found then return found end
  end
end
function children(window)
  local out = {}
  for _, c in ipairs(rawget(window, "_children")) do
    local cls = rawget(c, "_class")
    if cls == "Text" and prop(c, "style") == "Debug Font" then
      table.insert(out, "note:" .. tostring(prop(prop(c, "text"), 1)))
    elseif cls == "Text" and note_in(c) then   -- the note hangs under the next-level column: listed at its place
      table.insert(out, cls)
      table.insert(out, "note:" .. tostring(prop(prop(note_in(c), "text"), 1)))
    elseif cls == "Button" then
      local label = rawget(c, "_children")[1]
      table.insert(out, "button:" .. tostring(label and rawget(prop(label, "text"), "key")))
    else
      table.insert(out, cls)
    end
  end
  return out
end
-- the shop note's place (device FAIL AR2/AR3 on 3b528e: the note drew across the description, which the window
-- anchors at its bottom). The note must hang below the last label of the next-level column (the green "Lvl N+1"
-- label and its chain of stat labels), moved back by that column's x offset to the window's centre, in its own
-- colour. Returns a list of problems (empty when right).
function note_placement(window)
  local column
  for _, c in ipairs(rawget(window, "_children")) do
    local a, col = prop(c, "anchor"), prop(c, "color")
    if rawget(c, "_class") == "Text" and a and a[1] == "T" and a[2] == "T" and (a[3].x or a[3][1]) > 0
       and col and (col.g or col[2]) == 1 and (col.r or col[1]) == 0 then column = c end
  end
  if not column then return {"no next-level column"} end
  local last = column
  while true do
    local nxt
    for _, c in ipairs(rawget(last, "_children")) do
      if rawget(c, "_class") == "Text" and prop(c, "style") ~= "Debug Font" then nxt = c end
    end
    if not nxt then break end
    last = nxt
  end
  local note
  for _, c in ipairs(rawget(last, "_children")) do
    if prop(c, "style") == "Debug Font" then note = c end
  end
  if not note then return {"no note under the last label of the next-level column"} end
  local out, a, ca = {}, prop(note, "anchor"), prop(column, "anchor")
  local x, y = a[3].x or a[3][1], a[3].y or a[3][2]
  if a[1] ~= "T" or a[2] ~= "B" or y > 0 then table.insert(out, "not hung below the label") end
  if math.abs(x + (ca[3].x or ca[3][1])) > 0.01 then table.insert(out, "not centred in the window (x " .. x .. ")") end
  if not prop(note, "force_color") then table.insert(out, "no force_color (tinted green by the column)") end
  return out
end
function load_module(name, src)
  local f = assert(loadstring(src, "=" .. name))
  f("aodd_" .. name)
  chunks[name] = _G["aodd_" .. name]
end
'''


def main():
    ap = argparse.ArgumentParser(description='Offline check of the arsenal mod.')
    ap.add_argument('--balance', default=os.path.join(HERE, 'balance.tsv'), metavar='PATH',
                    help='where to write the balance table (default: balance.tsv beside this script)')
    balance_path = ap.parse_args().balance
    work = tempfile.mkdtemp(prefix='arsenal-check-')
    try:
        try:
            aodd_tree.lua_tree(work, ['arsenal'], diff_dir=os.path.dirname(DIFF))
        except aodd_tree.ApplyError as e:
            sys.exit('arsenal.diff does not apply: ' + str(e))
        lua = load_lua(work)
        vanilla = load_lua(SRC)
        g = lua.globals()
        ch = g.chunks
        stat = ch.load.getStat
        prop = g.prop
        fails = []

        def check(cond, msg):
            print(('ok   ' if cond else 'FAIL ') + msg)
            if not cond:
                fails.append(msg)

        count, faults = mock_faults(g)
        for fault in faults:
            check(False, 'mock: ' + fault)
        print('mock members: %d declared, %d not bound' % (count, len(faults)))

        def info_window(name, level, must_be_bought=False):
            """The upgrade window's children after setNameAndChunkName, or the Lua error as a string."""
            try:
                return list(g.children(g.open_info_window(name, level, must_be_bought)).values())
            except Exception as e:  # a Lua error in the window: the shop would show no button
                return 'error: %s' % str(e).splitlines()[0]

        def shop_note(name, level, chunk_name='units'):
            """The note texts aoddShopNote spawns into a strict window when called directly, or its Lua error."""
            w = g.Window()
            try:
                ch.explosive_arrow_ammo.aoddShopNote(w, chunk_name, name, level, -50)
            except Exception as e:
                return 'error: %s' % str(e).splitlines()[0]
            return list(g.children(w).values())

        # the mocks are strict: an engine member that is not listed raises
        for code, what in [('Text().outline = 1', 'Text: unknown property written'),
                           ('local _ = Text().font', 'Text: unknown property read'),
                           ('Text().options = {height = 15, align = "middle"}', 'Text: align that is not a TextAlign'),
                           ('Text().anchor = {Anchor.Anchor_B, "bottom", v3f(0, 0, 1)}', 'Text: anchor that is not an Anchor'),
                           ('local _ = Anchor.Anchor_Bottom', 'Anchor: unknown name'),
                           ('local _ = PartManager.PART_EFFECT', 'PartManager: unknown part kind'),
                           ('local _, o = make_object(1); o:getScene()', 'GameObject: unknown method'),
                           ('local _ = UserData.instance():getSave()', 'UserData: unknown method')]:
            try:
                lua.execute(code)
                raised = False
            except Exception:
                raised = True
            check(raised, 'mock is strict: %s raises' % what)

        # archer levels
        n = len(ch.units.archer.level_stat)
        check(n == 12, 'archer has 12 levels (%d)' % n)
        rows = []
        for lv in range(1, 13):
            w = stat('units', 'archer', 'weapon', lv)
            a = stat('weapons', w, 'ammo', lv)
            dmg = stat('ammo', a, 'damage', lv)
            exact = len(ch.ammo[a].level_stat) >= lv
            check(exact, 'archer %d: %s / %s has its own level %d' % (lv, w, a, lv))
            shown = stat('weapons', w, 'dps', lv)
            rel = stat('weapons', w, 'reload_delay', lv)
            splash = stat('ammo', a, 'splash_range', lv) or 0
            check(shown is not None and abs(shown - dmg / rel) <= 1, 'archer %d: shop dps %s matches %s/%s' % (lv, shown, dmg, rel))
            fl = 'flaming_' + w
            fw = ch.weapons[fl]
            check(fw is not None, 'archer %d: Torch-boy finds %s' % (lv, fl))
            fa = stat('weapons', fl, 'ammo', lv)
            fd = stat('ammo', fa, 'damage', lv)
            ff = stat('ammo', fa, 'flame_dps', lv) or 0
            check(len(ch.ammo[fa].level_stat) >= lv, 'archer %d: %s has level %d' % (lv, fa, lv))
            rows.append(['archer', lv, stat('units', 'archer', 'cost', lv), stat('units', 'archer', 'health', lv), w, a, dmg, rel,
                         round(dmg / rel, 1), splash, round(dmg / rel * (1.6 if splash else 1), 1), round(dmg / rel * (2.2 if splash else 1), 1), fa, fd, ff])
        # catapults
        n = len(ch.units.catapults.level_stat)
        check(n == 6, 'catapults have 6 levels (%d)' % n)
        for lv in range(1, 7):
            a = stat('weapons', 'catapults_weapon', 'ammo', lv)
            rel = stat('weapons', 'catapults_weapon', 'reload_delay', lv)
            cnt = stat('units', 'catapults', 'count', lv)
            dmg = stat('ammo', a, 'damage', lv)
            fl = stat('ammo', a, 'flame_dps', lv) or 0
            splash = stat('ammo', a, 'splash_range', lv) or 0
            check(len(ch.ammo[a].level_stat) >= lv, 'catapults %d: %s has level %d' % (lv, a, lv))
            per = cnt * dmg / rel
            rows.append(['catapults', lv, stat('units', 'catapults', 'cost', lv), '', 'catapults_weapon', a, dmg, rel,
                         round(per, 1), splash, round(per * (1.6 if splash else 1), 1), round(per * (2.2 if splash else 1), 1),
                         'count %d' % cnt, '', fl])
        # shop note, called directly
        for name, lv, want in [('archer', 9, None), ('archer', 10, 'Next level: Explosive Arrows'), ('archer', 11, None),
                               ('catapults', 3, 'Next level: Flaming Rocks'), ('catapults', 4, None),
                               ('catapults', 5, 'Next level: Explosive Rocks'), ('peasant', 3, None)]:
            got = shop_note(name, lv)
            check(got == ([] if want is None else ['note:' + want]), 'shop note %s level %d: %r' % (name, lv, got))
        check(shop_note('catapults_spell', 3, 'spells') == [], 'no shop note for spells')

        # shop note through the real info window (the hook in infowindow.lua, stats branch)
        for name, lv, castle, want in [('archer', 10, False, 'Next level: Explosive Arrows'), ('archer', 9, False, None),
                                       ('catapults', 3, True, 'Next level: Flaming Rocks'),
                                       ('catapults', 5, True, 'Next level: Explosive Rocks')]:
            kids = info_window(name, lv, castle)
            notes = [k for k in kids if k.startswith('note:')] if isinstance(kids, list) else kids
            check(notes == ([] if want is None else ['note:' + want]),
                  'info window %s %d: note %r' % (name, lv, notes))
            ok = isinstance(kids, list) and 'button:UPGRADE' in kids and (
                want is None or ('note:' + want in kids and kids.index('button:UPGRADE') > kids.index('note:' + want)))
            check(ok, 'info window %s %d: UPGRADE button spawned%s' % (name, lv, '' if want is None else ' after the note'))
        # the note hangs below the next-level stats column, centred, in its own colour (not across the description)
        for name, lv, castle in [('archer', 10, False), ('catapults', 3, True), ('catapults', 5, True)]:
            w = g.open_info_window(name, lv, castle)
            problems = list(lua.eval('function(w) return note_placement(w) end')(w).values())
            check(problems == [], 'info window %s %d: the note sits below the next-level column: %s' % (name, lv, problems or 'ok'))
        # a note that raises costs only the note (pcall in the hook): the button is still spawned
        real_note = ch.explosive_arrow_ammo.aoddShopNote
        ch.explosive_arrow_ammo.aoddShopNote = lua.eval('function() error("note failure (test)") end')
        kids = info_window('archer', 10)
        ch.explosive_arrow_ammo.aoddShopNote = real_note
        check(isinstance(kids, list) and 'button:UPGRADE' in kids and not any(k.startswith('note:') for k in kids),
              'info window archer 10, failing note: no error, no note, UPGRADE button still spawned (%s)'
              % (kids if isinstance(kids, str) else 'children %d' % len(kids)))

        # the switch off: every read of the extended tables equals pristine 1.1.1
        g.arsenal_on = False
        g.clock += 1
        vg = vanilla.globals()
        vch = vg.chunks
        for name, (data, n) in sorted(EXTENDED.items()):
            pt, vt = ch[data][name], vch[data][name]
            check(len(pt.level_stat) > n and len(vt.level_stat) == n and pt.aodd_arsenal_levels == n,
                  'off: %s keeps its %d levels in the data, marker %s' % (name, len(pt.level_stat), pt.aodd_arsenal_levels))
            stats = set(k for k in vt.keys() if k != 'level_stat')
            for lt in vt.level_stat.values():
                stats |= set(lt.keys())
            same = True
            for lv in range(1, 14):
                g.the_level = vg.the_level = lv
                same &= flat(lua, ch.load.getLevelData(pt, lv)) == flat(vanilla, vch.load.getLevelData(vt, lv))
                same &= bool(ch.load.hasNextLevel(data, name)) == bool(vch.load.hasNextLevel(data, name))
                same &= bool(ch.load.hasNextLevel(data, name, lv)) == bool(vch.load.hasNextLevel(data, name, lv))
                for st in stats:
                    if st == 'cost' and lv > n:
                        continue
                    same &= ch.load.getStat(data, name, st, lv) == vch.load.getStat(data, name, st, lv)
                    same &= ch.load.getStat(data, name, st) == vch.load.getStat(data, name, st)
            check(same, 'off: %s levels 1-13 read as 1.1.1 (getLevelData, getStat, hasNextLevel)' % name)
        g.the_level = 1
        check(stat('units', 'archer', 'cost', 12) == 40000 and stat('units', 'catapults', 'cost', 6) == 45000,
              'off: a bought level keeps its price (downgrade refund): archer 12 %s, catapults 6 %s'
              % (stat('units', 'archer', 'cost', 12), stat('units', 'catapults', 'cost', 6)))
        for name, lv in [('archer', 10), ('catapults', 3), ('catapults', 5)]:
            check(shop_note(name, lv) == [], 'off: no shop note at %s %d' % (name, lv))
        for name, lv, castle, button in [('archer', 10, False, False), ('archer', 9, False, True),
                                         ('catapults', 3, True, True), ('catapults', 5, True, False)]:
            kids = info_window(name, lv, castle)
            check(isinstance(kids, list) and not any(k.startswith('note:') for k in kids)
                  and ('button:UPGRADE' in kids) == button,
                  'off: info window %s %d: no note, %s' % (name, lv, 'UPGRADE button' if button else 'MAX (no button)')
                  + ('' if isinstance(kids, list) else ' (%s)' % kids))

        # the battle's build of a saved level 12 archer and level 6 catapults, switch off and on
        lua.execute('setmetatable(chunks, {__index = function() return {bindToObject = function() end} end})')  # unit scripts
        def build(unit, level):
            g.built = lua.table()
            ref, obj = g.make_object(level)
            ch.load.unit(ref, unit)
            weapon = [b for b in g.built.values() if b.kind == 'weapon']
            health = [prop(p, 'health') for p in obj._parts.values() if prop(p, 'health') is not None]
            wref, wobj = g.make_object(level)
            ch.load.weapon(wref, weapon[0].name)
            ammo = [prop(p, 'ammo') for p in wobj._parts.values() if prop(p, 'ammo') is not None]
            aref, aobj = g.make_object(level)
            ch.load.ammo(aref, ammo[0])
            dmg = [prop(p, 'damage_info').damage for p in aobj._parts.values() if prop(p, 'damage_info') is not None]
            return weapon[0].name, ammo[0], dmg[0] if dmg else None, health[0] if health else None

        for on, unit, lv, want in [
                (False, 'archer', 12, ('archer_bow', 'arrows', stat('ammo', 'arrows', 'damage', 10), 716)),
                (True, 'archer', 12, ('explosive_bow', 'explosive_arrows', 210, 1030)),
                (False, 'catapults', 6, ('catapults_weapon', 'flaming_rocks', stat('ammo', 'flaming_rocks', 'damage', 5), None)),
                (True, 'catapults', 6, ('catapults_weapon', 'explosive_rocks', 300, None))]:
            g.arsenal_on = on
            g.clock += 1
            got = build(unit, lv)
            check(got == want, '%s: saved %s level %d built as %r' % ('on' if on else 'off', unit, lv, got))
        g.arsenal_on = False
        g.clock += 1
        g.the_level = 12
        check(not ch.load.hasNextLevel('units', 'archer') and stat('units', 'archer', 'health') == 716
              and stat('units', 'archer', 'weapon') == 'archer_bow', 'off: saved archer 12 in the shop: MAX, health 716, archer_bow')
        g.arsenal_on = True
        reads = g.switch_reads
        check(not ch.load.hasNextLevel('units', 'archer'), 'cache: within the same second the switch is not read again')
        check(g.switch_reads == reads, 'cache: no extra read (%d)' % (g.switch_reads - reads))
        g.clock += 1
        check(not ch.load.hasNextLevel('units', 'archer') and stat('units', 'archer', 'health') == 1030 and g.switch_reads == reads + 1,
              'on again (next second): saved archer 12 restored (health 1030), one read')
        g.the_level = 1

        # gold income per wave (coins: gold_drop of each enemy at its level x the wave's gold_value, plus the
        # completion bonus), to put the new costs in proportion
        income = {}
        for wv in range(1, 51):
            w = ch.waves['wave_%02d' % wv]
            total = w.completion_bonus or 0
            for e in w.unit_stat.values():
                if ch.units[e.unit] is not None and ch.units[e.unit].level_stat is not None:
                    total += (stat('units', e.unit, 'gold_drop', e.level or 1) or 0) * (w.gold_value or 0)
            income[wv] = total
        print('gold per wave (kills + bonus): ' + ', '.join('%d: %d' % (k, income[k]) for k in (10, 20, 30, 40, 45, 50)))
        print('gold of waves 1-50: %d, waves 41-50: %d' % (sum(income.values()), sum(income[k] for k in range(41, 51))))
        head = ['unit', 'level', 'cost', 'health', 'weapon', 'ammo', 'damage_per_hit', 'reload_s', 'dps_single',
                'splash_range', 'dps_2_targets', 'dps_3_targets', 'torch_ammo_or_count', 'torch_damage', 'flame_dps']
        with open(balance_path, 'w', newline='\n') as out:
            out.write('# generated by check_arsenal.py; splash: the engine deals 0.6 x damage to every other enemy within\n'
                      '# +-splash_range of the target (BattleManager::dealSplashDamage), so 2 targets = 1.6 x, 3 = 2.2 x;\n'
                      '# catapult dps = count x damage / reload\n')
            out.write('\t'.join(head) + '\n')
            for r_ in rows:
                out.write('\t'.join(str(x) for x in r_) + '\n')
        print('%d failures' % len(fails))
        sys.exit(1 if fails else 0)
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == '__main__':
    main()
