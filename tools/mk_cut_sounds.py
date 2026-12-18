"""Maintained source of patches/lua/cut-sounds.diff (optional mod cut-sounds): the 9 sounds that every
version ships but no version plays (no Lua or libgame reference, iPhone 1.0.1 to Android 1.1.1), each at
a moment that matches its folder and the game's own voice-line rules. Counted substitutions on the
pristine lua-1.1.1 sources (tools/aodd_gen.py), like tools/mkluadiffs.py. Edit here and regenerate; do
not edit the .diff by hand.

Switchable (Mods page): the data tables keep every 1.1.1 sound
field unchanged; the cut sounds sit in their own fields (aodd_cut_*), and the code that picks a sound adds
them only while aodd_mod_on("cut-sounds") is true. Off = the 1.1.1 lists, the same random draws.

  spells.lua  catapults_spell.aodd_cut_button_press_sound: Ash "Ready the catapults!", Arthur
              "Catapults ... off!" (sound/objects/{skills,effects}); vortex.aodd_cut_cast_event_sound:
              vortex_03
  maingame.lua castCurrentSpell / onCastSpell add them to the button / cast pool (load.aoddCutSounds),
              so one of three per Catapult Volley press, one of two per vortex cast; checked per press
  units.lua   ash.aodd_cut_death_sound: ash_yell1, ash_yell2 (units/death); witch.aodd_cut_spawn_sound:
              witch_you_shall_die (units/spawn; the witch had no spawn line)
  load.lua    loadObject adds Ash's screams to his death pool when he is created (each battle), so 2 of 7
              lost battles end with a scream; playNextSpawnSound plays the witch's line at each witch spawn
              (a unit without spawn lines; played directly, the shared spawn-line rotation stays 1.1.1)
  pit.lua     an enemy thrown into the pit: Arthur "To the pit with him!" or the peasant "Into the pit
              with those bloodthirsty sons of boars!" (objects/effects), on half of the throws, at most
              one line per 20 s of game time; pit_splash_03 when the body lands, at most one per 0.3 s;
              the switch is read once per pit (each battle)

Every call into this mod's code from inside a Backflip function runs through aodd_try (aoddCutSounds in
onCastSpell / castCurrentSpell, aoddPitLine and aoddPitSplash in throwIntoPit, aoddCutSpawnSound in
playNextSpawnSound), so an error in the mod can never cut the game's own code short; if aoddCutSounds fails,
the 1.1.1 sound list stays. Test: tests/cut_sounds_hooks_test.py (faults put in, Lua 5.1 via lupa).

The files are shipped in 1.1.1 under their own names, so no asset change is needed; ios-audio and its
variants convert all 9 (lossless), android110-audio too.

Usage: mk_cut_sounds.py LUA_SRC_DIR OUT_DIR WORK_DIR
  LUA_SRC_DIR  the unpatched scripts of 1.1.1 under their short names
  OUT_DIR      patches/lua
  WORK_DIR     scratch folder (a/ b/ trees, replaced on each run)
"""
import os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from aodd_gen import GenError, Region, Sub, write_diff
from aodd_try import SAFE_CALL

T = '-- aodd v4 mod cut-sounds:'
FX = 'sound/fx/'
EFFECTS = 'sound/objects/effects/'

SPELLS = [
    Region('catapults_spell =\n', '\n}\n', [Sub(
        '\ton_button_press_sound = "sound/objects/skills/ash_catapults",\n',
        '\ton_button_press_sound = "sound/objects/skills/ash_catapults",\n'
        '\t%s Ash and Arthur lines that no version played, added to the pool while the switch is on\n'
        '\taodd_cut_button_press_sound = "sound/objects/skills/ash_ready_the_catapults;%sarthur_catapults_off",\n'
        % (T, EFFECTS))]),
    Region('vortex =\n', '\n}\n', [Sub(
        '\ton_cast_event_sound = "sound/fx/the_wrong_book_special_attack",\n',
        '\ton_cast_event_sound = "sound/fx/the_wrong_book_special_attack",\n'
        '\t%s vortex_03, shipped but never played, added to the pool while the switch is on\n'
        '\taodd_cut_cast_event_sound = "%svortex_03",\n' % (T, FX))]),
]

