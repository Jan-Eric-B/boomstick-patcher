"""Maintained source of patches/lua/leaderboards.diff. Edit here and
regenerate with tools/regen.py; do not edit the .diff by hand.

  leaderboards  (switch, off)  Backflip's leaderboards button in the main menu opens a list of the player's own records:
                mainmenuwindow.lua  the button (Backflip's picture and place, left of the trophy) and the list
                mainmenu.lua        the Android Back key closes the list first

The two boards of Game Center are gone, but the save still holds what the game sent to them. Off: the main menu of 1.1.1,
without a button. With the switch of polished-look on, the button gets a plate in the game's own art and stands beside
OPTIONS. The mod stands alone: it only asks whether the trophy of offline-achievements is there.

Usage: mk_leaderboards.py LUA_SRC_DIR OUT_DIR WORK_DIR   (as the other generators, see mk_restorations_2.py)
"""
import os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from aodd_gen import GenError, Sub, lua_ascii, write_diff
from aodd_try import SAFE_CALL

MOD = 'leaderboards'
TAG = '-- aodd v4 mod %s:' % MOD
SPAWNER = '-- The spawner.\nspawn = chunks.class.spawner( Window, LuaMainMenuWindow )\n'

SCREEN = lua_ascii(r'''@T@ the player's own records behind Backflip's leaderboards button. Game Center had two
-- boards; the game still keeps both values: all the gold ever collected (total_gold, shown nowhere in 1.1.1) and the best
-- endless score (also in Options). A popup on the base class of the Reset Game question.
local aodd_board = nil       -- the open list
-- One press of Back can arrive twice (on some phones when the key goes down and when it comes up). The second one must not
-- ask to leave the game, so for this long after Back closed the list the next one is ignored.
local AODD_BOARD_PAUSE = 0.45
local aodd_board_pause = false
local aodd_board_window = nil
local AoddBoard = nil
local AODD_BOARD_GOLD = colorf(0.93, 0.72, 0.26, 1.0)
local AODD_BOARD_WHITE = colorf(1.0, 1.0, 1.0, 1.0)
local AODD_BOARD_GREY = colorf(0.72, 0.72, 0.72, 1.0)

local function aodd_board_words(english, german) -- Android says "de" for every German (Locale.getLanguage)
    return engine.m_language == "de" and german or english
end

-- a record as text, in groups of three as the game writes scores. Gold is a number, a score a string of digits.
local function aodd_board_number(value)
    local digits = type(value) == "number" and string.format("%.0f", value) or tostring(value or "")
    digits = string.match(digits, "%d+") or "0"
    digits = string.gsub(digits, "^0+(%d)", "%1")
    local groups = string.gsub(string.reverse(digits), "(%d%d%d)", "%1 ")
    return (string.gsub(string.reverse(groups), "^ ", ""))
end

local function aodd_board_rows()
    local data = UserData.instance()
    local rows = {
        {icon = assets.textures.upgrade_gold_coin, name = aodd_board_words("Most Gold Ever", "Gesammeltes Gold"),
            text = aodd_board_words("All the gold you have ever collected", "Alles, was du je gesammelt hast"),
            value = data:getTotalGold()},
        {icon = assets.textures.enemy_progress_danger, name = aodd_board_words("Endless Mode Survivor", "Endlosmodus"),
            text = aodd_board_words("Your best score in endless mode", "Deine höchste Punktzahl"),
            value = data:getEndlessWaveScore()},
    }
    for _, m in ipairs(AODD_MODS) do -- the runs of endless-2011 keep their own best score
        if m.name == "endless-2011" and m.state == "switch" then
            table.insert(rows, {icon = assets.textures.enemy_progress_danger, name = aodd_board_words("Endless 2011", "Endlos 2011"),
                text = aodd_board_words("Waves of iPhone version 1.0.1", "Wellen der iPhone-Version 1.0.1"), value = data:getValue("aodd_endless_2011_score")})
        end
    end
    return rows
end

local function aodd_board_text(parent, text, style, height, color, max_width, align)
    local label = parent:spawn(Text())
    if engine.m_language ~= "de" then -- aodd_text_style knows ASCII only; the German texts are checked against the fonts (check_polished_look.py)
        style, text = aodd_text_style(style, text)
    end
    label.style = style
    label.options = {height = height, font_color = color, max_width = max_width, align = align}
    local text_string = lstring("stat")
    text_string:arg(1, text)
    label.text = text_string
    return label
end

local function aodd_close_board()
    local board = aodd_board
    if board == nil then
        return false
    end
    aodd_board = nil
    assets.playSound(assets.sounds.button_click_wav)
    board.lua:transitionOut(nil)
    return true
end

local function aodd_board_class()
    if AoddBoard ~= nil then
        return AoddBoard
    end
    AoddBoard = chunks.class.inherit(chunks.popup.LuaPopup){}

    function AoddBoard:created(owner)
        AoddBoard.super.created(self, owner)
        owner.location = v3f(0.0, 0.0, 450.0) -- above the buttons (z 200) and the torches (z 251)

        local rows = aodd_board_rows()
        local popup = self.m_popup
        local width, height = 350.0, 44.0 + #rows * 44.0
        assets.setTexture(popup, assets.textures.selection_box)
        popup.size = v2f(width, height)

        -- the title stands in the strip at the top of the picture, 7 % of its height
        local title = aodd_board_text(popup, aodd_board_words("Leaderboards", "Deine Rekorde"), "Georgia Bold", height * 0.064, AODD_BOARD_GOLD, 200.0, TextAlign.Center)
        title.fx = {drop_shadow = true, shadow_color = colorf(0, 0, 0, 1.0), shadow_offset = v3f(1, -1, 0), shadow_blur_amount = 1}
        title.anchor = {Anchor.Anchor_T, Anchor.Anchor_T, v3f(0.0, height * -0.007, 1.0)}

        for i, row in ipairs(rows) do
            -- a hidden row with its dark field beside the others: a child is drawn in its colour times its parent's
            local line = popup:spawn(Window())
            line.hidden, line.receive_input = true, false
            line.size = v2f(width - 22.0, 41.0)
            line.anchor = {Anchor.Anchor_T, Anchor.Anchor_T, v3f(0.0, -25.0 - (i - 1) * 44.0, 0.0)}
            local field = line:spawn(Window())
            field.receive_input = false
            field.color = colorf(0.0, 0.0, 0.0, 0.45)
            field.size = line.size
            field.anchor = {Anchor.Anchor_C, Anchor.Anchor_C, v3f(0.0, 0.0, 0.5)}
            local icon = util.createWindowWithTexture(line, row.icon)
            icon.size = row.icon.size * 0.9
            icon.anchor = {Anchor.Anchor_C, Anchor.Anchor_L, v3f(24.0, 0.0, 1.0)}
            local value = aodd_board_text(line, aodd_board_number(row.value), "Helvetica-Bold", 16.0, AODD_BOARD_GOLD, 100.0, TextAlign.Right)
            value.anchor = {Anchor.Anchor_R, Anchor.Anchor_R, v3f(-10.0, 2.3, 1.0)}
            local name = aodd_board_text(line, row.name, "Helvetica-Bold", 14.0, AODD_BOARD_WHITE, 165.0, TextAlign.Left)
            name.anchor = {Anchor.Anchor_TL, Anchor.Anchor_TL, v3f(48.0, -5.0, 1.0)}
            local text = aodd_board_text(line, row.text, "Helvetica-Bold", 10.0, AODD_BOARD_GREY, 165.0, TextAlign.Left)
            text.anchor = {Anchor.Anchor_TL, Anchor.Anchor_TL, v3f(48.0, -22.5, 1.0)}
        end

        -- BACK in the place and size of the shop's info window (infowindow.lua): painted in English, elsewhere the empty
        -- plate with the game's own word
        local back_format = {"Georgia Bold", 15.0, colorf(1.0, 1.0, 1.0, 1.0), 45.0, TextAlign.Center, 0.0, 3.0}
        local back = util.createButtonWithDefaultOrLocale(popup, lstring("options_back"), back_format, assets.textures.blank_button_locale, assets.textures.back_button)
        back.anchor = {Anchor.Anchor_TR, Anchor.Anchor_TR, v3f(16.0, 6.0, 2.0)} -- it reaches into the first row
        back.on_release = function() aodd_close_board() end

        popup.scale = v3f(0.0, 0.0, 1.0)
    end

    return AoddBoard
end

local function aodd_open_board(window)
    if aodd_board ~= nil then
        return
    end
    assets.playSound(assets.sounds.button_click_wav)
    local game = window:getGame()
    local group = game and game.lua and game.lua.m_asset_group
    if group then
        Resources.get():addResourceGroup(group)
    end
    aodd_board_pause = false
    local ok = aodd_try("leaderboards", function()
        aodd_board = chunks.class.spawner(Window, aodd_board_class())() -- known before it is built, so a failure can remove it
        window:spawn(aodd_board)
        aodd_board.lua:transitionIn()
    end)
    if group then
        Resources.get():removeResourceGroup(group)
    end
    if not ok and aodd_board ~= nil then -- a half-built list must not block the menu
        local board = aodd_board
        aodd_board = nil
        aodd_try("leaderboards", function() board:destroy() end)
    end
end

-- The Android Back key in the main menu (mainmenu.lua): true when it closed the list or was the echo of that press
function aoddLeaderboardsBack(events)
    if aodd_board == nil and not aodd_board_pause then
        return false
    end
    for event in events:all() do
        local e = AndroidEvent.fast_cast(event)
        if e and e.type == AndroidEvent.AndroidEvent_BackButton then
            if aodd_close_board() then
                aodd_board_pause = true
                aodd_board_window:addAction(LuaAction(AODD_BOARD_PAUSE, function() aodd_board_pause = false end))
            end
            return true
        end
    end
    return false
end

-- The button: Backflip's picture at Backflip's place, left of the trophy. With polished-look the picture, Apple's old Game
-- Center sign, gives way to a plate like the trophy's, and the button stands in the lower left corner, right of the trophy if there is one.
local function aodd_add_leaderboards_button(window)
    aodd_board, aodd_board_pause, aodd_board_window = nil, false, window -- a list of an earlier menu died with it
    local button
    if aodd_mod_on("polished-look") then
        button = util.createButtonWithTexture(window, assets.textures.buy_coins_button_locale)
        button.size = v2f(43.2, 42.6)
        local icon = util.createWindowWithTexture(button, assets.textures.enemy_progress_danger)
        icon.size = icon.size * 0.85
        icon.anchor = {Anchor.Anchor_C, Anchor.Anchor_C, v3f(0.0, 0.5, 1.0)}
        local trophy = chunks.achievements.showScreen ~= nil
        button.location = v3f(-window.size.x / 2 + (trophy and 70.3 or 27.2), -128.5, 200.0) -- its plate ends on one line below with the trophy's and OPTIONS
        aoddTouchToEdge(window, button)
    else
        button = util.createButtonWithTexture(window, assets.textures.leaderboards_button)
        button.anchor = {Anchor.Anchor_L, Anchor.Anchor_C, v3f(0.0, -137.0, 200.0)}
    end
    button.on_release = function() aodd_open_board(window) end
end

'''.replace('@T@', TAG))

