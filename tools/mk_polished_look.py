"""Maintained source of patches/lua/polished-look.diff. Edit here and
regenerate with tools/regen.py; do not edit the .diff by hand.

  polished-look  (switch, off)  the switch "Our polish": our version of every mod that is on. Its own part:
                 events.lua, mainmenu.lua  the question before leaving the game on a stone plate, not in a grey Android box
                 optionsresetpopup.lua     the Reset Game question in the same shape, with a note of what stays
                 The shape: plate 260 wide, gold title, text 14, two answers on the plate of MUSIC and
                 SOUND. demo-start, downgrade and mods-menu draw their questions alike, each with its own copy
                 The other parts are in the mods they belong to, which ask aodd_mod_on("polished-look"):
                 offline-achievements and leaderboards (places), debug-menu (plates), damage-numbers (sums, team colours)

Off: every line runs as in 1.1.1. The mod stands alone; the switch is read with aodd_mod_on of the mods-menu core.

Usage: mk_polished_look.py LUA_SRC_DIR OUT_DIR WORK_DIR   (as the other generators, see mk_restorations_2.py)
"""
import os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from aodd_gen import GenError, Sub, write_diff
from aodd_try import SAFE_CALL

MOD = 'polished-look'
TAG = '-- aodd v4 mod %s:' % MOD

