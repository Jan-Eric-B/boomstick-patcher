-- Desktop mocks of the AoDD engine API used by achievements.lua, popup.lua and the mod's hooks in mainmenu.lua and
-- mainmenuwindow.lua (only what they touch; every binding here is one the 1.1.1 scripts use).
-- Loaded by run_harness.py into Lua 5.1 (lupa). Not game code.

LOG = { sounds = {}, toasts = 0, errors = {} }

-- vectors and colours
local vmt = {}
vmt.__index = vmt
vmt.__mul = function(a, b)
    if type(b) == "number" then return v2f(a.x * b, a.y * b) end
    if type(a) == "number" then return v2f(b.x * a, b.y * a) end
    return v2f(a.x * b.x, a.y * b.y)
end
vmt.__add = function(a, b) return v2f(a.x + b.x, a.y + b.y) end
function v2f(x, y) return setmetatable({x = x, y = y}, vmt) end
function v3f(x, y, z) return setmetatable({x = x, y = y, z = z}, vmt) end
function colorf(r, g, b, a) return {r = r, g = g, b = b, a = a} end

TextAlign = { Left = 0, Center = 1, Right = 2 }
Anchor = {}
for _,n in ipairs({"Anchor_L","Anchor_R","Anchor_T","Anchor_B","Anchor_C","Anchor_TL","Anchor_TR","Anchor_BL","Anchor_BR"}) do Anchor[n] = n end
InterpAction = { Smooth = 1, Lerp = 2 }
GameObject = { TEAM_ALLY = 1, TEAM_ENEMY = 2 }

-- actions: recorded, run by runActions()
local function action(kind) return function(a, b, c) return {kind = kind, a = a, b = b, c = c} end end
AlphaAction = action("alpha"); SleepAction = action("sleep"); DestroyAction = action("destroy")
ScaleAction = action("scale")
function LuaAction(t, fn) return {kind = "lua", a = t, fn = fn} end
function SequenceAction() local s = {kind = "seq", list = {}}; function s:addAction(x) table.insert(self.list, x) end; return s end
function LoopAction() local s = {kind = "loop", list = {}}; function s:addAction(x) table.insert(self.list, x) end; return s end
function SplitAction() local s = {kind = "split", list = {}}; function s:addAction(x) table.insert(self.list, x) end; return s end

-- actors
ALL_ACTORS = {}
local Actor = {}
Actor.__index = Actor
local function new_actor(kind)
    local a = setmetatable({kind = kind, children = {}, actions = {}, destroyed = false, size = v2f(0, 0)}, Actor)
    table.insert(ALL_ACTORS, a)
    return a
end
function Actor:spawn(child)
    child.parent = self
    table.insert(self.children, child)
    if child.lua and child.lua.created then child.lua:created(child) end
    return child
end
function Actor:addAction(x) table.insert(self.actions, x) end
function Actor:destroy()
    self.destroyed = true
    for _,c in ipairs(self.children) do c:destroy() end
end
function Actor:getGame()
    local a = self
    while a.parent do a = a.parent end
    return a.game
end
function Window() return new_actor("Window") end
function Button() return new_actor("Button") end
function SpriteActor() return new_actor("SpriteActor") end
function Text() return new_actor("Text") end
function new_test_actor(kind) return new_actor(kind) end

-- A fake clock per actor: runActions plays the actor's actions in order from time `start` (default 0) and
-- records actor.timeline = { {t = end time of the action, kind = ..., hidden = hidden_recursive after it} };
-- Sleep, Alpha, Lua and Destroy last their first argument in seconds, Sequence the sum, Split the longest.
local function run_list(owner, list, t)
    for _,x in ipairs(list) do
        if x.kind == "seq" then
            t = run_list(owner, x.list, t)
        elseif x.kind == "split" then
            local last = t
            for _,y in ipairs(x.list) do last = math.max(last, run_list(owner, {y}, t)) end
            t = last
        else
            t = t + (tonumber(x.a) or 0)
            if x.kind == "lua" then x.fn(owner)
            elseif x.kind == "alpha" then owner.alpha = x.c
            elseif x.kind == "destroy" then owner:destroy() end
            table.insert(owner.timeline, {t = t, kind = x.kind, hidden = owner.hidden_recursive})
        end
    end
    return t
end
function runActions(actor, start)
    local list = actor.actions
    actor.actions = {}
    actor.timeline = actor.timeline or {}
    return run_list(actor, list, start or 0)
end

