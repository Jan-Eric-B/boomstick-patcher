"""Maintained source of six optional Lua mods (patches/lua/NAME.diff), all off by default: features that
Backflip wrote and switched off, or that the engine supports but no build used. Counted substitutions on the
pristine lua-1.1.1 sources (tools/aodd_gen.py), like tools/mk_cut_sounds.py. Edit here and regenerate; do
not edit the .diffs by hand.

  downgrade      infowindow.lua: the commented-out DOWNGRADE (sell-back) button in the shop's info window; the four
                 shop cells: the UPGRADE or BUY plate comes back after a sale from the top level
  fast-forward   maingamewindow.lua: a 1x/2x speed button beside the pause button in battle
  enemy-catch-up maingame.lua: lets the player turn off the hidden rubber-band difficulty (the spawn clock that
                 runs up to 5x faster); once called catch-up-off (switch ON = the original catch-up)
  restart-button maingamewindow.lua: the commented-out restart button on the defeat screen
  damage-numbers util.lua, baseunit.lua: floating damage and heal numbers through showBubbleText
  demo-start     optionsresetpopup.lua (end of file): Backflip's "unlocked demo" start (wave 20, Iron Fist,
                 Chainsaw, 10,000 gold, level 4, unlock waves halved) as a Mods page action behind a confirmation;
                 mainmenuwindow.lua sets the unlock waves of the save

Every one is switchable at run time on the Options Mods page: each
checks aodd_mod_on(NAME) at its point of use; off gives the original 1.1.1 behaviour there. demo-start registers
AODD_MOD_ACTIONS["demo-start"]. None touches optionsmenuwindow.lua (the page owns Options). The six touch
different lines, so any subset applies in any order, also on top of a preset
(apply-check.sh and check-combos.sh).

Usage: mk_cut_ui.py LUA_SRC_DIR OUT_DIR WORK_DIR
  LUA_SRC_DIR  the unpatched scripts of 1.1.1 under their short names
  OUT_DIR      patches/lua
  WORK_DIR     scratch folder (a/ b/ trees, replaced on each run)
"""
import os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from aodd_gen import Append, GenError, Region, Replace, Sub, lua_ascii, write_diff
from aodd_try import SAFE_CALL


def tag(mod):
    return '-- aodd v4 mod %s:' % mod


# Text style for an English label: the wanted style in the Latin-script languages (all have A-Z a-z 0-9 , - . :
# in Helvetica-Bold; Italian lacks a lower-case j, so no label uses one), else Debug Font (the same Roboto Bold,
# same glyphs in every language).
LATIN = '({en=1, fr=1, de=1, it=1, es=1, pt=1})[engine.m_language or ""] ~= nil'

# ---------------------------------------------------------------------------------------------- downgrade
T = tag('downgrade')
DOWNGRADE = lua_ascii('''\t--Downgrade button
\t%(T)s Backflip's sell-back button (commented out in every version), ported from
\t-- Label/TextFormat to the Text API. One level down for 60 %% of that level's cost (globals.downgrade_gold_return),
\t-- through the cell's own unpurchase function: Ash, troops, castle parts and spells. A castle part at level 1
\t-- goes back to locked only where the battle checks the lock (wall archers, catapults, pit): the book gate and
\t-- the smithy were never bought, so selling them would be free gold. Weapons keep no button (their unpurchase
\t-- refunds only while gold >= the refund, a Backflip bug). Achievements: typeUpgraded after a downgrade finds
\t-- a next level and returns; offline-achievements counts distinct full upgrades, so Shop Smart is unaffected.
\t-- Mods page switch, read each time an info window opens (off: no button, as in the original).
\tlocal aodd_relock = {inner_wall_archer = true, catapults = true, the_pit = true}
\tif unpurchase_fn ~= nil and (not locked) and chunk_name ~= "weapons" and
\t\t((level > 1) or ((not unbought) and must_be_bought and aodd_relock[name])) and aodd_mod_on("downgrade") then
\t\tlocal refund = load.getStat(chunk_name, name, "cost", level)
\t\tif refund then
\t\t\trefund = math.floor(refund * globals.downgrade_gold_return)
\t\t\tlocal aodd_latin = %(LATIN)s

\t\t\tlocal downgrade_button = util.createButtonWithTexture(self.m_upgrade_window, assets.textures.upgrade_button_blank)
\t\t\tdowngrade_button.anchor = {Anchor.Anchor_TL, Anchor.Anchor_BL, pool.get_v3f(10, 20, 1)}
\t\t\tdowngrade_button.scale = pool.get_v3f(upgrade_scale, upgrade_scale, 1)
\t\t\tlocal pressed = false -- one level per info window: a second tap while it shrinks sells nothing
\t\t\tdowngrade_button.on_release = function(owner)
\t\t\t\tif pressed then return end
\t\t\t\tpressed = true
\t\t\t\tlocal function sell()
\t\t\t\t\tself.m_upgrade_window:addAction(ScaleAction(0.25, InterpAction.Smooth, pool.get_v3f(0, 0, 1)))
\t\t\t\t\tself.owner:addAction(AlphaAction(0.25, InterpAction.Smooth, 0))
\t\t\t\t\tself.owner:addAction(DestroyAction(0))
\t\t\t\t\tunpurchase_fn()
\t\t\t\tend
\t\t\t\tif aodd_mod_on("polished-look") then -- the question; after an error in it the tap sells, as without it
\t\t\t\t\tlocal text = level > 1 and "Sell level " .. level .. " and go back to level " .. (level - 1) .. "."
\t\t\t\t\t\tor "Sell it. You can buy it again later."
\t\t\t\t\tif engine.m_language == "de" then -- the second one: the pit, the archers and the catapults of the wall are all "sie"
\t\t\t\t\t\ttext = level > 1 and "Du verkaufst Stufe " .. level .. " und kehrst zu Stufe " .. (level - 1) .. " zurück."
\t\t\t\t\t\t\tor "Du verkaufst sie, kannst sie später aber wieder kaufen."
\t\t\t\t\tend
\t\t\t\t\tif aodd_try("downgrade", self.aoddAskToSell, self, name, text, refund, aodd_latin, sell, function() pressed = false end) then return end
\t\t\t\tend
\t\t\t\tsell()
\t\t\tend

\t\t\tlocal downgrade_label = downgrade_button:spawn(Text())
\t\t\tdowngrade_label.style = aodd_latin and upgrade_font or "Debug Font"
\t\t\tdowngrade_label.options = {height = upgrade_font_size, max_width = 54, align = TextAlign.Center}
\t\t\tdowngrade_label.anchor = {Anchor.Anchor_C, Anchor.Anchor_C, pool.get_v3f(0, 7.5+4, 1)}
\t\t\tlocal downgrade_text = lstring("stat")
\t\t\tdowngrade_text:arg(1, "DOWNGRADE")
\t\t\tdowngrade_label.text = downgrade_text

\t\t\t--Refund window: coin and the gold you get back, with a plus and in the yellow of the player's gold.
\t\t\t-- hidden hides only this container's own quad, not
\t\t\t-- its children: the coin and the number still draw (hidden_recursive would hide them), as in UPGRADE's price
\t\t\tlocal refund_window = downgrade_button:spawn(Window())
\t\t\trefund_window.anchor = {Anchor.Anchor_B, Anchor.Anchor_B, pool.get_v3f(0, 10, 1)}
\t\t\trefund_window.hidden = true

\t\t\tlocal gold_icon = util.createWindowWithTexture(refund_window, assets.textures.upgrade_gold_coin)
\t\t\tgold_icon.scale = pool.get_v3f(0.5, 0.5, 1)
\t\t\tgold_icon.anchor = {Anchor.Anchor_L, Anchor.Anchor_L, pool.get_v3f(0, 0, 1)}

\t\t\tlocal refund_label = refund_window:spawn(Text())
\t\t\trefund_label.style = "Debug Font" -- the same Roboto Bold as Helvetica-Bold, with the plus in every language
\t\t\trefund_label.options = {height = upgrade_cost_font_size, max_width = 34}
\t\t\trefund_label.color = pool.get_colorf(1.0, 0.89, 0.28, 1.0)
\t\t\trefund_label.anchor = {Anchor.Anchor_R, Anchor.Anchor_R, pool.get_v3f(0, 0+3, 1)}
\t\t\tlocal refund_text = lstring("stat")
\t\t\trefund_text:arg(1, "+" .. refund)
\t\t\trefund_label.text = refund_text

\t\t\trefund_window.size = pool.get_v2f(gold_icon.size.x * gold_icon.scale.x + refund_label.size.x * refund_label.scale.x, math.max(gold_icon.size.y * gold_icon.scale.y, refund_label.size.y * refund_label.scale.y))
\t\tend
\tend
''' % {'T': T, 'LATIN': LATIN})

