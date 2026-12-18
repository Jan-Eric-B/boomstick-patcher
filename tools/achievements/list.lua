-- aodd mod offline-achievements: the list screen ---------------------------------------------
-- A popup over the main menu (the Options reset popup's base class), 6 achievements per page,
-- Prev / Next pages, BACK or the Android Back key closes it.
local AODD_ROWS = 6
local aodd_screen = nil
-- One press of Back can arrive twice (on some phones when the key goes down and when it comes up). The second one must not
-- ask to leave the game, so for this long after Back closed the list the next one is ignored.
local AODD_BACK_PAUSE = 0.45
local aodd_back_pause = false
local aodd_screen_window = nil
local AoddScreen = nil

local function aodd_text_button(parent, text, scale)
    local button = util.createButtonWithTexture(parent, assets.textures.blank_button_locale)
    button.size = assets.textures.blank_button_locale.size * scale
    local label = aodd_text(button, text, "Helvetica-Bold", 13.0, AODD_WHITE, button.size.x - 10.0, TextAlign.Center)
    label.fx = {drop_shadow = true, shadow_color = colorf(0, 0, 0, 1.0), shadow_offset = v3f(2, -2, 0), shadow_blur_amount = 100000}
    label.anchor = {Anchor.Anchor_C, Anchor.Anchor_C, v3f(0.0, 1.0, 0.1)}
    return button
end

local function aodd_close_screen()
    local screen = aodd_screen
    if screen == nil then
        return false
    end
    aodd_screen = nil
    assets.playSound(assets.sounds.button_click_wav)
    screen.lua:transitionOut(nil)
    return true
end

local function aodd_unlocked_count()
    local have = 0
    for _,entry in ipairs(aodd_list) do
        if aodd_percent(entry.id) >= 100 then
            have = have + 1
        end
    end
    return have, #aodd_list
end

-- The word of a row, its colour and, for a counted one, how much of it is done (0 to 1)
local function aodd_status(entry)
    if aodd_percent(entry.id) >= 100 then
        return aodd_words("Done", "Geschafft"), AODD_GOLD
    end
    if entry.progress ~= nil then
        local have, need = entry.progress()
        have = math.max(0, math.min(have, need))
        return string.format(aodd_words("%d of %d", "%d von %d"), have, need), AODD_WHITE, have / need
    end
    return aodd_words("Not yet", "Noch offen"), AODD_GREY
end

-- A plain field of one colour that takes no touch
local function aodd_quad(parent, width, height, color)
    local quad = parent:spawn(Window())
    quad.receive_input = false
    quad.size = v2f(width, height)
    quad.color = color
    return quad
end

local function aodd_screen_class()
    if AoddScreen ~= nil then
        return AoddScreen
    end

    AoddScreen = chunks.class.inherit(chunks.popup.LuaPopup)
    {
        m_page = 1,
        m_page_window = nil,
    }

    function AoddScreen:created(owner)
        AoddScreen.super.created(self, owner)
        owner.location = v3f(0.0, 0.0, 450.0) -- above the main menu buttons (z 200) and torches (z 251)

        local popup = self.m_popup
        local world = engine.platform.constants.main_menu_camera.window.world_size
        assets.setTexture(popup, assets.textures.selection_box)
        popup.size = v2f(math.min(world.x - 40.0, 460.0), world.y - 14.0) -- BACK hangs 16 over the right edge

        local title = aodd_text(popup, aodd_words("Achievements", "Erfolge"), "Georgia Bold", 20.0, AODD_GOLD, 220.0, TextAlign.Center)
        title.fx = {drop_shadow = true, shadow_color = colorf(0, 0, 0, 1.0), shadow_offset = v3f(2, -2, 0), shadow_blur_amount = 1}
        title.anchor = {Anchor.Anchor_T, Anchor.Anchor_T, v3f(0.0, -1.5, 1.0)} -- inside the header strip

        local have, total = aodd_unlocked_count()
        local count = aodd_text(popup, string.format(aodd_words("%d of %d done", "%d von %d"), have, total), "Helvetica-Bold", 13.0, AODD_WHITE, 100.0)
        count.anchor = {Anchor.Anchor_TL, Anchor.Anchor_TL, v3f(18.0, -7.5, 1.0)} -- level with the title's capitals

        local num_pages = math.ceil(#aodd_list / AODD_ROWS)
        local turn = function(delta)
            assets.playSound(assets.sounds.button_click_wav)
            self.m_page = ((self.m_page - 1 + delta) % num_pages) + 1
            self:buildPage()
        end

        local prev = aodd_text_button(popup, aodd_words("Prev", "Vorige"), 0.85)
        prev.anchor = {Anchor.Anchor_B, Anchor.Anchor_B, v3f(-95.0, 6.0, 1.0)}
        prev.on_release = function() turn(-1) end

        local next_button = aodd_text_button(popup, aodd_words("Next", "Nächste"), 0.85)
        next_button.anchor = {Anchor.Anchor_B, Anchor.Anchor_B, v3f(95.0, 6.0, 1.0)}
        next_button.on_release = function() turn(1) end

        -- BACK in the place and size of the shop's info window (infowindow.lua): the English plate has the word
        -- painted on, other languages get the blank plate with the game's own translated "options_back" string
        local back_format = {"Georgia Bold", 15.0, colorf(1.0, 1.0, 1.0, 1.0), 45.0, TextAlign.Center, 0.0, 3.0}
        local back = util.createButtonWithDefaultOrLocale(popup, lstring("options_back"), back_format, assets.textures.blank_button_locale, assets.textures.back_button)
        back.anchor = {Anchor.Anchor_TR, Anchor.Anchor_TR, v3f(16.0, 6.0, 1.0)}
        back.on_release = function() aodd_close_screen() end

        popup.scale = v3f(0.0, 0.0, 1.0)
    end

    function AoddScreen:buildPage()
        if self.m_page_window ~= nil then
            self.m_page_window:destroy()
        end

        local popup = self.m_popup
        local page = popup:spawn(Window())
        page.hidden = true
        page.receive_input = false
        page.size = popup.size
        page.anchor = {Anchor.Anchor_C, Anchor.Anchor_C, v3f(0.0, 0.0, 1.0)}
        self.m_page_window = page

        local width = popup.size.x - 24.0
        local first = (self.m_page - 1) * AODD_ROWS
        for i = 1, AODD_ROWS do
            local entry = aodd_list[first + i]
            if entry == nil then
                break
            end

            local done = aodd_percent(entry.id) >= 100
            -- the row is hidden and its dark field a child beside the others: a child is drawn in its colour times its
            -- parent's, so a black parent would darken them
            local row = aodd_quad(page, width, 36.5, colorf(1.0, 1.0, 1.0, 1.0))
            row.hidden = true
            row.anchor = {Anchor.Anchor_T, Anchor.Anchor_T, v3f(0.0, -32.0 - (i - 1) * 38.5, 0.0)}
            local field = aodd_quad(row, width, 36.5, colorf(0.0, 0.0, 0.0, 0.45))
            field.anchor = {Anchor.Anchor_C, Anchor.Anchor_C, v3f(0.0, 0.0, 0.5)}

            local icon = util.createWindowWithTexture(row, assets.textures.achievements_button)
            icon.size = v2f(30.0, 30.0)
            icon.anchor = {Anchor.Anchor_L, Anchor.Anchor_L, v3f(5.0, 0.0, 1.0)}
            if not done then
                icon.color = colorf(0.3, 0.3, 0.3, 1.0)
            end

            local name = aodd_text(row, entry.name, "Helvetica-Bold", 13.5, done and AODD_GOLD or AODD_WHITE, width - 136.0)
            name.anchor = {Anchor.Anchor_TL, Anchor.Anchor_TL, v3f(42.0, -3.0, 1.0)}
            local text = aodd_text(row, aodd_words(entry.text, entry.de), "Helvetica-Bold", 10.0, AODD_TEXT_GREY, width - 136.0)
            text.anchor = {Anchor.Anchor_TL, Anchor.Anchor_TL, v3f(42.0, -19.5, 1.0)}

            local status_text, status_color, part = aodd_status(entry)
            local status = aodd_text(row, status_text, "Helvetica-Bold", 13.0, status_color, 72.0, TextAlign.Right)
            if part ~= nil then -- counted: the number over a bar
                status.anchor = {Anchor.Anchor_TR, Anchor.Anchor_TR, v3f(-10.0, -5.0, 1.0)}
                local bar = aodd_quad(row, 70.0, 5.0, colorf(0.0, 0.0, 0.0, 1.0))
                bar.anchor = {Anchor.Anchor_BR, Anchor.Anchor_BR, v3f(-10.0, 7.0, 1.0)}
                if part > 0 then
                    local full = aodd_quad(bar, 70.0 * part, 5.0, AODD_GOLD)
                    full.force_color = true -- its parent is black
                    full.anchor = {Anchor.Anchor_L, Anchor.Anchor_L, v3f(0.0, 0.0, 0.1)}
                end
            elseif done then -- the check mark of Options
                status.anchor = {Anchor.Anchor_R, Anchor.Anchor_R, v3f(-29.0, 1.8, 1.0)}
                local check = util.createWindowWithTexture(row, assets.textures.check_mark)
                check.size = assets.textures.check_mark.size * 0.55
                check.anchor = {Anchor.Anchor_R, Anchor.Anchor_R, v3f(-4.0, 0.0, 1.0)}
            else
                status.anchor = {Anchor.Anchor_R, Anchor.Anchor_R, v3f(-10.0, 1.8, 1.0)}
            end
        end

        local page_label = aodd_text(page, string.format(aodd_words("Page %d of %d", "Seite %d von %d"), self.m_page, math.ceil(#aodd_list / AODD_ROWS)), "Helvetica-Bold", 12.0, AODD_WHITE, 110.0, TextAlign.Center)
        page_label.anchor = {Anchor.Anchor_B, Anchor.Anchor_B, v3f(0.0, 15.0, 1.0)}
    end

    return AoddScreen
end

-- Main menu trophy button (mainmenuwindow.lua)
function showScreen(parent)
    if aodd_screen ~= nil then
        return
    end
    assets.playSound(assets.sounds.button_click_wav)
    aodd_try("offline-achievements", aodd_catch_up)

    local game = parent:getGame()
    local group = game and game.lua and game.lua.m_asset_group
    if group then
        Resources.get():addResourceGroup(group)
    end

    local ok = aodd_try("offline-achievements", function()
        local screen = chunks.class.spawner(Window, aodd_screen_class())()
        aodd_screen_window, aodd_back_pause = parent, false
        aodd_screen = screen -- known before it is built, so a failure can remove it
        parent:spawn(screen)
        screen.lua:buildPage()
        screen.lua:transitionIn()
    end)

    if group then
        Resources.get():removeResourceGroup(group)
    end
    if not ok and aodd_screen ~= nil then -- a half-built list must not block the menu
        local screen = aodd_screen
        aodd_screen = nil
        aodd_try("offline-achievements", function() screen:destroy() end)
    end
end

-- Android Back key in the main menu (mainmenu.lua): true when it closed the list or was the echo of that press
function closeScreen()
    if aodd_back_pause then
        return true
    end
    if not aodd_close_screen() then
        return false
    end
    aodd_back_pause = true
    aodd_screen_window:addAction(LuaAction(AODD_BACK_PAUSE, function() aodd_back_pause = false end))
    return true
end

-- A new main menu: a list from an earlier one died with it
function forgetScreen()
    aodd_screen = nil
    aodd_back_pause = false
    aodd_try("offline-achievements", aodd_completed_waves) -- seeds aodd_max_won_wave on the first main menu of a save
end
