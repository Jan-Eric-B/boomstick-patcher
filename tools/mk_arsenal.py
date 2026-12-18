"""Maintained source of patches/lua/arsenal.diff (optional mod arsenal): the cut weapons in the game's own
upgrade progression. Counted substitutions on the pristine lua-1.1.1 sources (tools/aodd_gen.py), like
tools/mkluadiffs.py and tools/mk_cut_sounds.py. Edit here and regenerate; do not edit the .diff by hand.

  units.lua    archer: levels 11 and 12 (after the vanilla 10) carry the Explosive Bow (weapon per level,
               load.lua loadItemsForObject reads level_data.weapon first); catapults: level 6 (after the
               vanilla 5)
  weapons.lua  explosive_bow: levels 11 and 12 with a shop dps; catapults_weapon: level 6 fires
               explosive_rocks; new flaming_explosive_bow, so Torch-boy (torch_sword_boy.lua, weapon name
               "flaming_" .. old name) still lights the arrows of a level 11+ archer
  ammo.lua     explosive_arrows: levels 9-12; explosive_rocks: level 6; new flaming_explosive_arrows
  explosive_arrow_ammo.lua  aoddShopNote: one line "Next level: <ammo>" in the upgrade window when the
               next level changes the ammo (also shows the vanilla catapult switch to Flaming Rocks)
  infowindow.lua  one-line hook that calls aoddShopNote through aodd_try (a failing note never blocks the
               Upgrade button)
  load.lua     the run-time switch (Mods page, aodd_mod_on("arsenal")): each extended table carries
               aodd_arsenal_levels, its 1.1.1 level count; while the switch is off getLevelData and
               hasNextLevel stop there, so the shop, the battle and Torch-boy see vanilla 1.1.1 (a unit
               bought at 11-12 / 6 is used at 10 / 5, the save keeps the bought level); "cost" still reads
               the bought level, so a downgrade refunds what was paid

The flaming bow (flaming_archer_bow) is not touched: Torch-boy already hands it to every archer he passes.
The art and sounds (arrow_explode 12-frame sheet, explosive_boulder_01..03, rock_crash_01..02) ship in 1.1.1.

Usage: mk_arsenal.py LUA_SRC_DIR OUT_DIR WORK_DIR
  LUA_SRC_DIR  the unpatched scripts of 1.1.1 under their short names
  OUT_DIR      patches/lua
  WORK_DIR     scratch folder (a/ b/ trees, replaced on each run)
"""
import os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from aodd_gen import Append, Extend, GenError, Sub, write_diff
from aodd_try import SAFE_CALL

TAG = '-- aodd v4 mod arsenal'   # at the end of a line
T = TAG + ':'

# Balance. Archer levels 11, 12: Explosive Bow.
ARCHER_NEW = [  # (level, cost, health)
    (11, 30000, 860),
    (12, 40000, 1030),
]
# explosive_arrows damage per level; 1-8 are Backflip's, 9-10 continue at 0.89 x arrows (their level-8
# ratio, unused by this mod), 11-12 are the archer's new top levels
EXPLOSIVE_ARROWS_NEW = [(9, 130), (10, 155), (11, 175), (12, 210)]
EXPLOSIVE_ARROWS_ALL = [10, 14, 20, 28, 39, 55, 77, 108] + [d for _, d in EXPLOSIVE_ARROWS_NEW]
RELOAD = 1.25
# Torch-boy variant: direct damage x 0.65 (flaming_arrows level 10 is 0.64 x arrows), burn per second as
# flaming_arrows, continued x 1.2 per level past 10
FLAMING_ARROWS_FLAME = [5, 7, 10, 14, 20, 28, 39, 55, 77, 108, 130, 155]
# Wall catapults level 6: Explosive Rocks
CATAPULT_NEW = {'cost': 45000, 'count': 3, 'delay': 2}
CATAPULT_RELOAD = 4
EXPLOSIVE_ROCKS_L6 = 300


def extend(name, count, levels, note):
    """New top levels after the table's 1.1.1 `count` levels (aodd_gen.Extend checks that count), with the
    table's marker: its 1.1.1 level count, read by load.lua while the switch is off."""
    return Extend(name, count, '\t\t%s %s\n%s' % (T, note, levels),
                  '\taodd_arsenal_levels = %d, %s 1.1.1 level count (load.lua: the cap while off)\n' % (count, T))


def lvl(fields):
    return '\t\t{\n' + ''.join('\t\t\t%s = %s,\n' % kv for kv in fields) + '\t\t},\n'