# With polished-look on: the question before the sale, in the shape of all our questions
# (mk_polished_look.py; each mod holds its own copy). One press of Back can arrive twice on some phones.
SELL_QUESTION = '''@T@ with Our polish on, the question before a sale: the item, what happens, the refund, Cancel and
-- OK (words of the game). While it is open, and AODD_SELL_PAUSE s longer, Back goes to it and not to the info window below.
local AODD_SELL_PAUSE = 0.45
local AoddSellPopup = nil

function LuaInfoWindow:aoddAskToSell(name, text, refund, latin, sell, cancelled)
\tAoddSellPopup = AoddSellPopup or chunks.class.inherit(chunks.popup.LuaPopup){}
\tlocal window = self.owner
\tlocal shop = window:getGame().lua
\tlocal question = chunks.class.spawner(Window, AoddSellPopup)()
\twindow:getOwner():spawn(question)

\tlocal style = latin and "Helvetica-Bold" or "Debug Font"
\tlocal shadow = {drop_shadow = true, shadow_color = colorf(0, 0, 0, 1), shadow_offset = v3f(2, -2, 0), shadow_blur_amount = 100000}
\tlocal function label(parent, words, font, options, anchor)
\t\tlocal l = parent:spawn(Text())
\t\tl.style = font
\t\tl.options = options
\t\tl.anchor = anchor
\t\tl.text = words
\t\treturn l
\tend
\tlocal function plain(words)
\t\tlocal s = lstring("stat")
\t\ts:arg(1, words)
\t\treturn s
\tend

\tlocal open = true
\tlocal back = {lua = {}}
\tlocal function close(callback)
\t\tif not open then return false end
\t\topen = false
\t\tquestion.lua:transitionOut(callback)
\t\treturn true
\tend
\tlocal function cancel()
\t\tif close(nil) then
\t\t\tcancelled()
\t\t\twindow:addAction(LuaAction(AODD_SELL_PAUSE, function()
\t\t\t\tif shop.m_dismissable == back then shop.m_dismissable = window end
\t\t\tend))
\t\tend
\tend
\tback.lua.dismiss = cancel

\tlocal ok, message = aodd_try("downgrade", function()
\t\tquestion.location = v3f(0, 0, 460) -- the info window is at z 400
\t\tlocal popup = question.lua.m_popup
\t\tassets.setTexture(popup, assets.textures.selection_box)
\t\tpopup.size = v2f(260, 150)
\t\tlabel(popup, lstring(name .. "_title"), "Georgia Bold",
\t\t\t{height = 20, max_width = 230, align = TextAlign.Center, font_color = colorf(0.93, 0.72, 0.26, 1)},
\t\t\t{Anchor.Anchor_T, Anchor.Anchor_T, v3f(0, -19.5, 1)}).fx = shadow
\t\tlabel(popup, plain(text), style, {height = 14, wrapping = 226, max_width = 226, align = TextAlign.Center, max_lines = 2},
\t\t\t{Anchor.Anchor_T, Anchor.Anchor_T, v3f(0, -47.5, 1)})

\t\tlocal row = popup:spawn(Window()) -- coin and refund, centred; hidden hides only the quad of the row itself
\t\trow.hidden = true
\t\trow.anchor = {Anchor.Anchor_T, Anchor.Anchor_T, v3f(0, -88, 1)}
\t\tlocal coin = util.createWindowWithTexture(row, assets.textures.upgrade_gold_coin)
\t\tcoin.scale = v3f(0.5, 0.5, 1)
\t\tcoin.anchor = {Anchor.Anchor_L, Anchor.Anchor_L, v3f(0, 0, 1)}
\t\tlocal gold = label(row, plain("+" .. refund), "Debug Font", {height = 16, max_width = 80}, {Anchor.Anchor_R, Anchor.Anchor_R, v3f(0, 3, 1)})
\t\tgold.color = colorf(1, 0.89, 0.28, 1)
\t\trow.size = v2f(coin.size.x * 0.5 + 3 + gold.size.x * gold.scale.x, math.max(coin.size.y * 0.5, gold.size.y * gold.scale.y))

\t\tlocal function button(word, x, pressed)
\t\t\tlocal b = util.createButtonWithTexture(popup, assets.textures.music_button_locale)
\t\t\tb.size = v2f(110, 47.4)
\t\t\tb.anchor = {Anchor.Anchor_C, Anchor.Anchor_B, v3f(x, 3, 1)}
\t\t\tlabel(b, lstring(word), "Helvetica-Bold", {height = 16, max_width = 86, align = TextAlign.Center}, {Anchor.Anchor_C, Anchor.Anchor_C, v3f(0, 3, 1)}).fx = shadow
\t\t\tb.on_release = function()
\t\t\t\tif open then
\t\t\t\t\tassets.playSound(assets.sounds.button_click_wav)
\t\t\t\t\tpressed()
\t\t\t\tend
\t\t\tend
\t\tend
\t\tbutton("CANCEL", -65, cancel)
\t\tbutton("ok", 65, function() close(sell) end)
\t\tpopup.scale = v3f(0, 0, 1)
\t\tquestion.lua:transitionIn()
\tend)
\tif not ok then
\t\tquestion:destroy()
\t\terror(message)
\tend
\tassets.playSound(assets.sounds.button_click_wav)
\tself.m_aodd_back = back
\tshop.m_dismissable = back
end

'''.replace('@T@', T)

