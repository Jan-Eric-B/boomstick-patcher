"""Generator of patches/lua/mods-menu.diff: the in-game Mods page (Options > MODS, page v2) and the run-time switch core.

The build writes the registry of util.lua (tools/aodd_mods.py mods-registry, in place of REGISTRY_LINE): one entry per
page row, every mod of the patcher (variant groups as one row), in page order (tabs BATTLE, MENUS, SOUND, FIXES), with
the state this build gives it and the build id:
    local AODD_MODS = { -- aodd mods-registry: written by the build (tools/aodd_mods.py mods-registry)
        build = "a1b2c3",
        {name = "fast-forward", tab = "BATTLE", state = "switch", key = "aodd_mod_fast_forward", start = true,
         effect = "battle", title = "Fast forward", info = "...", hint = "", origin = "OURS"},
        ...
    }
  state   switch (built in, on/off), action (built in, a START button: AODD_MOD_ACTIONS[name]), fixed (built in, no
          switch), absent (not in this build)
  hint    right-column hint of fixed and absent rows (at most 16 characters)
  origin  HIDDEN, OLDER, OURS or "" (a fix): the small word at the right end of the title line

What the diff adds (what an extra may rely on is the contract of the Mods page):
  util.lua            the core, appended: AODD_MODS (the registry), aodd_mod_on(name), aodd_mod_set(name, on) (switch
                      rows only), aodd_mod_reset(), AODD_MOD_ACTIONS, the Back-key stack (aodd_back_push/pop/unwind/clear,
                      aodd_back) and aodd_text_style (language-safe labels); all set on _G
  optionsmenuwindow   the module-level function aodd_add_mods_plate(window) (before the spawner), called from
                      LuaOptionsMenuWindow:created through aodd_try, so an error in it leaves Options intact: a MODS
                      plate right of Legal (only when AODD_MODS is not empty), that opens the page: the background
                      of Options, the upgrade shop's scroll region, ScrollView, Scrollbar and tabs (BATTLE, MENUS, SOUND, FIXES),
                      one row per registry entry (title, description, ON/OFF toggle, START, or the built-in / not in
                      this build note), a status line, counts, DEFAULTS (asks, then aodd_mod_reset), BACK; the page build and each action run under aodd_try
                      too (Back entry pushed first, unwound on an error)
  optionsmenu.lua     the Android Back key closes the newest panel or the page before it leaves Options, and then rests for 0.45 s
  engine.lua          Reset Game (resetData, asked by optionsmenuwindow.lua) keeps the player's choices on the page

Usage: mk_mods_menu.py LUA_SRC_DIR OUT_DIR WORK_DIR
  LUA_SRC_DIR  the unpatched scripts of 1.1.1 under their short names;  OUT_DIR  patches/lua
Stdlib only (plus tools/aodd_gen.py and GNU diff, as the other generators).
Desktop test: the harness of the Mods page, run_harness.py (also imports UTIL_CORE, PAGE, PAGE_FUNCTION and the glyph sets from here).
"""
import os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from aodd_gen import Sub, Append, write_diff  # noqa: E402

from aodd_try import SAFE_CALL  # noqa: E402
from aodd_page import REGISTRY_LINE, SWITCH_CHARS  # noqa: E402  (the registry placeholder; the Debug Font set)

# The ASCII glyphs each style of the page can draw, per language (sorted, without the space): the pre-rendered lists of the
# game's styles files, stored here so that the generator needs no file of the game. The harness of the page (glyph_faults in
# run_harness.py) compares them with the fonts of your own copy.
# The limit is the font file, not the list, so the serif styles (DroidSerif-Bold.ttf) count every letter that any
# list of their file has: all of A-Z a-z 0-9, so the tabs look alike in every Latin language. The other styles
# keep their lists: Helvetica-Bold falls back to Debug Font, the same font file; ko, ja and zh would get ARIALUNI.
# The languages as engine.m_language names them. No Chinese: Android says "zh" for every Chinese,
# and an unknown language gets our English labels in Debug Font, all alike.
LATIN = ('en', 'fr', 'de', 'it', 'es', 'pt')
_AZ = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz'
_SERIF = dict.fromkeys(LATIN, "!$%'*,-.0123456789:?" + _AZ)
_SANS = '%&(),-.0123456789:?'
GLYPHS = {
    'Helvetica-Bold': {
        'en': "!%&'(),-.0123456789:?" + _AZ,
        'fr': "!%&'(),-.0123456789:?" + _AZ,
        'de': '!' + _SANS + _AZ,
        'it': "!%&'(),-./0123456789:?" + _AZ.replace('j', ''),
        'es': '!' + _SANS + _AZ,
        'pt': '!' + _SANS + _AZ,
        'ko': '!' + _SANS + _AZ.replace('U', '').replace('X', '').replace('j', ''),
        'ja': _SANS + _AZ.replace('U', '').replace('X', '').replace('j', '')},
    'Georgia Bold': dict(_SERIF, ko='!$%*,-.0123456789:?Llv', ja='$%*,-.0123456789:KO'),
    'Gothic_Large': dict(_SERIF, ko='!', ja=''),
}
# Debug Font: the glyphs of every language (the fallback style of aodd_text_style)
SAFE_GLYPHS = ''.join(sorted(SWITCH_CHARS - {' '}))


def lua_glyph_table():
    out = ['local AODD_GLYPHS = {']
    for style, langs in GLYPHS.items():
        out.append('    ["%s"] = {' % style)
        out += ['        ["%s"] = "%s",' % (l, g.replace('\\', '\\\\').replace('"', '\\"')) for l, g in langs.items()]
        out.append('    },')
    out.append('}')
    return '\n'.join(out)