QUESTION = r'''@T@ the question before leaving the game on the stone plate, in the shape of
-- all our questions, with the game's serif font in the Latin languages. The texts are those of the Android box.
-- One press of Back can arrive twice on some phones, so a press within AODD_QUIT_PAUSE s of the last one counts as the same.
local AODD_QUIT_PAUSE = 0.45
local AODD_QUIT_LATIN = {en = true, fr = true, de = true, it = true, es = true, pt = true}
local AODD_QUIT_CJK = {ko = true, ja = true, zh = true} -- Android says "zh" for every Chinese
local AoddQuit = nil

-- The state lives in the Lua object of the main menu (menu), so a question or a pause never outlasts its menu:
-- m_aodd_quit the open question, m_aodd_quit_pause true while a press of Back counts as an echo.
local function aodd_quit_hold(menu, window)
    menu.m_aodd_quit_pause = true
    window:addAction(LuaAction(AODD_QUIT_PAUSE, function() menu.m_aodd_quit_pause = false end))
end

-- A new main menu (mainmenu.lua): the second half of the press that closed Options must not ask
function aoddQuitHold(menu, window)
    aodd_quit_hold(menu, window)
end

local function aodd_quit_close(menu, window, callback)
    local question = menu.m_aodd_quit
    if question == nil then
        return
    end
    menu.m_aodd_quit = nil
    local assets = engine.instance.chunks.assets
    assets.playSound(assets.sounds.button_click_wav)
    question.lua:transitionOut(callback)
    aodd_quit_hold(menu, window)
end

local function aodd_quit_class()
    if AoddQuit ~= nil then
        return AoddQuit
    end
    local chunks = engine.instance.chunks
    local assets, util = chunks.assets, chunks.util
    AoddQuit = chunks.class.inherit(chunks.popup.LuaPopup){}

    function AoddQuit:created(owner)
        AoddQuit.super.created(self, owner)
        owner.location = v3f(0.0, 0.0, 460.0) -- above the buttons (z 200), the torches (z 251) and the lists (z 450)

        local popup = self.m_popup
        assets.setTexture(popup, assets.textures.selection_box)
        popup.size = v2f(260.0, 140.0)

        local language = engine.instance.m_language
        local serif = AODD_QUIT_LATIN[language] and "Georgia Bold" or "Helvetica-Bold"
        local shadow = {drop_shadow = true, shadow_color = colorf(0, 0, 0, 1.0), shadow_offset = v3f(2, -2, 0), shadow_blur_amount = 100000}
        local function label(parent, text, style, options, anchor)
            local l = parent:spawn(Text())
            l.style = style
            l.options = options
            l.anchor = anchor
            l.text = lstring(text)
            return l
        end

        -- Chinese: the font of the game lacks the second sign of the title, so the word of the button stands there
        local title = label(popup, language == "zh" and "quit_dialog_quit_android" or "quit_dialog_title_android", serif,
            {height = 20.0, max_width = 230.0, align = TextAlign.Center, font_color = colorf(0.93, 0.72, 0.26, 1.0)},
            {Anchor.Anchor_T, Anchor.Anchor_T, v3f(0.0, -19.5, 1.0)})
        title.fx = shadow
        label(popup, "quit_dialog_message_android", "Helvetica-Bold",
            {height = 14.0, wrapping = 226.0, max_width = 226.0, align = TextAlign.Center, max_lines = 3},
            {Anchor.Anchor_T, Anchor.Anchor_T, v3f(0.0, -47.5, 1.0)})

        local function button(text, x)
            local b = util.createButtonWithTexture(popup, assets.textures.music_button_locale)
            b.size = v2f(110.0, 47.4)
            b.anchor = {Anchor.Anchor_C, Anchor.Anchor_B, v3f(x, 3.0, 1.0)}
            label(b, text, "Helvetica-Bold", {height = 16.0, max_width = 86.0, align = TextAlign.Center},
                {Anchor.Anchor_C, Anchor.Anchor_C, v3f(0.0, 3.0, 1.0)}).fx = shadow
            return b
        end
        self.m_cancel_button = button("quit_dialog_cancel_android", -65.0)
        self.m_quit_button = button("quit_dialog_quit_android", 65.0)

        popup.scale = v3f(0.0, 0.0, 1.0)
    end

    return AoddQuit
end

-- True when the question is on the screen, was just closed by this press or the press was an echo; false: the Android box
-- is needed (switch off, a language whose letters the game's fonts lack, no main menu, an error while it was built)
local function aodd_ask_to_quit()
    if not aodd_mod_on("polished-look") then
        return false
    end
    local language = engine.instance.m_language
    if not (AODD_QUIT_LATIN[language] or AODD_QUIT_CJK[language]) then
        return false
    end
    local game = engine.instance.m_root_game:getOwned(0)
    local menu, window = game.lua, game:getWindow()
    if menu.m_aodd_quit_pause then
        return true
    end
    if menu.m_aodd_quit ~= nil then
        aodd_quit_close(menu, window, nil)
        return true
    end
    if menu.m_asset_group then
        Resources.get():addResourceGroup(menu.m_asset_group)
    end
    local question
    local ok = aodd_try("polished-look", function()
        question = engine.instance.chunks.class.spawner(Window, aodd_quit_class())() -- known before it is built, so a failure can remove it
        window:spawn(question)
        question.lua.m_cancel_button.on_release = function() aodd_quit_close(menu, window, nil) end
        question.lua.m_quit_button.on_release = function()
            aodd_quit_close(menu, window, function() GameService.get():exitGame() end)
        end
        question.lua:transitionIn()
    end)
    if menu.m_asset_group then
        Resources.get():removeResourceGroup(menu.m_asset_group)
    end
    if not ok then
        if question ~= nil then
            question:destroy()
        end
        return false
    end
    menu.m_aodd_quit = question
    aodd_quit_hold(menu, window)
    return true
end

function onShouldExit()
	local aodd_ok, aodd_asked = aodd_try("polished-look", aodd_ask_to_quit) @T@ else the Android box
	if aodd_ok and aodd_asked then
		return
	end
'''.replace('@T@', TAG)

