"""A failing mod helper must not cut Backflip's code short (cut-sounds hooks).
Usage: python -I cut_sounds_hooks_test.py PATCHED_LUA_DIR   (lua-1.1.1 with cut-sounds applied; needs lupa)
Run by check-combos.sh. A second part asks whether the nine sounds really play, with the shipped data of
units.lua and spells.lua and a clock: each at its moment while the switch is on, none while it is off, the limits of the
pit (20 s between two lines, 0.3 s between two splashes), and the same random draws as 1.1.1 with the switch off.
Loads the real patched functions (maingame.lua onCastSpell / castCurrentSpell, pit.lua whole file,
load.lua aoddCutSounds + playNextSpawnSound) into Lua 5.1 (lupa) against small mocks."""
import os, sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools'))
import paths  # noqa: E402
paths.need('lupa', 'scripts')
from lupa.lua51 import LuaRuntime  # noqa: E402

src = sys.argv[1]
read = lambda f: open(os.path.join(src, f), encoding='latin-1').read()


def func(text, header):
    a = text.index(header)
    b = text.index('\nend\n', a) + 5
    return text[a:b]


MOCK = r'''
LOG = {}
local function log(s) LOG[#LOG + 1] = s end
MODON = true      -- value of aodd_mod_on
MODFAIL = false   -- aodd_mod_on raises (a mod-side fault)
function aodd_mod_on(name)
    if MODFAIL then error("injected mod fault") end
    return MODON
end
local V3 = {}
V3.__index = V3
V3.__add = function(a, b) return setmetatable({x = a.x + b.x, y = a.y + b.y, z = a.z + b.z}, V3) end
V3.__sub = function(a, b) return setmetatable({x = a.x - b.x, y = a.y - b.y, z = a.z - b.z}, V3) end
function v3f(x, y, z) return setmetatable({x = x, y = y, z = z}, V3) end
pool = {get_v3f = v3f, get_colorf = function() return {} end}
STATS = {spells = {zap = {on_cast_event_sound = "a;b", on_button_press_sound = "c",
                          script = "zapscript", aodd_cut_cast_event_sound = "x", aodd_cut_button_press_sound = "y"}},
         units = {witch = {aodd_cut_spawn_sound = "w"}, plain = {on_spawn_sound = "s1"}}}
function getStat(f, t, k) local e = STATS[f] and STATS[f][t]; return e and e[k] end
util = {
  splitString = function(s, sep) local r = {} for p in string.gmatch(s, "[^;]+") do r[#r + 1] = p end return r end,
  playRandomSoundFromTable = function(t) log("play:" .. table.concat(t, ",")) end,
  playSoundLeftOfCamera = function(p) log("left:" .. p) end,
  playSoundAtCamera = function(p) log("cam:" .. p) end,
}
chunks = {load = {getStat = getStat}, util = util, units = STATS.units,
          zapscript = {cast = function() log("CAST") return true end},
          class = {inherit = function(base) return function(t) t.super = base return t end end,
                   gameObjectBinder = function() end},
          baseunit = {LuaBaseUnit = {}}, achievements = {unitKnockedIntoPit = function() log("KNOCKED") end}}
achievements = {spellCast = function() log("achv") end}
analytics = {sendSpellCast = function() end}
chunks.pool = pool
engine = {instance = {chunks = chunks}}
function module() end
globals = {non_user_targeted_spell_offset = v3f(0, 0, 0)}
-- castCurrentSpell
local orders = {clearOrders = function() end, addOrder = function() log("ORDER") end}
local render = {render_actor = {getWorldLocation = function() return v3f(10, 0, 0) end, clearActions = function() end}}
function PartOrdersIndex() return {get = function() return orders end} end
function PartRenderIndex() return {get = function() return render end} end
function CastOrder() return {} end
PartOrders = {QUEUE_END = 1, QUEUE_FIRST = 2}
-- pit
local function action() return {addAction = function() end} end
SplitAction = action SequenceAction = action
RotateAction = function() return {} end MoveOffsetAction = RotateAction ScaleAction = RotateAction
KnockbackOrder = RotateAction
InterpAction = {Smooth = 1, Fall = 2, Ramp = 3}
GameObject = {TEAM_NEUTRAL = 1, TEAM_ENEMY = 2}
SpriteActor = {fast_cast = function() return {size = {y = 10}} end}
CALLBACKS = {}
LuaAction = function(t, fn) CALLBACKS[#CALLBACKS + 1] = fn return {} end
CLOCK = 100
function new_pit(clock_fails)
    local mg = {getGameTime = function() if clock_fails then error("injected clock fault") end return CLOCK end}
    local owner = {label = "pit", location = v3f(0, 0, 0), getMainGame = function() return mg end,
                   getWorldLocation = function() return v3f(0, 0, 0) end, getObjectIndex = function() return 1 end}
    return owner
end
function new_object()
    return {label = "orc", location = v3f(0, 0, 0), getWorldLocation = function() return v3f(10, 0, 0) end,
            getObjectIndex = function() return 2 end, clearActions = function() end,
            addAction = function() end, die = function() log("DIE") end}
end
'''

