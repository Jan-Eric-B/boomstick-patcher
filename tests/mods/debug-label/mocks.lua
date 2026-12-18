-- Desktop mocks of the AoDD engine API that the Options DEBUG entry and the debug options window touch while they
-- are built (created() and updateUI(); the on_release actions are not run). Loaded by check_debug_labels.py into
-- Lua 5.1 (lupa). Modelled on tests/mods/mods-menu/harness/mocks.lua; only bindings Backflip's 1.1.1 scripts use themselves.
-- Not game code.
local vmt = {}
vmt.__index = vmt
vmt.__mul = function(a, b) if type(b) == "number" then return v2f(a.x * b, a.y * b) end return v2f(a.x * b.x, a.y * b.y) end
vmt.__add = function(a, b) return v2f(a.x + b.x, a.y + b.y) end
vmt.__sub = function(a, b) return v2f(a.x - b.x, a.y - b.y) end
function v2f(x, y) return setmetatable({x = x, y = y}, vmt) end
function v3f(x, y, z) return setmetatable({x = x, y = y, z = z}, vmt) end
function colorf(r, g, b, a) return {r = r, g = g, b = b, a = a} end
TextAlign = { Left = 0, Center = 1, Right = 2 }
Anchor = {}
for _, n in ipairs({"Anchor_L","Anchor_R","Anchor_T","Anchor_B","Anchor_C","Anchor_TL","Anchor_TR","Anchor_BL","Anchor_BR"}) do Anchor[n] = n end

-- Actors. A Text keeps every text it is given (label.text = lstring: the engine reads the string when it is
-- assigned, so a shared stat_string changed later does not change the label), so the check sees each state.
local Actor = {}
-- lstring objects; Text.text takes nothing else: libgame 1.1.1 binds only
-- Text::setText(engine::localization::lstring const&), so a plain string raises on the device
local lmt = {}
lmt.__index = lmt
local function new_actor(kind)
    local a = {kind = kind, children = {}, texts = {}, size = v2f(40, 20), hidden = false, color = colorf(1, 1, 1, 1)}
    return setmetatable(a, {
        __index = function(t, k)
            if k == "text" then return rawget(t, "_text") end
            return Actor[k]
        end,
        __newindex = function(t, k, v)
            if k == "text" then
                if getmetatable(v) ~= lmt then error("Text.text: lstring expected, got " .. type(v), 2) end
                rawset(t, "_text", v)
                table.insert(rawget(t, "texts"), type(v) == "table" and v.value or v)
            else
                rawset(t, k, v)
            end
        end,
    })
end
function Actor:spawn(child) rawset(child, "parent", self); table.insert(self.children, child); return child end
function Window() return new_actor("Window") end
function Button() return new_actor("Button") end
function Text() return new_actor("Text") end
function SpriteActor() return new_actor("SpriteActor") end

-- every Text below a root: {style, {texts...}}
function collect_texts(root, out)
    out = out or {}
    for _, c in ipairs(root.children) do
        if c.kind == "Text" then table.insert(out, {style = rawget(c, "style"), texts = rawget(c, "texts")}) end
        collect_texts(c, out)
    end
    return out
end

function lmt:arg(i, s) self.value = s end
function lstring(id) return setmetatable({id = id, value = id}, lmt) end

STATE = { wave = 1, locked = {iron_fist = true, chainsaw = true}, gold = 0 }
UserData = { instance = function() return {
    getCurrentWave = function() return STATE.wave end,
    setCurrentWave = function(_, v) STATE.wave = v end,
    getLocked = function(_, k) return STATE.locked[k] end,
    setLocked = function(_, k, v) STATE.locked[k] = v end,
    getGold = function() return STATE.gold end,
    setGold = function(_, v) STATE.gold = v end,
} end }

local function texture(n, w, h) return { name = n, size = v2f(w, h) } end
local assets = { textures = {}, sounds = { button_click_wav = "click" } }
for n, s in pairs({ legal_button = {98.4, 29.5}, coinstore_button = {190.3, 48.8},
                    blank_button_locale = {65.2, 35.2}, music_button_locale = {121.9, 52.5},
                    check_mark = {39.4, 38.4}, back_button = {98.4, 29.5},
                    castle_front_background = {568.0, 320.0} }) do
    assets.textures[n] = texture(n, s[1], s[2])
end
function assets.setTexture(actor, tex) rawset(actor, "texture", tex); actor.size = tex.size end
function assets.playSound(s) end

local pool = { get_v3f = v3f, get_v2f = v2f, get_colorf = colorf }
local class = {
    new = function(t) return t end,
    spawner = function(base, cls) return function() end end,
}
-- util: filled by check_debug_labels.py with Backflip's own createButtonWithText, createButtonWithTexture and
-- createButtonWithTextAndTexture
local util = {}

ENGINE = {
    m_language = "en",
    m_default_language_used = true,
    g_god_mode = false,
    chunks = { assets = assets, pool = pool, util = util, events = {}, class = class },
    platform = { constants = { main_menu_camera = { window = { world_size = v2f(568.9, 320) } } } },
}
engine = { instance = ENGINE }
chunks = ENGINE.chunks  -- for the util.lua functions, which refer to chunks.assets

function set_language(code)
    ENGINE.m_language = code
    ENGINE.m_default_language_used = (code == "en")
end

-- aodd_mod_on comes from the mods-menu core (util.lua); every variant reads its own switch with it
function aodd_mod_on(name) return true end