UNITS = [
    Sub('\ton_death_sound = ash_spawn_string,\n',
        '\ton_death_sound = ash_spawn_string,\n'
        '\t%s Ash\'s two death screams (units/death), shipped but never played, join his pool\n'
        '\taodd_cut_death_sound = "sound/objects/units/death/ash_yell1;sound/objects/units/death/ash_yell2",\n' % T),
    Region('witch =\n', '\n}\n', [Sub(
        '\ton_death_sound = "sound/objects/units/death/witch_yell",\n',
        '\ton_death_sound = "sound/objects/units/death/witch_yell",\n'
        '\t%s her spawn line (units/spawn), shipped but never played (the witch had none)\n'
        '\taodd_cut_spawn_sound = "sound/objects/units/spawn/witch_you_shall_die",\n' % T)]),
]

LOAD = [
    Sub('''function playNextSpawnSound(type_name, game)
''', SAFE_CALL + '''
%(T)s the cut sounds sit in their own data fields (aodd_cut_*); while the
-- Mods page switch is on they join the sound list at the point of use, off = the 1.1.1 list unchanged.
function aoddCutSounds(list, data_file_name, type_name, field)
	if list == nil then
		return list
	end
	local extra = getStat(data_file_name, type_name, field)
	if extra and aodd_mod_on("cut-sounds") then
		return list .. ";" .. extra
	end
	return list
end

%(T)s a unit without spawn lines (the witch) plays its cut line at each spawn, directly,
-- so the shared spawn-line rotation (main_sound_set, built at startup) stays exactly 1.1.1.
local function aoddCutSpawnSound(type_name, game)
	local data = chunks.units[type_name]
	local line = data and data.aodd_cut_spawn_sound
	if line and aodd_mod_on("cut-sounds") then
		util.playSoundLeftOfCamera("?://" .. line, game)
	end
end

function playNextSpawnSound(type_name, game)
''' % {'T': T}),
    Region('function playNextSpawnSound(type_name, game)\n', '\nend\n', [Sub(
        '''	if on_spawn_sound_list == nil or #on_spawn_sound_list == 0 then
		return
''', '''	if on_spawn_sound_list == nil or #on_spawn_sound_list == 0 then
		aodd_try("cut-sounds", aoddCutSpawnSound, type_name, game) %s an error can never cut the spawn routine short
		return
''' % T[:-1])]),
    Sub('''	local on_death_sound = level_data.on_death_sound or type_data.on_death_sound
''', '''	local on_death_sound = level_data.on_death_sound or type_data.on_death_sound
	local aodd_cut = level_data.aodd_cut_death_sound or type_data.aodd_cut_death_sound %(T)s Ash's screams
	if on_death_sound and aodd_cut and aodd_mod_on("cut-sounds") then
		on_death_sound = on_death_sound .. ";" .. aodd_cut
	end
''' % {'T': T}),
]

MAINGAME = [
    Sub('''	local on_cast_event_sounds = chunks.load.getStat("spells", spell_type, "on_cast_event_sound")
''', '''	local on_cast_event_sounds = chunks.load.getStat("spells", spell_type, "on_cast_event_sound")
	%(T)s through aodd_try: an error here must never cut the spell short; on failure the 1.1.1 list stays
	local aodd_ok, aodd_sounds = aodd_try("cut-sounds", chunks.load.aoddCutSounds, on_cast_event_sounds, "spells", spell_type, "aodd_cut_cast_event_sound")
	if aodd_ok then on_cast_event_sounds = aodd_sounds end
''' % {'T': T}),
    Sub('''	local on_button_press_sounds = chunks.load.getStat("spells", spell_type, "on_button_press_sound")
''', '''	local on_button_press_sounds = chunks.load.getStat("spells", spell_type, "on_button_press_sound")
	%(T)s through aodd_try: an error here must never stop the cast order; on failure the 1.1.1 list stays
	local aodd_ok, aodd_sounds = aodd_try("cut-sounds", chunks.load.aoddCutSounds, on_button_press_sounds, "spells", spell_type, "aodd_cut_button_press_sound")
	if aodd_ok then on_button_press_sounds = aodd_sounds end
''' % {'T': T}),
]