RESET = r'''@T@ the Reset Game question in the shape of all our questions. Title, text and Cancel are
-- Backflip's; the answer is his word in normal case (his is in capitals), and a note tells what happens to the mods.
local AODD_RESET_LATIN = {en = true, fr = true, de = true, it = true, es = true, pt = true}
local AODD_RESET_WORD = {en = "Reset", fr = "R\195\169initialisation", de = "Zur\195\188cksetzen", it = "Azzera", es = "Reiniciar", pt = "Reiniciar"}

local function aodd_reset_question(self)
	local popup, assets = self.m_popup, chunks.assets
	assets.setTexture(popup, assets.textures.selection_box)

	local language = engine.m_language or ""
	local shadow = {drop_shadow = true, shadow_color = colorf(0, 0, 0, 1), shadow_offset = v3f(2, -2, 0), shadow_blur_amount = 100000}
	local function label(parent, text, style, options, anchor)
		local l = parent:spawn(Text())
		l.style = style
		l.options = options
		l.anchor = anchor
		l.text = text
		return l
	end
	local function plain(s)
		local text = lstring("stat")
		text:arg(1, s)
		return text
	end

	label(popup, lstring("RESET_GAME"), AODD_RESET_LATIN[language] and "Georgia Bold" or "Helvetica-Bold",
		{height = 20, max_width = 230, align = TextAlign.Center, font_color = colorf(0.93, 0.72, 0.26, 1)},
		{Anchor.Anchor_T, Anchor.Anchor_T, v3f(0, -19.5, 1)}).fx = shadow
	local message = label(popup, lstring("RESET_MESSAGE"), "Helvetica-Bold",
		{height = 14, wrapping = 226, max_width = 226, align = TextAlign.Center, max_lines = 8}, {Anchor.Anchor_T, Anchor.Anchor_T, v3f(0, -47.5, 1)})
	local achievements = chunks.achievements
	local trophies = achievements and achievements.showScreen -- offline-achievements is in the build
	local said = (trophies and "Achievements start again.\n" or "") .. "Choices on the Mods page stay."
	if language == "de" then
		said = (trophies and "Die Erfolge beginnen von vorn.\n" or "") .. "Die Mods-Seite bleibt, wie sie ist."
	end
	local note = label(popup, plain(said), "Debug Font", -- English or German: its letters are in every language
		{height = 12, wrapping = 226, max_width = 226, align = TextAlign.Center, max_lines = 2},
		{Anchor.Anchor_T, Anchor.Anchor_T, v3f(0, -47.5 - message.size.y - 7, 1)})
	note.color = colorf(1, 0.92, 0.55, 1)
	popup.size = v2f(260, math.max(180, 47.5 + message.size.y + 7 + note.size.y + 30)) -- the answers begin 26.7 above the lower edge

	local function button(text, x)
		local b = util.createButtonWithTexture(popup, assets.textures.music_button_locale)
		b.size = v2f(110, 47.4)
		b.anchor = {Anchor.Anchor_C, Anchor.Anchor_B, v3f(x, 3, 1)}
		label(b, text, "Helvetica-Bold", {height = 16, max_width = 86, align = TextAlign.Center},
			{Anchor.Anchor_C, Anchor.Anchor_C, v3f(0, 3, 1)}).fx = shadow
		return b
	end
	self.m_cancel_button = button(lstring("CANCEL"), -65)
	self.m_confirmation_button = button(AODD_RESET_WORD[language] and plain(AODD_RESET_WORD[language]) or lstring("RESET"), 65)

	-- closes once, by an answer or by Back; until it is gone, Back does not leave Options before the answer has acted
	local open, cancel = true, nil
	self.m_aodd_close = function(callback)
		if open then
			open = false
			assets.playSound(assets.sounds.button_click_wav)
			self:transitionOut(function()
				aodd_back_pop(cancel)
				if callback then
					callback()
				end
			end)
		end
	end
	cancel = function() self.m_aodd_close(nil) end
	self.m_cancel_button.on_release = cancel
	aodd_back_push(cancel)
	popup.scale = v3f(0, 0, 1)
end

'''.replace('@T@', TAG)