-- One frame of the engine for the actions of an actor (runActions above ignores frames). As in libgame 1.1.1: an action
-- starts with its own time, loses the whole frame time at once and is done at 0 (0x4d0b4c); a sequence then gives the
-- next action the whole frame time again, in the same frame (0x4d084c), so short actions do not spread over frames.
-- A loop starts over at most once a frame (0x4d0918); a split runs its parts side by side (0x4d0a9c).
local function smooth(t) return t * t * (3 - 2 * t) end
local tick
local function tick_list(owner, x, dt) -- true when the list is through
    x.at = x.at or 1
    while x.list[x.at] do
        if owner.destroyed then return true end
        if not tick(owner, x.list[x.at], dt) then return false end
        x.at = x.at + 1
    end
    return true
end
local function forget(x) -- Action::reset
    x.at, x.left, x.from = nil, nil, nil
    for _,y in ipairs(x.list or {}) do y.done = nil; forget(y) end
end
function tick(owner, x, dt) -- true when the action is done
    if x.kind == "seq" then return tick_list(owner, x, dt) end
    if x.kind == "loop" then
        if tick_list(owner, x, dt) then forget(x) end
        return false
    end
    if x.kind == "split" then
        local all = true
        for _,y in ipairs(x.list) do
            if owner.destroyed then return true end
            y.done = y.done or tick(owner, y, dt)
            all = all and y.done
        end
        return all
    end
    if x.left == nil then
        x.left, x.from = tonumber(x.a) or 0, x.kind == "scale" and owner.scale or nil
    end
    x.left = x.left - dt
    local done = x.left <= 0
    if x.kind == "scale" then
        local t = done and 1 or smooth(1 - x.left / x.a)
        owner.scale = v3f(x.from.x + (x.c.x - x.from.x) * t, x.from.y + (x.c.y - x.from.y) * t, 1)
    elseif x.kind == "lua" and done then x.fn(owner)
    elseif x.kind == "destroy" and done then owner:destroy() end
    return done
end
function frame(actor, dt)
    actor.sequence = actor.sequence or {kind = "seq", list = actor.actions}
    if not actor.destroyed then tick_list(actor, actor.sequence, dt) end
end

-- strings
function lstring(key)
    local s = {key = key, args = {}}
    function s:arg(i, v) self.args[i] = v end
    return s
end

-- save
SAVE = {}
USER = { gold = 0, wave = 1, levels = {}, locked = {} }
UserData = {}
local ud = {}
function ud:getValue(k) return SAVE[k] or "" end
function ud:setValue(k, v) assert(type(v) == "string", "setValue wants a string"); SAVE[k] = v end
function ud:getGold() return USER.gold end
function ud:getCurrentWave() return USER.wave end
function ud:getTypeLevel(n) return USER.levels[n] or 0 end
-- getLocked: the castle items not bought yet (the pit, wall archers, catapults on a fresh save; maingame.lua:697-708)
function ud:getLocked(n) return USER.locked[n] == true end
function UserData.instance() return ud end

-- resource groups: LOG.groups counts adds minus removes (0 = every add was removed again)
LOG.groups = 0
Resources = { get = function() return {
    addResourceGroup = function() LOG.groups = LOG.groups + 1 end,
    removeResourceGroup = function() LOG.groups = LOG.groups - 1 end,
} end }
GameCenterService = { get = function() return nil end }

-- the mods-menu core's switch (util.lua in the game): MOD_ON[name] = false turns an extra off
MOD_ON = { ["offline-achievements"] = true }
function aodd_mod_on(name) return MOD_ON[name] == true end

-- engine and chunks
local chunks = {}
local E = { chunks = chunks, platform = { device = "android", constants = { main_menu_camera = { window = { world_size = v2f(568.9, 320.0) } } } } }
engine = { instance = E }