UTIL_CORE = r'''
-- aodd v4 mod mods-menu: run-time switches of the extras built into this APK (Options > MODS). The build fills
-- AODD_MODS (tools/aodd_mods.py mods-registry): build (the content id, "" when unknown), version and one entry per page row,
-- every mod of the patcher in page order: name, tab, state ("switch", "action", "fixed" or "absent": what this
-- build has), key (save key, custom group; every row about a switch, built in or not), start (the switch on a save that has no key yet: a build
-- option), effect (when a change takes effect), title, info,
-- hint (fixed and absent rows), origin (HIDDEN, OLDER, OURS or ""). All names below
-- are also set on _G.
''' + SAFE_CALL + REGISTRY_LINE + r'''
local aodd_mod_by_name = {}
for _, aodd_m in ipairs(AODD_MODS) do
    aodd_mod_by_name[aodd_m.name] = aodd_m
end

-- True when the extra is built in as a switch and the switch is on (no key in the save: the build's start state).
-- Reads the save without writing it, so the save holds only the player's own choices ("1" on, "0" off).
-- Fixed, absent and action rows never read or write the save.
function aoddModOn(name)
    local m = aodd_mod_by_name[name]
    if m == nil or m.state ~= "switch" then
        return false
    end
    local data = UserData.instance():getValue(m.key)
    if data == nil or #data == 0 then
        return m.start == true
    end
    return (tonumber(data) or 0) ~= 0
end

function aoddModSet(name, on)
    local m = aodd_mod_by_name[name]
    if m ~= nil and m.state == "switch" then
        setBooleanValue(m.key, on == true)
    end
end

-- The player's own choices, save key -> value. Reset Game keeps them (engine.lua resetData).
function aoddModChoices()
    local choices = {}
    for _, m in ipairs(AODD_MODS) do
        if m.state == "switch" then
            local data = UserData.instance():getValue(m.key)
            if data ~= nil and #data > 0 then
                choices[m.key] = data
            end
        end
    end
    return choices
end

-- Every switch back to its start state: forget the choices, also those for switches this build lacks. Only the keys of
-- the registry: our other aodd_ keys are progress, records and the battle speed. (UserData cannot remove a key; an empty
-- one counts as missing, as in the game's own saves of selected units.)
function aoddModReset()
    for _, m in ipairs(AODD_MODS) do
        if m.key ~= "" then
            UserData.instance():setValue(m.key, "")
        end
    end
end

-- The mods that had an error in this build, in page order: {name =, title =, text =}. The notes are those of aodd_try, in
-- the save and, when it could not be written, in memory; a note of another build does not count.
local function aoddErrorKey(name)
    return "aodd_err_" .. string.gsub(name, "-", "_")
end
function aoddModErrors()
    local errors = {}
    local build = (AODD_MODS.build or "") .. " "
    local function look(name, title)
        local text = AODD_ERRORS[name]
        local note = UserData.instance():getValue(aoddErrorKey(name)) or ""
        if string.sub(note, 1, #build) == build then
            text = string.sub(note, #build + 1)
        end
        if text ~= nil then
            table.insert(errors, {name = name, title = title, text = text})
        end
    end
    for _, m in ipairs(AODD_MODS) do
        look(m.name, m.title)
    end
    look("mods-menu", "Mods page")
    return errors
end
function aoddModErrorsForget()
    for _, e in ipairs(aoddModErrors()) do
        AODD_ERRORS[e.name] = nil
        UserData.instance():setValue(aoddErrorKey(e.name), "")
    end
end

-- The Android Back key in Options closes the newest panel of the Mods page first (optionsmenu.lua).
local aodd_back_stack = {}
function aoddBackPush(fn)
    table.insert(aodd_back_stack, fn)
end
function aoddBackPop(fn)
    for i = #aodd_back_stack, 1, -1 do
        if aodd_back_stack[i] == fn then
            table.remove(aodd_back_stack, i)
            return
        end
    end
end
-- drop the entries pushed after fn without calling them (the panels of an action that failed: they belong to the
-- action layer, which the page destroys)
function aoddBackUnwind(fn)
    while #aodd_back_stack > 0 and aodd_back_stack[#aodd_back_stack] ~= fn do
        table.remove(aodd_back_stack)
    end
end
function aoddBackClear()
    while #aodd_back_stack > 0 do
        table.remove(aodd_back_stack)
    end
end
function aoddBack()
    local fn = table.remove(aodd_back_stack)
    if fn == nil then
        return false
    end
    fn()
    return true
end

-- Language-safe labels: the wanted style when it can draw the text in the current language, else Debug Font
-- (the same Roboto Bold, the same glyphs in every language) with the characters it lacks dropped.
''' + lua_glyph_table() + r'''
local AODD_SAFE_GLYPHS = "''' + SAFE_GLYPHS + r'''"
local function aodd_fits(text, glyphs)
    for i = 1, #text do
        local c = string.sub(text, i, i)
        if c ~= " " and string.find(glyphs, c, 1, true) == nil then
            return false
        end
    end
    return true
end
function aoddTextStyle(style, text)
    local sets = AODD_GLYPHS[style]
    local glyphs = sets and sets[engine.m_language or "en"]
    if glyphs ~= nil and aodd_fits(text, glyphs) then
        return style, text
    end
    local safe = ""
    for i = 1, #text do
        local c = string.sub(text, i, i)
        if c == " " or string.find(AODD_SAFE_GLYPHS, c, 1, true) ~= nil then
            safe = safe .. c
        end
    end
    return "Debug Font", safe
end

_G.AODD_MODS = AODD_MODS
_G.AODD_MOD_ACTIONS = _G.AODD_MOD_ACTIONS or {}
_G.AODD_MOD_CHANGED = _G.AODD_MOD_CHANGED or {}
_G.aodd_mod_on = aoddModOn
_G.aodd_mod_set = aoddModSet
_G.aodd_mod_choices = aoddModChoices
_G.aodd_mod_reset = aoddModReset
_G.aodd_mod_errors = aoddModErrors
_G.aodd_mod_errors_forget = aoddModErrorsForget
_G.aodd_back_push = aoddBackPush
_G.aodd_back_pop = aoddBackPop
_G.aodd_back_unwind = aoddBackUnwind
_G.aodd_back_clear = aoddBackClear
_G.aodd_back = aoddBack
_G.aodd_text_style = aoddTextStyle
'''

