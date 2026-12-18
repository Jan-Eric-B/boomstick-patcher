"""Maintained source of patches/lua/endless-2011.diff (optional mod endless-2011): switches the
endless-mode wave generator between Android 1.1.1 (2016, switch off) and iPhone 1.0.1 (2011, switch on).
The switch is the Mods page row "endless-2011" (aodd_mod_on of the mod mods-menu); each
endless run reads it once in created(). Counted substitutions on the pristine lua-1.1.1 sources (tools/aodd_gen.py), like tools/mkluadiffs.py. Edit here and regenerate; do not edit the .diff by hand.

Usage: mk_endless_2011.py LUA_SRC_DIR OUT_DIR WORK_DIR
  LUA_SRC_DIR  the unpatched scripts of 1.1.1 under their short names
  OUT_DIR      patches/lua
  WORK_DIR     scratch folder (a/ b/ trees, replaced on each run)
"""
import os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from aodd_gen import GenError, Region, Sub, write_diff

T = '-- aodd v4 mod endless-2011:'
SCORE_KEY = 'aodd_endless_2011_score'  # custom group, best score of 2011 runs

ENDLESS_HEAD = '''local stat_string = lstring("stat")

@T@ switchable generator. The Mods page switch (aodd_mod_on("endless-2011"))
-- picks it; each run reads it once in created(), so a change takes effect at the next endless run.
-- 2016 = this file unchanged. 2011 = the iPhone 1.0.1 generator (scripts/tutorials/endless.luc, May 2011),
-- restored from its bytecode; it differs only in:
--   spawnPushBack: every push-back group leads with a level-2 horseback skeleton (counted as an enemy),
--     and its switch to ranged picks spear 20%, crossbow 30%, horseback 50% (2016: spear 50%, crossbow 50%,
--     no horsebacks in endless); horseback levels per challenge as in 1.0.1 (aodd_horseback_levels_2011);
--   tick, boss: math.random(7) instead of 15, and when Evil Ash is picked Evil Sheila comes with him
--     if (10 - r) > challenge / 2;
--   tick, front line past 80% while allies outnumber enemies: challenge + 1 on every such frame, with no cap
--     at 10.
-- 2011 runs keep their own best score (key @SCORE_KEY@). checkForGateCamping keeps the 2015 nil check
-- in both modes (1.0.1 raised a Lua error there when no enemy or no ally was on the field).
local AODD_2011_SCORE_KEY = "@SCORE_KEY@"
-- The 1.0.1 horseback level table. Only rows 4, 6 and 8 differ from units.horseback_skeleton.levels of 1.1.1:
-- row 4 {1,1,2} (1.1.1: {1,1,1,2}), row 6 {1,2,2} (1.1.1: {1,2}), row 8 {1,2,2,2,2} (1.1.1: {1,2,2,2});
-- the other seven rows are the same as in 1.1.1.
local aodd_horseback_levels_2011 = {
	{1}, {1}, {1,1,1,2}, {1,1,2}, {1,2}, {1,2,2}, {1,2,2,2}, {1,2,2,2,2}, {2}, {2},
}
local function aodd_horseback_level_2011(challenge)
	if challenge < 1 then challenge = 1 end
	if challenge > 10 then challenge = 10 end
	local set = aodd_horseback_levels_2011[challenge]
	return set[math.random(1, #set)]
end
'''.replace('@T@', T).replace('@SCORE_KEY@', SCORE_KEY)

PUSHBACK_LEAD = '''	local challenge = self.m_challenge

	if self.m_aodd_2011 then @T@ 2011 push-back groups lead with a level-2 horseback skeleton
		self.m_enemy_count = self.m_enemy_count + 1
		self.m_wave:addAction( LuaAction(1, function()
			self.m_last_unit_spawned = util.createUnitOnPath(self.m_game, "horseback_skeleton", 2)
		end))
		self.m_total_spawn_time = self.m_total_spawn_time + 1
	end
'''.replace('@T@', T)

