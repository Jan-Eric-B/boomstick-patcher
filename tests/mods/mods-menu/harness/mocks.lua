-- Desktop mocks of the AoDD 1.1.1 engine bindings that the Mods page, its core and the demo-start action touch.
-- Loaded by run_harness.py into Lua 5.1 (lupa) before the game's own textures.lua, assets.lua and util.lua (patched),
-- which then run unchanged on top of these mocks. Not game code.
--
-- Strict on purpose (a mock that offers a binding the engine lacks hides device bugs): an
-- actor offers only the members of its class in the engine table lua-bindings.tsv or used by the 1.1.1 scripts, readable
-- and writable apart; any other member read or written raises "attempted to access non-readable property" (or
-- "non-writable"), as the engine does. Values the engine
-- copies (vectors, colours, anchors, options) are copied on assignment, and pool.get_* hands out one shared object per
-- type as the game's pool.lua does, so code that keeps a pool object and reads it later sees it overwritten.
LOG = { sounds = {} }
-- lstring objects (strings section below); Text.text takes nothing else: libgame 1.1.1 binds only
-- Text::setText(engine::localization::lstring const&), so a plain string raises on the device
local lmt = {}
lmt.__index = lmt

-- vectors and colours ---------------------------------------------------------------------------------------------
local vmt = {}
vmt.__index = vmt
local function is3(a) return rawget(a, "z") ~= nil end
vmt.__add = function(a, b)
    if is3(a) then return v3f(a.x + b.x, a.y + b.y, a.z + (b.z or 0)) end
    return v2f(a.x + b.x, a.y + b.y)
end
vmt.__sub = function(a, b)
    if is3(a) then return v3f(a.x - b.x, a.y - b.y, a.z - (b.z or 0)) end
    return v2f(a.x - b.x, a.y - b.y)
end
vmt.__mul = function(a, b)
    if type(b) == "number" then return v2f(a.x * b, a.y * b) end
    return v2f(a.x * b.x, a.y * b.y)
end
function v2f(x, y) return setmetatable({x = x, y = y}, vmt) end
function v2i(x, y) return setmetatable({x = x, y = y}, vmt) end
function v3f(x, y, z) return setmetatable({x = x, y = y, z = z}, vmt) end
local cmt = {}
function colorf(r, g, b, a) return setmetatable({r = r, g = g, b = b, a = a}, cmt) end
function coloroffsetf(r, g, b, a) return {r = r, g = g, b = b, a = a} end
local function copy_value(v)
    if type(v) ~= "table" then return v end
    if getmetatable(v) == vmt then
        if is3(v) then return v3f(v.x, v.y, v.z) end
        return v2f(v.x, v.y)
    end
    if getmetatable(v) == cmt then return colorf(v.r, v.g, v.b, v.a) end
    local out = {}
    for k, x in pairs(v) do out[k] = copy_value(x) end
    return out
end
TextAlign = { Left = 0, Center = 1, Right = 2 }
Anchor = {}
for _, n in ipairs({"Anchor_L","Anchor_R","Anchor_T","Anchor_B","Anchor_C","Anchor_TL","Anchor_TR","Anchor_BL","Anchor_BR"}) do
    Anchor[n] = n
end

-- actors -----------------------------------------------------------------------------------------------------------
-- members per class: MEMBERS[kind] = {read = {...}, write = {...}} from run_harness.py, which takes them from
-- tests/engine_model.py (the one engine class model: lua-bindings.tsv, getters and methods readable,
-- setters writable, over the class and its bases, plus the members the 1.1.1 scripts use that the table does not
-- list). Text align, height, wrapping and line_spacing have getters only: writing them raises. A Button is a
-- Control (enabled, on_enable, on_disable), a plain Window is not.
local function set(list) local s = {} for _, k in ipairs(list) do s[k] = true end return s end
local READ, WRITE = {}, {}
if next(MEMBERS) == nil then      -- no engine tables on this PC: nothing to judge by (engine_model.py says so)
    local all = setmetatable({}, {__index = function() return setmetatable({}, {__index = function() return true end}) end})
    READ, WRITE = all, all
end
for kind, rw in pairs(MEMBERS) do
    READ[kind], WRITE[kind] = set(rw.read), set(rw.write)
    READ[kind].lua, WRITE[kind].lua = true, true    -- the Lua object of an actor (class.lua:74), any class
end
local COPIED = set({"size", "location", "scale", "color", "anchor", "options", "content_size", "handle_inset", "fx"})

