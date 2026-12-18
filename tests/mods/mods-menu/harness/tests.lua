-- Tests of the Mods page v2 (run_harness.py). They adapt to the registry loaded (AODD_MODS: a build's or a fixture);
-- EXPECT (a fixture's "-- expect:" line or --expect) adds count checks. Globals from run_harness.py: EXPECT, HAVE_DEMO,
-- GLYPH_SETS (styles.tsv: ASCII glyphs per language and style), SAFE (the Debug Font glyphs of every language,
-- mk_mods_menu.SAFE_GLYPHS), LANGS, HARNESS_LABEL, options_created (the patched LuaOptionsMenuWindow:created).
local fails, checks = 0, 0
local function check(cond, what)
    checks = checks + 1
    if not cond then fails = fails + 1; print("FAIL " .. what) end
end
local E = engine.instance
local A = E.chunks.assets
local TABS = {"BATTLE", "MENUS", "SOUND", "FIXES"}
local STATES = {switch = true, action = true, fixed = true, absent = true}
local EFFECTS = {now = true, options = true, battle = true, endless = true, restart = true}
local function tex(name) return "?://" .. A.textures[name].path end
local function near(a, b) return math.abs(a - b) < 0.01 end
local function same_color(c, r, g, b, a) return near(c.r, r) and near(c.g, g) and near(c.b, b) and near(c.a, a) end
local function fits(s, glyphs)
    for i = 1, #s do
        local c = string.sub(s, i, i)
        if c ~= " " and string.find(glyphs, c, 1, true) == nil then return false, c end
    end
    return true
end
local function tab_of(m)
    for _, t in ipairs(TABS) do if m.tab == t then return t end end
    return "FIXES"
end
local function rows_of(tab)
    local out = {}
    for _, m in ipairs(AODD_MODS) do if tab_of(m) == tab then table.insert(out, m) end end
    return out
end
local function live_row(m) return m.state == "switch" or m.state == "action" end

-- Reset Game keeps the choices of the Mods page, DEBUG > RESET ALL DATA does not: the game's
-- own resetData, with the save, the menu and the choices ------------------------------------------------------------
do
    local picked = {}
    for _, m in ipairs(AODD_MODS) do if m.state == "switch" then table.insert(picked, m) end end
    local function choose()
        SAVE = {wave = "33", gold = "500", aodd_ach_x = "100", aodd_demo_unlocks = "1"}
        for i, m in ipairs(picked) do if i % 2 == 1 then aodd_mod_set(m.name, not m.start) end end
    end
    local at_menu
    local owner = {g_god_mode = true, m_root_game = {getNumOwned = function() return 0 end}, setupDefaultUserdata = function() end}
    owner.spawnMainMenu = function()
        at_menu = {}
        for k, v in pairs(SAVE) do at_menu[k] = v end
    end
    choose()
    RESET_DATA(owner, nil, true)
    local ok = at_menu ~= nil and SAVE.wave == nil and SAVE.gold == nil and SAVE.aodd_ach_x == nil and SAVE.aodd_demo_unlocks == nil
    check(ok, "Reset Game: progress, achievements and the Demo start unlocks are gone")
    ok = true
    for i, m in ipairs(picked) do
        local want = i % 2 == 1 and (m.start and "0" or "1") or nil
        ok = ok and SAVE[m.key] == want and at_menu[m.key] == want
    end
    check(ok, "Reset Game: the player's choices stay, there when the main menu opens; rows never touched stay without a key")
    choose()
    RESET_DATA(owner)
    check(next(SAVE) == nil, "RESET ALL DATA: everything is gone, the choices too")
    -- the notes about errors go as well, also the copy in memory: else the page still names the mod, and its next error
    -- would leave no note in the save
    for _, keeps in ipairs({true, false}) do
        for k in pairs(AODD_ERRORS) do AODD_ERRORS[k] = nil end
        choose()
        aodd_try("mods-menu", error, "first", 0)
        local before = #aodd_mod_errors()
        RESET_DATA(owner, nil, keeps)
        check(before == 1 and #aodd_mod_errors() == 0, "reset, choices kept " .. tostring(keeps) .. ": no note about an error is left")
        aodd_try("mods-menu", error, "second", 0)
        check(string.find(SAVE.aodd_err_mods_menu or "", "second", 1, true) ~= nil, "reset, choices kept " .. tostring(keeps) .. ": the next error is in the save again")
    end
    local keep = _G.aodd_mod_choices
    _G.aodd_mod_choices = function() error("injected fault") end
    choose(); at_menu = nil
    check(pcall(RESET_DATA, owner, nil, true) and at_menu ~= nil and SAVE.wave == nil, "Reset Game: a fault in the mod never stops the reset")
    _G.aodd_mod_choices = keep
    SAVE, WRITES = {}, 0
end

-- DEFAULTS: every switch back to its start state by forgetting its key, also the keys of switches this build lacks;
-- nothing else that the mods or the game keep
local OTHER = {wave = "33", gold = "500", aodd_speed = "2", aodd_endless_2011_score = "12", aodd_max_won_wave = "40",
               aodd_demo_unlocks = "1", aodd_ach_kill_100 = "100", aodd_fx_err = "old", aodd_mod_of_a_lost_mod = "1"}
local function other_kept()
    for k, v in pairs(OTHER) do if SAVE[k] ~= v then return false, k end end
    return true
end
local function save_choices()
    SAVE = {}
    for k, v in pairs(OTHER) do SAVE[k] = v end
    for _, m in ipairs(AODD_MODS) do
        if m.state == "switch" then SAVE[m.key] = m.start and "0" or "1"
        elseif m.key ~= "" then SAVE[m.key] = "1" end
    end
end
local function no_choice_left()
    for _, m in ipairs(AODD_MODS) do
        if m.key ~= "" and #(SAVE[m.key] or "") > 0 then return false, m.key end
    end
    return true
end
do
    save_choices()
    aodd_mod_reset()
    local ok, first = no_choice_left()
    check(ok, "aodd_mod_reset: no switch has a key any more, first: " .. tostring(first))
    ok, first = other_kept()
    check(ok, "aodd_mod_reset: progress, records, the battle speed and unknown keys stay, first lost: " .. tostring(first))
    SAVE, WRITES = {}, 0
end

-- the registry ------------------------------------------------------------------------------------------------------
local count = {switch = 0, action = 0, fixed = 0, absent = 0}
local defaults_button, word_button, question -- below, used by the error tests too
local names = {}
for i, m in ipairs(AODD_MODS) do
    local id = "row " .. i .. " " .. tostring(m.name)
    check(type(m.name) == "string" and m.name ~= "" and not names[m.name], id .. ": a name, once")
    names[m.name or ""] = true
    check(tab_of(m) == m.tab, id .. ": tab is one of BATTLE MENUS SOUND FIXES, got " .. tostring(m.tab))
    check(STATES[m.state], id .. ": state is switch, action, fixed or absent, got " .. tostring(m.state))
    if STATES[m.state] then count[m.state] = count[m.state] + 1 end
    check(type(m.title) == "string" and #m.title > 0 and #m.title <= 24, id .. ": title of 1 to 24 characters")
    check(type(m.info) == "string" and #m.info > 0 and #m.info <= 110, id .. ": info of 1 to 110 characters")
    check(type(m.hint) == "string" and #m.hint <= 16, id .. ": hint of at most 16 characters")
    check(m.origin == "" or m.origin == "HIDDEN" or m.origin == "OLDER" or m.origin == "OURS", id .. ": origin is HIDDEN, OLDER, OURS or empty, got " .. tostring(m.origin))
    if m.state == "fixed" or m.state == "absent" then
        check(type(m.hint) == "string" and m.hint ~= "", id .. ": a fixed or absent row has a hint (the page has no fallback)")
    end
    check(fits(tostring(m.title) .. tostring(m.info) .. tostring(m.hint), SAFE), id .. ": texts only in the Debug Font set " .. SAFE)
    if live_row(m) then
        check(EFFECTS[m.effect], id .. ": effect now, options, battle, endless or restart, got " .. tostring(m.effect))
    end
    if m.state == "switch" then
        check(type(m.key) == "string" and m.key ~= "", id .. ": a switch has a save key")
        check(type(m.start) == "boolean", id .. ": start is a boolean")
        check(m.invert == nil, id .. ": no invert field (every key stores the switch itself)")
    end
end
check(AODD_MODS.build == nil or AODD_MODS.build == "" or string.match(AODD_MODS.build, "^%x%x%x%x%x%x$") ~= nil,
      "build is 6 hex digits or empty, got " .. tostring(AODD_MODS.build))
local n_live = count.switch + count.action
if EXPECT then
    for _, k in ipairs({"switch", "action", "fixed", "absent"}) do
        if EXPECT[k] then check(count[k] == EXPECT[k], string.format("%s rows: %d, expected %d", k, count[k], EXPECT[k])) end
    end
    if EXPECT.rows then check(#AODD_MODS == EXPECT.rows, string.format("rows: %d, expected %d", #AODD_MODS, EXPECT.rows)) end
end
print(string.format("registry: %d rows (switch %d, action %d, fixed %d, absent %d), version %q, build %q", #AODD_MODS,
    count.switch, count.action, count.fixed, count.absent, tostring(AODD_MODS.version), tostring(AODD_MODS.build)))

-- the core ----------------------------------------------------------------------------------------------------------
for _, m in ipairs(AODD_MODS) do
    if m.state == "switch" then
        check(aodd_mod_on(m.name) == m.start, m.name .. ": no key in the save gives the start state")
    else
        check(aodd_mod_on(m.name) == false, m.name .. ": a " .. m.state .. " row is never on")
        aodd_mod_set(m.name, true)
    end
end
check(next(SAVE) == nil and WRITES == 0, "reading the switches and setting non-switch rows write nothing")
check(aodd_mod_on("no-such-mod") == false, "a mod that is not in the registry is off")
-- the mod fx ("Battle effects") is gone: an older save may hold its switch and its stored error text
SAVE = {aodd_mod_fx = "1", aodd_fx_err = "2c6494 dust: some error"}
check(aodd_mod_on("fx") == false, "the switch of the removed mod fx in an old save is ignored")
aodd_mod_set("fx", true)
check(SAVE.aodd_mod_fx == "1" and SAVE.aodd_fx_err == "2c6494 dust: some error" and WRITES == 0, "the old keys of fx stay untouched")
SAVE = {}
for _, m in ipairs(AODD_MODS) do
    if m.state == "switch" then
        SAVE[m.key] = "1"
        check(aodd_mod_on(m.name) == true, m.name .. ": key 1 reads on")
        SAVE[m.key] = "0"
        check(aodd_mod_on(m.name) == false, m.name .. ": key 0 reads off")
        aodd_mod_set(m.name, true)
        check(SAVE[m.key] == "1" and aodd_mod_on(m.name), m.name .. ": set on stores 1")
        aodd_mod_set(m.name, false)
        check(SAVE[m.key] == "0" and not aodd_mod_on(m.name), m.name .. ": set off stores 0")
        SAVE[m.key] = nil
    end
end
for _, m in ipairs(AODD_MODS) do
    if m.name == "enemy-catch-up" and m.state == "switch" then
        -- its own key, stored as the switch (on = 1 = the original catch-up);
        -- the old inverted key aodd_catch_up_off of the "Catch-up off" switch is ignored
        check(m.key == "aodd_mod_enemy_catch_up", "Enemy catch-up: key aodd_mod_enemy_catch_up, got " .. tostring(m.key))
        for _, old in ipairs({"1", "0"}) do
            SAVE = {aodd_catch_up_off = old}
            check(aodd_mod_on(m.name) == m.start, "Enemy catch-up: old key aodd_catch_up_off " .. old .. " is ignored (start state)")
            aodd_mod_set(m.name, true)
            check(SAVE.aodd_mod_enemy_catch_up == "1" and SAVE.aodd_catch_up_off == old, "Enemy catch-up: ON stores 1 in its own key, the old key untouched")
        end
        SAVE = {}
    end
end
check(aodd_back() == false, "empty Back stack: Back leaves Options")
SAVE, WRITES = {}, 0

-- the mocks refuse what the engine does not bind (lua-bindings.tsv): Text wrapping has a getter only, on_enable is
-- a Control member (Button), not a Window one. Without the engine tables the mocks allow every member (mocks.lua)
if next(MEMBERS) ~= nil then
    check(not pcall(function() Text().wrapping = 238 end) and pcall(function() return Text().wrapping end),
          "mocks: Text.wrapping is readable, not writable")
    check(not pcall(function() Window().on_enable = function() end end) and pcall(function() Button().on_enable = function() end end),
          "mocks: on_enable on a Button (Control), not on a plain Window")
end
check(not pcall(function() Text().text = "1234" end) and not pcall(function() Text().text = 1234 end)
      and pcall(function() Text().text = lstring("stat") end),
      "mocks: Text.text takes an lstring only (libgame binds Text::setText(lstring const&))")

-- page helpers ------------------------------------------------------------------------------------------------------
local function options_window()
    local w = Window()
    w.size = v2f(480, 320)
    return w
end
local function mods_plate(window)
    for _, b in ipairs(live(window, "Button")) do
        local t = children_of(b)[1]
        if t and kind_of(t) == "Text" and text_of(t) == "MODS" then return b, t end
    end
end
local function tap(b)
    if b.on_enter then b.on_enter(b) end
    b.on_release(b)
    if b.on_exit then b.on_exit(b) end
end
-- open the page from a fresh Options window: the parts by role
local function open_page()
    local w = options_window()
    open_options(w)
    local plate = mods_plate(w)
    if plate == nil then return nil end
    tap(plate)
    local P = {window = w, plate = plate}
    for _, c in ipairs(children_of(w)) do
        if kind_of(c) == "Window" and not is_destroyed(c) and raw(c).receive_input and raw(c).anchor then P.layer = c end
    end
    P.page = children_of(P.layer)[1]
    for _, c in ipairs(children_of(P.page)) do
        if raw(c).texture == tex("scroll_region") then P.region = c end
        if kind_of(c) == "Button" and (raw(c).texture == tex("back_button") or raw(c).texture == tex("blank_button_locale")) then P.back = c end
    end
    P.tabs = {}
    for _, c in ipairs(children_of(P.region)) do
        if kind_of(c) == "ScrollView" then P.view = c end
        if kind_of(c) == "Scrollbar" then P.bar = c end
        if raw(c).texture == tex("tab_inactive") then table.insert(P.tabs, {inactive = c, label = children_of(c)[1]}) end
        if raw(c).texture == tex("tab_active") then P.tabs[#P.tabs].active = c end
    end
    P.contents = children_of(P.view.content_view)
    for i, t in ipairs(P.tabs) do t.content = P.contents[i] end
    local texts = {}
    for _, c in ipairs(children_of(P.page)) do if kind_of(c) == "Text" then table.insert(texts, c) end end
    local n = 2 -- header, version, build, status, counts, the line that explains the origin words, then the two lines about errors
    for _, k in ipairs({"version", "build"}) do
        if (AODD_MODS[k] or "") ~= "" then P[k] = texts[n]; n = n + 1 end
    end
    P.header, P.status, P.counts, P.origins, P.error_line, P.error_text = texts[1], texts[n], texts[n + 1], texts[n + 2], texts[n + 3], texts[n + 4]
    return P
end
local function rows_in(content)
    local out = {}
    for _, c in ipairs(children_of(content)) do if raw(c).texture == tex("upgrade_box") then table.insert(out, c) end end
    return out
end
local function row_parts(row)
    local r = {texts = {}}
    for _, c in ipairs(children_of(row)) do
        local a = kind_of(c) == "Text" and raw(c).anchor
        if a and a[1] == "Anchor_TR" then r.origin = c elseif a then table.insert(r.texts, c) end -- the origin word stands right
        if kind_of(c) == "Button" then r.button = c end
        if kind_of(c) == "Window" and raw(c).texture == tex("check_mark") then r.check = c end
    end
    r.title, r.info = r.texts[1], r.texts[2]
    if r.button then
        for _, c in ipairs(children_of(r.button)) do
            if kind_of(c) == "Text" then r.word = c end
            if raw(c).texture == tex("check_mark") then r.check = c end
        end
    end
    return r
end
local function shown_tab(P)
    for i, t in ipairs(P.tabs) do if not raw(t.content).hidden_recursive then return i end end
end
local function all_nodes(root)
    local out = live(root)
    table.insert(out, 1, root)
    return out
end
-- every actor of a subtree (root included) is drawn in its own colour at full strength, not tinted by a dim layer
-- or a tinted row above it (mocks.lua drawn_color); returns the first actor that is not, or nil
local function tinted(root)
    for _, a in ipairs(all_nodes(root)) do
        local c, own = drawn_color(a), raw(a).color
        if c.r < own.r - 0.01 or c.g < own.g - 0.01 or c.b < own.b - 0.01 or c.a < own.a - 0.01 then
            return a
        end
    end
end
-- every actor of a subtree (root included) lies between the menu camera's clipping planes (constants.lua
-- main_menu_camera.window.clipping_planes, near x and far y), so the camera draws it (device bug MM7: the action
-- layer at z 400 over the page layer at 100 put the Demo start panel past the near plane, undrawn but taking every
-- touch); returns the first actor outside and its world z, or nil
local function clipped(root)
    local planes = E.platform.constants.main_menu_camera.window.clipping_planes
    for _, a in ipairs(all_nodes(root)) do
        local z = world_location(a).z
        if not (z < planes.x and z > planes.y) then return a, z end
    end
end
local function what(a)
    if a == nil then return "none" end
    local c = drawn_color(a)
    return string.format("%s %s drawn (%.2f, %.2f, %.2f, %.2f)", kind_of(a), tostring(text_of(a) or raw(a).texture), c.r, c.g, c.b, c.a)
end
local function find_row(P, m)
    for ti, t in ipairs(P.tabs) do
        local list = rows_of(TABS[ti])
        for i, x in ipairs(list) do
            if x == m then return rows_in(t.content)[i], ti end
        end
    end
end
local expected_first = 4
for i = #TABS, 1, -1 do
    for _, m in ipairs(rows_of(TABS[i])) do if live_row(m) then expected_first = i end end
end

-- an empty registry has no MODS plate -------------------------------------------------------------------------------
do
    local saved = {}
    while #AODD_MODS > 0 do table.insert(saved, 1, table.remove(AODD_MODS)) end
    local w = options_window()
    open_options(w)
    check(mods_plate(w) == nil and #children_of(w) == 0, "an empty registry: no MODS plate, nothing added to Options")
    for _, m in ipairs(saved) do table.insert(AODD_MODS, m) end
end
if #AODD_MODS == 0 then
    print(string.format("%d checks, %d failed", checks, fails))
    return fails == 0
end

-- the plate and the page --------------------------------------------------------------------------------------------
local P = open_page()
check(P ~= nil, "MODS plate in Options")
check(P.plate ~= nil and raw(P.plate).anchor[1] == "Anchor_L" and near(raw(P.plate).anchor[3].x, aodd_mod_on("polished-look") and 1.65 or 120),
      "MODS plate anchored to the window, beside Legal, or under it with Our polish (the place on the screen: check_options_buttons.py)")
local world = E.platform.constants.main_menu_camera.window.world_size
check(near(raw(P.layer).size.x, world.x) and near(raw(P.layer).size.y, world.y), "the page layer covers the menu world")
check(same_color(raw(P.layer).color, 0, 0, 0, 1) and raw(P.layer).receive_input == true, "the layer is black and takes every touch")
check(raw(P.page).texture == nil and raw(P.page).hidden == true and near(raw(P.page).size.x, 480)
      and near(raw(P.page).size.y, 320) and raw(P.page).force_color, "the page: an unseen frame of 480 x 320, force_color")
-- the picture is a child of its own without children, or its colour would tint the page; it follows "Our polish" at once
local function check_picture(Q, on, when)
    local p = children_of(Q.page)[1]
    check(kind_of(p) == "Window" and #children_of(p) == 0 and raw(p).force_color and near(raw(p).size.x, 480) and near(raw(p).size.y, 320)
          and near(raw(p).anchor[3].z, 0), when .. ": the picture, 480 x 320, under everything, nothing in it")
    if on then
        check(raw(p).texture == "?://texture/UI/menu/upgrade/upgrade_background_locale" and same_color(raw(p).color, 0.62, 0.42, 1, 1), when .. ": the shop wall in purple")
    else
        check(raw(p).texture == "?://texture/UI/menu/options/options_screen_bg_locale" and same_color(raw(p).color, 1, 1, 1, 1), when .. ": the picture of Options in its own colours")
    end
end
check_picture(P, aodd_mod_on("polished-look"), "the page opens")
check(text_of(P.header) == "MODS" and raw(P.header).style == "Georgia Bold" and raw(P.header).options.height == 23,
      "header MODS in Georgia Bold 23")
if (AODD_MODS.build or "") ~= "" then -- the version in the header, the content id in small print under it
    check(string.match(AODD_MODS.version or "", "^%d+%.%d+%.%d+$") ~= nil or string.match(AODD_MODS.version or "", "^%d+%.%d+%.%d+%-dev$") ~= nil,
          "the registry holds the version: " .. tostring(AODD_MODS.version))
    check(text_of(P.version) == "Version " .. AODD_MODS.version and text_of(P.build) == "Build " .. AODD_MODS.build,
          "header: " .. tostring(text_of(P.version)) .. ", " .. tostring(text_of(P.build)))
    check(raw(P.build).options.height <= 0.5 * raw(P.version).options.height, "the content id is the small print")
    local function box(l) local at = world_location(l); return at.x - l.size.x / 2, at.x + l.size.x / 2, at.y - l.size.y / 2, at.y + l.size.y / 2 end
    local left, right, low, top = box(P.version)
    local left2, right2, low2, top2 = box(P.build)
    local title_left = box(P.header)
    check(near(right, right2) and right < title_left and math.min(left, left2) >= -105, "both right of the moon and left of MODS")
    check(top <= 160 and top2 <= low and low2 >= world_location(P.region).y + P.region.size.y / 2, "one under the other, above the list")
else
    check(P.version == nil and P.build == nil, "no version and no build when they are unknown")
end
check(P.back ~= nil and raw(P.back).anchor[1] == "Anchor_TR", "BACK at the top right, where the shop has MENU")
check(P.view ~= nil and raw(P.view).force_color and raw(P.view).allows_horizontal_movement == false
      and P.view.vertical_scrollbar == P.bar and raw(P.bar).receive_input == false, "scroll view and scroll bar as the shop")
check(raw(P.bar).texture == tex("scroll_bar") and raw(P.bar.handle).texture == tex("scroll_control")
      and near(raw(P.bar).handle_inset.x, 3) and near(raw(P.bar).handle_inset.y, 3.5), "scroll bar textures and handle inset")
-- tabs
check(#P.tabs == 4, "4 tabs, got " .. #P.tabs)
do -- the moon of the background is as bright as the grey tab names: a dark layer behind the whole tab column
    local shade
    for _, c in ipairs(children_of(P.region)) do
        local r = raw(c)
        if r.texture == nil and r.color ~= nil and same_color(r.color, 0, 0, 0, 0.6) then shade = r end
    end
    check(shade ~= nil, "a dark layer behind the tabs")
    if shade ~= nil then
        local tab = raw(P.tabs[1].inactive)
        check(near(shade.size.x, tab.size.x) and near(shade.size.y, 4 * tab.size.y), "the dark layer covers the four tabs")
        check(shade.anchor[1] == tab.anchor[1] and shade.anchor[2] == tab.anchor[2] and shade.anchor[3].z < tab.anchor[3].z,
              "the dark layer lies behind the tabs")
        check(shade.force_color == true and shade.receive_input == false, "the dark layer keeps its colour and takes no touch")
    end
end
for i, t in ipairs(P.tabs) do
    check(text_of(t.label) == TABS[i] and raw(t.label).style == "Georgia Bold", "tab " .. i .. " label " .. TABS[i] .. " in Georgia Bold")
    check(near(raw(t.inactive).size.x, 116) and near(raw(t.inactive).size.y, 226.5 / 4) and raw(t.inactive).force_color
          and raw(t.active).force_color, "tab " .. i .. ": 116 x 56.6, force_color")
    check(raw(t.inactive).anchor[1] == "Anchor_TR" and raw(t.inactive).anchor[2] == "Anchor_TL"
          and near(raw(t.inactive).anchor[3].y, -(i - 1) * 226.5 / 4), "tab " .. i .. " left of the region, stacked")
end
if EXPECT and EXPECT.first then
    check(TABS[expected_first] == EXPECT.first, "expected first tab " .. EXPECT.first .. ", the registry gives " .. TABS[expected_first])
end
check(shown_tab(P) == expected_first, "opens on " .. TABS[expected_first] .. " (the first tab with a switch or action, else FIXES), got " .. tostring(shown_tab(P)))
check(text_of(P.status) == (n_live > 0 and "Only the ON and OFF buttons switch a mod. Grey rows are set by the build."
      or "Read only: the full patch adds the switchable mods."), "status line: " .. tostring(text_of(P.status)))
local built = #AODD_MODS - count.absent
check(text_of(P.counts) == "Built in: " .. built .. " of " .. #AODD_MODS .. ". " .. (count.switch > 0 and ("Switches: " .. count.switch) or "No switches"),
      "counts: " .. tostring(text_of(P.counts)))

-- rows per tab, in registry order, drawn by state
local step = A.textures.upgrade_box.size.y + 2
for ti, t in ipairs(P.tabs) do
    local want, got = rows_of(TABS[ti]), rows_in(t.content)
    check(#got == #want, TABS[ti] .. ": " .. #want .. " rows, got " .. #got)
    for i, m in ipairs(want) do
        local row = got[i]
        if row then
            local r = row_parts(row)
            local id = TABS[ti] .. " row " .. i .. " " .. m.name
            check(kind_of(row) == "Window" and row.on_release == nil and raw(row).receive_input == false,
                  id .. ": the row body is a Window without a handler (tapping it never toggles)")
            check(near(raw(row).anchor[3].y, -((i - 1) * step + 2)), id .. ": at its place in the list")
            check(text_of(r.title) == m.title and raw(r.title).style == "Helvetica-Bold" and raw(r.title).options.height == 14, id .. ": title")
            check(text_of(r.info) == m.info and raw(r.info).options.wrapping == 238 and raw(r.info).options.max_lines == 3, id .. ": description, 3 lines")
            if m.origin == "" then
                check(r.origin == nil, id .. ": no origin word")
            else
                local a = r.origin and raw(r.origin).anchor
                check(a and text_of(r.origin) == m.origin and raw(r.origin).options.height < 14, id .. ": a small origin word " .. m.origin)
                check(a and a[2] == "Anchor_TL" and near(a[3].x, 247) and raw(r.title).options.max_width <= 247 - 9 - 34, id .. ": at the right end of the title line, clear of the title")
            end
            local note = {}
            for k = 3, #r.texts do table.insert(note, text_of(r.texts[k])) end
            note = table.concat(note, "|")
            if m.state == "switch" then
                local on = aodd_mod_on(m.name)
                check(r.button and raw(r.button).texture == tex("upgrade_button_blank") and r.word and r.check,
                      id .. ": switch: upgrade_button_blank with a word and a check mark")
                check(text_of(r.word) == (on and "ON" or "OFF"), id .. ": shows " .. (on and "ON" or "OFF"))
                check(on and same_color(raw(r.word).color, 1, 0.89, 0.28, 1) or (not on and same_color(raw(r.word).color, 0.75, 0.75, 0.75, 1)), id .. ": ON gold, OFF grey")
                check(same_color(raw(r.check).color, 1, 1, 1, 1) == on, id .. ": check mark full when on, faint when off")
                check(same_color(raw(row).color, 1, 1, 1, 1), id .. ": full brightness")
            elseif m.state == "action" then
                check(r.button and r.word and text_of(r.word) == "START" and r.check == nil, id .. ": action: a START button")
            elseif m.state == "fixed" then
                check(r.button == nil and r.check ~= nil and raw(r.check).force_color, id .. ": fixed: no button, a check mark")
                check(same_color(raw(row).color, 0.62, 0.62, 0.62, 1), id .. ": fixed: box tinted 0.62")
                check(note == "BUILT IN|" .. (m.hint ~= "" and m.hint or "Always on"), id .. ": fixed: BUILT IN and the hint, got " .. note)
            else
                check(r.button == nil and r.check == nil, id .. ": absent: no button, no check mark")
                check(same_color(raw(row).color, 0.45, 0.45, 0.45, 1), id .. ": absent: box tinted 0.45")
                check(note == "NOT IN|THIS BUILD|" .. (m.hint ~= "" and m.hint or "Rebuild"), id .. ": absent: NOT IN THIS BUILD and the hint, got " .. note)
                check(same_color(raw(r.texts[#r.texts]).color, 0.84, 0.47, 0.31, 1) and raw(r.title).fx == nil, id .. ": absent: orange hint, no title shadow")
            end
        end
    end
    if #want == 0 then
        check(#children_of(t.content) == 1 and text_of(children_of(t.content)[1]) == "No mods in this tab.", TABS[ti] .. ": an empty tab says so")
    end
end
for _, m in ipairs(AODD_MODS) do
    if m.name == "polished-look" and m.state == "switch" then
        local row, ti = find_row(P, m)
        tap(P.tabs[ti].inactive)
        for i = 1, 2 do
            local want = not aodd_mod_on(m.name)
            tap(row_parts((find_row(P, m))).button)
            check_picture(P, want, "Our polish tapped " .. i)
            check(tinted(P.page) == nil, "the rows keep their colours")
        end
        tap(P.tabs[1].inactive)
    end
end
local bad = tinted(P.page)
check(bad == nil, "nothing on the page (all tabs) is tinted by the black layer, the region or a row, first: " .. what(bad))

-- tab switching: visibility and the scroll content size (as the shop's inactiveTabClicked)
for ti, t in ipairs(P.tabs) do
    P.view:setVerticalScrollPercent(0.5, false)
    local sounds = #LOG.sounds
    tap(t.inactive)
    check(#LOG.sounds == sounds + 1 and LOG.sounds[#LOG.sounds] == A.sounds.button_click_wav.path, TABS[ti] .. ": tapping the tab clicks once")
    local ok = true
    for tj, u in ipairs(P.tabs) do
        local on = tj == ti
        for _, a in ipairs(all_nodes(u.content)) do if a ~= u.content and not_drawn(a) == on then ok = false end end
        if not_drawn(u.inactive) ~= on or not_drawn(u.active) == on then ok = false end
        if not same_color(raw(u.label).color, on and 1 or 0.75, on and 0.89 or 0.75, on and 0.28 or 0.75, 1) then ok = false end
        if not_drawn(u.label) then ok = false end
    end
    check(ok, TABS[ti] .. ": tapping the tab shows its content and active tab only, label gold")
    local cs, size = raw(P.view).content_size, raw(t.content).size
    local want_h = math.max(step * #rows_of(TABS[ti]), raw(P.view).size.y - 2)
    check(near(size.y, want_h) and near(cs.y, size.y + 2) and near(cs.x, size.x), TABS[ti] .. ": content size " .. want_h .. " + 2")
    check(P.view:getVerticalScrollPercent() == 0, TABS[ti] .. ": a tab switch scrolls to the top")
end

-- toggles
local toggled = 0
for _, m in ipairs(AODD_MODS) do
    if m.state == "switch" then
        local row = find_row(P, m)
        local r = row_parts(row)
        local before, writes = aodd_mod_on(m.name), WRITES
        tap(r.button)
        local now = aodd_mod_on(m.name)
        check(now == not before and SAVE[m.key] == ((not before) and "1" or "0") and WRITES == writes + 1,
              m.name .. ": a tap flips the switch and writes " .. m.key)
        check(text_of(r.word) == (now and "ON" or "OFF"), m.name .. ": the button shows the new state")
        local when = ({now = "Active at once.", options = "Takes effect when Options opens again.",
                       battle = "Takes effect in the following battle.", endless = "Takes effect in the following endless run.",
                       restart = "Takes effect after the game restarts."})[m.effect]
        check(text_of(P.status) == m.title .. (now and " on. " or " off. ") .. when, m.name .. ": status line " .. tostring(text_of(P.status)))
        check(same_color(raw(r.button).color, 1, 1, 1, 1), m.name .. ": the press dim is undone")
        local heard, kept = nil, AODD_MOD_CHANGED[m.name]
        AODD_MOD_CHANGED[m.name] = function() heard = aodd_mod_on(m.name); error("caught by the page") end
        tap(r.button)
        AODD_MOD_CHANGED[m.name] = kept
        check(heard == before, m.name .. ": AODD_MOD_CHANGED is called after the change")
        tap(r.button)
        tap(r.button)
        check(aodd_mod_on(m.name) == before, m.name .. ": a second tap restores it")
        toggled = toggled + 1
    end
end
-- a drag over a toggle: the content moves under the finger between press and release
for ti, t in ipairs(P.tabs) do
    local rows = rows_of(TABS[ti])
    if step * #rows > raw(P.view).size.y + 10 then
        for i, m in ipairs(rows) do
            if m.state == "switch" then
                tap(t.inactive)
                local r = row_parts(rows_in(t.content)[i])
                local before, writes = aodd_mod_on(m.name), WRITES
                r.button.on_enter(r.button)
                P.view:setVerticalScrollPercent(0.5, false)
                r.button.on_release(r.button)
                r.button.on_exit(r.button)
                check(aodd_mod_on(m.name) == before and WRITES == writes, m.name .. ": a release after the list scrolled does not toggle")
                P.view:setVerticalScrollPercent(0.0, false)
                tap(r.button)
                check(aodd_mod_on(m.name) ~= before, m.name .. ": a tap without scrolling toggles")
                tap(r.button)
                break
            end
        end
        break
    end
end
if n_live == 0 then
    -- read-only build: no toggle, no save write, whatever is tapped
    local buttons = 0
    for _, t in ipairs(P.tabs) do buttons = buttons + #live(t.content, "Button") end
    check(buttons == 0, "a build without switches has no button in any row")
    local writes = WRITES
    for _, t in ipairs(P.tabs) do tap(t.inactive) end
    check(WRITES == writes and next(SAVE) == nil, "a read-only page never writes the save")
end

-- DEFAULTS: asks on the stone plate, then every switch goes back to its start state, on the page too
function defaults_button(Q)
    for _, b in ipairs(live(Q.page, "Button")) do
        local t = children_of(b)[1]
        if t and kind_of(t) == "Text" and text_of(t) == "DEFAULTS" then return b, t end
    end
end
function word_button(root, id)
    for _, b in ipairs(live(root, "Button")) do
        for _, c in ipairs(children_of(b)) do if kind_of(c) == "Text" and localized_id(c) == id then return b, c end end
    end
end
-- the question on the screen: its layer and its plate (nil when it is closed: shrinking to nothing, then destroyed)
function question(Q)
    local over = children_of(Q.layer)[#children_of(Q.layer)]
    if over == Q.page or is_destroyed(over) then return nil end
    return over, children_of(over)[1]
end
local function run_actions(a)
    for _, act in ipairs(actions_of(a)) do if act.kind == "LuaAction" then act.fn() end end
end
check((defaults_button(P) ~= nil) == (count.switch > 0), "a DEFAULTS button when the build has switches")
if count.switch > 0 then
    local button, label = defaults_button(P)
    check(raw(button).texture == tex("legal_button") and raw(label).style == "Gothic_Large", "DEFAULTS looks like the MODS plate")
    local where, size = world_location(button), raw(button).size
    local region_bottom = world_location(P.region).y - raw(P.region).size.y / 2
    check(where.y + size.y / 2 <= region_bottom and where.x + size.x / 2 <= 240, "DEFAULTS stands below the list, inside the page")
    local counts_at, counts_h = world_location(P.counts), P.counts.size.y
    check(where.y - size.y / 2 >= counts_at.y + counts_h / 2, "DEFAULTS stands above the counts")
    check(where.x - size.x / 2 >= world_location(P.status).x + 140, "DEFAULTS stands right of the status line")

    local function open_question()
        tap(button)
        return question(P)
    end
    save_choices()
    P = open_page()
    button = defaults_button(P)
    local over, plate = open_question()
    check(over ~= nil and raw(plate).texture == tex("selection_box") and raw(over).receive_input and no_choice_left() == false,
          "DEFAULTS asks first, on the stone plate")
    local cancel, ok_button = word_button(over, "CANCEL"), word_button(over, "ok")
    check(cancel and ok_button and raw(cancel).anchor[3].x < 0 and raw(ok_button).anchor[3].x > 0, "Cancel left, OK right, the words of the game")
    local out, z = clipped(P.layer)
    check(out == nil and world_location(over).z > world_location(P.bar).z, "the question lies above the page, inside the clipping planes: " .. tostring(z))
    local bad_node = tinted(plate)
    check(bad_node == nil, "the question is not tinted, first: " .. what(bad_node))
    tap(cancel)
    run_actions(plate)
    check(question(P) == nil and no_choice_left() == false and not is_destroyed(P.layer), "Cancel closes the question and changes nothing")
    over, plate = open_question()
    check(aodd_back() == true and no_choice_left() == false, "Back closes the question and changes nothing")
    tap(word_button(over, "ok"))
    check(no_choice_left() == false, "OK does nothing once the question is closed")
    run_actions(plate)
    check(question(P) == nil and not is_destroyed(P.layer), "the question is gone, the page stays")

    local heard, kept = {}, {}
    local unchanged
    for _, m in ipairs(AODD_MODS) do
        if m.state == "switch" then
            kept[m.name] = AODD_MOD_CHANGED[m.name] or false
            AODD_MOD_CHANGED[m.name] = function() heard[m.name] = (heard[m.name] or 0) + 1; error("caught by the page") end
            if unchanged == nil then unchanged = m; SAVE[m.key] = m.start and "1" or "0" end -- chosen, but the same as the default
        end
    end
    over, plate = open_question()
    tap(word_button(over, "ok"))
    tap(word_button(over, "ok"))
    run_actions(plate)
    local ok, first = no_choice_left()
    check(ok, "OK: no choice is left, first: " .. tostring(first))
    ok, first = other_kept()
    check(ok, "OK: gold, records, achievements and the battle speed stay, first lost: " .. tostring(first))
    ok, first = true, nil
    for _, m in ipairs(AODD_MODS) do
        if m.state == "switch" then
            local r = row_parts((find_row(P, m)))
            if text_of(r.word) ~= (m.start and "ON" or "OFF") then ok, first = false, first or m.name end
            if heard[m.name] ~= (m ~= unchanged and 1 or nil) then ok, first = false, first or (m.name .. " heard " .. tostring(heard[m.name])) end
            AODD_MOD_CHANGED[m.name] = kept[m.name] or nil
        end
    end
    check(ok, "OK: every row shows its default, and Options hears of each switch that changed, once: " .. tostring(first))
    check(text_of(P.status) == "Every switch is at its default, at the latest from the next battle on.", "OK: the status line says so, got " .. tostring(text_of(P.status)))
    check(aodd_back() == true and is_destroyed(P.layer) and aodd_back() == false, "then Back closes the page, then leaves Options")

    -- a fault while the question is built leaves the page as it was
    P = open_page()
    button = defaults_button(P)
    local real = E.chunks.util.createWindowWithTexture
    E.chunks.util.createWindowWithTexture = function(parent, t)
        if t == A.textures.selection_box then error("injected question fault") end
        return real(parent, t)
    end
    check(pcall(tap, button) and question(P) == nil and aodd_back() == true and is_destroyed(P.layer), "a fault in the question: no layer left, Back closes the page")
    E.chunks.util.createWindowWithTexture = real
    for _, lang in ipairs(LANGS) do
        E.m_language = lang
        local Q = open_page()
        tap((defaults_button(Q)))
        over = question(Q)
        local lacks
        for _, a in ipairs(live(over, "Text")) do
            local set = GLYPH_SETS_ALL[lang][raw(a).style]
            local letters = localized_id(a) == nil and GLYPH_SETS[lang][raw(a).style] or set
            for ch in string.gmatch(text_of(a), "[%z\1-\127\194-\244][\128-\191]*") do
                if ch ~= " " and not string.find(letters or "", ch, 1, true) then lacks = lacks or (ch .. " in " .. text_of(a)) end
            end
        end
        check(lacks == nil, lang .. ": the question can be drawn, lacks " .. tostring(lacks))
        aodd_back(); aodd_back()
    end
    E.m_language = "en"
    SAVE, WRITES = {}, 0
    P = open_page()
end

-- actions: START opens the action layer above the page; Back closes it first
for _, m in ipairs(AODD_MODS) do
    if m.state == "action" and (not HAVE_DEMO or m.name ~= "demo-start") and AODD_MOD_ACTIONS[m.name] == nil then
        -- stand-in for an action whose block is not loaded: the contract of CONTRACT.md
        AODD_MOD_ACTIONS[m.name] = function(parent)
            local panel = E.chunks.util.createWindowWithTexture(parent, A.textures.selection_box)
            panel.force_color = true
            local close
            close = function() aodd_back_pop(close); parent:destroy() end
            aodd_back_push(close)
        end
    end
end
for _, m in ipairs(AODD_MODS) do
    if m.state == "action" then
        local row, ti = find_row(P, m)
        tap(P.tabs[ti].inactive)
        local r = row_parts(row)
        local n = #children_of(P.layer)
        local said_before = text_of(P.status)
        tap(r.button)
        local over = children_of(P.layer)[#children_of(P.layer)]
        check(#children_of(P.layer) == n + 1 and kind_of(over) == "Window" and raw(over).receive_input
              and same_color(raw(over).color, 0, 0, 0, 0.4) and #children_of(over) >= 1,
              m.name .. ": START opens the action layer (dim 0.4) with its panel")
        check(world_location(over).z > world_location(P.bar).z, m.name .. ": the action layer lies above the scroll bar")
        local out, z = clipped(P.layer)
        check(out == nil, m.name .. ": the page and its open action layer lie inside the camera's clipping planes, first: "
              .. what(out) .. " at z " .. tostring(z))
        bad = tinted(children_of(over)[1])
        check(bad == nil, m.name .. ": the action panel is not tinted, first: " .. what(bad))
        check(aodd_back() == true and is_destroyed(over) and not is_destroyed(P.layer), m.name .. ": Back closes the panel, the page stays")
        check(text_of(P.status) == said_before, m.name .. ": Back leaves the status line as it was, got " .. tostring(text_of(P.status)))
        if m.name == "demo-start" and HAVE_DEMO then
            local C = E.chunks
            local function demo_start()   -- open the panel, tap START; the panel and START (nil if none)
                tap(r.button)
                local o = children_of(P.layer)[#children_of(P.layer)]
                local start
                for _, b in ipairs(live(o, "Button")) do
                    for _, c in ipairs(children_of(b)) do if text_of(c) == "START" or text_of(c) == "Start" then start = b end end
                end
                if start then tap(start) end
                return o, start
            end
            local function last_sound() return LOG.sounds[#LOG.sounds] end
            -- a fresh save: Backflip's demo values (mainmenuwindow.lua "Hack demo code"), levels capped at a type's
            -- last level (cut-ui S4: swordboy and torchboy have one)
            SAVE = {}
            local start
            over, start = demo_start()
            check(start ~= nil, "demo-start: the panel has START")
            check(is_destroyed(over) and not is_destroyed(P.layer), "demo-start: START closes the panel")
            check(SAVE.wave == "20" and SAVE.gold == "10000" and SAVE.locked_iron_fist == "0" and SAVE.locked_chainsaw == "0",
                  "demo-start: wave 20, 10000 gold, Iron Fist and Chainsaw unlocked")
            local function want(chunk, name) return tostring(math.min(4, #C[chunk][name].level_stat)) end
            local wrong, capped = {}, 0
            local function expect_level(chunk, name)
                if SAVE["level_" .. name] ~= want(chunk, name) then
                    table.insert(wrong, name .. "=" .. tostring(SAVE["level_" .. name]) .. " (want " .. want(chunk, name) .. ")")
                end
                if want(chunk, name) ~= "4" then capped = capped + 1 end
            end
            expect_level("units", "ash")
            for _, u in ipairs(C.util.getValidUnits()) do expect_level("units", u.name) end
            for _, sp in ipairs(C.util.getValidSpells()) do expect_level("spells", sp.name) end
            check(#wrong == 0, "demo-start: Ash, every troop and every spell at level 4 or their last level: " .. table.concat(wrong, " "))
            check(capped >= 2, "demo-start: the one-level troops (swordboy, torchboy) are in the set, got " .. capped)
            check(last_sound() == A.sounds.upgrade.path, "demo-start: START plays the upgrade sound, got " .. tostring(last_sound()))
            -- the result on the page's status line through done(text)
            check(text_of(P.status) == "Demo start applied." and raw(P.status).style == "Helvetica-Bold",
                  "demo-start: START says Demo start applied. on the status line, got " .. tostring(text_of(P.status)))
            -- higher values stay
            SAVE = {wave = "30", gold = "20000", level_ash = "6"}
            demo_start()
            check(SAVE.wave == "30" and SAVE.gold == "20000" and SAVE.level_ash == "6", "demo-start: wave 30, 20000 gold, Ash level 6 stay")
            -- a save write that fails: no error escapes the tap, the error sound instead of the upgrade sound (cut-ui S5)
            SAVE = {}
            local instance = UserData.instance
            UserData.instance = function()
                local ud = instance()
                ud.setGold = function() error("injected save fault") end
                return ud
            end
            local tapped, err = pcall(demo_start)
            UserData.instance = instance
            check(tapped, "demo-start: a failing save write raises nothing out of START: " .. tostring(err))
            check(last_sound() == A.sounds.error.path, "demo-start: a failing save write plays the error sound, got " .. tostring(last_sound()))
            check(text_of(P.status) == "Demo start failed: the save may be partly written.",
                  "demo-start: a failing save write says so on the status line, got " .. tostring(text_of(P.status)))
            -- every label of the panel drawable in every language; CANCEL is the game's translation (cut-ui S1)
            local function chars(str) local out = {} for ch in string.gmatch(str, "[%z\1-\127\194-\244][\128-\191]*") do table.insert(out, ch) end return out end
            for _, lang in ipairs(LANGS) do
                E.m_language = lang
                tap(r.button)
                local o = children_of(P.layer)[#children_of(P.layer)]
                local first, cancel
                for _, a in ipairs(live(o, "Text")) do
                    local str, style = text_of(a) or "", raw(a).style
                    if localized_id(a) == "CANCEL" then cancel = a end
                    local set = GLYPH_SETS_ALL[lang][style]
                    for _, ch in ipairs(chars(str)) do
                        if ch ~= " " and ch ~= "\n" and (set == nil or string.find(set, ch, 1, true) == nil) then
                            first = first or string.format("%q lacks %q in %s", str, ch, tostring(style))
                        end
                    end
                end
                local tr = LSTRINGS[lang] and LSTRINGS[lang].CANCEL
                check(cancel ~= nil and (tr == nil or text_of(cancel) == tr),
                      "demo-start " .. lang .. ": CANCEL shows the game's translation " .. tostring(tr))
                check(first == nil, "demo-start " .. lang .. ": every panel label drawable, first: " .. tostring(first))
                aodd_back()
            end
            E.m_language = "en"
            SAVE = {}
        end
    end
end
-- Back order and BACK
check(aodd_back() == true and is_destroyed(P.layer), "Back closes the page")
check(aodd_back() == false, "then Back leaves Options")
P = open_page()
tap(P.back)
check(is_destroyed(P.layer) and aodd_back() == false, "BACK closes the page and pops it")

-- faults in the page code: the real LuaOptionsMenuWindow:created of the patched optionsmenuwindow.lua,
-- which calls the page under pcall; a Lua error ends a C++ callback silently on Android ---------------------------
local function live_count(a)
    local n = 0
    for _, c in ipairs(children_of(a)) do if not is_destroyed(c) then n = n + 1 end end
    return n
end
local function textures_of(w)
    local out = {}
    for _, c in ipairs(children_of(w)) do
        if not is_destroyed(c) and raw(c).texture then table.insert(out, raw(c).texture) end
    end
    table.sort(out)
    return table.concat(out, " ")
end
local function has_texture(w, name)
    for _, c in ipairs(children_of(w)) do
        if not is_destroyed(c) and raw(c).texture == tex(name) then return true end
    end
    return false
end
do
    -- Options as created without the page (an empty registry)
    local saved = {}
    while #AODD_MODS > 0 do table.insert(saved, 1, table.remove(AODD_MODS)) end
    local base = options_window()
    local ran, err = pcall(options_created, base)
    for _, m in ipairs(saved) do table.insert(AODD_MODS, m) end
    check(ran, "created runs on the mocks: " .. tostring(err))
    local want = textures_of(base)
    local restore = has_texture(base, "restore_purchases_button")   -- hide-restore-purchases removes it
    local function options_complete(w, plate)
        return has_texture(w, "intro_button") and has_texture(w, "credits_button") and has_texture(w, "reset_game_button")
            and has_texture(w, "restore_purchases_button") == restore and textures_of(w) == (plate or want)
    end
    check(options_complete(base), "Options without the page: Intro, Credits, Reset All Data" .. (restore and ", Restore Purchases" or ""))
    local w = options_window()
    ran, err = pcall(options_created, w)
    check(ran and mods_plate(w) ~= nil, "created adds the MODS plate: " .. tostring(err))
    local with_plate = textures_of(w)
    aodd_back_clear()
    local style_fn = aodd_text_style
    local function fault_on(word)
        _G.aodd_text_style = function(style, text)
            if text == word then error("injected page fault") end
            return style_fn(style, text)
        end
    end
    -- a fault in the plate itself
    fault_on("MODS")
    w = options_window()
    ran, err = pcall(options_created, w)
    _G.aodd_text_style = style_fn
    check(ran, "a fault in the plate raises nothing out of created: " .. tostring(err))
    check(mods_plate(w) == nil and options_complete(w), "a fault in the plate: no plate, Options keeps Intro, Credits, Reset All Data"
          .. (restore and ", Restore Purchases" or "") .. " and the rest (" .. textures_of(w) .. ")")
    check(aodd_back() == false, "a fault in the plate: Back leaves Options")
    -- a fault while the page is built (the tab labels come after the layer, BACK and the scroll region)
    w = options_window()
    options_created(w)
    local plate = mods_plate(w)
    local n = live_count(w)
    fault_on("BATTLE")
    ran, err = pcall(tap, plate)
    _G.aodd_text_style = style_fn
    check(ran, "a fault while the page is built raises nothing out of the tap: " .. tostring(err))
    check(live_count(w) == n and options_complete(w, with_plate), "a fault while the page is built: the black layer is closed again, Options complete")
    check(aodd_back() == false, "a fault while the page is built: no page entry left, Back leaves Options")
    ran, err = pcall(tap, plate)
    check(ran and live_count(w) == n + 1, "after a failed open the plate opens the page: " .. tostring(err))
    check(aodd_back() == true and live_count(w) == n and aodd_back() == false, "then Back closes the page, then leaves Options")
    -- a fault in an action, and an action row without an action
    for _, m in ipairs(AODD_MODS) do
        if m.state == "action" then
            local Q = open_page()
            local row, ti = find_row(Q, m)
            tap(Q.tabs[ti].inactive)
            local r = row_parts(row)
            local n_layer = live_count(Q.layer)
            local action = AODD_MOD_ACTIONS[m.name]
            AODD_MOD_ACTIONS[m.name] = function(parent)
                E.chunks.util.createWindowWithTexture(parent, A.textures.selection_box)
                local close
                close = function() aodd_back_pop(close); parent:destroy() end
                aodd_back_push(close)
                error("injected action fault")
            end
            ran, err = pcall(tap, r.button)
            check(ran and live_count(Q.layer) == n_layer, m.name .. ": a fault in the action raises nothing and closes the action layer: " .. tostring(err))
            AODD_MOD_ACTIONS[m.name] = nil
            ran, err = pcall(tap, r.button)
            check(ran and live_count(Q.layer) == n_layer, m.name .. ": an action row without an action: nothing raised, no layer left: " .. tostring(err))
            AODD_MOD_ACTIONS[m.name] = action
            check(aodd_back() == true and is_destroyed(Q.layer) and aodd_back() == false,
                  m.name .. ": after a failed action Back closes the page, then leaves Options")
            break
        end
    end
end

-- errors of the mods: the page names the mod in plain words, with the text of the first error in small print
-- (the note itself: safe_call_test.py)
do
    local function clear() SAVE, WRITES = {}, 0; for k in pairs(AODD_ERRORS) do AODD_ERRORS[k] = nil end end
    local function shown(Q, l) return l ~= nil and not not_drawn(l) and text_of(l) or nil end
    local build = AODD_MODS.build or ""
    clear()
    local Q = open_page()
    check(Q.error_line == nil and Q.error_text == nil, "no line about errors without an error")
    check(shown(Q, Q.origins) == "HIDDEN: in the game, but switched off. OLDER: from another version. OURS: new.",
          "in their place the line that explains the origin words: " .. tostring(shown(Q, Q.origins)))
    local line, half = world_location(Q.origins).y, Q.origins.size.y / 2
    check(line - half >= -160 and line + half <= world_location(Q.status).y - Q.status.size.y / 2 + 0.01, "it stands inside the page, below the status line")
    check(line + half <= world_location(Q.status).y - Q.status.size.y / 2 - 2 + 0.01, "clear of the shadow of the status line")
    aodd_back()
    SAVE = {[ "aodd_err_" .. string.gsub(AODD_MODS[1].name, "-", "_")] = "another text"}
    Q = open_page()
    check(Q.error_line == nil, "a note of another build is not shown")
    aodd_back(); clear()
    local a, b, c, d = AODD_MODS[1], AODD_MODS[2], AODD_MODS[3], AODD_MODS[4]
    aodd_try(b.name, error, '[string "scripts/menu/main_window.lua"]:812: attempt to index field \'m_foo\' (a nil value)', 0)
    Q = open_page()
    check(shown(Q, Q.error_line) == b.title .. " had an error and may not work fully.", "one error: " .. tostring(shown(Q, Q.error_line)))
    check(shown(Q, Q.origins) == nil, "the lines about errors take the place of the line about the origin words")
    check(shown(Q, Q.error_text) == "main-window.lua:812: attempt to index field m-foo a nil value", "its small print: " .. tostring(shown(Q, Q.error_text)))
    check(raw(Q.error_text).options.height < raw(Q.error_line).options.height, "the technical text is the smaller one")
    aodd_back()
    AODD_ERRORS[b.name] = nil; SAVE = {}
    -- the longest case: two lines of status, two lines of small print; a shadow falls 2 units
    aodd_try(b.name, error, "maingamewindow.lua:1234: " .. string.rep("attempt to call a method ", 8), 0)
    Q = open_page()
    local function edges(l) local y, h = world_location(l).y, l.size.y / 2; return y + h, y - h end
    local _, status_low = edges(Q.status)
    local line_top, line_low = edges(Q.error_line)
    local text_top, text_low = edges(Q.error_text)
    check(Q.status.size.y == 22 and Q.error_text.size.y == 12, "two lines each")
    check(status_low - 2 >= line_top and line_low - 2 >= text_top, string.format("no shadow falls on the line below: %.1f to %.1f, %.1f to %.1f", status_low, line_top, line_low, text_top))
    check(text_low >= -158, "the second small line is whole: " .. text_low)
    check(edges(Q.status) <= world_location(Q.region).y - Q.region.size.y / 2, "the status line is below the list")
    aodd_back()
    AODD_ERRORS[b.name] = nil; SAVE = {}
    aodd_try(b.name, error, "m.lua:1: text", 0)
    AODD_ERRORS[b.name] = nil
    Q = open_page()
    check(shown(Q, Q.error_line) ~= nil, "after a restart the note in the save still tells it")
    aodd_back()
    aodd_try(a.name, error, "x.lua:1: first", 0)
    Q = open_page()
    check(shown(Q, Q.error_line) == a.title .. " and " .. b.title .. " had errors and may not work fully." and shown(Q, Q.error_text) == "x.lua:1: first",
          "two errors: " .. tostring(shown(Q, Q.error_line)))
    aodd_back()
    aodd_try(c.name, error, "y", 0); aodd_try(d.name, error, "z", 0); aodd_try("mods-menu", error, "page", 0)
    Q = open_page()
    check(shown(Q, Q.error_line) == a.title .. ", " .. b.title .. " and 3 more had errors and may not work fully.", "five errors, one of the page: " .. tostring(shown(Q, Q.error_line)))
    if count.switch > 0 then
        tap((defaults_button(Q)))
        tap(word_button(question(Q), "ok"))
        check(shown(Q, Q.error_line) == nil and shown(Q, Q.error_text) == nil and shown(Q, Q.origins) ~= nil and #aodd_mod_errors() == 0, "DEFAULTS forgets the notes")
    end
    aodd_back(); clear()
    if count.switch > 0 then -- an error behind OK: the engine calls that button later, so it needs a safe call of its own
        Q = open_page()
        tap((defaults_button(Q)))
        local keep = _G.aodd_mod_reset
        _G.aodd_mod_reset = function() error("injected defaults fault") end
        local ran, err = pcall(tap, word_button(question(Q), "ok"))
        _G.aodd_mod_reset = keep
        check(ran, "DEFAULTS: an error behind OK stays inside: " .. tostring(err))
        local said = false
        for _, l in ipairs(children_of(Q.page)) do if kind_of(l) == "Text" and text_of(l) == "Mods page had an error and may not work fully." then said = true end end
        check(said and #aodd_mod_errors() == 1, "DEFAULTS: the page tells about an error behind OK")
        while aodd_back() do end
        clear()
    end
    Q = open_page()
    for _, m in ipairs(AODD_MODS) do
        if m.state == "switch" then -- an error while the page is open
            local kept = AODD_MOD_CHANGED[m.name]
            AODD_MOD_CHANGED[m.name] = function() error("late") end
            tap(row_parts((find_row(Q, m))).button)
            AODD_MOD_CHANGED[m.name] = kept
            local texts = {}
            for _, l in ipairs(children_of(Q.page)) do if kind_of(l) == "Text" then table.insert(texts, text_of(l)) end end
            check(texts[#texts - 1] == m.title .. " had an error and may not work fully.", "an error while the page is open shows at once: " .. tostring(texts[#texts - 1]))
            break
        end
    end
    aodd_back(); clear()
    for _, m in ipairs(AODD_MODS) do
        if m.name == "polished-look" and m.state == "switch" then -- an error while the page changes its own picture
            SAVE[m.key] = "0"
            Q = open_page()
            local real = colorf
            colorf = function(r, ...) if r == 0.62 then error("injected picture fault") end return real(r, ...) end
            local ran, err = pcall(tap, row_parts((find_row(Q, m))).button)
            colorf = real
            local said = false
            for _, l in ipairs(children_of(Q.page)) do said = said or kind_of(l) == "Text" and text_of(l) == "Mods page had an error and may not work fully." end
            check(ran and said and aodd_mod_on(m.name), "an error in the picture of the page: the switch is set, the page tells it: " .. tostring(err))
            aodd_back(); clear()
        end
    end
end

-- every label drawable in every language, nothing dropped -------------------------------------------------------------
local function page_texts(lang)
    E.m_language = lang
    local Q = open_page()
    local out = {}
    for ti, t in ipairs(Q.tabs) do
        tap(t.inactive)
        for _, a in ipairs(all_nodes(Q.layer)) do
            if kind_of(a) == "Text" and localized_id(a) == nil then
                table.insert(out, {style = raw(a).style, text = text_of(a)})
            end
        end
    end
    local _, plate_label = mods_plate(Q.window)
    table.insert(out, {style = raw(plate_label).style, text = text_of(plate_label)})
    aodd_back()
    E.m_language = "en"
    return out
end
local en = page_texts("en")
local stars = {}
for _, x in ipairs(en) do
    if string.find(x.text, "*", 1, true) then table.insert(stars, x.text) end
end
check(#stars == 0, "no page text has a * (not in the Debug Font set): " .. table.concat(stars, " | "))
for _, lang in ipairs(LANGS) do
    local got = page_texts(lang)
    local ok, first = #got == #en, nil
    for i, x in ipairs(got) do
        local set = GLYPH_SETS[lang][x.style]
        local fit, c = fits(x.text or "", set or "")
        if set == nil or not fit or (en[i] and x.text ~= en[i].text) then
            ok = false
            first = first or string.format("%q in %s (%s)", tostring(x.text), tostring(x.style), set == nil and "no such style" or (c and ("lacks " .. c) or "text changed"))
        end
    end
    check(ok, lang .. ": every label drawable, nothing dropped (" .. #got .. " labels), first: " .. tostring(first))
end
-- the tab names look alike in each language: serif (Georgia Bold) in the Latin languages, else all Debug Font
for lang, want in pairs({en = "GGGG", fr = "GGGG", de = "GGGG", it = "GGGG", pt = "GGGG", es = "GGGG", ko = "DDDD", ja = "DDDD",
                         zh = "DDDD"}) do
    E.m_language = lang
    local Q, got = open_page(), ""
    for _, t in ipairs(Q.tabs) do
        got = got .. (({["Georgia Bold"] = "G", ["Debug Font"] = "D"})[raw(t.label).style] or "?")
    end
    check(got == want, lang .. ": tab styles " .. got .. ", expected " .. want)
    aodd_back()
    E.m_language = "en"
end
do
    E.m_language = "ko"
    local w = options_window(); open_options(w)
    local _, t = mods_plate(w)
    check(raw(t).style == "Debug Font", "ko: MODS plate label in Debug Font")
    E.m_language = "en"
end

print(string.format("%d checks, %d failed (%s; %d switches toggled)", checks, fails, HARNESS_LABEL, toggled))

-- The dump (run_harness.py --dump OUT.json): the page's actor tree once per tab, for a renderer (e.g. Pillow).
-- {world_size = [w, h], language, build, tabs = [{name, tree}]}; tree = node of the full-screen layer:
--   kind        Window, Button, Text, ScrollView, Scrollbar
--   texture     "?://texture/..." (the game path; scroll_region's path is misspelled in 1.1.1 and draws nothing:
--               the region is its colour only), texture_size [w, h] from assets.lua (nil when not in assets.lua)
--   size [w, h] (Text: an estimate), anchor [child point, parent point, [x, y, z]] (child point on parent point plus
--   the offset; Anchor_C/L/R/T/B/TL/TR/BL/BR), location [x, y, z] (used without an anchor: offset of the centre),
--   world [x, y, z] the centre in menu world units (y up, origin the screen centre; the mock's layout, z summed),
--   color, drawn_color [r, g, b, a] (drawn = own times parent's unless force_color), force_color, hidden (not drawn:
--   hidden, or it or an actor above it hidden_recursive), receive_input,
--   text, localized_id (an lstring the game translates, e.g. options_back), style, options {height, max_width,
--   wrapping, max_lines, align (0 left, 1 centre, 2 right)}, shadow (drop shadow 2, -2 in black),
--   ScrollView: content_size, scroll_percent and clip = true (children are clipped to the view's rectangle);
--   children [...] in spawn order (later children are drawn above earlier ones at equal z).
local function vec(v) if v == nil then return nil end if v.z then return {v.x, v.y, v.z} end return {v.x, v.y} end
local function col(c) return {c.r, c.g, c.b, c.a} end
local texture_size = {}
for _, t in pairs(A.textures) do texture_size["?://" .. t.path] = t.size end
local function node(a)
    local d = raw(a)
    local n = {kind = kind_of(a), size = vec(kind_of(a) == "Text" and a.size or d.size), location = vec(d.location),
               world = vec(world_location(a)), color = col(d.color), drawn_color = col(drawn_color(a)),
               force_color = d.force_color, hidden = not_drawn(a), receive_input = d.receive_input, children = {}}
    if d.texture then n.texture = d.texture; n.texture_size = vec(texture_size[d.texture]) end
    if d.anchor then n.anchor = {d.anchor[1], d.anchor[2], vec(d.anchor[3])} end
    if kind_of(a) == "Text" then
        n.text, n.localized_id, n.style = text_of(a), localized_id(a), d.style
        local o = d.options or {}
        n.options = {height = o.height, max_width = o.max_width, wrapping = o.wrapping, max_lines = o.max_lines, align = o.align}
        n.shadow = d.fx ~= nil and d.fx.drop_shadow == true
    end
    if kind_of(a) == "ScrollView" then
        n.content_size, n.scroll_percent, n.clip = vec(d.content_size), d.scroll or 0, true
    end
    for _, c in ipairs(children_of(a)) do
        if not is_destroyed(c) then table.insert(n.children, node(c)) end
    end
    return n
end
function make_dump(lang)
    E.m_language = lang or "en"
    local Q = open_page()
    local out = {world_size = vec(world), language = E.m_language, version = AODD_MODS.version or "", build = AODD_MODS.build or "", tabs = {}}
    for ti, t in ipairs(Q.tabs) do
        tap(t.inactive)
        table.insert(out.tabs, {name = TABS[ti], tree = node(Q.layer)})
    end
    aodd_back()
    E.m_language = "en"
    return out
end

return fails == 0
