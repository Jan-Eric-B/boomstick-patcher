"""The window of the game that shows a stored page (mods offline-legal and privacy-button), one template for both: each mod
carries its own copy, so it works alone. text_window() returns Lua for the
end of a script of the mod. It defines there

    aoddShowText(window, heading, page) -> true when the window stands; else the caller opens the web page

page is the table of tools/offline_pages.py (note, then entries in reading order). Every letter of it is drawn in "Debug Font"
(Roboto-Bold, the same file with the Latin letters in every language); the converter lets no other sign through. heading is
the word of the button, a string or an lstring, in the font of the titles.
The scaffold repeats the Mods page (mk_mods_menu.py): the layer, the picture, BACK, the ScrollView and its Scrollbar.
"""
from aodd_try import SAFE_CALL

# How Back reaches the window: aodd_hold_back(window, close) returns a function that lets go. One press of Back can arrive
# twice on some phones. Options rests for 0.45 s after each close (optionsmenu.lua of mods-menu); here the main menu does.
BACK_IN_OPTIONS = r'''local function aodd_hold_back(window, close) -- the stack of the Mods page (util.lua), which Options asks first
    aodd_back_push(close)
    return function() aodd_back_pop(close) end
end
'''
BACK_IN_MAIN_MENU = r'''-- Back in the main menu asks events.onShouldExit whether to leave the game. While the window is open it closes the window.
aodd_text_back = nil
local aodd_leave = nil
local function aodd_hold_back(window, close)
    local events = chunks.events
    if aodd_leave == nil then
        aodd_leave = events.onShouldExit
        events.onShouldExit = function(...)
            if aodd_text_back ~= nil then
                return aodd_text_back()
            end
            return aodd_leave(...)
        end
    end
    aodd_text_back = close
    return function()
        local echo
        echo = function()
            if aodd_text_back == echo then
                aodd_text_back = nil
            end
        end
        aodd_text_back = echo
        window:addAction(LuaAction(0.45, echo))
    end
end
'''

