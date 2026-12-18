"""Maintained source of mods that bring back or repair unused parts of the game: patches/lua/{boss-music,no-rating-prompt,endless-roster,
tablet-hud,battle-gold,flying-books,original-lettering}.diff. Counted substitutions on the pristine lua-1.1.1 sources (tools/aodd_gen.py), like
tools/mkluadiffs.py. Edit here and regenerate; do not edit the .diff files by hand.

  boss-music        (default on, fix)   findSongByPathName builds "music://NAME" but 1.1.x names its songs
                                        "?://music/NAME", so the 11 milestone waves never play in_game_2
  no-rating-prompt  (default on, removal) no "rate this app" dialog after waves 14, 29, 44 and no call of
                                        the removed GameEventContext / GameBridge (a Lua error 3 s after the victory)
  endless-roster    (switch, off)       the filler support dice test r > 7 (witch) before r > 8 (flute), so
                                        endless never sends a flute skeleton; push-back "drummer/flute" only drummers
  tablet-hud        (switch, off)       Backflip's iPad battle layout (spells bottom right, smithy above
                                        the first troop button)
  battle-gold       (switch, off)       the cut battle gold counter, ported to the Text API
  flying-books      (switch, off)       fly_in_on_start for the Flying Necronomicon (Backflip's fly-in code in
                                        util.createUnitOnPath), plus a victory guard for books still in the air
  original-lettering (switch, off)      the painted English buttons and titles in every language, and the painted word
                                        ENDLESS above the best score in Options (Backflip's call, commented out)

Each mod stands alone (no shared run-time code); the switches use aodd_mod_on of mods-menu,
which the planner adds to every build with a switchable mod.

Usage: mk_restorations_2.py LUA_SRC_DIR OUT_DIR WORK_DIR
  LUA_SRC_DIR  the unpatched scripts of 1.1.1 under their short names
  OUT_DIR      patches/lua
  WORK_DIR     scratch folder (a/ b/ trees, replaced on each run)
"""
import os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from aodd_gen import GenError, Region, Sub, write_diff
from aodd_try import SAFE_CALL


def tag(mod):
    return '-- aodd v4 mod %s:' % mod


# ---- boss-music (assets.lua): the lookup prefix of 1.0.x ("music://") against the 1.1.x song URIs
BOSS_MUSIC = {
    'assets.lua': [
        Sub('    local uri = "music://" .. name\n',
            '    %s 1.1.x names its songs "?://music/NAME" (1.0.x "music://NAME"), so the\n'
            '    -- old prefix never matched and every battle played in_game_1; waves.lua asks for in_game_2 on 11 waves\n'
            '    local uri = "?://music/" .. name\n' % tag('boss-music')),
    ],
}

# ---- no-rating-prompt (maingamewindow.lua): the 2016 native rating dialog and the dead 2011 engine event
NO_RATING_PROMPT = {
    'maingamewindow.lua': [
        Sub('\t\t\tself:showRatingDialog()\n',
            '\t\t\t%s no "rate this app" dialog (the app is delisted)\n'
            '\t\t\t-- self:showRatingDialog()\n' % tag('no-rating-prompt')),
        Sub('\t\t\t\tevents.on_ratings_dialog()\n',
            '\t\t\t\t%s GameEventContext and GameBridge are gone from libgame 1.1.1:\n'
            '\t\t\t\t-- this call raised a Lua error after the victories of waves 14, 29 and 44\n'
            '\t\t\t\t-- events.on_ratings_dialog()\n' % tag('no-rating-prompt')),
    ],
}