# The shop rows: in 1.1.1 nothing leaves its top level, so a cell makes its plate only when there is a next level and
# only ever hides it. After a sale from the top level it has to come back: with the switch on
# the plate is always made, and updateText shows it again. hidden_recursive is a flag of its own (ActorBase 0x8f), so the
# cost window inside keeps its own hidden.
def shop_cell(plate_if, hide_if):
    return [
        Sub('\t\t\tif %s then\n\t\t\t\tlocal upgrade_button' % plate_if,
            '\t\t\tif %s or aodd_mod_on("downgrade") then %s also at the top level, updateText hides it\n'
            '\t\t\t\tlocal upgrade_button' % (plate_if, T)),
        Sub('\tif self.m_upgrade_button and %s then\n'
            '\t\tself.m_upgrade_button.hidden_recursive = true\n'
            '\t\tself.m_upgrade_button.receive_input = false\n'
            '\tend\n' % hide_if,
            '\tif self.m_upgrade_button and %s then\n'
            '\t\tself.m_upgrade_button.hidden_recursive = true\n'
            '\t\tself.m_upgrade_button.receive_input = false\n'
            '\telseif self.m_upgrade_button and aodd_mod_on("downgrade") then %s sold from the top level\n'
            '\t\tself.m_upgrade_button.hidden_recursive = false\n'
            '\t\tself.m_upgrade_button.receive_input = true\n'
            '\tend\n' % (hide_if, T)),
    ]


DOWNGRADE_MOD = {
    'infowindow.lua': [
        Sub('function LuaInfoWindow:setNameAndChunkName(', SAFE_CALL + '\n' + SELL_QUESTION + 'function LuaInfoWindow:setNameAndChunkName('),
        Region('\t--[[Downgrade button\n', '\t--]]\n', [Replace(DOWNGRADE)]),
        Sub('    if window:getGame().lua.m_dismissable == window then\n',
            '    local aodd_back = window:getGame().lua.m_dismissable %s or the question before a sale\n'
            '    if aodd_back == window or (aodd_back ~= nil and aodd_back == self.m_aodd_back) then\n' % T)],
    'ashcell.lua': shop_cell('load.hasNextLevel("units", name)', 'not has_next_level'),
    'troopcell.lua': shop_cell('load.hasNextLevel("units", name)', 'not has_next_level'),
    'spellcell.lua': shop_cell('load.hasNextLevel("spells", name)', 'not has_next_level'),
    'castlecell.lua': shop_cell('load.hasNextLevel("units", name) or UserData.instance():getLocked(self.m_name)',
                                'not has_next_level and not locked'),
}

# ------------------------------------------------------------------------------------------- fast-forward
T = tag('fast-forward')
FF_CREATE = '''\t\t\tself.m_pause_button = button
\t\tend
\tend

\tif aodd_mod_on("fast-forward") then %(T)s 1x/2x button right of the pause button (Mods page switch)
\t\taodd_try("fast-forward", self.aoddCreateSpeedButton, self, window) -- an error in the plate must not cost the battle its HUD
\tend
''' % {'T': T}