# The page: a module-level function of optionsmenuwindow.lua (before the spawner, so the file's header aliases
# assets, pool, util and constants are its upvalues), called once from LuaOptionsMenuWindow:created(window) after the
# Legal plate under aodd_try (PAGE_CALL). Every engine call repeats one the 1.1.1 scripts make (mostly
# upgradeunitmenuwindow.lua) or is in the table of the engine's bindings; check_engine_calls.py of the harness checks
# that (check-combos.sh runs it). Layout in menu world units:
# the page window is 480 x 320.
PAGE_FUNCTION = 'aodd_add_mods_plate'
PAGE = r'''-- aodd v4 mod mods-menu : the MODS plate in Options opens the Mods page: every mod of the
-- patcher in four tabs, each row with the state this build gives it (AODD_MODS, util.lua: switch, action, fixed,
-- absent). The page repeats the call pattern of the upgrade shop (upgradeunitmenuwindow.lua: scroll
-- region, ScrollView, Scrollbar, tabs that hide and show one content window each, rows on upgrade_box with a nested
-- upgrade_button_blank). No plate when the registry is empty. PLATE GRAPHIC: aodd_mods_plate (the Legal plate;
-- another entry of assets.textures, or a new PNG for legal_button, changes it). Called by created under aodd_try: a Lua
-- error ends a C++ callback silently on Android, so an error here must not take the rest of Options with it.
local function aodd_add_mods_plate(window)
    if #AODD_MODS == 0 then
        return
    end
    local aodd_mods_plate = assets.textures.legal_button
    -- colours are fresh colorf values: pool.get_colorf hands out one shared object that the next call overwrites
    local aodd_c = {
        white = colorf(1.0, 1.0, 1.0, 1.0),
        gold = colorf(1.0, 0.89, 0.28, 1.0),            -- the shop's active tab label
        grey = colorf(0.75, 0.75, 0.75, 1.0),           -- the shop's inactive tab label
        cream = colorf(1.0, 0.92, 0.55, 1.0),           -- the info window's description
        wave = colorf(0.93, 0.72, 0.26, 1.0),           -- the shop's wave label
        faint = colorf(0.4, 0.4, 0.4, 0.18),            -- the empty check of a switch that is off
        fixed_title = colorf(0.84, 0.84, 0.84, 1.0),
        fixed_text = colorf(0.8, 0.76, 0.59, 1.0),
        fixed_check = colorf(0.85, 0.85, 0.85, 1.0),
        fixed_note = colorf(0.9, 0.8, 0.47, 1.0),
        fixed_hint = colorf(0.67, 0.67, 0.67, 1.0),
        absent_title = colorf(0.55, 0.55, 0.55, 1.0),
        absent_text = colorf(0.49, 0.47, 0.41, 1.0),
        absent_note = colorf(0.59, 0.59, 0.59, 1.0),
        orange = colorf(0.84, 0.47, 0.31, 1.0),
    }
    local aodd_tab_names = {"BATTLE", "MENUS", "SOUND", "FIXES"}
    local aodd_when = {
        now = "Active at once.",
        options = "Takes effect when Options opens again.",
        battle = "Takes effect in the following battle.",
        endless = "Takes effect in the following endless run.",
        restart = "Takes effect after the game restarts.",
    }
    local aodd_string = function(s)
        local text = lstring("stat")
        text:arg(1, s)
        return text
    end
    -- a label in the wanted style when the language can draw it (aodd_text_style), else in Debug Font. force:
    -- keep its own colour inside a tinted row (an actor is drawn in its colour times its parent's unless it sets
    -- force_color)
    local aodd_label = function(parent, text, style, options, anchor, color, shadow, force)
        local label = parent:spawn(Text())
        local st, tx = aodd_text_style(style, text)
        label.style = st
        label.options = options
        label.color = color
        if shadow then
            label.fx = {drop_shadow = true, shadow_color = colorf( 0, 0, 0, 1.0 ), shadow_offset = v3f( 2, -2, 0), shadow_blur_amount = 100000}
        end
        if force then
            label.force_color = true
        end
        label.anchor = anchor
        label.text = aodd_string(tx)
        return label
    end
    local aodd_relabel = function(label, style, text, color)
        local st, tx = aodd_text_style(style, text)
        label.style = st
        label.text = aodd_string(tx)
        label.color = color
    end
    -- a tap, not a drag: while the list scrolls, the content moves with the finger, so a release more than 3
    -- units (world y) away from where the press entered the button is a drag and is ignored. on_enter (util's
    -- press dim, kept) and getWorldLocation are engine bindings; without an on_enter the release counts.
    local aodd_on_tap = function(button, fn)
        local pressed_y = nil
        button.on_enter = function(owner)
            owner.color = colorf( 0.7, 0.7, 0.7, 1.0 )
            pressed_y = owner:getWorldLocation().y
        end
        button.on_release = function(owner)
            local y = pressed_y
            pressed_y = nil
            if y ~= nil and math.abs(owner:getWorldLocation().y - y) > 3.0 then
                return
            end
            fn(owner)
        end
    end

    -- the page in its full-screen layer (spawned by aodd_open_page); close_page closes it (BACK, the Back key)
    local aodd_build_page = function(layer, close_page)
        local world = constants.main_menu_camera.window.world_size
        -- the layer over Options: takes every touch, black beyond the page
        layer.size = world
        layer.color = pool.get_colorf(0.0, 0.0, 0.0, 1.0)
        layer.receive_input = true
        layer.anchor = { Anchor.Anchor_C, Anchor.Anchor_C, pool.get_v3f(0.0, 0.0, 100.0) }

        -- the page: an unseen frame, 480 x 320 and centred (the menu world is 320 high and at least 480 wide, as
        -- native-backgrounds lays out the shop); force_color: its parent is black
        local page = layer:spawn(Window())
        page.hidden = true
        page.size = pool.get_v2f(480.0, 320.0)
        page.force_color = true
        page.anchor = { Anchor.Anchor_C, Anchor.Anchor_C, pool.get_v3f(0.0, 0.0, 1.0) }
        -- its picture is a child without children, so that its colour tints nothing else. Our polish: the wall of the shop
        -- in purple; else the picture of Options. Both are the ones without painted text
        local picture = page:spawn(Window())
        picture.size = pool.get_v2f(480.0, 320.0)
        picture.force_color = true
        picture.anchor = { Anchor.Anchor_C, Anchor.Anchor_C, pool.get_v3f(0.0, 0.0, 0.0) }
        local show_picture = function()
            if aodd_mod_on("polished-look") then
                picture.texture = "?://texture/UI/menu/upgrade/upgrade_background_locale"
                picture.color = colorf( 0.62, 0.42, 1.0, 1.0 )
            else
                picture.texture = "?://texture/UI/menu/options/options_screen_bg_locale"
                picture.color = colorf( 1.0, 1.0, 1.0, 1.0 )
            end
        end
        show_picture()

        -- header: MODS where the shop writes UPGRADES, the version left of it (right of the moon) with the content id in small
        -- print under it, BACK where MENU is
        aodd_label(page, "MODS", "Georgia Bold", {height = 23.0, max_width = 150.0, align = TextAlign.Right},
            { Anchor.Anchor_R, Anchor.Anchor_R, pool.get_v3f(-75.0, 147.0, 0.5) }, aodd_c.white, false)
        if (AODD_MODS.version or "") ~= "" then
            aodd_label(page, "Version " .. AODD_MODS.version, "Georgia Bold", {height = 17.0, max_width = 135.0, align = TextAlign.Right},
                { Anchor.Anchor_R, Anchor.Anchor_C, pool.get_v3f(45.0, 147.0, 1.0) }, aodd_c.wave, false)
        end
        if (AODD_MODS.build or "") ~= "" then
            aodd_label(page, "Build " .. AODD_MODS.build, "Helvetica-Bold", {height = 8.0, max_width = 135.0, align = TextAlign.Right},
                { Anchor.Anchor_R, Anchor.Anchor_C, pool.get_v3f(45.0, 131.0, 1.0) }, aodd_c.grey, false)
        end
        do
            local format = {"Georgia Bold", 16.0, aodd_c.white, 40.0, TextAlign.Center, 0.0, 2.4, 0.4}
            local back = util.createButtonWithDefaultOrLocale(page, lstring("options_back"), format, assets.textures.blank_button_locale, assets.textures.back_button)
            back.anchor = { Anchor.Anchor_TR, Anchor.Anchor_TR, pool.get_v3f(0.0, 0.0, 1.0) }
            back.on_release = function(owner)
                assets.playSound(assets.sounds.button_click_wav)
                close_page()
            end
        end

        -- status line under the region (the last change and when it takes effect) and the counts
        local n_built, n_switch, n_live = 0, 0, 0
        for _, m in ipairs(AODD_MODS) do
            if m.state ~= "absent" then n_built = n_built + 1 end
            if m.state == "switch" then n_switch = n_switch + 1 end
            if m.state == "switch" or m.state == "action" then n_live = n_live + 1 end
        end
        local help = "Only the ON and OFF buttons switch a mod. Grey rows are set by the build."
        if n_live == 0 then
            help = "Read only: the full patch adds the switchable mods."
        end
        local status = aodd_label(page, help, "Helvetica-Bold", {height = 11.0, max_width = 280.0, wrapping = 280.0, max_lines = 2, align = TextAlign.Left},
            { Anchor.Anchor_TL, Anchor.Anchor_BL, pool.get_v3f(8.0, 52.0, 1.0) }, aodd_c.white, true)
        local counts = "Built in: " .. n_built .. " of " .. #AODD_MODS .. ". "
        if n_switch > 0 then
            counts = counts .. "Switches: " .. n_switch
        else
            counts = counts .. "No switches"
        end
        aodd_label(page, counts, "Helvetica-Bold", {height = 10.0, max_width = 190.0, align = TextAlign.Right},
            { Anchor.Anchor_BR, Anchor.Anchor_BR, pool.get_v3f(-8.0, 8.0, 1.0) }, aodd_c.wave, true)

        -- under the list: the status line (two lines of 11, 52 to 30 above the screen edge), then 2 units for its shadow, then
        -- this: which mods had an error (aodd_try), in plain words, and the text of the first one small.
        -- The two labels are made with the first error; nothing is there without one
        -- In their place, as long as there is no error: what the small words beside the titles mean (AODD_MODS, origin)
        local origins = aodd_label(page, "HIDDEN: in the game, but switched off. OLDER: from another version. OURS: new.", "Helvetica-Bold",
            {height = 9.0, max_width = 290.0, wrapping = 290.0, max_lines = 2, align = TextAlign.Left},
            { Anchor.Anchor_TL, Anchor.Anchor_BL, pool.get_v3f(8.0, 28.0, 1.0) }, aodd_c.wave, true)
        local error_line, error_text
        local show_errors = function()
            local errors = aodd_mod_errors()
            origins.hidden = #errors > 0
            if #errors == 0 then
                if error_line ~= nil then
                    error_line.hidden, error_text.hidden = true, true
                end
                return
            end
            local who = errors[1].title
            if #errors == 2 then
                who = who .. " and " .. errors[2].title
            elseif #errors > 2 then
                who = who .. ", " .. errors[2].title .. " and " .. (#errors - 2) .. " more"
            end
            local said = who .. (#errors == 1 and " had an error and may not work fully." or " had errors and may not work fully.")
            -- file:line: message, without the folder, in the letters every language can draw
            local small = string.gsub(errors[1].text, '^%[string "(.-)"%]', "%1")
            small = string.gsub(string.gsub(small, "^%S*[/\\]", ""), "_", "-")
            small = string.gsub(string.gsub(small, "[^%w ,.:%%+%-]", " "), "%s+", " ")
            small = string.gsub(string.sub(small, 1, 130), "%s$", "")
            if error_line == nil then
                error_line = aodd_label(page, said, "Helvetica-Bold", {height = 10.0, max_width = 290.0, align = TextAlign.Left},
                    { Anchor.Anchor_TL, Anchor.Anchor_BL, pool.get_v3f(8.0, 28.0, 1.0) }, aodd_c.orange, true)
                error_text = aodd_label(page, small, "Helvetica-Bold", {height = 6.0, max_width = 270.0, wrapping = 270.0, max_lines = 2, align = TextAlign.Left},
                    { Anchor.Anchor_TL, Anchor.Anchor_BL, pool.get_v3f(8.0, 16.0, 1.0) }, aodd_c.grey, false)
            else
                error_line.hidden, error_text.hidden = false, false
                aodd_relabel(error_line, "Helvetica-Bold", said, aodd_c.orange)
                aodd_relabel(error_text, "Helvetica-Bold", small, aodd_c.grey)
            end
        end
        show_errors()

        -- the scroll region, its edges, the scroll view and the scroll bar: as the shop (a 480 x 320 window)
        local region = util.createWindowWithTexture(page, assets.textures.scroll_region)
        region.anchor = { Anchor.Anchor_R, Anchor.Anchor_R, pool.get_v3f(0.0, 8.0, 1.0) }
        region.color = pool.get_colorf(0, 0, 0, 0.35)
        local top = util.createWindowWithTexture(region, assets.textures.scroll_region_top)
        top.anchor = { Anchor.Anchor_T, Anchor.Anchor_T, pool.get_v3f(0.0, 0.0, 0.1) }
        top.force_color = true
        local right = util.createWindowWithTexture(region, assets.textures.scroll_region_right)
        right.anchor = { Anchor.Anchor_R, Anchor.Anchor_R, pool.get_v3f(0.0, 0.0, 0.1) }
        right.force_color = true
        local bottom = util.createWindowWithTexture(region, assets.textures.scroll_region_bottom)
        bottom.anchor = { Anchor.Anchor_B, Anchor.Anchor_B, pool.get_v3f(0.0, 0.0, 0.1) }
        bottom.force_color = true
        local inset = v2f(15, 4)
        local view = region:spawn(ScrollView())
        view.force_color = true
        view.location = view.location + v3f(-5, 0, 0)
        view.size = region.size - inset
        view.content_size = region.size - inset
        view.allows_horizontal_movement = false
        local bar = region:spawn(Scrollbar())
        bar.receive_input = false
        bar.force_color = true
        bar.anchor = { Anchor.Anchor_R, Anchor.Anchor_R, pool.get_v3f(0, 0, 250) }
        assets.setTexture(bar, assets.textures.scroll_bar)
        bar.handle_inset = pool.get_v2f(3, 3.5)
        assets.setTexture(bar.handle, assets.textures.scroll_control)
        view.vertical_scrollbar = bar

        -- the action layer: a full-screen layer of its own (an action, the question of DEFAULTS) over the page, at z 300 in the page layer (itself
        -- at 100), so world z 400 as the shop's info window and above the scroll bar (100 + 1 + 1 + 250); deeper and
        -- it passes the menu camera's near clipping plane (500): not drawn, yet it takes every touch (seen on
        -- a phone). fill(layer) spawns the panel in it, which destroys it on closing. An
        -- error in fill (or no action for an action row) closes the layer and drops the Back entries it
        -- pushed, so the page stays usable
        local open_layer = function(mod, fill)
            local over = layer:spawn(Window())
            over.size = world
            over.color = pool.get_colorf(0.0, 0.0, 0.0, 0.4)
            over.receive_input = true
            over.anchor = { Anchor.Anchor_C, Anchor.Anchor_C, pool.get_v3f(0.0, 0.0, 300.0) }
            if not aodd_try(mod, fill, over) then
                aodd_back_unwind(close_page)
                if not over:isDestroyed() then
                    over:destroy()
                end
                show_errors()
            end
        end
        -- done(text), the action's second argument: its result on the status line (a plain English string, e.g. "Demo
        -- start applied."); nothing once the page is closed
        local open_action = function(m)
            local done = function(text)
                if not status:isDestroyed() then
                    aodd_relabel(status, "Helvetica-Bold", tostring(text), aodd_c.white)
                end
            end
            open_layer(m.name, function(over) AODD_MOD_ACTIONS[m.name](over, done) end)
        end
        local aodd_changed = function(m) -- what this page and Options itself show of the switch
            if m.name == "polished-look" and not aodd_try("mods-menu", show_picture) then
                show_errors()
            end
            if AODD_MOD_CHANGED[m.name] ~= nil then
                if not aodd_try(m.name, AODD_MOD_CHANGED[m.name]) then
                    show_errors()
                end
            end
        end
        local show_switch = {} -- mod name -> function(on) that draws the button of its row

        -- one row: upgrade_box, a Window (tapping its body does nothing), title and description left, the
        -- right column by state
        local step = assets.textures.upgrade_box.size.y + 2.0
        local make_row = function(content, i, m)
            local box = util.createWindowWithTexture(content, assets.textures.upgrade_box)
            box.anchor = { Anchor.Anchor_T, Anchor.Anchor_T, pool.get_v3f(0.0, -1.0 * ((i - 1) * step + 2.0), 1.0) }
            local dimmed = m.state == "fixed" or m.state == "absent"
            local title_color, text_color = aodd_c.white, aodd_c.cream
            if m.state == "fixed" then
                box.color = pool.get_colorf(0.62, 0.62, 0.62, 1.0)
                title_color, text_color = aodd_c.fixed_title, aodd_c.fixed_text
            elseif m.state == "absent" then
                box.color = pool.get_colorf(0.45, 0.45, 0.45, 1.0)
                title_color, text_color = aodd_c.absent_title, aodd_c.absent_text
            end
            aodd_label(box, m.title, "Helvetica-Bold", {height = 14.0, max_width = m.origin ~= "" and 196.0 or 240.0, align = TextAlign.Left},
                { Anchor.Anchor_TL, Anchor.Anchor_TL, pool.get_v3f(9.0, -4.5, 1.0) }, title_color, m.state ~= "absent", dimmed)
            aodd_label(box, m.info, "Helvetica-Bold", {height = 10.5, max_width = 238.0, wrapping = 238.0, max_lines = 3, align = TextAlign.Left},
                { Anchor.Anchor_TL, Anchor.Anchor_TL, pool.get_v3f(9.0, -22.0, 1.0) }, text_color, false, dimmed)
            if m.origin ~= "" then -- ends where the description ends; the title above keeps clear of it
                aodd_label(box, m.origin, "Helvetica-Bold", {height = 8.0, max_width = 40.0, align = TextAlign.Right},
                    { Anchor.Anchor_TR, Anchor.Anchor_TL, pool.get_v3f(247.0, -8.5, 1.0) }, m.state == "absent" and aodd_c.absent_note or aodd_c.wave, m.state ~= "absent", true)
            end
            local note = function(text, y, color, shadow)
                aodd_label(box, text, "Helvetica-Bold", {height = 9.0, max_width = 68.0, align = TextAlign.Center},
                    { Anchor.Anchor_C, Anchor.Anchor_R, pool.get_v3f(-42.6, y, 1.0) }, color, shadow, true)
            end
            if m.state == "switch" then
                local button = util.createButtonWithTexture(box, assets.textures.upgrade_button_blank)
                button.anchor = { Anchor.Anchor_R, Anchor.Anchor_R, pool.get_v3f(-7.0, 0.0, 1.0) }
                local word = aodd_label(button, "ON", "Helvetica-Bold", {height = 13.0, max_width = 60.0, align = TextAlign.Center},
                    { Anchor.Anchor_C, Anchor.Anchor_C, pool.get_v3f(0.0, 14.0, 1.0) }, aodd_c.gold, true)
                local check = util.createWindowWithTexture(button, assets.textures.check_mark)
                check.size = pool.get_v2f(24.0, 23.4)
                check.anchor = { Anchor.Anchor_C, Anchor.Anchor_C, pool.get_v3f(0.0, -6.6, 1.0) }
                -- on and off differ in colour only: a tab switch sets hidden_recursive on the whole content
                local show = function(on)
                    if on then
                        aodd_relabel(word, "Helvetica-Bold", "ON", aodd_c.gold)
                        check.color = aodd_c.white
                    else
                        aodd_relabel(word, "Helvetica-Bold", "OFF", aodd_c.grey)
                        check.color = aodd_c.faint
                    end
                end
                show(aodd_mod_on(m.name))
                show_switch[m.name] = show
                aodd_on_tap(button, function(owner)
                    assets.playSound(assets.sounds.button_click_wav)
                    aodd_mod_set(m.name, not aodd_mod_on(m.name))
                    local now_on = aodd_mod_on(m.name)
                    show(now_on)
                    aodd_changed(m)
                    local said = m.title .. " off. "
                    if now_on then
                        said = m.title .. " on. "
                    end
                    aodd_relabel(status, "Helvetica-Bold", said .. aodd_when[m.effect], aodd_c.white)
                end)
            elseif m.state == "action" then
                local button = util.createButtonWithTexture(box, assets.textures.upgrade_button_blank)
                button.anchor = { Anchor.Anchor_R, Anchor.Anchor_R, pool.get_v3f(-7.0, 0.0, 1.0) }
                aodd_label(button, "START", "Helvetica-Bold", {height = 13.0, max_width = 60.0, align = TextAlign.Center},
                    { Anchor.Anchor_C, Anchor.Anchor_C, pool.get_v3f(0.0, 1.0, 1.0) }, aodd_c.gold, true)
                aodd_on_tap(button, function(owner)
                    assets.playSound(assets.sounds.button_click_wav)
                    open_action(m)
                end)
            elseif m.state == "fixed" then
                local check = util.createWindowWithTexture(box, assets.textures.check_mark)
                check.size = pool.get_v2f(20.0, 19.5)
                check.color = aodd_c.fixed_check
                check.force_color = true
                check.anchor = { Anchor.Anchor_C, Anchor.Anchor_R, pool.get_v3f(-42.6, 10.4, 1.0) }
                note("BUILT IN", -7.9, aodd_c.fixed_note, true)
                note(m.hint, -18.9, aodd_c.fixed_hint, false)
            else
                note("NOT IN", 10.1, aodd_c.absent_note, false)
                note("THIS BUILD", 0.1, aodd_c.absent_note, false)
                note(m.hint, -13.9, aodd_c.orange, false)
            end
        end

        -- the tabs (the shop's inactive Button and active Window per tab, left of the region; four tabs share
        -- its height) and one content window per tab in the scroll view
        local tabs, tab_of, tab_labels = {}, {}, {}
        local tab_h = region.size.y / #aodd_tab_names
        -- the moon of the background is as bright as the grey tab names: a dark layer behind the tab column
        local shade = region:spawn(Window())
        shade.color = pool.get_colorf(0.0, 0.0, 0.0, 0.6)
        shade.force_color = true
        shade.receive_input = false
        shade.size = pool.get_v2f(assets.textures.tab_inactive.size.x, region.size.y)
        shade.anchor = { Anchor.Anchor_TR, Anchor.Anchor_TL, pool.get_v3f(0.0, 0.0, 0.5) }
        -- the four names in one look: Georgia Bold, or all four in Debug Font when one does not fit (ko, ja, zh)
        local tab_style = "Georgia Bold"
        for _, name in ipairs(aodd_tab_names) do
            if aodd_text_style(tab_style, name) == "Debug Font" then
                tab_style = "Debug Font"
            end
        end
        local select_tab
        for i, name in ipairs(aodd_tab_names) do
            local t = {name = name, rows = {}}
            local inactive = util.createButtonWithTexture(region, assets.textures.tab_inactive)
            inactive.force_color = true
            inactive.size = pool.get_v2f(assets.textures.tab_inactive.size.x, tab_h)
            inactive.anchor = { Anchor.Anchor_TR, Anchor.Anchor_TL, pool.get_v3f(0.0, -1.0 * (i - 1) * tab_h, 1.0) }
            inactive.hidden = false
            inactive.on_release = function(owner) assets.playSound(assets.sounds.button_click_wav); select_tab(i) end
            t.label = aodd_label(inactive, name, tab_style, {height = 21.0, max_width = 105.0, align = TextAlign.Center},
                { Anchor.Anchor_C, Anchor.Anchor_C, pool.get_v3f(0.0, 5.0, 100.0) }, aodd_c.grey, false)
            local active = util.createWindowWithTexture(region, assets.textures.tab_active)
            active.force_color = true
            active.size = pool.get_v2f(assets.textures.tab_active.size.x, tab_h)
            active.anchor = { Anchor.Anchor_TR, Anchor.Anchor_TL, pool.get_v3f(0.0, -1.0 * (i - 1) * tab_h, 1.0) }
            active.hidden_recursive = true
            t.inactive, t.active = inactive, active
            tabs[i] = t
            tab_of[name] = t
            table.insert(tab_labels, t.label)
        end
        util.unifyTextHeight(tab_labels)
        for _, m in ipairs(AODD_MODS) do
            local t = tab_of[m.tab]
            table.insert(t.rows, m)
        end
        local view_size = region.size - inset
        for _, t in ipairs(tabs) do
            local content = view.content_view:spawn(Window())
            content.size = v2f(view_size.x, math.max(step * #t.rows, view_size.y - 2.0))
            content.hidden = true
            content.receive_input = false
            t.content = content
            for i, m in ipairs(t.rows) do
                make_row(content, i, m)
            end
            if #t.rows == 0 then
                aodd_label(content, "No mods in this tab.", "Helvetica-Bold", {height = 12.0, max_width = 300.0, align = TextAlign.Center},
                    { Anchor.Anchor_T, Anchor.Anchor_T, pool.get_v3f(0.0, -20.0, 1.0) }, aodd_c.grey, true)
            end
        end

        -- DEFAULTS: every switch back to its start state, after a question on the plate of the Reset Game question, as the
        -- other questions of the mods (polished-look): it opens and closes as popup.lua does it
        local use_defaults = function()
            local was = {}
            for name in pairs(show_switch) do
                was[name] = aodd_mod_on(name)
            end
            aodd_mod_reset()
            aodd_mod_errors_forget() -- they belong to the choices that are gone
            show_errors()
            for _, m in ipairs(AODD_MODS) do
                if show_switch[m.name] ~= nil then
                    local on = aodd_mod_on(m.name)
                    show_switch[m.name](on)
                    if on ~= was[m.name] then
                        aodd_changed(m)
                    end
                end
            end
            aodd_relabel(status, "Helvetica-Bold", "Every switch is at its default, at the latest from the next battle on.", aodd_c.white)
        end
        local ask_defaults = function(over)
            local plate = util.createWindowWithTexture(over, assets.textures.selection_box)
            plate.force_color = true
            plate.anchor = { Anchor.Anchor_C, Anchor.Anchor_C, pool.get_v3f(0.0, 0.0, 1.0) }
            -- Our polish: the shape of all our questions (mk_polished_look.py), else the plate of before
            local polished = aodd_mod_on("polished-look")
            local title_w, text_h, text_w, title_y, text_y = 200.0, 13.0, 195.0, -18.0, -46.0
            if polished then
                title_w, text_h, text_w, title_y, text_y = 230.0, 14.0, 226.0, -19.5, -47.5
            end
            plate.size = pool.get_v2f(polished and 260.0 or 230.0, 140.0)
            aodd_label(plate, "Default switches", "Georgia Bold", {height = 20.0, max_width = title_w, align = TextAlign.Center},
                { Anchor.Anchor_T, Anchor.Anchor_T, pool.get_v3f(0.0, title_y, 1.0) }, aodd_c.wave, true)
            aodd_label(plate, "Sets every switch of this page back to its default. Gold, upgrades, achievements and records stay.",
                "Helvetica-Bold", {height = text_h, max_width = text_w, wrapping = text_w, max_lines = 4, align = TextAlign.Center},
                { Anchor.Anchor_T, Anchor.Anchor_T, pool.get_v3f(0.0, text_y, 1.0) }, aodd_c.white, false)
            local open = true
            local cancel
            local close = function()
                if not open then
                    return false
                end
                open = false
                aodd_back_pop(cancel)
                assets.playSound(assets.sounds.button_click_wav)
                plate:addAction(ScaleAction(0.2, InterpAction.Smooth, v3f(0.0, 0.0, 1.0)))
                plate:addAction(LuaAction(0.0, function() over:destroy() end))
                return true
            end
            cancel = function() close() end
            local answer = function(word, x, fn)
                local button = util.createButtonWithTexture(plate, polished and assets.textures.music_button_locale or assets.textures.upgrade_button_blank)
                if polished then
                    button.size = v2f(110.0, 47.4)
                end
                button.anchor = { Anchor.Anchor_C, Anchor.Anchor_B, pool.get_v3f(polished and (x > 0 and 65.0 or -65.0) or x, polished and 3.0 or 0.0, 1.0) }
                local label = aodd_label(button, "", "Helvetica-Bold", {height = 16.0, max_width = polished and 86.0 or 56.0, align = TextAlign.Center},
                    { Anchor.Anchor_C, Anchor.Anchor_C, pool.get_v3f(0.0, polished and 3.0 or 4.5, 1.0) }, aodd_c.white, true)
                -- a word of the game, translated: the game's own style, which has the letters of every language. Never
                -- aodd_text_style: it chooses by the English letters and falls back to Debug Font, which has no Chinese
                label.style = "Helvetica-Bold"
                label.text = lstring(word)
                button.on_release = fn
            end
            answer("CANCEL", -57.0, cancel)
            answer("ok", 57.0, function(owner)
                if close() and not aodd_try("mods-menu", use_defaults) then
                    show_errors()
                end
            end)
            aodd_back_push(cancel)
            plate.scale = v3f(0.0, 0.0, 1.0)
            plate:addAction(ScaleAction(0.2, InterpAction.Smooth, v3f(1.0, 1.0, 1.0)))
        end
        if n_switch > 0 then
            local style, text = aodd_text_style("Gothic_Large", "DEFAULTS")
            local button = util.createButtonWithTextAndTexture(page, aodd_string(text), {style, 18.0, aodd_c.white, 75.0, TextAlign.Center, 0.0, 5.0}, aodd_mods_plate)
            button.anchor = { Anchor.Anchor_BR, Anchor.Anchor_BR, pool.get_v3f(-8.0, 21.0, 1.0) }
            button.on_release = function(owner)
                assets.playSound(assets.sounds.button_click_wav)
                open_layer("mods-menu", ask_defaults)
            end
        end

        -- as the shop's inactiveTabClicked
        select_tab = function(i)
            for _, t in ipairs(tabs) do
                t.inactive.hidden = false
                t.active.hidden_recursive = true
                t.label.color = aodd_c.grey
                t.content.hidden_recursive = true
            end
            local t = tabs[i]
            t.inactive.hidden = true
            t.active.hidden_recursive = false
            t.label.color = aodd_c.gold
            t.content.hidden_recursive = false
            view.content_size = t.content.size + pool.get_v2f(0, 2)
            view:setVerticalScrollPercent(0.0, true)
        end
        -- the first tab with a switch or an action, else FIXES
        local first_tab = function()
            for i, t in ipairs(tabs) do
                for _, m in ipairs(t.rows) do
                    if m.state == "switch" or m.state == "action" then
                        return i
                    end
                end
            end
            return #tabs
        end
        select_tab(first_tab())
    end

    -- opening the page: its Back entry first, then the layer and the page under aodd_try. An error while the page is
    -- built closes the layer again, so Options is never left under a black layer that Back cannot close
    local aodd_open_page = function()
        local layer = nil
        local close_page
        close_page = function()
            aodd_back_pop(close_page)
            if layer ~= nil and not layer:isDestroyed() then
                layer:destroy()
            end
        end
        aodd_back_push(close_page)
        if not aodd_try("mods-menu", function()
            layer = window:spawn(Window())
            aodd_build_page(layer, close_page)
        end) then
            close_page()
        end
    end

    -- the MODS plate: in the column of the Sound button (120, optionsmenuwindow.lua); with Our polish the column
    -- LEGAL, MODS, DEBUG (debug-menu) stands below MUSIC, the left edges of the stone in line and the gaps even
    local style, text = aodd_text_style("Gothic_Large", "MODS")
    local format = {style, 18.0, aodd_c.white, 75.0, TextAlign.Center, 0.0, 5.0}
    local mods_button = util.createButtonWithTextAndTexture(window, aodd_string(text), format, aodd_mods_plate)
    mods_button.anchor = { Anchor.Anchor_L, Anchor.Anchor_L, pool.get_v3f(120.0, 0.0, 1.0) }
    if aodd_mod_on("polished-look") then
        legal_button.anchor = { Anchor.Anchor_L, Anchor.Anchor_L, pool.get_v3f(1.65, 9.0, 1.0) } -- a global of Backflip's, made just before in created
        mods_button.anchor = { Anchor.Anchor_L, Anchor.Anchor_L, pool.get_v3f(1.65, -28.5, 1.0) }
    end
    mods_button.on_release = function(owner)
        assets.playSound(assets.sounds.button_click_wav)
        aodd_open_page()
    end
end

'''