LEADERBOARDS = {
    'mainmenuwindow.lua': [
        Sub(SPAWNER, SAFE_CALL + '\n' + SCREEN + SPAWNER),
        Sub('    -- Leaderboards Button\n',
            '    if aodd_mod_on("leaderboards") then %s the block below needs Game Center\n' % TAG +
            '        aodd_try("leaderboards", aodd_add_leaderboards_button, window)\n'
            '    end\n'
            '    -- Leaderboards Button\n'),
    ],
    'mainmenu.lua': [
        Sub('function LuaMainMenuGame:onInputEvents( game, events )\n',
            'function LuaMainMenuGame:onInputEvents( game, events )\n'
            '\tlocal aodd_ok, aodd_closed = aodd_try("leaderboards", function() return chunks.main_menu_window.aoddLeaderboardsBack(events) end) %s Back closes the list first\n'
            '\tif aodd_ok and aodd_closed then\n'
            '\t\treturn\n'
            '\tend\n' % TAG),
    ],
}


def main(argv):
    if len(argv) != 4:
        sys.exit(__doc__)
    src, out, work = argv[1:4]
    try:
        print('wrote', write_diff(MOD, LEADERBOARDS, src, out, work))
    except GenError as e:
        sys.exit(str(e))


if __name__ == '__main__':
    main(sys.argv)