FF_FUNCS = '''%(T)s a 1x/2x speed button in battle (Backflip left "game.delta_time_factor = 2.0"
-- commented out in maingame.lua for god mode). The factor is set on the MainGame actor, so everything it ticks
-- runs twice as fast: units, animations, projectiles, the wave clock and its rubber band, iron, cool-downs, the
-- game time that rate-limits voice lines and pit lines. Music and sound pitch stay normal. The engine caps a
-- frame's time at delta_time_cap (1/20 s on Android) before the factor is applied, so at 2x the cap is halved:
-- one game step never exceeds the 50 ms the game is built for, and below 20 fps the game slows down instead.
-- The speed chosen last is kept in the save (aodd_speed) and used again by the next battle and after a
-- pause; the pause window, victory and defeat themselves run at 1x.
-- Mods page switch, read when the battle HUD is created: off = no button, factor 1, engine cap never touched.
local AODD_SPEED_ON_COLOR = colorf(1.0, 0.89, 0.28, 1.0)
local AODD_SPEED_OFF_COLOR = colorf(1.0, 1.0, 1.0, 1.0)
local AODD_SPEED_KEY = "aodd_speed"
local aodd_speed_window = nil -- the battle that set the engine cap last: a restart makes the new one before the old one goes
-- The arrow picture is far finer than the pause button's at this size, so a single arrow looks harder than PAUSE.
-- Four copies a quarter of a unit apart, each fainter than the one below (together their average), look as soft.
local AODD_SPEED_COPIES = { {-0.22, 0.22, 1}, {0.22, -0.22, 1 / 2}, {-0.22, -0.22, 1 / 3}, {0.22, 0.22, 1 / 4} }

function LuaMainGameWindow:aoddCreateSpeedButton(window)
\tlocal button = util.createButtonWithTexture(window, assets.textures.blank_button_locale)
\tbutton.size = pool.get_v2f(54.0, 37.5)
\t-- the pause button is 40.8 x 37.5 at (1, -45) from the top left: same row, same height
\tbutton.anchor = { Anchor.Anchor_TL, Anchor.Anchor_TL, pool.get_v3f(46.0, -45.0, 1.0) }

\t-- The flat face of the plate is x 6.0 to 47.8. At 2x the pair and the text leave 3.3 units on both sides; the one
\t-- arrow of 1x stands at the middle of the pair. Arrows as high as the bars of PAUSE. go_arrow points left; flipped
\t-- as wave_01.lua flips it, and anchored by its centre, so the mirror (about the centre) cannot move it.
\tlocal arrows = {}
\tfor speed, places in ipairs({ {17.2}, {13.4, 21.0} }) do
\t\tlocal tint = speed == 2 and 1.0 or 0.75
\t\tarrows[speed] = {}
\t\tfor i, x in ipairs(places) do
\t\t\tfor k, copy in ipairs(AODD_SPEED_COPIES) do
\t\t\t\tlocal arrow = util.createWindowWithTexture(button, assets.textures.go_arrow)
\t\t\t\tarrow.size = pool.get_v2f(9.6, 14.0)
\t\t\t\tarrow.scale = pool.get_v3f(-1, 1, 1)
\t\t\t\tarrow.anchor = { Anchor.Anchor_C, Anchor.Anchor_L, pool.get_v3f(x + copy[1], copy[2], 1.0 + (4 * (i - 1) + k) * 0.1) }
\t\t\t\tarrow.color = colorf(tint, tint, tint, copy[3])
\t\t\t\ttable.insert(arrows[speed], arrow)
\t\t\tend
\t\tend
\tend

\tlocal label = button:spawn(Text())
\tlabel.style = %(LATIN)s and "Helvetica-Bold" or "Debug Font" -- as the other labels
\tlabel.options = {height = 14.0, max_width = 20.0, align = TextAlign.Center}
\tlabel.anchor = { Anchor.Anchor_C, Anchor.Anchor_L, pool.get_v3f(37.2, 1.75, 1.0) }
\tlabel.fx = {drop_shadow = true, shadow_color = colorf( 0, 0, 0, 1.0 ), shadow_offset = v3f( 1, -1, 0), shadow_blur_amount = 100000}

\tbutton.on_release = function()
\t\tutil.playSoundAtCamera("?://" .. assets.sounds.button_click_wav.path)
\t\tself:aoddSetSpeed(self.m_aodd_speed == 2 and 1 or 2)
\t\tUserData.instance():setValue(AODD_SPEED_KEY, tostring(self.m_aodd_speed))
\tend

\tself.m_aodd_speed_button = button
\tself.m_aodd_speed_arrows = arrows
\tself.m_aodd_speed_label = label
\tself:aoddSetSpeed(tonumber(UserData.instance():getValue(AODD_SPEED_KEY)) == 2 and 2 or 1)
end

-- The speed the battle runs at now; the chosen one (m_aodd_speed, the plate) stays
function LuaMainGameWindow:aoddApplySpeed(speed)
\tlocal game = self.owner:getGame()
\tif game then
\t\tgame.delta_time_factor = speed
\tend
\tengine.owner.delta_time_cap = constants.delta_time_cap / speed
\taodd_speed_window = self
end

function LuaMainGameWindow:aoddSetSpeed(speed)
\tself.m_aodd_speed = speed
\tself:aoddApplySpeed(speed)

\tif self.m_aodd_speed_label then
\t\tlocal text = lstring("stat")
\t\ttext:arg(1, speed == 2 and "2x" or "1x")
\t\tself.m_aodd_speed_label.text = text
\t\tself.m_aodd_speed_label.color = speed == 2 and AODD_SPEED_ON_COLOR or AODD_SPEED_OFF_COLOR
\t\tfor arrow_speed, stack in ipairs(self.m_aodd_speed_arrows) do
\t\t\tfor _, arrow in ipairs(stack) do
\t\t\t\tarrow.hidden = arrow_speed ~= speed
\t\t\tend
\t\tend
\tend
end

function LuaMainGameWindow:showPauseWindow()
''' % {'T': T, 'LATIN': LATIN}

FF_MOD = {
    'maingamewindow.lua': [
        Sub('\t\t\tself.m_pause_button = button\n\t\tend\n\tend\n', FF_CREATE),
        Sub('\tself.m_pause_button.enabled = false \t-- Disable the pause button since the game over screen will be coming up soon\n',
            '\tself.m_pause_button.enabled = false \t-- Disable the pause button since the game over screen will be coming up soon\n'
            '\tif self.m_aodd_speed_button then %s back to 1x, button gone\n'
            '\t\taodd_try("fast-forward", self.aoddApplySpeed, self, 1) -- must not stop the victory or defeat screen\n'
            '\t\tself.m_aodd_speed_button.enabled = false\n'
            '\t\tself.m_aodd_speed_button.hidden_recursive = true\n'
            '\tend\n' % T),
        Sub('function LuaMainGameWindow:showPauseWindow()\n', SAFE_CALL + '\n' + FF_FUNCS),
        Sub('    if self.m_pause_window == nil then\n'
            '        self.m_pause_window = self.owner:spawn(chunks.pause_window.spawn())\n',
            '    if self.m_pause_window == nil then\n'
            '        if self.m_aodd_speed_button then aodd_try("fast-forward", self.aoddApplySpeed, self, 1) end %s the pause window runs at 1x\n'
            '        self.m_pause_window = self.owner:spawn(chunks.pause_window.spawn())\n' % T),
        Sub('\t\tself.m_pause_window:destroy()\n        self.m_pause_window = nil\n',
            '\t\tself.m_pause_window:destroy()\n        self.m_pause_window = nil\n'
            '        if self.m_aodd_speed_button then aodd_try("fast-forward", self.aoddApplySpeed, self, self.m_aodd_speed or 1) end %s back to the chosen speed\n' % T),
        Sub('function LuaMainGameWindow:destroy()\n',
            'function LuaMainGameWindow:destroy()\n'
            '\tif aodd_speed_window == self then %s the engine cap back to normal\n'
            '\t\taodd_speed_window = nil\n'
            '\t\tengine.owner.delta_time_cap = constants.delta_time_cap\n'
            '\tend\n' % T),
    ],
}

# ----------------------------------------------------------------------------------------- enemy-catch-up
T = tag('enemy-catch-up')
CU_MOD = {
    'maingame.lua': [
        Sub('\t--Comment this line out to disable wave difficulty scaling\n\tif enable_wave_difficulty_scaling then\n',
            '\t%s Mods page switch "Enemy catch-up", read when a battle starts (ON = the original\n'
            '\t-- catch-up; save key aodd_mod_enemy_catch_up).\n'
            '\t-- Off: the wave clock keeps its normal speed (factor 1) all wave long, whatever the front line and the saved\n'
            '\t-- average front line (the spawn hook below overrides the factor); the front line is still measured and\n'
            '\t-- saved, so switching it on again behaves as before.\n'
            '\tself.m_aodd_catch_up_off = not aodd_mod_on("enemy-catch-up")\n'
            '\t--Comment this line out to disable wave difficulty scaling\n'
            '\tif enable_wave_difficulty_scaling then\n' % T),
        Sub('\t\twave_action_actor.delta_time_factor = dt_factor\n',
            '\t\tif self.m_aodd_catch_up_off then %s normal spawn clock\n'
            '\t\t\tdt_factor = 1\n'
            '\t\tend\n'
            '\t\twave_action_actor.delta_time_factor = dt_factor\n' % T),
    ],
}