PAGE_CALL = r'''    -- aodd v4 mod mods-menu: the MODS plate (aodd_add_mods_plate, above), under aodd_try: an error in the page code
    -- leaves Intro, Credits, Reset All Data, Restore Purchases and the endless score in place
    aodd_back_clear()
    aodd_try("mods-menu", aodd_add_mods_plate, window)

'''

# the page goes before the spawner's comment: lines no other mod's hunk changes (native-backgrounds edits line 30)
SPAWNER = '\n-- The spawner.\nspawn = chunks.class.spawner( Window, LuaOptionsMenuWindow )\n'
BACK_OLD = '''				assets.playSound(assets.sounds.button_click_wav)
				engine:goToPreviousGame()
'''
BACK_NEW = '''				-- aodd v4 mod mods-menu: Back closes the newest panel or page of a mod first. One press can arrive twice
				-- on some phones, so for 0.45 s after that Back does nothing.
				if not self.m_aodd_back_pause then
					self.m_aodd_back_pause = true
					game:getWindow():addAction(LuaAction(0.45, function() self.m_aodd_back_pause = false end))
					assets.playSound(assets.sounds.button_click_wav)
					if not (aodd_back ~= nil and aodd_back()) then engine:goToPreviousGame() end
				end
'''

RESET = '''    for mod in pairs(AODD_ERRORS) do AODD_ERRORS[mod] = nil end -- aodd v4 mod mods-menu: the notes in the save go too
    local aodd_ok, aodd_choices = aodd_try("mods-menu", function() return aodd_keep_choices and aodd_mod_choices() end) -- aodd v4 mod mods-menu
    UserData.instance():reset()
    if aodd_ok and aodd_choices then -- before the main menu opens: it reads switches too
        for key, value in pairs(aodd_choices) do
            UserData.instance():setValue(key, value)
        end
    end
'''

MOD = {
    'util.lua': [Append(UTIL_CORE)],
    'optionsmenuwindow.lua': [Sub(SPAWNER, '\n' + PAGE + SPAWNER[1:]),
                              Sub('                engine:resetData()\n',
                                  '                engine:resetData(nil, true) -- aodd v4 mod mods-menu: the choices on the Mods page stay\n'),
                              Sub('\n    local text_button_controls = {}\n', '\n' + PAGE_CALL + '    local text_button_controls = {}\n')],
    'optionsmenu.lua': [Sub(BACK_OLD, BACK_NEW)],
    # Reset Game keeps the player's choices; DEBUG > RESET ALL DATA calls resetData without the argument and wipes all
    'engine.lua': [Sub('function LuaEngine:resetData(owner)\n', 'function LuaEngine:resetData(owner, aodd_keep_choices)\n'),
                   Sub('    UserData.instance():reset()\n', RESET)],
}


def main(argv):
    if len(argv) != 4:
        print(__doc__)
        return 2
    src, out, work = argv[1:]
    write_diff('mods-menu', MOD, src, out, work)
    print('wrote %s' % os.path.join(out, 'mods-menu.diff'))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