PIT = [
    Sub('''LuaPit = chunks.class.inherit(chunks.baseunit.LuaBaseUnit)
{
    m_object_count = 0,
    m_main_game = nil,
}
''', '''LuaPit = chunks.class.inherit(chunks.baseunit.LuaBaseUnit)
{
    m_object_count = 0,
    m_main_game = nil,
    m_aodd_next_line = 0.0,   %(T)s game time of the next allowed pit line
    m_aodd_next_splash = 0.0, %(T)s game time of the next allowed splash
    m_aodd_on = nil,          %(T)s the Mods page switch, read once per pit (battle)
}

%(T)s the two pit lines (sound/objects/effects) and pit_splash_03, shipped but never played.
-- A line on half of the throws, at most one per 20 s of game time (Ash's kill lines: 3 s, fewer in later
-- waves); the splash when the body lands, at most one per 0.3 s, for pits that swallow a group at once.
-- Switch off: both return before any random draw, so the pit plays exactly as in 1.1.1.
local aodd_pit_lines = {
    "%(E)sarthur_to_the_pit_with_him",
    "%(E)speasant_into_the_pit_with_those_bloodthirsy_sons_of_boars",
}
local aodd_pit_line_gap = 20.0
local aodd_pit_line_chance = 0.5
local aodd_pit_splash_gap = 0.3

function LuaPit:aoddOn()
    if self.m_aodd_on == nil then
        self.m_aodd_on = aodd_mod_on("cut-sounds")
    end
    return self.m_aodd_on
end

function LuaPit:aoddPitLine()
    if not self:aoddOn() then
        return
    end
    local now = self.owner:getMainGame():getGameTime()
    if now >= self.m_aodd_next_line and math.random() < aodd_pit_line_chance then
        self.m_aodd_next_line = now + aodd_pit_line_gap
        chunks.util.playRandomSoundFromTable(aodd_pit_lines, {priority=10.0}) -- chunks.util: pit.lua never uses its alias
    end
end

function LuaPit:aoddPitSplash()
    if not self:aoddOn() then
        return
    end
    local now = self.owner:getMainGame():getGameTime()
    if now >= self.m_aodd_next_splash then
        self.m_aodd_next_splash = now + aodd_pit_splash_gap
        chunks.util.playSoundAtCamera("?://%(F)spit_splash_03", {priority=1.0})
    end
end
''' % {'T': T, 'E': EFFECTS, 'F': FX}),
    Sub('''        if math.abs(dist_x) < range then
''', '''        if math.abs(dist_x) < range then
            aodd_try("cut-sounds", self.aoddPitLine, self) %s an error can never cut the throw short
''' % T[:-1]),
    Sub('''                object:die();
                self:decrementCount();
''', '''                object:die();
                self:decrementCount();
                aodd_try("cut-sounds", self.aoddPitSplash, self); %s an error can never cut this short
''' % T[:-1]),
]

MODS = {
    'cut-sounds': {
        'spells.lua': SPELLS,
        'units.lua': UNITS,
        'pit.lua': PIT,
        'load.lua': LOAD,
        'maingame.lua': MAINGAME,
    },
}


def main(argv):
    if len(argv) != 4:
        sys.exit(__doc__)
    src, out, work = argv[1:4]
    try:
        for mod, files in MODS.items():
            print('wrote', write_diff(mod, files, src, out, work))
    except GenError as e:
        sys.exit(str(e))


if __name__ == '__main__':
    main(sys.argv)