lua = LuaRuntime(unpack_returned_tuples=True)
lua.execute(MOCK)
from aodd_try import SAFE_CALL  # noqa: E402
if SAFE_CALL not in read('load.lua'):
    sys.exit('FAIL load.lua does not carry the safe call of cut-sounds')
lua.execute(SAFE_CALL)   # it stands at the top level of load.lua, outside the functions cut out below
mg = read('maingame.lua')
lua.execute('LuaMainGame = {}\n' + func(mg, 'function LuaMainGame:onCastSpell(') + func(mg, 'function LuaMainGame:castCurrentSpell('))
ld = read('load.lua')
a = ld.index('function aoddCutSounds(')
lua.execute(ld[a:ld.index('\nend\n', a) + 5] + '\nchunks.load.aoddCutSounds = aoddCutSounds')
a = ld.index('local function aoddCutSpawnSound(')
lua.execute('local util, chunks = util, chunks\n main_sound_set = {"s1"}\n main_sound_index = 0\n'
            'function findStringInSet(s, set) for _, v in ipairs(set) do if v == s then return true end end end\n'
            + ld[a:ld.index('\nend\n', ld.index('function playNextSpawnSound(', a)) + 5])
# the block of loadObject that picks the sound of a death, up to the list it picks from
a = ld.index('\tlocal on_death_sound = level_data.on_death_sound or type_data.on_death_sound\n')
lua.execute('function death_sounds(level_data, type_data)\n' + ld[a:ld.index('\tif on_death_sound then\n', a)] + '\treturn on_death_sound\nend')
pit = read('pit.lua')
module = 'module(...,package.seeall)'
with open(os.path.join(paths.SCRIPTS, 'pit.lua'), encoding='latin-1') as f:
    lua.execute(f.read().replace(module, '', 1) + '\nORIGINAL_PIT = LuaPit')
lua.execute(pit.replace(module, '', 1))
lua.execute('DATA = {}')
for name in ('units', 'spells'):
    load = lua.eval('function(name, source) local f = assert(loadstring(source, name)); local e = setmetatable({}, {__index = _G}); '
                    'setfenv(f, e); f(); DATA[name] = e end')
    load(name, read(name + '.lua').replace(module, '', 1))