# ---- endless-roster (endless.lua). Variant A: filler support roll 1-10, 5-10 = support:
# witch 9-10, flute 8, drummer 5-7 (original: witch 8-10, drummer 5-7, the flute branch dead); push-back
# "drummer/flute": drummer or flute 50/50. The 2011 generator (endless-2011) shares both code paths, so the roster
# applies in both modes. Off: the original dice, and no extra math.random call (same random stream as 1.1.1).
ENDLESS_ROSTER = {
    'endless.lua': [
        Sub('\t\tif r > 7 then -- spawn a witch\n',
            '\t\t%s witch on 9-10, flute on 8 (the original tests r > 7 first, so\n'
            '\t\t-- the flute branch below never ran)\n'
            '\t\tlocal aodd_roster = aodd_mod_on("endless-roster")\n'
            '\t\tif r > (aodd_roster and 8 or 7) then -- spawn a witch\n' % tag('endless-roster')),
        Sub('\t\telseif r > 8 then -- spawn a flute skeleton\n',
            '\t\telseif r > (aodd_roster and 7 or 8) then -- spawn a flute skeleton\n'),
        Sub('\t\t\tprint("EndlessWave: pushback, queueing DRUMMER")\n'
            '\t\t\tself.m_wave:addAction( LuaAction(1, function()\n'
            '\t\t\t\tself.m_last_unit_spawned = util.createUnitOnPath(self.m_game, "drummer_skeleton", 1)\n',
            '\t\t\tprint("EndlessWave: pushback, queueing DRUMMER")\n'
            '\t\t\tlocal aodd_support = "drummer_skeleton" %s drummer or flute, 50/50\n'
            '\t\t\tif aodd_mod_on("endless-roster") and math.random(2) == 2 then\n'
            '\t\t\t\taodd_support = "flute_skeleton"\n'
            '\t\t\tend\n'
            '\t\t\tself.m_wave:addAction( LuaAction(1, function()\n'
            '\t\t\t\tself.m_last_unit_spawned = util.createUnitOnPath(self.m_game, aodd_support, 1)\n'
            % tag('endless-roster')),
    ],
}

# ---- tablet-hud (maingamewindow.lua created()): Backflip's iPad branch, also when the switch is on
TABLET_HUD = {
    'maingamewindow.lua': [
        Sub('\t\tlocal num_buttons_in_row = math.min(2, #buttons)\n',
            '\t\tlocal num_buttons_in_row = math.min(2, #buttons)\n'
            '\t\tself.m_aodd_tablet_hud = aodd_mod_on("tablet-hud") %s Backflip\'s iPad battle layout\n'
            % tag('tablet-hud')),
        Sub('\t\t\tif engine.platform.device == "ipad" then\n'
            '\t\t\t\tif i <= num_buttons_in_row then\n',
            '\t\t\tif engine.platform.device == "ipad" or self.m_aodd_tablet_hud then\n'
            '\t\t\t\tif i <= num_buttons_in_row then\n'),
        Sub('\t\t\t\tif engine.platform.device == "ipad" then\n'
            '\t\t\t\t\tself.m_smithy_button.anchor',
            '\t\t\t\tif engine.platform.device == "ipad" or self.m_aodd_tablet_hud then\n'
            '\t\t\t\t\tself.m_smithy_button.anchor'),
    ],
}