chunks.pool = {
    get_v2f = v2f, get_v3f = v3f, get_colorf = colorf,
}
local function named(list)
    local t = {}
    for name in list:gmatch("%S+") do t[#t + 1] = {name = name} end
    return t
end
chunks.globals = {
    final_wave = 50,
    ally_units = named("archer armored_guard arthur henry horseman peasant spearman swordboy swordsman torchboy wiseman"),
}
-- events.onShouldExit (the exit prompt) is what Back does in the main menu without the list
LOG.exits = 0
chunks.events = { onShouldExit = function() LOG.exits = LOG.exits + 1 end }
-- upgrade levels: every type has MAX_LEVEL levels in level_stat except those in LEVELS (their own count)
MAX_LEVEL = 5
LEVELS = { the_pit = 1, archer = 10 } -- the 1.1.1 counts (units.lua); arsenal appends archer 11-12
function max_level(name) return LEVELS[name] or MAX_LEVEL end
local function level_stat(name)
    local t = {}
    for i = 1, max_level(name) do t[i] = {} end
    return t
end
chunks.spells = {}
for _,n in ipairs({"vortex","arrow_volley","magic_words","catapults_spell","deathcoaster_spell","super_boomstick_blast"}) do chunks.spells[n] = { level_stat = level_stat(n) } end
chunks.units = {}
for _,n in ipairs({"peasant","swordsman","spearman","archer","arthur","wiseman","armored_guard","horseman","henry","necronomicon","inner_wall_archer","catapults","smithy","the_pit"}) do chunks.units[n] = { level_stat = level_stat(n) } end
-- is there a level above this one (else above the one in the save)? What the game does not know has none
chunks.load = {
    hasNextLevel = function(file, name, at)
        local known = (chunks[file] or {})[name]
        return known ~= nil and (at or UserData.instance():getTypeLevel(name)) < #known.level_stat
    end,
}
local function split(str, pat)
    local t = {}
    for part in string.gmatch(str, "([^" .. pat .. "]+)") do table.insert(t, part) end
    return t
end
chunks.util = {
    getNumberValue = function(id, default)
        local d = ud:getValue(id)
        if #d == 0 then ud:setValue(id, tostring(default or 0)); d = ud:getValue(id) end
        return tonumber(d)
    end,
    setNumberValue = function(id, v) ud:setValue(id, tostring(v)) end,
    loadStringList = function(id) local d = ud:getValue(id); if #d == 0 then return {} end; return split(d, ";") end,
    saveStringList = function(id, list) ud:setValue(id, table.concat(list, ";")) end,
    createWindowWithTexture = function(parent, texture)
        local w = parent:spawn(Window()); w.texture = texture.path; w.size = texture.size; w.receive_input = false; return w
    end,
    playSoundAtCamera = function(uri) table.insert(LOG.sounds, (string.gsub(uri.path or uri, "^%?://", ""))) end,
    createButtonWithTexture = function(parent, texture)
        local b = parent:spawn(Button()); b.texture = texture.path; b.size = texture.size; return b
    end,
}
-- as util.lua: English = painted plate, other languages = blank plate + translated lstring (not our text)
chunks.util.createButtonWithDefaultOrLocale = function(parent, text, format, locale_texture, default_texture)
    local b = chunks.util.createButtonWithTexture(parent, engine.instance.m_language == "en" and default_texture or locale_texture)
    b.locale_text = text
    return b
end
local ratio = v2f(480/1024, 480/1024)
assets = {
    textures = {
        tutorial_window = { path = "texture/UI/game/tutorial_box", size = v2f(720, 192) * ratio },
        achievements_button = { path = "texture/UI/menu/achievements_button", size = v2f(103, 103) * ratio * 0.8 },
        selection_box = { path = "texture/UI/menu/selection_box", size = v2f(648, 569) * ratio },
        back_button = { path = "texture/UI/menu/back_button", size = v2f(139, 75) * ratio },
        check_mark = { path = "texture/UI/menu/options/check", size = v2f(84, 82) * ratio },
        blank_button_locale = { path = "texture/UI/menu/blank_button_locale", size = v2f(139, 75) * ratio },
    },
    sounds = { unlock = { path = "sound/ui/upgrade_01" }, upgrade = { path = "sound/ui/upgrade_05" }, button_click_wav = { path = "sound/ui/button_02" } },
    setTexture = function(actor, texture) actor.texture = texture.path; actor.size = texture.size end,
    playSound = function(s) table.insert(LOG.sounds, s.path) end,
}
chunks.assets = assets

-- the engine's game stack: one top game
ROOT = { owned = {} }
function ROOT:getNumOwned() return #self.owned end
function ROOT:getOwned(i) return self.owned[i + 1] end
E.m_root_game = ROOT

-- input (mainmenu.lua onInputEvents, as creditsmenu.lua and maingame.lua use them): an event list with all()
AndroidEvent = { AndroidEvent_BackButton = 4 }
function AndroidEvent.fast_cast(event) return event end
function new_input_events(list)
    return { all = function() local i = 0; return function() i = i + 1; return list[i] end end }
end
function SingleTouchWindowGame() return new_actor("Game") end