lua.execute(r'''
local failures, n = {}, 0
local function check(name, cond, extra)
    n = n + 1
    if not cond then failures[#failures + 1] = name .. (extra and (" :: " .. tostring(extra)) or "") end
end
local function has(s) for _, l in ipairs(LOG) do if l == s then return true end end return false end
local function reset(on, fail) LOG = {} CALLBACKS = {} MODON = on MODFAIL = fail end
local game = LuaMainGame

-- onCastSpell
reset(true, false); game:onCastSpell({}, "zap", nil)
check("cast: on  -> cut sound joins the pool", has("play:a,b,x") and has("CAST"), table.concat(LOG, "|"))
reset(false, false); game:onCastSpell({}, "zap", nil)
check("cast: off -> 1.1.1 list", has("play:a,b") and has("CAST"), table.concat(LOG, "|"))
reset(true, true); local ok, err = pcall(game.onCastSpell, game, {}, "zap", nil)
check("cast: mod fault -> no error, spell still cast", ok and has("CAST"), err)
check("cast: mod fault -> 1.1.1 sound list kept", has("play:a,b"), table.concat(LOG, "|"))

-- castCurrentSpell
local self = setmetatable({m_ash = {get = function() return {location = v3f(0,0,0)} end}}, {__index = LuaMainGame})
reset(true, false); LuaMainGame.castCurrentSpell(self, "zap", v3f(0,0,0))
check("press: on -> cut sound joins the pool", has("play:c,y") and has("ORDER"), table.concat(LOG, "|"))
reset(true, true); ok, err = pcall(LuaMainGame.castCurrentSpell, self, "zap", v3f(0,0,0))
check("press: mod fault -> no error, order still queued", ok and has("ORDER"), err)
check("press: mod fault -> 1.1.1 sound list kept", has("play:c"), table.concat(LOG, "|"))

-- throwIntoPit
local function throw(clock_fails)
    reset(true, false)
    local inst = setmetatable({owner = new_pit(clock_fails), m_object_count = 0,
                               incrementCount = function() end, decrementCount = function() LOG[#LOG + 1] = "DEC" end}, {__index = LuaPit})
    local ok, err = pcall(LuaPit.throwIntoPit, inst, new_object())
    local cbok, cberr = true, nil
    if ok then for _, f in ipairs(CALLBACKS) do local o, e = pcall(f) if not o then cbok, cberr = false, e end end end
    return ok, err, cbok, cberr
end
math.randomseed(1)
local ok, err, cbok, cberr = throw(false)
check("pit: healthy throw completes", ok and has("KNOCKED"), err)
ok, err, cbok, cberr = throw(true)
check("pit: mod fault -> throw still completes", ok and has("KNOCKED"), err)
check("pit: mod fault -> landing callback runs clean", cbok, cberr)

-- playNextSpawnSound (the witch has no spawn line of her own)
reset(true, false); playNextSpawnSound("witch", {})
check("spawn: on -> witch line", has("left:?://w"), table.concat(LOG, "|"))
reset(false, false); playNextSpawnSound("witch", {})
check("spawn: off -> silent", #LOG == 0, table.concat(LOG, "|"))
reset(true, true); ok, err = pcall(playNextSpawnSound, "witch", {})
check("spawn: mod fault -> no error", ok, err)
reset(true, false); playNextSpawnSound("plain", {})
check("spawn: unit with lines keeps 1.1.1 rotation", has("left:?://s1"), table.concat(LOG, "|"))

-- the shipped data: what plays, and when ------------------------------------------------------------------------------
STATS.units, STATS.spells = DATA.units, DATA.spells
chunks.units, chunks.spells = DATA.units, DATA.spells
DATA.spells.vortex.script, DATA.spells.catapults_spell.script = "zapscript", "zapscript"
NINE = {"sound/fx/pit_splash_03", "sound/fx/vortex_03", "sound/objects/effects/arthur_catapults_off",
        "sound/objects/effects/arthur_to_the_pit_with_him",
        "sound/objects/effects/peasant_into_the_pit_with_those_bloodthirsy_sons_of_boars",
        "sound/objects/skills/ash_ready_the_catapults", "sound/objects/units/death/ash_yell1",
        "sound/objects/units/death/ash_yell2", "sound/objects/units/spawn/witch_you_shall_die"}
local draws, real_random = 0, math.random
math.random = function(...) draws = draws + 1 return real_random(...) end
local function heard(into)      -- the cut sounds in the log
    local n = 0
    for _, l in ipairs(LOG) do
        for _, s in ipairs(NINE) do
            if string.find(l .. ",", s .. ",", 1, true) or string.find(l .. ";", s .. ";", 1, true) then into[s] = true n = n + 1 end
        end
    end
    return n
end
local function others(on)       -- the two spells, the witch, the death of Ash
    local n, all = 0, {}
    for _, run in ipairs({function() game:onCastSpell({}, "vortex", nil) end,
                          function() LuaMainGame.castCurrentSpell(self, "catapults_spell", v3f(0,0,0)) end,
                          function() playNextSpawnSound("witch", {}) end,
                          function() LOG[#LOG + 1] = "death:" .. death_sounds(DATA.units.ash.level_stat[1], DATA.units.ash) end}) do
        reset(on, false) run() n = n + heard(all)
    end
    return n, all
end
local n_on, all = others(true)
local n_off = others(false)
check("data: on -> vortex, both catapult lines, the witch and both screams", n_on == 6, n_on)
check("data: off -> none of them", n_off == 0, n_off)
reset(true, false)
check("data: the 1.1.1 death lines stay in the list", #util.splitString(death_sounds(DATA.units.ash.level_stat[1], DATA.units.ash)) == 7)
check("data: only Ash got screams", death_sounds(DATA.units.witch.level_stat[1], DATA.units.witch) == "sound/objects/units/death/witch_yell")

-- 400 throws half a second apart, as a full pit does; returns {lines at, splashes at}, the draws
local function pit_run(on)
    reset(on, false)
    CLOCK, draws = 100, 0
    math.randomseed(7)
    local say = print
    print = function() end      -- the pit reports every throw
    local inst = setmetatable({owner = new_pit(false), m_object_count = 0, incrementCount = function() end, decrementCount = function() end}, {__index = LuaPit})
    local lines, splashes, names = {}, {}, {}
    for i = 1, 400 do
        LOG, CALLBACKS = {}, {}
        LuaPit.throwIntoPit(inst, new_object())
        for _, l in ipairs(LOG) do if string.find(l, "play:", 1, true) then lines[#lines + 1] = CLOCK end end
        heard(names)
        CLOCK = CLOCK + 0.1
        LOG = {}
        for _, f in ipairs(CALLBACKS) do f() end
        for _, l in ipairs(LOG) do if l == "cam:?://sound/fx/pit_splash_03" then splashes[#splashes + 1] = CLOCK end end
        heard(names)
        CLOCK = CLOCK + (i % 2 == 0 and 0.4 or 0.1)
    end
    print = say
    return lines, splashes, names, draws
end
local function closest(t)
    local least = math.huge
    for i = 2, #t do least = math.min(least, t[i] - t[i - 1]) end
    return least
end
local lines, splashes, names = pit_run(true)
for k in pairs(names) do all[k] = true end
check("pit: on -> lines, at least 20 s apart", #lines >= 3 and closest(lines) >= 20, #lines .. " lines, " .. closest(lines))
check("pit: on -> splashes, at least 0.3 s apart", #splashes >= 100 and #splashes < 400 and closest(splashes) >= 0.3 - 1e-6, #splashes .. ", " .. closest(splashes))
lines, splashes, names, draws_off = pit_run(false)
check("pit: off -> silent", #lines == 0 and #splashes == 0 and next(names) == nil)
LuaPit = ORIGINAL_PIT
local _, _, _, draws_original = pit_run(false)
check("pit: off -> the random draws of 1.1.1", draws_off == draws_original and draws_off == 800, draws_off .. " and " .. draws_original)
for _, s in ipairs(NINE) do check("all nine sounds are heard: " .. s, all[s]) end

if #failures > 0 then print(#failures .. " of " .. n .. " FAILED") for _, f in ipairs(failures) do print("  FAIL " .. f) end FAILED = true
else print("all " .. n .. " checks passed") end
''')
sys.exit(1 if lua.eval('FAILED') else 0)