# ---- battle-gold (maingamewindow.lua created()): Backflip's --[[ Gold Label ]] block (its texture key gold_icon
# and the Label/TextFormat API are gone in 1.1.1) at its place, with the coin icon and the Text API; refreshed
# four times a second, so coins Ash picks up and kill bonuses show as they come.
# Text.text takes an lstring only (libgame 1.1.1 binds Text::setText(engine::localization::lstring const&); a Lua
# string raises a Lua error), so the number goes through lstring("stat") ("%1" in all ten languages), as Backflip's
# own counters do. With tostring(gold) the error ended created() silently, so the enemy
# progress bar, the necro icon and the blood overlay below were never made.
# The block and each refresh run in aodd_try, so no fault here can end created() again.
BATTLE_GOLD_BLOCK = '''
	%(T)s Backflip's cut battle gold counter (the block above), with the coin icon
	-- gold_coin_icon and the Text API; Debug Font has the digits in every language. In aodd_try: a fault here must not
	-- end created() (the enemy progress bar, the necro icon and the blood overlay are made below)
	if aodd_mod_on("battle-gold") then
%(TRY)s
		aodd_try("battle-gold", function()
			local coin = window:spawn(Window())
			coin.receive_input = false
			assets.setTexture(coin, assets.textures.gold_coin_icon)
			coin.anchor = {Anchor.Anchor_TL, Anchor.Anchor_TL, pool.get_v3f(50.0, -33.0, 2.0)}

			local gold_label = coin:spawn(Text())
			gold_label.style = "Debug Font"
			gold_label.options = {height = 17.0, font_color = pool.get_colorf(1.0, 0.89, 0.28, 1.0)}
			-- black behind the yellow digits, as other texts of the game: near the castle the moon stands behind them
			gold_label.fx = {drop_shadow = true, shadow_color = colorf(0, 0, 0, 1.0), shadow_offset = v3f(1, -1, 0), shadow_blur_amount = 100000}
			gold_label.anchor = {Anchor.Anchor_L, Anchor.Anchor_R, pool.get_v3f(2.0, 3.0, 1.0)}
			local shown = nil
			local refresh = function()
				local gold = UserData.instance():getGold()
				if gold ~= shown then
					-- Text.text takes an lstring, not a Lua string; "stat" is "%%1" in every language
					local text = lstring("stat")
					text:arg(1, tostring(gold))
					gold_label.text = text
					shown = gold
				end
			end
			aodd_try("battle-gold", refresh)
			local sequence = SequenceAction()
			sequence:addAction(LuaAction(0.25, function() aodd_try("battle-gold", refresh) end))
			local loop = LoopAction()
			loop:addAction(sequence)
			gold_label:addAction(loop)
		end)
	end
''' % {'T': tag('battle-gold'), 'TRY': SAFE_CALL.rstrip('\n')}

BATTLE_GOLD = {
    'maingamewindow.lua': [
        Region('\t--[[ Gold Label\n', '\t]]\n', [
            Sub('\t]]\n', '\t]]\n' + BATTLE_GOLD_BLOCK),
        ]),
    ],
}

# ---- flying-books (util.lua createUnitOnPath, maingame.lua victory check)
FLYING_BOOKS = {
    'util.lua': [
        Sub('\tlocal fly_in_on_start = chunks.load.getStat("units", unit.label, "fly_in_on_start", level) or false\n',
            '\tlocal fly_in_on_start = chunks.load.getStat("units", unit.label, "fly_in_on_start", level) or false\n'
            '\tif not fly_in_on_start and unit.label == "flying_book" and aodd_mod_on("flying-books") then\n'
            '\t\tfly_in_on_start = true %s no data row ever set the field; the book is the\n'
            '\t\t-- one flier. It glides down for 3 s as a neutral unit (untargetable), then turns enemy\n'
            '\tend\n' % tag('flying-books')),
        Region('\t\tif fly_in_on_start == true and team == GameObject.TEAM_ENEMY then\n', '\n\t\telse\n', [
            Sub('\t\t\t\tunit.team = GameObject.TEAM_NEUTRAL\n',
                '\t\t\t\tunit.team = GameObject.TEAM_NEUTRAL\n'
                '\t\t\t\tlocal aodd_game = game.lua %s count it while in the air, so the victory\n'
                '\t\t\t\t-- check (no enemy left) waits for it\n'
                '\t\t\t\tif aodd_game then\n'
                '\t\t\t\t\taodd_game.m_aodd_books_in_air = (aodd_game.m_aodd_books_in_air or 0) + 1\n'
                '\t\t\t\tend\n' % tag('flying-books')),
            Sub('\t\t\t\t\tinner.team = team\n',
                '\t\t\t\t\tinner.team = team\n'
                '\t\t\t\t\tif aodd_game and (aodd_game.m_aodd_books_in_air or 0) > 0 then\n'
                '\t\t\t\t\t\taodd_game.m_aodd_books_in_air = aodd_game.m_aodd_books_in_air - 1\n'
                '\t\t\t\t\tend\n'),
        ]),
    ],
    'maingame.lua': [
        Sub('\t\tif self.m_last_unit_spawned and game:getNumObjectsOnTeam(GameObject.TEAM_ENEMY)==0 then\n',
            '\t\t%s a book still gliding down is neutral, not yet an enemy\n'
            '\t\tif self.m_last_unit_spawned and game:getNumObjectsOnTeam(GameObject.TEAM_ENEMY)==0\n'
            '\t\t\t\tand (self.m_aodd_books_in_air or 0) == 0 then\n' % tag('flying-books')),
    ],
}