local INFO = setmetatable({}, {__mode = "k"})    -- actor -> {kind, children, parent, destroyed, data}
local Methods = {}
local amt = {}
amt.__index = function(a, k)
    local info = INFO[a]
    if not READ[info.kind][k] then
        error("attempted to access non-readable property '" .. info.kind .. "." .. tostring(k) .. "'", 2)
    end
    if Methods[k] then return Methods[k] end
    if k == "size" and info.kind == "Text" then return text_size(a) end
    local v = info.data[k]
    if COPIED[k] then return copy_value(v) end
    return v
end
amt.__newindex = function(a, k, v)
    local info = INFO[a]
    if not WRITE[info.kind][k] then
        error("attempted to access non-writable property '" .. info.kind .. "." .. tostring(k) .. "'", 2)
    end
    if k == "text" and getmetatable(v) ~= lmt then
        error("Text.text: lstring expected, got " .. type(v), 2)
    end
    -- the engine lays the letters out when the text or the options are set: a later style waits for that
    if k == "style" and info.kind == "Text" and info.data.text ~= nil then info.late_style = v; return end
    if (k == "text" or k == "options") and info.late_style ~= nil then info.data.style, info.late_style = info.late_style, nil end
    -- setText(lstring const&) keeps a copy: debugoptionsmenuwindow.lua fills four labels from one lstring
    if k == "text" then v = setmetatable({id = v.id, value = v.value, literal = v.literal}, lmt) end
    if k == "content_size" then
        INFO[info.data.content_view].data.size = copy_value(v)
    end
    if COPIED[k] then v = copy_value(v) end
    info.data[k] = v
end
amt.__tostring = function(a) return "actor " .. INFO[a].kind end

local function new_actor(kind)
    local a = setmetatable({}, amt)
    INFO[a] = {kind = kind, children = {}, parent = nil, destroyed = false, actions = {},
               data = {size = v2f(0, 0), color = colorf(1, 1, 1, 1), force_color = false, hidden = false, hidden_recursive = false,
                       location = v3f(0, 0, 0), scale = v3f(1, 1, 1)}}
    if kind == "Window" or kind == "Button" then INFO[a].data.receive_input = true end
    return a
end
function Methods.spawn(self, child)
    local ci = INFO[child]
    ci.parent = self
    table.insert(INFO[self].children, child)
    local class = ci.data.lua       -- the engine calls created of a Lua class when its actor is spawned
    if type(class) == "table" and class.created then class:created(child) end
    return child
end
-- the game an actor lives in: set_game (test side) on the actor at the top
function Methods.getGame(self)
    local a = self
    while INFO[a].parent do a = INFO[a].parent end
    return INFO[a].game
end
function set_game(a, game) INFO[a].game = game end
function Methods.destroy(self)
    INFO[self].destroyed = true
    for _, c in ipairs(INFO[self].children) do c:destroy() end
end
function Methods.isDestroyed(self) return INFO[self].destroyed end
function Methods.getOwner(self) return INFO[self].parent end
function Methods.getNumOwned(self) return #INFO[self].children end
function Methods.getOwned(self, i) return INFO[self].children[i + 1] end
function Methods.addAction(self, action) table.insert(INFO[self].actions, action) end
function Methods.clearActions(self) end
function Methods.destroyOwned(self) for _, c in ipairs(INFO[self].children) do c:destroy() end end
function Methods.getWorldLocation(self) return world_location(self) end
function Methods.setVerticalScrollPercent(self, p, animated) INFO[self].data.scroll = p end
function Methods.getVerticalScrollPercent(self) return INFO[self].data.scroll or 0 end
function Methods.getHorizontalScrollPercent(self) return 0 end

function Window() return new_actor("Window") end
function Button() return new_actor("Button") end
function Text() local t = new_actor("Text"); INFO[t].data.color = colorf(1, 1, 1, 1); return t end
function ScrollView()
    local v = new_actor("ScrollView")
    local cv = new_actor("Window")
    INFO[cv].content_of = v
    Methods.spawn(v, cv)
    INFO[v].data.content_view = cv
    INFO[v].data.scroll = 0
    return v
end
function Scrollbar()
    local b = new_actor("Scrollbar")
    local h = new_actor("Window")
    Methods.spawn(b, h)
    INFO[b].data.handle = h
    return b
end

-- test-side access (not engine API) ---------------------------------------------------------------------------------
function kind_of(a) return INFO[a].kind end
function children_of(a) return INFO[a].children end
function parent_of(a) return INFO[a].parent end
function raw(a) return INFO[a].data end
function is_destroyed(a) return INFO[a].destroyed end
function actions_of(a) return INFO[a].actions end
function is_content_view(a) return INFO[a].content_of ~= nil end
-- As engine::ActorBase::getHidden (0x4dd404): two flags of its own, hidden (this actor only) and hidden_recursive (the
-- actor and everything below it); setting one never changes the other or a child's.
function not_drawn(a)
    if INFO[a].data.hidden then return true end
    while a do
        if INFO[a].data.hidden_recursive then return true end
        a = INFO[a].parent
    end
    return false