WINDOW = r'''
-- entry kind -> height, space above, colour
local AODD_TEXT_KINDS = {
    title = {18.0, 4.0, colorf(0.93, 0.72, 0.26, 1.0)},
    head = {16.0, 16.0, colorf(0.93, 0.72, 0.26, 1.0)},
    subhead = {13.0, 11.0, colorf(1.0, 0.92, 0.55, 1.0)},
    text = {12.5, 7.0, colorf(1.0, 1.0, 1.0, 1.0)},
    item = {12.5, 4.0, colorf(1.0, 1.0, 1.0, 1.0)},
}

-- The size of a text is its lines times their height: the engine leaves line_spacing out of it, but draws each line that much
-- further below the upper edge. So the block one sees is as high as aodd_text_height says, from the same upper edge.
local AODD_LINE_SPACING = 1.15

local function aodd_text_height(label)
    return label.size.y * AODD_LINE_SPACING
end

local function aodd_text_label(parent, text, height, width, color, align, style)
    local label = parent:spawn(Text())
    label.style = style or "Debug Font" -- before the text: a later style changes nothing
    label.options = {height = height, max_width = width, wrapping = width, line_spacing = AODD_LINE_SPACING, align = align or TextAlign.Left}
    label.color = color
    local words = text
    if type(text) == "string" then
        words = lstring("stat")
        words:arg(1, text)
    end
    label.text = words
    return label
end

local function aodd_plain_window(parent, width, height, color)
    local field = parent:spawn(Window())
    field.receive_input = false
    field.color = color
    field.size = v2f(width, height)
    return field
end

-- the page into the scroll view: first every text and logo, which tells their heights, then the places from top to bottom
local function aodd_fill_text(view, page)
    local width = view.size.x
    local content = view.content_view:spawn(Window())
    content.hidden = true
    content.receive_input = false
    local places, y = {}, 0.0
    local function put(actor, x, top, z)
        table.insert(places, {actor, x, top, z})
    end

    -- our note in a frame of its own
    local left = 12.0
    local heading = aodd_text_label(content, page.note[1], 13.0, width - 2 * left, AODD_TEXT_KINDS.head[3])
    local note = aodd_text_label(content, page.note[2], 11.5, width - 2 * left, colorf(1.0, 0.92, 0.55, 1.0))
    local frame_height = 8.0 + aodd_text_height(heading) + 6.0 + aodd_text_height(note) + 9.0
    local frame_width = width - 4.0
    put(aodd_plain_window(content, frame_width, frame_height, colorf(0.93, 0.72, 0.26, 1.0)), 2.0, 2.0, 0.2)
    put(aodd_plain_window(content, frame_width - 2.0, frame_height - 2.0, colorf(0.16, 0.1, 0.22, 1.0)), 3.0, 3.0, 0.4)
    put(heading, left, 10.0, 1.0)
    put(note, left, 10.0 + aodd_text_height(heading) + 6.0, 1.0)
    y = 2.0 + frame_height + 14.0

    left = 4.0
    for _, entry in ipairs(page) do
        if entry[1] == "logo" then -- dark letters for a white page, so on white; half a unit for a pixel
            local w, h = entry[3] * 0.5, entry[4] * 0.5
            y = y + 8.0
            put(aodd_plain_window(content, w + 12.0, h + 10.0, colorf(1.0, 1.0, 1.0, 1.0)), left, y, 0.4)
            local logo = aodd_plain_window(content, w, h, colorf(1.0, 1.0, 1.0, 1.0))
            logo.texture = "?://" .. entry[2]
            put(logo, left + 6.0, y + 5.0, 1.0)
            y = y + h + 10.0
        else
            local kind = AODD_TEXT_KINDS[entry[1]]
            local label = aodd_text_label(content, entry[2], kind[1], width - 2 * left, kind[3])
            y = y + kind[2]
            put(label, left, y, 1.0)
            y = y + aodd_text_height(label)
        end
    end

    y = math.max(y + 14.0, view.size.y)
    content.size = v2f(width, y)
    for _, place in ipairs(places) do
        place[1].anchor = {Anchor.Anchor_TL, Anchor.Anchor_TL, v3f(place[2], -place[3], place[4])}
    end
    view.content_size = v2f(width, y)
    view:setVerticalScrollPercent(0.0, true)
end

local function aodd_build_text(layer, heading, page, close)
    -- a layer over the whole menu, which takes every touch, black beyond the page of 480 x 320
    layer.size = constants.main_menu_camera.window.world_size
    layer.color = colorf(0.0, 0.0, 0.0, 1.0)
    layer.receive_input = true
    layer.anchor = {Anchor.Anchor_C, Anchor.Anchor_C, v3f(0.0, 0.0, 300.0)}
    local frame = layer:spawn(Window())
    frame.hidden = true
    frame.force_color = true -- its parent is black
    frame.size = v2f(480.0, 320.0)
    frame.anchor = {Anchor.Anchor_C, Anchor.Anchor_C, v3f(0.0, 0.0, 1.0)}
    local picture = frame:spawn(Window()) -- as behind the Mods page
    picture.size = v2f(480.0, 320.0)
    picture.anchor = {Anchor.Anchor_C, Anchor.Anchor_C, v3f(0.0, 0.0, 0.0)}
    if aodd_mod_on("polished-look") then
        picture.texture = "?://texture/UI/menu/upgrade/upgrade_background_locale"
        picture.color = colorf(0.62, 0.42, 1.0, 1.0)
    else
        picture.texture = "?://texture/UI/menu/options/options_screen_bg_locale"
    end

    local title = aodd_text_label(frame, heading, 23.0, 300.0, colorf(1.0, 1.0, 1.0, 1.0), TextAlign.Center, "Georgia Bold") -- its file has the letters of both words in every language
    title.fx = {drop_shadow = true, shadow_color = colorf(0, 0, 0, 1.0), shadow_offset = v3f(2, -2, 0), shadow_blur_amount = 100000}
    title.anchor = {Anchor.Anchor_C, Anchor.Anchor_T, v3f(0.0, -17.0, 1.0)}
    local format = {"Georgia Bold", 16.0, colorf(1.0, 1.0, 1.0, 1.0), 40.0, TextAlign.Center, 0.0, 2.4, 0.4}
    local back = util.createButtonWithDefaultOrLocale(frame, lstring("options_back"), format, assets.textures.blank_button_locale, assets.textures.back_button)
    back.anchor = {Anchor.Anchor_TR, Anchor.Anchor_TR, v3f(0.0, 0.0, 5.0)}
    back.on_release = function() close() end

    -- a dark field, in it the text and at its right edge the scroll bar, which only shows the place
    local region = aodd_plain_window(frame, 464.0, 276.0, colorf(0.0, 0.0, 0.0, 0.78))
    region.receive_input = true
    region.anchor = {Anchor.Anchor_B, Anchor.Anchor_B, v3f(0.0, 8.0, 1.0)}
    local view = region:spawn(ScrollView())
    view.force_color = true
    view.location = view.location + v3f(-8.0, 0.0, 0.0)
    view.size = v2f(436.0, 268.0)
    view.content_size = v2f(436.0, 268.0)
    view.allows_horizontal_movement = false
    local bar = region:spawn(Scrollbar())
    bar.receive_input = false
    bar.force_color = true
    assets.setTexture(bar, assets.textures.scroll_bar)
    bar.size = v2f(assets.textures.scroll_bar.size.x, 272.0)
    bar.anchor = {Anchor.Anchor_R, Anchor.Anchor_R, v3f(-1.0, 0.0, 20.0)}
    bar.handle_inset = v2f(3.0, 3.5)
    assets.setTexture(bar.handle, assets.textures.scroll_control)
    view.vertical_scrollbar = bar

    aodd_fill_text(view, page)
end

function aoddShowText(window, heading, page)
    local layer, let_go
    local function close(quiet)
        if let_go == nil then -- closed already
            return
        end
        let_go()
        let_go = nil
        if not quiet then
            assets.playSound(assets.sounds.button_click_wav)
        end
        if layer ~= nil then
            layer:destroy()
        end
    end
    -- the pictures go with the menu, as the others of it
    local game = window:getGame()
    local group = game and game.lua and game.lua.m_asset_group
    if group then
        Resources.get():addResourceGroup(group)
    end
    local ok = aodd_try("@MOD@", function()
        let_go = aodd_hold_back(window, close)
        layer = window:spawn(Window())
        aodd_build_text(layer, heading, page, close)
        assets.playSound(assets.sounds.button_click_wav)
    end)
    if group then
        Resources.get():removeResourceGroup(group)
    end
    if not ok then
        aodd_try("@MOD@", close, true)
    end
    return ok
end
'''


def text_window(mod, hold_back):
    return ('\n-- aodd v4 mod %s: the stored page in a window of the game (tools/aodd_text_window.py)\n' % mod + SAFE_CALL
            + hold_back + WINDOW.replace('@MOD@', mod))