def dps(damage):
    return int(round(damage / RELOAD))


ARCHER_LEVELS = ''.join(lvl([('cooldown', 3), ('cost', c), ('health', h), ('weapon', '"explosive_bow"')])
                        for _, c, h in ARCHER_NEW)

UNITS = [
    extend('archer', 10, ARCHER_LEVELS, 'levels 11 and 12 fire the Explosive Bow (explosive_arrows, splash 25)'),
    extend('catapults', 5, lvl(CATAPULT_NEW.items()),
           'level 6 throws Explosive Rocks (catapults_weapon)'),
]

EXPLOSIVE_BOW_LEVELS = ''.join(lvl([('dps', dps(d)), ('reload_delay', RELOAD)])
                               for l, d in EXPLOSIVE_ARROWS_NEW if l >= 11)


def flaming_explosive_bow():
    levels = ''.join(lvl([('dps', dps(round(d * 0.65))), ('reload_delay', RELOAD)]) for d in EXPLOSIVE_ARROWS_ALL)
    return '''%s the Explosive Bow lit by Torch-boy (he equips "flaming_" .. the weapon's name)
flaming_explosive_bow =
{
\tammo = "flaming_explosive_arrows",
\tlevel_stat =
\t{
%s\t},
\trange = 300,
\ttarget_ally = false,
\ttitle = "Flaming Explosive Bow",
}

''' % (T, levels)


WEAPONS = [
    extend('explosive_bow', 10, EXPLOSIVE_BOW_LEVELS, "levels 11 and 12: the archer's new top levels (dps shown in the shop)"),
    Sub('\nflute =\n{\n', '\n' + flaming_explosive_bow() + 'flute =\n{\n'),
    extend('catapults_weapon', 5, lvl([('ammo', '"explosive_rocks"'), ('reload_delay', CATAPULT_RELOAD)]), 'level 6'),
]


def flaming_explosive_arrows():
    levels = ''.join(lvl([('damage', round(d * 0.65)), ('flame_dps', f), ('speed', 250)])
                     for d, f in zip(EXPLOSIVE_ARROWS_ALL, FLAMING_ARROWS_FLAME))
    return '''%s ammo of flaming_explosive_bow: explosive arrows set alight (splash carries the burn)
flaming_explosive_arrows =
{
\texplosive = true,
\tflaming = true,
\tknockback_multiplier = 0,
\tlevel_stat =
\t{
%s\t},
\ton_deal_damage_sound = "sound/fx/rock_crash_01;sound/fx/rock_crash_02",
\ton_fired_sound = "sound/fx/shoot_arrow1;sound/fx/shoot_arrow2;sound/fx/shoot_arrow3",
\tscript = "explosive_arrow_ammo",
\tsplash_range = 25,
\ttexture = "texture/objects/ammo/flaming_arrow",
\ttitle = "Flaming Explosive Arrows",
\ttrajectory = "arching",
}

''' % (T, levels)


EXPLOSIVE_ARROWS_LEVELS = ''.join(lvl([('damage', d), ('speed', 250)]) for _, d in EXPLOSIVE_ARROWS_NEW)

AMMO = [
    extend('explosive_arrows', 8, EXPLOSIVE_ARROWS_LEVELS, 'levels 9-12 (11 and 12: archer levels 11 and 12)'),
    extend('explosive_rocks', 5, lvl([('damage', EXPLOSIVE_ROCKS_L6), ('speed', 300)]), 'level 6: wall catapults level 6'),
    Sub('\nflaming_rocks =\n{\n', '\n' + flaming_explosive_arrows() + 'flaming_rocks =\n{\n'),
]