# ----------------------------------------------------------------------------------------- restart-button
T = tag('restart-button')
RESTART = '''\t-- Restart Button
\t%(T)s Backflip's defeat-screen restart (commented out in every version), built by
\t-- aoddAddRestartButton; through aodd_try: an error in the plate must not stop the defeat screen or its gold boxes.
\t-- Mods page switch, read when the defeat screen opens (off: no button, as in the original).
\tif team == GameObject.TEAM_ENEMY and aodd_mod_on("restart-button") then
\t\taodd_try("restart-button", self.aoddAddRestartButton, self, game_over_window)
\tend
''' % {'T': T}

RESTART_FUNC = '''%(T)s the defeat screen's restart plate (delayedGameOver). Backflip's spot
-- (0, -60) is under the gold box now, so the plate sits right of CONTINUE at its height (2/3 size). Same as the
-- pause menu's restart, without its quit bookkeeping: the wave already ended as a defeat. One restart per tap.
function LuaMainGameWindow:aoddAddRestartButton(game_over_window)
\tlocal button = util.createButtonWithTexture(game_over_window, assets.textures.restart_button)
\tbutton.size = assets.textures.restart_button.size * 0.66
\tbutton.anchor = {Anchor.Anchor_L, Anchor.Anchor_C, pool.get_v3f(67.0, -75.0-36.0, 2.0)}

\tlocal pressed = false
\tbutton.on_release = function(owner)
\t\tif pressed then return end
\t\tpressed = true
\t\tutil.playSoundAtCamera(assets.sounds.button_click_wav)
\t\tengine:spawnMainGame()
\tend
end

function LuaMainGameWindow:delayedGameOver(team, award)
''' % {'T': T}

RESTART_MOD = {
    'maingamewindow.lua': [
        Sub('function LuaMainGameWindow:delayedGameOver(team, award)\n', SAFE_CALL + '\n' + RESTART_FUNC),
        Region('\t--[[ Restart Button\n', '\t]]\n', [Replace(RESTART)]),
    ],
}

# ----------------------------------------------------------------------------------------- damage-numbers
T = tag('damage-numbers')
BUBBLE = '''function showBubbleText(game_object, text, height, color, plain, edge)
\t%(T)s Backflip's bubble text (never called in 1.1.1), ported from Label/TextFormat to
\t-- the Text API. Spawned in the scene above the object (not under its render actor: no mirroring, and the
\t-- number outlives a unit that dies), in front of the units (coins sit at the near plane, 1 nearer).
\t-- plain: the size and movement of Backflip's two functions here and below, for the look without polished-look
\t-- edge: black letters behind it, up and to the left (the shadow lies on the other side). outline_color of a Text
\t-- does nothing on Android. They move and fade with the number, their parent
\tlocal renderer = PartRenderIndex(game_object:getObjectIndex()):get()
\tif not renderer or not renderer.render_actor then
\t\treturn
\tend
\tlocal game = game_object:getGame()
\tif not game then
\t\treturn
\tend

\tlocal label = game:getScene():spawn(Text())
\tlabel.receive_input = false
\tlabel.style = "Debug Font" -- same Roboto Bold as Helvetica-Bold, with + and - in every language
\tlabel.options = {height = plain and 12.0 or 13.0, font_color = color or pool.get_colorf(1.0, 0.0, 0.0, 1.0), align = TextAlign.Center}
\tlabel.fx = {drop_shadow = true, shadow_color = colorf( 0, 0, 0, 1.0 ), shadow_offset = v3f( 1, -1, 0), shadow_blur_amount = 100000}
\tlocal text_string = lstring("stat")
\ttext_string:arg(1, text or "")
\tlabel.text = text_string

\tif edge then
\t\tlocal behind = label:spawn(Text())
\t\tbehind.receive_input = false
\t\tbehind.style = label.style
\t\tbehind.options = {height = label.options.height, font_color = pool.get_colorf(0, 0, 0, 1), align = TextAlign.Center}
\t\tbehind.text = text_string
\t\tbehind.location = pool.get_v3f(-1, 1, -1)
\tend

\tlocal where = renderer.render_actor:getWorldLocation()
\tlabel.location = pool.get_v3f(where.x + (plain and 0 or math.random(-6, 6)), where.y + (height or 40.0),
\t\tengine.platform.constants.game_camera.scene.clipping_planes.x - 2)

\tif plain then
\t\tlocal length = 1.3
\t\tlabel:addAction(MoveOffsetAction(length*0.5, InterpAction.Fall, pool.get_v3f(0, 100, 0)))
\t\tlocal split = SplitAction()
\t\tsplit:addAction(AlphaAction(length*0.5, InterpAction.Lerp, 0))
\t\tlocal pop = SequenceAction()
\t\tpop:addAction(ScaleAction(length*0.25, InterpAction.Smooth, pool.get_v3f(2, 2, 1)))
\t\tpop:addAction(ScaleAction(length*0.25, InterpAction.Smooth, pool.get_v3f(1, 1, 1)))
\t\tsplit:addAction(pop)
\t\tlabel:addAction(split)
\t\tlabel:addAction(DestroyAction(0))
\t\treturn
\tend

\tlocal length = 0.9
\tlocal split = SplitAction()
\tsplit:addAction(MoveOffsetAction(length, InterpAction.Fall, pool.get_v3f(0, 26, 0)))
\tlocal fade = SequenceAction()
\tfade:addAction(SleepAction(length * 0.45))
\tfade:addAction(AlphaAction(length * 0.55, InterpAction.Lerp, 0))
\tsplit:addAction(fade)
\tlocal pop = SequenceAction()
\tpop:addAction(ScaleAction(0.1, InterpAction.Smooth, pool.get_v3f(1.4, 1.4, 1)))
\tpop:addAction(ScaleAction(0.15, InterpAction.Smooth, pool.get_v3f(1, 1, 1)))
\tsplit:addAction(pop)
\tlabel:addAction(split)
\tlabel:addAction(DestroyAction(0))
end
''' % {'T': T}