# ---- original-lettering. engine.m_default_language_used is Backflip's one choice between a painted English word and a
# typed translation (util.lua, loading, menus, shop, battle, pause, BOOM!); nothing else reads it, the language of
# texts and fonts is m_language and the engine's own. 1.1.1 sets it once at start. The mod sets it again before
# every screen, so it never changes while a screen is open. The save is loaded before the Lua starts
# (jni::GameEngine::onInitialize 0x0011dbb0); aodd_mod_on exists once chunks.lua has loaded util.lua.
ORIGINAL_LETTERING = {
    'engine.lua': [
        Sub('    require("chunks")\n\n',
            '    require("chunks")\n\n'
            '    self:aoddLettering() %s before the loading picture is made\n\n' % tag('original-lettering')),
        Sub('function LuaEngine:unloadResources()\n',
            SAFE_CALL + '\n%s painted English words (true) or typed ones for the next screen: the choice of\n'
            '-- 1.1.1 (painted only in English), or painted in every language when the Mods page switch is on\n'
            'function LuaEngine:aoddLettering()\n'
            '    local ok, on = aodd_try("original-lettering", aodd_mod_on, "original-lettering")\n'
            '    self.m_default_language_used = self.m_language == "en" or (ok and on == true)\n'
            'end\n\n'
            'function LuaEngine:unloadResources()\n' % tag('original-lettering')),
        Sub('            self:unloadResources()\n',
            '            self:unloadResources()\n'
            '            self:aoddLettering() %s\n' % tag('original-lettering')[:-1], count=2),
    ],
    'assets.lua': [
        Sub('textures.intro_button = { path = "texture/UI/menu/options/intro_button", size = v2f(168,89)*ratio }\n',
            'textures.intro_button = { path = "texture/UI/menu/options/intro_button", size = v2f(168,89)*ratio }\n'
            'textures.endless_options = { path = "texture/UI/menu/options/endless_options", size = v2f(205, 88)*ratio } '
            '%s in the APK, but the entry was gone\n' % tag('original-lettering')),
    ],
    'optionsmenuwindow.lua': [
        Sub('        --endless.anchor = {Anchor.Anchor_BL, Anchor.Anchor_TL, pool.get_v3f(-8, 0, 1)}\n',
            '        --endless.anchor = {Anchor.Anchor_BL, Anchor.Anchor_TL, pool.get_v3f(-8, 0, 1)}\n'
            '        %s the painted word above the box, at the place of the two lines above, but\n'
            '        -- a plain picture: their button would dim under a finger and do nothing\n'
            '        if aodd_mod_on("original-lettering") then\n'
            '            local aodd_caption = util.createWindowWithTexture(score_window, assets.textures.endless_options)\n'
            '            aodd_caption.anchor = {Anchor.Anchor_BL, Anchor.Anchor_TL, pool.get_v3f(-8, 0, 1)}\n'
            '        end\n' % tag('original-lettering')),
    ],
}

MODS = {
    'original-lettering': ORIGINAL_LETTERING,
    'boss-music': BOSS_MUSIC,
    'no-rating-prompt': NO_RATING_PROMPT,
    'endless-roster': ENDLESS_ROSTER,
    'tablet-hud': TABLET_HUD,
    'battle-gold': BATTLE_GOLD,
    'flying-books': FLYING_BOOKS,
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