end
-- live actors below a root, of a kind
function live(root, kind, out)
    out = out or {}
    for _, c in ipairs(INFO[root].children) do
        if not INFO[c].destroyed then
            if kind == nil or INFO[c].kind == kind then table.insert(out, c) end
            live(c, kind, out)
        end
    end
    return out
end
function text_of(label)
    local t = INFO[label].data.text
    if type(t) == "table" then return t.value end
    return t
end
-- an lstring id the game translates itself (not a literal passed through lstring("stat"))
function localized_id(label)
    local t = INFO[label].data.text
    if type(t) == "table" and not t.literal then return t.id end
end

-- The colour an actor is drawn with. The engine multiplies an actor's colour by its parent's drawn colour unless
-- the actor sets force_color (lua-1.1.1 popup.lua: the dim owner is (0, 0, 0, 0.5) and its popup child sets
-- force_color = true; infowindow.lua and coinstore.lua do the same). Without it, every child of a dim layer is
-- drawn black and translucent.
function drawn_color(a)
    local c = INFO[a].data.color
    local p = INFO[a].parent
    if INFO[a].data.force_color or p == nil then
        return c
    end
    local pc = drawn_color(p)
    return colorf(c.r * pc.r, c.g * pc.g, c.b * pc.b, c.a * pc.a)
end

-- Layout (an approximation for the harness and the dump): an anchor {child point, parent point, offset} puts the
-- child's point on the parent's point plus the offset; without an anchor the child's centre is the parent's centre
-- plus its location. A scroll view's content view is top-aligned in the view and moves up by percent x (content
-- height - view height). Text sizes are estimates: 0.5 x height per character, height per line, wrapping,
-- max_lines, and max_width scales the whole label down.
local POINT = {Anchor_C = {0, 0}, Anchor_L = {-1, 0}, Anchor_R = {1, 0}, Anchor_T = {0, 1}, Anchor_B = {0, -1},
               Anchor_TL = {-1, 1}, Anchor_TR = {1, 1}, Anchor_BL = {-1, -1}, Anchor_BR = {1, -1}}
function text_size(a)
    local d = INFO[a].data
    local o = d.options or {}
    local h = o.height or 24
    local s = text_of(a) or ""
    local w = #s * h * 0.5
    local lines = 1
    if o.wrapping and w > o.wrapping then
        lines = math.ceil(w / o.wrapping)
        if o.max_lines then lines = math.min(lines, o.max_lines) end
        w = o.wrapping
    end
    local k = 1
    if o.max_width and o.max_width > 0 and w > o.max_width then k = o.max_width / w end
    return v2f(w * k, lines * h * k)
end
local function size_of(a)
    if INFO[a].kind == "Text" then return text_size(a) end
    return INFO[a].data.size
end
function world_location(a)
    local info = INFO[a]
    local p = info.parent
    local d = info.data
    if p == nil then return v3f(d.location.x, d.location.y, d.location.z) end
    local pc = world_location(p)
    if info.content_of then
        local view = INFO[info.content_of].data
        local ch, vh = d.size.y, view.size.y
        local y = vh / 2 - ch / 2 + (view.scroll or 0) * math.max(0, ch - vh)
        return v3f(pc.x, pc.y + y, pc.z)
    end
    if d.anchor then
        local cp, pp, off = POINT[d.anchor[1]], POINT[d.anchor[2]], d.anchor[3]
        local ps, cs = size_of(p), size_of(a)
        return v3f(pc.x + pp[1] * ps.x / 2 - cp[1] * cs.x / 2 + off.x,
                   pc.y + pp[2] * ps.y / 2 - cp[2] * cs.y / 2 + off.y, pc.z + (off.z or 0))
    end
    return v3f(pc.x + d.location.x, pc.y + d.location.y, pc.z + (d.location.z or 0))
end

-- actions (the 1.1.1 scripts construct these; addAction above records them, nothing runs) -------------------------
InterpAction = { Lerp = 0, Smooth = 1, Fall = 2, Ramp = 3 }
local function action(kind) return function(...) return {kind = kind, args = {...}} end end
ScaleAction, AlphaAction, DestroyAction, SleepAction = action("ScaleAction"), action("AlphaAction"),
    action("DestroyAction"), action("SleepAction")
function LuaAction(t, fn) return {kind = "LuaAction", time = t, fn = fn} end
GameObject = { TEAM_NEUTRAL = 0, TEAM_ALLY = 1, TEAM_ENEMY = 2 }
function clampi(v, lo, hi) return math.max(lo, math.min(hi, math.floor(v))) end   -- global CallFn (load.lua:33)