# The lower buttons of the main menu end 5 to 11 units above the edge of the screen, about 2 mm. A button without a picture
# below each of them takes the touches there and passes them on, as Backflip's UPGRADE bar does for the smithy.
TOUCH = r'''@T@ a touch between a lower button and the edge of the screen is for the button
function aoddTouchToEdge(window, button)
    local half_width, half_height = window.size.x / 2, window.size.y / 2
    local middle, half = button.location.x, button.size.x / 2
    -- 2 units less at the sides: OPTIONS lies 2 over Privacy, which ends higher; a button in a corner takes the corner too
    local left = middle - half - 8 < -half_width and -half_width or middle - half + 2
    local right = middle + half + 8 > half_width and half_width or middle + half - 2
    local height = button.location.y - button.size.y / 2 + half_height
    local strip = window:spawn(Button())
    strip.color = colorf(1.0, 1.0, 1.0, 0.0)    -- a button without a picture is a filled field; a hidden one takes no touch
    strip.size = v2f(right - left, height)
    strip.location = v3f((left + right) / 2, height / 2 - half_height, 200.0)
    strip.on_enter = function() button.on_enter(button) end
    strip.on_exit = function() button.on_exit(button) end
    strip.on_release = function() button.on_release(button) end
end

'''.replace('@T@', TAG)

POLISHED_LOOK = {
    'mainmenuwindow.lua': [
        Sub('function LuaMainMenuWindow:spawnUpgradeMenu()\n', TOUCH + 'function LuaMainMenuWindow:spawnUpgradeMenu()\n'),
        Sub('    util.unifyTextHeight(text_controls)\n',
            '    util.unifyTextHeight(text_controls)\n'
            '    local aodd_options = self.m_options_button %s in the corner, not lifted by a Privacy button below it\n'
            '    if aodd_mod_on("polished-look") and aodd_options.location.y - aodd_options.size.y / 2 < -window.size.y / 2 + 6 then\n'
            '        aoddTouchToEdge(window, aodd_options)\n'
            '    end\n' % TAG)],
    'optionsresetpopup.lua': [
        Sub('-- The created method.\nfunction LuaOptionsResetPopup:created( owner )\n',
            RESET + '-- The created method.\nfunction LuaOptionsResetPopup:created( owner )\n'),
        Sub('\tlocal popup = self.m_popup\n\n\t-- Settings.\n',
            '\tif aodd_mod_on("polished-look") then %s after an error Backflip\'s window, on a fresh plate\n'
            '\t\tif aodd_try("polished-look", aodd_reset_question, self) then return end\n'
            '\t\tself.m_popup:destroy()\n'
            '\t\tself.m_popup = owner:spawn(Window())\n'
            '\t\tself.m_popup.force_color = true\n'
            '\tend\n'
            '\tlocal popup = self.m_popup\n\n\t-- Settings.\n' % TAG),
        Sub('\tself:transitionIn()\n',
            '\tself:transitionIn()\n'
            '\tif self.m_aodd_close then %s the new question\n'
            '\t\tself.m_confirmation_button.on_release = function() self.m_aodd_close(callback) end\n'
            '\t\treturn\n'
            '\tend\n' % TAG)],
    'events.lua': [Sub('function onShouldExit()\n', SAFE_CALL + '\n' + QUESTION)],
    'mainmenu.lua': [Sub('\tevents.on_main_menu_enter()\n',
                         '\tevents.on_main_menu_enter()\n'
                         '\taodd_try("polished-look", function() events.aoddQuitHold(self, game_window) end) %s Back that closed Options does not ask\n' % TAG)],
}


def main(argv):
    if len(argv) != 4:
        sys.exit(__doc__)
    src, out, work = argv[1:4]
    try:
        print('wrote', write_diff(MOD, POLISHED_LOOK, src, out, work))
    except GenError as e:
        sys.exit(str(e))


if __name__ == '__main__':
    main(sys.argv)