SHOP_NOTE = '''

%(T)s the upgrade window names the new ammo when the next level brings one (archer 11: Explosive
-- Arrows, wall catapults 4: Flaming Rocks, 6: Explosive Rocks). English, in Debug Font: the same Roboto
-- Bold as Helvetica-Bold, and its glyph set (A-Z a-z 0-9 : and space) is complete in every language.
-- Called from infowindow.lua (stats branch) through aodd_try, 20 lines before the Upgrade button: an error here
-- costs only the note. Kept in this file (arsenal's own) so the shared infowindow.lua hunk stays one line.
-- Arguments: the last label of the next-level stats column, chunk name, type name, current level, and the x
-- offset from that column to the window's centre. The note hangs below that label, so it follows the number of
-- stat rows and stays above the description (the window anchors the description at its bottom; hidden on its
-- parent Window does not hide the text, so it is drawn: seen on a phone, where the note sat inside
-- that area). force_color: the column is green and a child is drawn in its colour times its parent's. No note
-- while the switch is off (also not the vanilla switch to Flaming Rocks: 1.1.1 has no note).
local aodd_note_titles = {
	explosive_arrows = "Explosive Arrows",
	flaming_rocks = "Flaming Rocks",
	explosive_rocks = "Explosive Rocks",
}

function aoddShopNote(below, chunk_name, name, level, x)
	if chunk_name ~= "units" or not aodd_mod_on("arsenal") then
		return
	end
	local function ammo_at(lvl)
		-- chunks.load, not the header alias: 1.1.1 never uses it in this file, so it may be nil (check_lua_runtime.py)
		local weapon = chunks.load.getStat("units", name, "weapon", lvl)
		return weapon and chunks.load.getStat("weapons", weapon, "ammo", lvl)
	end
	local next_ammo = ammo_at(level + 1)
	local title = next_ammo and next_ammo ~= ammo_at(level) and aodd_note_titles[next_ammo]
	if not title then
		return
	end
	local label = below:spawn(Text())
	local text = lstring("stat")
	text:arg(1, "Next level: " .. title)
	label.text = text
	label.style = "Debug Font"
	label.options = {height = 15, align = TextAlign.Center}
	label.color = pool.get_colorf(1, 0.92, 0.55, 1)
	label.force_color = true
	label.anchor = {Anchor.Anchor_T, Anchor.Anchor_B, pool.get_v3f(x, -6, 1)}
end
''' % {'T': T}

INFOWINDOW = [
    Sub('''\t\tlocal description_label = util.createMultiLineLabel(description_parent, description_text, description_label_format, 275)

\t--No stats: show description and flavor text
''', '''\t\tlocal description_label = util.createMultiLineLabel(description_parent, description_text, description_label_format, 275)
\t\taodd_try("arsenal", chunks.explosive_arrow_ammo.aoddShopNote, next_parent, chunk_name, name, level, -lvl_offset) %s

\t--No stats: show description and flavor text
''' % TAG),
]

LOAD_SWITCH = '''
%(T)s the run-time switch (Mods page). A table the mod extends carries aodd_arsenal_levels,
-- its 1.1.1 level count. While the switch is off every level read stops there: the shop shows MAX at the old
-- cap, and a unit bought higher (archer 11-12, wall catapults 6) is built, shown and played at the old top
-- level. The save keeps the bought level, so switching on again restores it. Read at most once a second:
-- this runs for every unit, weapon and projectile created.
local aodd_arsenal_on, aodd_arsenal_read_at = true, nil

local function aoddArsenalCap(type_data) -- the level count to use, or nil for all levels
	local levels = type_data.aodd_arsenal_levels
	if levels == nil then
		return nil
	end
	local now = os.time()
	if now ~= aodd_arsenal_read_at then
		aodd_arsenal_read_at = now
		aodd_arsenal_on = aodd_mod_on("arsenal")
	end
	if aodd_arsenal_on then
		return nil
	end
	return levels
end

''' % {'T': T}

LOAD = [
    Sub('\n-- Helper Functions\nfunction hasNextLevel(', LOAD_SWITCH + '-- Helper Functions\nfunction hasNextLevel('),
    Sub('''	level = level + 1
	local level_data = type_data.level_stat[level]
''', '''	level = level + 1
	if level > (aoddArsenalCap(type_data) or level) then %s
		return false
	end
	local level_data = type_data.level_stat[level]
''' % TAG),
    Sub('''function getLevelData(type_data, level)
	level = clampi(level, 1, #type_data.level_stat)
''', '''function getLevelData(type_data, level, aodd_bought) %s aodd_bought = ignore the switch
	level = clampi(level, 1, (not aodd_bought and aoddArsenalCap(type_data)) or #type_data.level_stat)
''' % T),
    Sub('''	local level_data = getLevelData(type_data, level)

	if level_data == nil then
		return type_data[stat_name]
''', '''	local level_data = getLevelData(type_data, level, stat_name == "cost") %s a bought level keeps its price (refund)

	if level_data == nil then
		return type_data[stat_name]
''' % T),
]

MODS = {
    'arsenal': {
        'load.lua': LOAD,
        'units.lua': UNITS,
        'weapons.lua': WEAPONS,
        'ammo.lua': AMMO,
        'explosive_arrow_ammo.lua': [Append('\n\n' + SAFE_CALL + SHOP_NOTE[1:])],
        'infowindow.lua': INFOWINDOW,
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