DN_FUNCS = '''%(T)s floating numbers over every unit, Ash and the book gate when they lose or gain
-- health (util.showBubbleText), in one of two looks, read once per battle with the switch (cached on the MainGame Lua object,
-- then on each unit at its first hit):
--   as Backflip wrote it (showDamagehBubbleText in util.lua, switched off in 1.1.1): each hit alone, -N red, +N green.
--     Burning and the regeneration of the gate hit in every frame, so a unit waits 0.2 s of game time for its next number
--     and adds up what comes in between; nobody sees the difference between two hits closer than that.
--   with the switch polished-look: hits within 0.35 s added up, damage to enemies cream, to your side red, heals pale green.
--     A heal shows only the health really gained (aodd_gained). The gate is orange and purple and all hits land on one
--     place: its numbers are a stronger red with a dark edge, and the next one waits until the last is gone (0.9 s).
local AODD_PLAIN = {plain = true, gap = 0.2, enemy = colorf(1.0, 0.0, 0.0, 1.0), ally = colorf(1.0, 0.0, 0.0, 1.0),
	heal = colorf(0.0, 1.0, 0.0, 1.0)}
local AODD_POLISHED = {plain = false, gap = 0.35, enemy = colorf(1.0, 0.95, 0.75, 1.0), ally = colorf(1.0, 0.3, 0.25, 1.0),
	heal = colorf(0.4, 1.0, 0.4, 1.0),
	-- height: under its health bar, two at once too; over it the speed button and the gold counter cover the number
	gate = {gap = 0.9, ally = colorf(1.0, 0.1, 0.1, 1.0), heal = colorf(0.4, 1.0, 0.4, 1.0), edge = true, height = 16}}
local function aodd_number_look() -- false: the numbers are off
	return aodd_mod_on("damage-numbers") and (aodd_mod_on("polished-look") and AODD_POLISHED or AODD_PLAIN)
end

-- The health that a heal of this amount really gave: at most what the health grew since the last call on this unit (the
-- first call counts as full health before it). game::PartHealth::takeDamage changes the health before it calls
-- onTakeDamage (read in the decompiled code); if it ever came after, the number would be missing or come late, never too
-- high. Not shown: the steady healing of Ash (exactly his regen_rate, every second, maingame.lua) and of the book gate
-- (tiny parts in every frame: less than 5 %% of its full health; Magic Words gives 25 %%).
local function aodd_gained(self, healed)
	local part = PartHealthIndex(self.owner:getObjectIndex()):get()
	if part == nil then
		return 0
	end
	local now, full = part:getHealthRemaining(), part.health
	local before = self.m_aodd_health or full
	self.m_aodd_health = now
	if healed <= 0 then
		return 0
	end
	local label = self.owner.label
	if label == "ash" and math.abs(healed - (chunks.load.getStat("units", "ash", "regen_rate") or 0)) < 0.01 then
		return 0
	end
	if label == "necronomicon" and healed < full * 0.05 then
		return 0
	end
	return math.max(0, math.min(healed, now - before))
end

function LuaBaseUnit:aoddDamageNumber(damage)
	if self.m_aodd_numbers == nil then
		local game = self.owner:getGame()
		local main = game and game.lua
		if main then
			if main.m_aodd_numbers == nil then
				main.m_aodd_numbers = aodd_number_look()
			end
			self.m_aodd_numbers = main.m_aodd_numbers
		else
			self.m_aodd_numbers = aodd_number_look()
		end
	end
	if not self.m_aodd_numbers or damage == nil or damage == 0 then
		return
	end
	local healed = -damage
	if not self.m_aodd_numbers.plain then
		healed = aodd_gained(self, healed)
	end
	if damage > 0 then
		self.m_aodd_hurt = (self.m_aodd_hurt or 0) + damage
	else
		self.m_aodd_heal = (self.m_aodd_heal or 0) + healed
	end
	if not self.m_aodd_number_busy then
		self:aoddShowNumbers()
	end
end

function LuaBaseUnit:aoddShowNumbers()
	local look = self.m_aodd_numbers
	if self.owner.label == "necronomicon" and look.gate then
		look = look.gate
	end
	local hurt = math.floor((self.m_aodd_hurt or 0) + 0.5)
	local heal = math.floor((self.m_aodd_heal or 0) + 0.5)
	self.m_aodd_number_busy = false
	if hurt < 1 and heal < 1 and not look.plain then
		return -- a weak fire takes less than half a point in each frame: keep it until it makes a number
	end
	if look.plain then
		self.m_aodd_hurt, self.m_aodd_heal = 0, 0
	else -- the rest after rounding stays for the next number, or the sums of a fire drift
		self.m_aodd_hurt, self.m_aodd_heal = (self.m_aodd_hurt or 0) - hurt, (self.m_aodd_heal or 0) - heal
	end
	local object = self.owner:getObjectIndex():get()
	if object == nil or (hurt < 1 and heal < 1) then
		return
	end
	-- chunks.load, not the header alias: baseunit.lua's `local load = chunks.load` is nil at run time (the file
	-- loads before load.lua; 1.1.1 never uses it). load.getHeight here cut onTakeDamage short, so Ash's HUD
	-- bar never updated (tools/check_lua_runtime.py catches it)
	local height = look.plain and 0 or look.height or chunks.load.getHeight("units", self.owner.label) + 18 -- 65 for a type without a height
	if look.height and hurt >= 1 and heal >= 1 then
		height = height - 14
	end
	if hurt >= 1 then
		local color = (self.owner.team == GameObject.TEAM_ENEMY) and look.enemy or look.ally
		util.showBubbleText(object, "-" .. hurt, height, color, look.plain, look.edge)
	end
	if heal >= 1 then
		util.showBubbleText(object, "+" .. heal, height + (hurt >= 1 and 14 or 0), look.heal, look.plain, look.edge)
	end
	self.m_aodd_number_busy = true
	self.owner:addAction(LuaAction(look.gap, function() self:aoddShowNumbers() end))
end

function LuaBaseUnit:onDeath(object)
''' % {'T': T}