ENDLESS = [
    Sub('local stat_string = lstring("stat")\n', ENDLESS_HEAD),
    Sub('\tm_pushing_back = false,\n',
        '\tm_pushing_back = false,\n\tm_aodd_2011 = false, @T@ true: this run uses the 2011 generator\n'.replace('@T@', T)),
    Sub('\tself.m_score = BigNum.new(0)\n',
        '\tself.m_score = BigNum.new(0)\n'
        '\tself.m_aodd_2011 = aodd_mod_on("endless-2011") @T@ generator of this run\n'.replace('@T@', T)),
    Sub('\tlocal previous = BigNum.new(UserData.instance():getEndlessWaveScore())\n',
        '\tif self.m_aodd_2011 then @T@ a 2011 run keeps its own best score\n'
        '\t\tlocal saved = tostring(UserData.instance():getValue(AODD_2011_SCORE_KEY) or "")\n'
        '\t\tif #saved == 0 then saved = "0" end\n'
        '\t\tif self.m_score > BigNum.new(saved) then\n'
        '\t\t\tUserData.instance():setValue(AODD_2011_SCORE_KEY, tostring(self.m_score))\n'
        '\t\tend\n'
        '\t\treturn true\n'
        '\tend\n\n'
        '\tlocal previous = BigNum.new(UserData.instance():getEndlessWaveScore())\n'.replace('@T@', T)),
    Sub('\t\t\tself:spawnTankAndSpank(self.m_challenge + 2)\n',
        '\t\t\tself:spawnTankAndSpank(self.m_challenge + 2)\n'
        '\t\t\tif self.m_aodd_2011 then @T@ 2011: no cap at 10\n'
        '\t\t\t\tself.m_challenge = self.m_challenge + 1\n'
        '\t\t\tend\n'.replace('@T@', T)),
    Sub('\t\t\tlocal r = math.random(15)\n',
        '\t\t\tlocal r = math.random(15)\n'
        '\t\t\tif self.m_aodd_2011 then r = math.random(7) end @T@ 2011 range\n'.replace('@T@', T)),
    Sub('\t\t\t\tself.m_last_unit_spawned = util.createUnitOnPath(self.m_game, "evil_ash", 1)\n',
        '\t\t\t\tself.m_last_unit_spawned = util.createUnitOnPath(self.m_game, "evil_ash", 1)\n'
        '\t\t\t\tif self.m_aodd_2011 and (10-r) > self.m_challenge/2 then @T@ 2011: Sheila comes with Ash\n'
        '\t\t\t\t\tutil.createUnitOnPath(self.m_game, "evil_sheila", 1)\n'
        '\t\t\t\tend\n'.replace('@T@', T)),
    Region('function EndlessWave:spawnPushBack()', '\nend\n', [
        Sub('\tlocal challenge = self.m_challenge\n', PUSHBACK_LEAD),
        Sub('\t\t\t\tif which < 6 then\n'
            '\t\t\t\t\tunit_to_spawn = "spear_skeleton"\n',
            '\t\t\t\tif self.m_aodd_2011 then @T@ 2011: spear 20%, crossbow 30%, horseback 50%\n'
            '\t\t\t\t\tif which < 3 then\n'
            '\t\t\t\t\t\tunit_to_spawn = "spear_skeleton"\n'
            '\t\t\t\t\telseif which < 6 then\n'
            '\t\t\t\t\t\tunit_to_spawn = "crossbow_skeleton"\n'
            '\t\t\t\t\telse\n'
            '\t\t\t\t\t\tunit_to_spawn = "horseback_skeleton"\n'
            '\t\t\t\t\tend\n'
            '\t\t\t\telseif which < 6 then\n'
            '\t\t\t\t\tunit_to_spawn = "spear_skeleton"\n'.replace('@T@', T)),
        Sub('\t\tlocal unit_level = self:generateUnitLevel(unit_to_spawn, challenge)\n',
            '\t\tlocal unit_level = self:generateUnitLevel(unit_to_spawn, challenge)\n'
            '\t\tif unit_to_spawn == "horseback_skeleton" then @T@ 2011 horseback levels\n'
            '\t\t\tunit_level = aodd_horseback_level_2011(challenge)\n'
            '\t\tend\n'.replace('@T@', T)),
    ]),
]

OPTIONS_SCORE = '''        local aodd_show_score = function()
        @T@ the box shows the best score of the mode the Mods page
        -- switch selects: off = the 1.1.1 best (unchanged code path), on = the best of 2011 runs (key @SCORE_KEY@).
        local aodd_best = UserData.instance():getEndlessWaveScore()
        if aodd_mod_on("endless-2011") then
            aodd_best = tostring(UserData.instance():getValue("@SCORE_KEY@") or "")
            if #aodd_best == 0 then aodd_best = "0" end
        end
        local score = BigNum.new(aodd_best)
'''.replace('@T@', T).replace('@SCORE_KEY@', SCORE_KEY)

# the box is filled by a function, which the Mods page (over Options) calls again when the switch changes
OPTIONS_SHOW = '''        if not score_label:isDestroyed() then score_label.text = stat_string end
        end
        aodd_show_score()
        AODD_MOD_CHANGED["endless-2011"] = aodd_show_score @T@ the Mods page calls it after a change
'''.replace('@T@', T)

FILES = {
    'endless.lua': ENDLESS,
    'optionsmenuwindow.lua': [Sub('        local score = BigNum.new(UserData.instance():getEndlessWaveScore())\n',
                                  OPTIONS_SCORE),
                              Sub('        score_label.text = stat_string\n', OPTIONS_SHOW)],
}


def main(argv):
    if len(argv) != 4:
        sys.exit(__doc__)
    src, out, work = argv[1:4]
    try:
        print('wrote', write_diff('endless-2011', FILES, src, out, work))
    except GenError as e:
        sys.exit(str(e))


if __name__ == '__main__':
    main(sys.argv)