-- strings, save, engine ----------------------------------------------------------------------------------------------
-- lstring(id): the translation of the current language when run_harness.py loaded one (LSTRINGS[lang][id], from the
-- game's lstrings files), else the id itself
LSTRINGS = {}
function lmt:arg(i, s) self.value = type(s) == "number" and tostring(s) or s; self.literal = (self.id == "stat") end
function lstring(id)
    if type(id) == "table" then return id end
    local tr = LSTRINGS[engine.instance.m_language]
    return setmetatable({id = id, value = (tr and tr[id]) or id}, lmt)
end

SAVE = {}
WRITES = 0
UserData = { instance = function() return {
    getValue = function(_, k) return SAVE[k] or "" end,
    reset = function() for k in pairs(SAVE) do SAVE[k] = nil end end,
    setValue = function(_, k, v) WRITES = WRITES + 1; SAVE[k] = v end,
    getCurrentWave = function() return tonumber(SAVE.wave or "1") end,
    setCurrentWave = function(_, v) SAVE.wave = tostring(v) end,
    setLocked = function(_, k, v) SAVE["locked_" .. k] = v and "1" or "0" end,
    getLocked = function(_, k) return SAVE["locked_" .. k] ~= "0" end,
    getGold = function() return tonumber(SAVE.gold or "0") end,
    setGold = function(_, v) SAVE.gold = tostring(v) end,
    getTypeLevel = function(_, k) return tonumber(SAVE["level_" .. k] or "1") end,
    setTypeLevel = function(_, k, v) SAVE["level_" .. k] = tostring(v) end,
    getEndlessWaveScore = function() return SAVE.endless_wave_score or "0" end,
    getTotalGold = function() return tonumber(SAVE.total_gold or "0") end,
} end }

local the_v2f, the_v3f, the_colorf = v2f(0, 0), v3f(0, 0, 0), colorf(0, 0, 0, 0)
local pool = {
    get_v2f = function(x, y) the_v2f.x, the_v2f.y = x, y; return the_v2f end,
    get_v3f = function(x, y, z) the_v3f.x, the_v3f.y, the_v3f.z = x, y, z; return the_v3f end,
    get_colorf = function(r, g, b, a) the_colorf.r, the_colorf.g, the_colorf.b, the_colorf.a = r, g, b, a; return the_colorf end,
}
local constants = { main_menu_camera = { window = { world_size = v2f(568.9, 320), clipping_planes = v2f(500.0, -500.0) } }, widescreen = true,
                    delta_time_cap = 1.0 / 20.0 }   -- constants.lua (Android)
local chunks = {
    pool = pool,
    globals = { ally_units = {}, auto_select_max_wave = 5 },
    spells = {},
    meshes = { get_mesh_spawner = function() return function() end end },
    sounds = {
        get_sound_spawner = function() return function(s) return s end end,
        play_sound_spawner = function() return function(s) table.insert(LOG.sounds, s and s.path or tostring(s)) end end,
        play_looping_sound_spawner = function() return function() end end,
        play = function(path) table.insert(LOG.sounds, path) end,   -- util.playSoundAtCamera
    },
}
engine = { instance = { chunks = chunks, platform = { constants = constants }, m_language = "en",
                        m_default_language_used = true,
                        owner = { delta_time_cap = constants.delta_time_cap } } }   -- the Engine actor (engine.lua:78)
BFS_DEBUG = false

-- the rest of LuaOptionsMenuWindow:created (run_harness.py loads the whole patched optionsmenuwindow.lua): the class
-- helpers of class.lua (the instance is a plain table here), GameOptions.instance() (lua-bindings.tsv: instance,
-- music_on, sound_on), and BigNum (required by the file, used only for the endless score)
chunks.class = { new = function(defaults) return defaults end, spawner = function() return function() end end }
GameOptions = { instance = function() return { music_on = true, sound_on = true } end }
package.preload["common.BigNum"] = function() return true end

-- load one of the game's module scripts (module(..., package.seeall)) into chunks[name]
function load_module(name, source)
    source = string.gsub(source, "module%(%.%.%.%s*,%s*package%.seeall%)", "", 1)
    local f, err = loadstring(source, "=" .. name .. ".lua")
    if not f then error(err) end
    local env = setmetatable({}, {__index = _G})
    setfenv(f, env)
    f()
    chunks[name] = env
    -- module(name) in Lua 5.1 also makes the module a global of its name (util.lua's setLocaleTexture reads the
    -- global assets); a name that is already a global (load) is left alone
    if rawget(_G, name) == nil then rawset(_G, name, env) end
    return env
end