DN_MOD = {
    'util.lua': [Region('function showBubbleText(game_object, text, height)\n', '\nend\n', [Replace(BUBBLE)])],
    'baseunit.lua': [
        Sub('\tachievements.unitDamaged(object, damage_packet.damage_info.damage)\nend\n',
            '\tachievements.unitDamaged(object, damage_packet.damage_info.damage)\n\n'
            '\taodd_try("damage-numbers", self.aoddDamageNumber, self, damage_packet.damage_info.damage) %s a number is decoration: an\n'
            '\t-- error in it must never end this callback early (LuaAshUnit updates the HUD bar after it returns)\n'
            'end\n' % T),
        Sub('function LuaBaseUnit:onDeath(object)\n', SAFE_CALL + '\n' + DN_FUNCS),
    ],
}

# ------------------------------------------------------------------------------------------- demo-start
T = tag('demo-start')
DEMO = '''
%(T)s Backflip's "unlocked demo" start (mainmenuwindow.lua "Hack demo code", run on every
-- main-menu visit when the native BuildInfo.isUnlockedDemo was set) as a one-off action of the Mods page, behind a
-- confirmation. Same values: current wave at least 20, Iron Fist and Chainsaw unlocked, gold at least 10,000, Ash,
-- every troop and every spell at least level 4, troops and spells auto-selected, and every troop and spell unlocks at
-- half its wave. Never sets isDemo (that build flag disables Options).
-- Registered at module load (this file loads at start-up, after util.lua and its Mods page core); the page calls
-- it with a full-screen layer of its own as parent (it takes every touch); closing destroys that layer. The panel
-- closes on CANCEL, START and the Android Back key. START reports its result on the page's status line through
-- done(text), the second argument; CANCEL and Back report nothing.
-- The halved unlock waves are no save data but fields of the unit and spell tables, as in Backflip's code. The save key
-- aodd_demo_unlocks remembers them; aodd_demo_unlocks() sets the fields from it, always from the waves of 1.1.1: after
-- START and whenever the main menu opens (app start, Reset Game, which clears the key).
local AODD_DEMO_KEY = "aodd_demo_unlocks"
local aodd_unlock_waves = nil
function aoddDemoUnlocks()
\tif aodd_unlock_waves == nil then
\t\taodd_unlock_waves = {}
\t\tfor _, unit in ipairs(util.getValidUnits()) do
\t\t\ttable.insert(aodd_unlock_waves, {data = chunks.units[unit.name], wave = chunks.units[unit.name].unlock_wave})
\t\tend
\t\tfor _, spell in ipairs(util.getValidSpells()) do
\t\t\ttable.insert(aodd_unlock_waves, {data = chunks.spells[spell.name], wave = chunks.spells[spell.name].unlock_wave})
\t\tend
\tend
\tlocal half = UserData.instance():getValue(AODD_DEMO_KEY) == "1"
\tfor _, entry in ipairs(aodd_unlock_waves) do
\t\tentry.data.unlock_wave = half and math.floor(entry.wave / 2) or entry.wave
\tend
end
_G.aodd_demo_unlocks = aoddDemoUnlocks

if AODD_MOD_ACTIONS then
\tAODD_MOD_ACTIONS["demo-start"] = function(parent, done)
\t\tlocal assets = chunks.assets
\t\tlocal aodd_latin = %(LATIN)s
\t\tlocal aodd_style = aodd_latin and "Helvetica-Bold" or "Debug Font"
\t\tlocal aodd_string = function(s)
\t\t\tlocal text = lstring("stat")
\t\t\ttext:arg(1, s)
\t\t\treturn text
\t\tend
\t\t-- the page's status line (a plain string: the page makes the lstring and picks the style); absent on an older
\t\t-- page core, and under aodd_try: an error in a button's callback is not caught by the page
\t\tlocal aodd_done = function(s)
\t\t\tif done ~= nil then
\t\t\t\taodd_try("demo-start", done, s)
\t\t\tend
\t\tend
\t\tlocal aodd_apply = function()
\t\t\tlocal ud = UserData.instance()
\t\t\tud:setCurrentWave(math.max(ud:getCurrentWave(), 20))
\t\t\tud:setLocked("iron_fist", false)
\t\t\tud:setLocked("chainsaw", false)
\t\t\tud:setGold(math.max(ud:getGold(), 10000))
\t\t\t-- level 4, or the type's last level when it has fewer (swordboy and torchboy have one; Backflip set 4,
\t\t\t-- which the shop showed as level 4 and downgrade offered to sell for 0)
\t\t\tlocal at_least_4 = function(chunk_name, name)
\t\t\t\tlocal data = chunks[chunk_name][name]
\t\t\t\tlocal top = (data and data.level_stat) and math.min(4, #data.level_stat) or 4
\t\t\t\tud:setTypeLevel(name, math.max(ud:getTypeLevel(name), top))
\t\t\tend
\t\t\tat_least_4("units", "ash")
\t\t\tfor _, unit in ipairs(util.getValidUnits()) do
\t\t\t\tat_least_4("units", unit.name)
\t\t\tend
\t\t\tfor _, spell in ipairs(util.getValidSpells()) do
\t\t\t\tat_least_4("spells", spell.name)
\t\t\tend
\t\t\tud:setValue(AODD_DEMO_KEY, "1")
\t\t\taoddDemoUnlocks()
\t\t\tutil.tryToAutoSelectObjects(true)
\t\tend

\t\t-- the confirmation: a panel, START and CANCEL, on the page's layer for this action (it takes every touch)
\t\t-- force_color: parent is a dim layer; a child is drawn in its colour times its parent's unless it sets this
\t\tlocal panel = util.createWindowWithTexture(parent, assets.textures.selection_box)
\t\tpanel.force_color = true
\t\tpanel.size = pool.get_v2f(250.0, 190.0)
\t\tpanel.anchor = { Anchor.Anchor_C, Anchor.Anchor_C, pool.get_v3f(0.0, 12.0, 1.0) }
\t\tlocal polished = aodd_mod_on("polished-look") -- Our polish: the shape of all our questions (mk_polished_look.py)

\t\tlocal title = panel:spawn(Text())
\t\ttitle.style = aodd_style
\t\ttitle.options = {height = 20.0, max_width = 220.0, align = TextAlign.Center}
\t\ttitle.anchor = { Anchor.Anchor_T, Anchor.Anchor_T, pool.get_v3f(0.0, -14.0, 1.0) }
\t\tif polished then
\t\t\ttitle.style = aodd_latin and "Georgia Bold" or "Debug Font"
\t\t\ttitle.options = {height = 20.0, max_width = 230.0, align = TextAlign.Center, font_color = colorf(0.93, 0.72, 0.26, 1.0)}
\t\t\ttitle.anchor = { Anchor.Anchor_T, Anchor.Anchor_T, v3f(0.0, -19.5, 1.0) }
\t\t\ttitle.fx = {drop_shadow = true, shadow_color = colorf( 0, 0, 0, 1.0 ), shadow_offset = v3f( 2, -2, 0), shadow_blur_amount = 100000}
\t\tend
\t\ttitle.text = aodd_string("Demo start")

\t\tlocal message = panel:spawn(Text())
\t\tmessage.style = aodd_style
\t\tmessage.options = {height = 13.0, wrapping = 220.0, max_width = 220.0, align = TextAlign.Center, max_lines = 8}
\t\tmessage.anchor = { Anchor.Anchor_T, Anchor.Anchor_T, pool.get_v3f(0.0, -42.0, 1.0) }
\t\tlocal what = "Jumps to wave 20 with 10000 gold, Iron Fist, Chainsaw, and Ash, all troops and all skills at level 4. Troops and skills unlock at half their wave."
\t\tlocal stays = "Higher values stay.%%sThis cannot be undone."
\t\tif polished then
\t\t\tmessage.options = {height = 14.0, wrapping = 226.0, max_width = 226.0, align = TextAlign.Center, max_lines = 8}
\t\t\tmessage.anchor = { Anchor.Anchor_T, Anchor.Anchor_T, v3f(0.0, -47.5, 1.0) }
\t\t\tmessage.text = aodd_string(what)
\t\t\tlocal note = panel:spawn(Text())
\t\t\tnote.style = aodd_style
\t\t\tnote.options = {height = 12.0, wrapping = 226.0, max_width = 226.0, align = TextAlign.Center, max_lines = 2}
\t\t\tnote.color = colorf(1.0, 0.92, 0.55, 1.0)
\t\t\tnote.anchor = { Anchor.Anchor_T, Anchor.Anchor_T, v3f(0.0, -47.5 - message.size.y - 7.0, 1.0) }
\t\t\tnote.text = aodd_string(string.format(stays, "\\n"))
\t\t\tpanel.size = v2f(260.0, math.max(180.0, 47.5 + message.size.y + 7.0 + note.size.y + 30.0)) -- the answers begin 26.7 above the lower edge
\t\telse
\t\t\tmessage.text = aodd_string(what .. " " .. string.format(stays, " "))
\t\tend

\t\tlocal closed = false
\t\tlocal cancel
\t\tlocal close = function()
\t\t\tif closed then return false end
\t\t\tclosed = true
\t\t\taodd_back_pop(cancel)
\t\t\tparent:destroy()
\t\t\treturn true
\t\tend
\t\tcancel = function()
\t\t\tif close() then
\t\t\t\tassets.playSound(assets.sounds.button_click_wav)
\t\t\tend
\t\tend
\t\tlocal make_button = function(text, x, on_press, style)
\t\t\tlocal button = util.createButtonWithTexture(panel, polished and assets.textures.music_button_locale or assets.textures.upgrade_button_blank)
\t\t\tbutton.anchor = { Anchor.Anchor_C, Anchor.Anchor_B, pool.get_v3f(x, 0.0, 1.0) }
\t\t\tlocal label = button:spawn(Text())
\t\t\tlabel.style = style
\t\t\tlabel.options = {height = 16.0, max_width = 50.0, align = TextAlign.Center}
\t\t\tlabel.anchor = { Anchor.Anchor_C, Anchor.Anchor_C, pool.get_v3f(0.0, -2.5+7, 1.0) }
\t\t\tif polished then
\t\t\t\tbutton.size = v2f(110.0, 47.4)
\t\t\t\tbutton.anchor = { Anchor.Anchor_C, Anchor.Anchor_B, v3f(x > 0 and 65.0 or -65.0, 3.0, 1.0) }
\t\t\t\tlabel.options = {height = 16.0, max_width = 86.0, align = TextAlign.Center}
\t\t\t\tlabel.anchor = { Anchor.Anchor_C, Anchor.Anchor_C, v3f(0.0, 3.0, 1.0) }
\t\t\tend
\t\t\tlabel.fx = {drop_shadow = true, shadow_color = colorf( 0, 0, 0, 1.0 ), shadow_offset = v3f( 2, -2, 0), shadow_blur_amount = 100000}
\t\t\tlabel.text = text
\t\t\tbutton.on_release = on_press
\t\tend
\t\t-- CANCEL is the game's translated string (Korean, Japanese, Chinese too): Helvetica-Bold in every language, as
\t\t-- Backflip's reset popup draws it (optionsresetpopup.lua); Debug Font has Latin letters only
\t\tmake_button(lstring("CANCEL"), -0.25 * 250.0, cancel, "Helvetica-Bold")
\t\tmake_button(aodd_string(polished and "Start" or "START"), 0.25 * 250.0, function()
\t\t\tif close() then
\t\t\t\t-- the panel is gone already: a failed write is told by the error sound instead of the upgrade sound
\t\t\t\tif aodd_try("demo-start", aodd_apply) then
\t\t\t\t\tassets.playSound(assets.sounds.upgrade)
\t\t\t\t\taodd_done("Demo start applied.")
\t\t\t\telse
\t\t\t\t\tassets.playSound(assets.sounds.error)
\t\t\t\t\taodd_done("Demo start failed: the save may be partly written.")
\t\t\t\tend
\t\t\tend
\t\tend, aodd_style)
\t\taodd_back_push(cancel)
\tend
end
''' % {'T': T, 'LATIN': LATIN}

DEMO_MOD = {
    'optionsresetpopup.lua': [Append('\n' + SAFE_CALL + DEMO)],
    'mainmenuwindow.lua': [
        Sub('    --Hack demo code\n',
            '    aodd_try("demo-start", aodd_demo_unlocks) %s the unlock waves this save has\n'
            '    --Hack demo code\n' % T),
    ],
}

MODS = {
    'downgrade': DOWNGRADE_MOD,
    'fast-forward': FF_MOD,
    'enemy-catch-up': CU_MOD,
    'restart-button': RESTART_MOD,
    'damage-numbers': DN_MOD,
    'demo-start': DEMO_MOD,
}


COMPACT = {'downgrade', 'damage-numbers'}


def main(argv):
    if len(argv) != 4:
        sys.exit(__doc__)
    src, out, work = argv[1:4]
    try:
        for mod, files in MODS.items():
            # downgrade and damage-numbers replace whole blocks of Backflip's code: compact diffs (removed lines
            # stored as count and hash, tools/aodd_diff.py)
            print('wrote', write_diff(mod, files, src, out, work, compact=mod in COMPACT))
    except GenError as e:
        sys.exit(str(e))


if __name__ == '__main__':
    main(sys.argv)
