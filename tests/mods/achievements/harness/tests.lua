-- Fake-event tests of the offline-achievements tracker (patched achievements.lua) and its list screen.
-- Run by run_harness.py after mocks.lua and the game modules. Not game code.

local A = achievements
local fails, passes = 0, 0
local function check(cond, what)
    if cond then passes = passes + 1 else fails = fails + 1; print("FAIL " .. what) end
end
function chunks_category(n)
    if engine.instance.chunks.spells[n] then return "spells" end
    return "units"
end
local function unlocked(id) return tonumber(SAVE["aodd_ach_" .. id] or "0") == 100 end
local function reset()
    for k in pairs(SAVE) do SAVE[k] = nil end
    USER.gold, USER.wave, USER.levels, USER.locked = 0, 1, {}, {}
    ROOT.owned = {}
end

-- open and close the achievements list once (showScreen runs the catch-up)
function open_list_once()
    local menu = new_test_actor("Window"); menu.game = new_test_actor("Game"); menu.game.lua = {}
    A.showScreen(menu)
    A.closeScreen()
end

-- a battle: a game whose lua has a main game window
local function new_battle()
    local game = new_test_actor("Game")
    local window = new_test_actor("Window")
    window.lua = { m_asset_group = nil }
    game.lua = { m_game_window = window }
    return game, window
end
local function toasts_in(window)
    local n = 0
    for _,c in ipairs(window.children) do if c.texture == "texture/UI/game/tutorial_box" then n = n + 1 end end
    return n
end
-- the sounds of toasts so far: upgrade_05 in a battle, upgrade_01 in the upgrade screen
local function toast_sounds(name)
    local n = 0
    for _,s in ipairs(LOG.sounds) do
        if s == "sound/ui/upgrade_05" or s == "sound/ui/upgrade_01" then
            if name == nil or s == "sound/ui/" .. name then n = n + 1 end
        end
    end
    return n
end
local function toast_name(window, i)
    local k = 0
    for _,c in ipairs(window.children) do
        if c.texture == "texture/UI/game/tutorial_box" then
            k = k + 1
            if k == i then
                for _,t in ipairs(c.children) do
                    if t.kind == "Text" and t.text.args[1] ~= "Achievement unlocked" then return t.text.args[1] end
                end
            end
        end
    end
end

-- 1. waves 1 and 2 are not tracked
reset()
do
    local game, window = new_battle()
    A.waveStarted(game, 2)
    for i = 1, 60 do A.unitDied("sword_skeleton", GameObject.TEAM_ENEMY, 2000, "") end
    check(SAVE["ach_bone_crusher"] == nil, "wave 2 kills are not counted")
    A.waveEnded(2, true)
end

-- 2. kills unlock Bone Crusher at the 50th skeleton, with one toast in the battle window
reset()
USER.wave = 3
do
    local game, window = new_battle()
    A.waveStarted(game, 3)
    for i = 1, 49 do A.unitDied("sword_skeleton", GameObject.TEAM_ENEMY, 2000, "") end
    check(not unlocked("ach_bone_crusher"), "49 skeletons: still locked")
    check(SAVE["aodd_ach_ach_bone_crusher"] == "98", "49 skeletons: progress 98")
    A.unitDied("crossbow_skeleton", GameObject.TEAM_ENEMY, 2000, "")
    check(unlocked("ach_bone_crusher"), "50 skeletons: Bone Crusher unlocked")
    check(toasts_in(window) == 1 and toast_name(window, 1) == "Bone Crusher", "one toast named Bone Crusher")
    A.unitDied("sword_skeleton", GameObject.TEAM_ENEMY, 2000, "")
    check(toasts_in(window) == 1, "no second toast after unlocking")
    -- the toast's actions run without errors and play the battle's toast sound once
    for _,c in ipairs(window.children) do runActions(c) end
    check(toast_sounds() == 1 and toast_sounds("upgrade_05") == 1, "a toast in a battle plays the louder upgrade_05, once")
    check(window.lua.aodd_toasts == 0, "toast queue empties")

    -- 3. a won wave with only archers, nobody in the courtyard, Ash idle
    A.unitSpawned("archer", GameObject.TEAM_ALLY)
    A.unitSpawned("archer", GameObject.TEAM_ALLY)
    A.waveEnded(3, true)
    check(unlocked("ach_bend_my_bow"), "only archers: I'll Bend My Bow")
    check(not unlocked("ach_tank_n_spank"), "only archers: not Tank 'N Spank")
    check(unlocked("ach_defend_the_castle"), "no enemy in the courtyard: Defend the Castle")
    check(unlocked("ach_stay_with_the_book"), "Ash did not attack: Stay with the Book")
    check(not unlocked("ach_one_man_show"), "allies spawned: not One Man Show")
    check(toasts_in(window) == 4, "three more toasts queued (4 in total)")
    -- the battle is already over for the tracker when these show: still the battle's sound, once each
    LOG.sounds = {}
    for _,c in ipairs(window.children) do if not c.destroyed then runActions(c) end end
    check(toast_sounds() == 3 and toast_sounds("upgrade_05") == 3, "victory toasts play the louder sound, once each")
    local s = SAVE["ach_whos_with_me"]
    check(s == "archer", "Who's with me list keeps archer")
end

-- 4. full upgrades and Shop Smart (distinct types only)
reset()
do
    local all = {"peasant","swordsman","spearman","archer","arthur","wiseman","armored_guard","horseman","henry","necronomicon","inner_wall_archer","catapults","smithy","the_pit","vortex","arrow_volley","magic_words","catapults_spell","deathcoaster_spell"}
    -- upgrade, downgrade and upgrade again the first type: must count once
    USER.levels.peasant = MAX_LEVEL; A.typeUpgraded("units", "peasant")
    USER.levels.peasant = MAX_LEVEL - 1; A.typeUpgraded("units", "peasant")
    USER.levels.peasant = MAX_LEVEL; A.typeUpgraded("units", "peasant")
    check(unlocked("ach_it_goes_to_eleven"), "peasant full: It Goes to Eleven")
    check(SAVE["aodd_ach_ach_shop_smart"] == "5", "Shop Smart 1 of 19 = 5%")
    for i = 2, #all - 1 do
        local n = all[i]
        USER.levels[n] = max_level(n)
        A.typeUpgraded(chunks_category(n), n)
    end
    check(not unlocked("ach_shop_smart"), "18 of 19: Shop Smart locked")
    USER.levels[all[#all]] = max_level(all[#all])
    A.typeUpgraded("spells", all[#all])
    check(unlocked("ach_hello_21st_centry"), "deathcoaster spell full")
    check(unlocked("ach_shop_smart"), "19 of 19: Shop Smart")
    -- no battle and no upgrade screen: the toasts wait
    local game, window = new_battle()
    USER.wave = 3
    A.waveStarted(game, 3)
    check(toasts_in(window) == 20, "20 pending toasts (19 full upgrades + Shop Smart) shown at the next battle: " .. toasts_in(window))
    A.waveQuit(3)
end

-- 5. upgrade screen hosts the toast
reset()
do
    local top = new_test_actor("Game")
    local mw = new_test_actor("Window")
    mw.lua = {}
    top.lua = { m_main_window = mw }
    ROOT.owned = { top }
    USER.gold = 6000
    A.goldChanged()
    check(unlocked("ach_materialistic") and not unlocked("ach_hoarder"), "6000 gold: Materialistic only")
    check(toasts_in(mw) == 1, "toast on the upgrade screen window")
    LOG.sounds = {}
    for _,c in ipairs(mw.children) do runActions(c) end
    check(toast_sounds() == 1 and toast_sounds("upgrade_01") == 1, "a toast in the upgrade screen plays the unlock sound, once")
end

-- 6. retroactive catch-up when the list opens: silent unlocks from the save
reset()
do
    USER.wave = 31; USER.gold = 12000
    SAVE["ach_bone_saw"] = "100"; SAVE["ach_skull_crusher"] = "40"
    SAVE["ach_brute_force"] = "20" -- last wave with a spell: 20, 30 completed -> streak 10
    SAVE["ach_whos_with_me"] = "archer;peasant"
    local menu = new_test_actor("Window")
    local game = new_test_actor("Game"); game.lua = {}
    menu.game = game
    LOG.sounds = {}
    A.showScreen(menu)
    check(unlocked("ach_gonna_be_a_long_night"), "30 waves done: Long Night")
    check(not unlocked("ach_he_who_is_prophesized"), "30 waves: not all 50")
    check(SAVE["aodd_ach_ach_he_who_is_prophesized"] == "60", "30 of 50 = 60%")
    check(unlocked("ach_materialistic") and unlocked("ach_hoarder") and not unlocked("ach_avaricious"), "12000 gold")
    check(unlocked("ach_bone_saw") and not unlocked("ach_skull_crusher"), "counters from the save")
    check(unlocked("ach_brute_force"), "streak of 10 waves without spells")
    check(SAVE["aodd_ach_ach_whos_with_me"] == "18", "2 of 11 units = 18%")
    local screen = menu.children[1]
    check(screen ~= nil and screen.lua ~= nil and screen.lua.m_page == 1, "list screen open on page 1")
    check(screen.location.z == 450.0, "list above the main menu buttons")
    -- every page builds, Prev and Next wrap
    local popup = screen.lua.m_popup
    local prev, nxt
    for _,c in ipairs(popup.children) do
        if c.kind == "Button" and c.children[1] and c.children[1].text then
            if c.children[1].text.args[1] == "Prev" then prev = c elseif c.children[1].text.args[1] == "Next" then nxt = c end
        end
    end
    check(prev ~= nil and nxt ~= nil, "Prev and Next buttons")
    for i = 1, 9 do nxt.on_release() end
    check(screen.lua.m_page == 1, "9 x Next wraps back to page 1")
    prev.on_release()
    check(screen.lua.m_page == 9, "Prev from page 1 goes to page 9")
    local rows = 0
    for _,r in ipairs(screen.lua.m_page_window.children) do for _,c in ipairs(r.children) do if c.texture == "texture/UI/menu/achievements_button" then rows = rows + 1 end end end
    check(rows == 4, "last page has 4 rows (52 = 8 x 6 + 4)")
    check(A.closeScreen() == true and A.closeScreen() == true, "closeScreen closes, and takes the echo of the same press of Back")
    for _, a in ipairs(menu.actions) do if a.kind == "lua" then a.fn(menu) end end
    check(A.closeScreen() == false, "after the pause Back is not for the list")
    -- no toast for catch-up unlocks
    check(toast_sounds() == 0, "catch-up is silent")
end

-- 6b. the three kinds of a row: "Done" with the check mark, "n of m" over a bar of that share, "Not yet"
reset()
do
    local function open_rows(saved)
        reset()
        USER.wave = 1; SAVE["ach_skull_crusher"] = saved
        local menu = new_test_actor("Window"); menu.game = new_test_actor("Game"); menu.game.lua = {}
        A.showScreen(menu)
        local screen, rows = menu.children[1], {}
        for p = 1, 9 do
            screen.lua.m_page = p; screen.lua:buildPage()
            for _,r in ipairs(screen.lua.m_page_window.children) do
                local words, marks, bar = {}, 0, nil
                for _,c in ipairs(r.children) do
                    if c.text then table.insert(words, c.text.args[1]) end
                    if c.texture == "texture/UI/menu/options/check" then marks = marks + 1 end
                    if c.texture == nil and c.kind == "Window" and c.size.x == 70 then bar = c end
                end
                if #words == 3 then rows[words[1]] = {status = words[3], marks = marks, bar = bar} end
            end
        end
        A.closeScreen()
        return rows
    end
    for _, case in ipairs({{"0", "0 of 100", 0}, {"1", "1 of 100", 0.7}, {"99", "99 of 100", 69.3}, {"100", "Done"}}) do
        local rows, n = open_rows(case[1]), 0
        for name, r in pairs(rows) do
            n = n + 1
            local have, need = string.match(r.status, "^(%d+) of (%d+)$")
            local full = r.bar and r.bar.children[1]
            if have then
                check(r.marks == 0 and r.bar ~= nil and (tonumber(have) == 0) == (full == nil), "counted " .. name .. ": a bar, nothing in it at 0")
                check(full == nil or (full.force_color and full.size.x > 0 and full.size.x < 70), "counted " .. name .. ": the bar ends inside its field")
            else
                check(r.bar == nil and r.marks == (r.status == "Done" and 1 or 0) and (r.status == "Done" or r.status == "Not yet"), name .. ": " .. r.status)
            end
        end
        local r = rows["Skull Crusher"]
        check(n == 52 and r.status == case[2], "Skull Crusher with " .. case[1] .. ": " .. r.status)
        local full = r.bar and r.bar.children[1]
        check(r.bar == nil and case[3] == nil or r.bar ~= nil and math.abs((full and full.size.x or 0) - case[3]) < 0.001, "the bar of " .. case[2])
        check(rows["One Man Show"].status == "Not yet", "not counted and not done: Not yet")
    end
end

-- 7. every language of styles.tsv (LANG_GLYPHS, set by run_harness.py) plus an unknown one: every
-- label of the list (all 9 pages) and of the toasts uses only characters its style has in that language
local function scan(lang)
    local glyphs = LANG_GLYPHS[lang] or {}
    local bad, texts = {}, 0
    for _,a in ipairs(ALL_ACTORS) do
        if a.kind == "Text" and a.text and a.text.args[1] then
            texts = texts + 1
            local s = tostring(a.text.args[1])
            local set = glyphs[a.style]
            if lang == "xx" then set = LANG_GLYPHS["en"]["Debug Font"] end
            if set == nil then
                bad[#bad + 1] = a.style .. ": no such style"
            else
                for ch in s:gmatch("[%z\1-\127\194-\244][\128-\191]*") do
                    if ch ~= " " and not set:find(ch, 1, true) then bad[#bad + 1] = a.style .. ": " .. s; break end
                end
            end
        end
    end
    return bad, texts
end

local langs = {}
for lang in pairs(LANG_GLYPHS) do table.insert(langs, lang) end
table.sort(langs)
table.insert(langs, "xx") -- a device language the game has no styles for
local fallbacks = {}
for _,lang in ipairs(langs) do
    reset()
    engine.instance.m_language = lang
    for i = #ALL_ACTORS, 1, -1 do ALL_ACTORS[i] = nil end
    -- toasts: 19 full upgrades, Shop Smart and the gold ones, live in a battle
    local game, window = new_battle()
    USER.wave = 3
    A.waveStarted(game, 3)
    USER.gold = 60000; A.goldChanged()
    for n,_ in pairs(engine.instance.chunks.units) do USER.levels[n] = max_level(n); A.typeUpgraded("units", n) end
    for _,n in ipairs({"vortex","arrow_volley","magic_words","catapults_spell","deathcoaster_spell"}) do USER.levels[n] = max_level(n); A.typeUpgraded("spells", n) end
    A.waveQuit(3)
    -- the list, every page
    local menu = new_test_actor("Window"); menu.game = new_test_actor("Game"); menu.game.lua = {}
    A.showScreen(menu)
    local screen = menu.children[1]
    for p = 1, 9 do screen.lua.m_page = p; screen.lua:buildPage() end
    A.closeScreen()
    local bad, texts = scan(lang)
    for _,b in ipairs(bad) do print("  [" .. lang .. "] glyph missing: " .. b) end
    check(#bad == 0 and texts > 200, lang .. ": all " .. texts .. " labels drawable")
    local shown = {}
    for _,a in ipairs(ALL_ACTORS) do if a.kind == "Text" and a.text then shown[tostring(a.text.args[1])] = true end end
    for _,name in ipairs({"It's Gonna Be a Long Night", "Tank 'N Spank", "SWOOORD BOOOOY!", "I'll Bend My Bow", "Poor Man's Army", "It's a Miracle!", "Who's with me!?"}) do
        check(shown[name], lang .. ": the name " .. name .. " with every sign")
    end
    local n = 0
    for _,a in ipairs(ALL_ACTORS) do if a.kind == "Text" and a.style == "Debug Font" then n = n + 1 end end
    fallbacks[#fallbacks + 1] = lang .. " " .. n
end

-- 7b. German: every text of ours but the names is German, whole and in the wanted style, also one that somebody adds later
do
    local function texts_of(lang)
        reset()
        engine.instance.m_language = lang
        for i = #ALL_ACTORS, 1, -1 do ALL_ACTORS[i] = nil end
        local game = new_battle()
        USER.wave = 3
        A.waveStarted(game, 3)
        USER.gold = 60000; A.goldChanged()
        A.waveQuit(3)
        local menu = new_test_actor("Window"); menu.game = new_test_actor("Game"); menu.game.lua = {}
        A.showScreen(menu)
        local screen = menu.children[1]
        for p = 1, 9 do screen.lua.m_page = p; screen.lua:buildPage() end
        A.closeScreen()
        local out = {}
        for _, a in ipairs(ALL_ACTORS) do
            if a.kind == "Text" and a.text and a.text.args[1] then out[#out + 1] = {text = tostring(a.text.args[1]), style = a.style, height = a.options.height} end
        end
        return out
    end
    local en, de = texts_of("en"), texts_of("de")
    local names, same, toast = 0, {}, false
    for i, x in ipairs(en) do
        local g = de[i] or {}
        local name = x.height == 13.5 or x.height == 15 -- the names, in the list and in the message
        if name then names = names + 1
        elseif g.text == x.text or g.style ~= x.style then same[#same + 1] = x.text .. " / " .. tostring(g.text) .. " in " .. tostring(g.style) end
        toast = toast or g.text == "Erfolg freigeschaltet"
    end
    check(#en == #de and #same == 0 and names >= 53, "German: every text but the names: " .. table.concat(same, "; "))
    check(toast, "German: the achievement message")
    engine.instance.m_language = "en"
end
print("  Debug Font fallbacks per language: " .. table.concat(fallbacks, ", "))
engine.instance.m_language = "en"

-- 8. the Mods page switch covers only the toasts: off = unlocks saved and listed, no toast, no sound,
-- and an unlock made while off is not toasted later; pending toasts are dropped when it is off
reset()
USER.wave = 3
do
    MOD_ON["offline-achievements"] = false
    LOG.sounds = {}
    local game, window = new_battle()
    A.waveStarted(game, 3)
    for i = 1, 50 do A.unitDied("sword_skeleton", GameObject.TEAM_ENEMY, 2000, "") end
    check(unlocked("ach_bone_crusher"), "switch off: Bone Crusher still unlocked and saved")
    check(toasts_in(window) == 0, "switch off: no toast in the battle")
    for _,c in ipairs(window.children) do runActions(c) end
    check(toast_sounds() == 0, "switch off: no toast sound")
    A.waveQuit(3)
    -- an unlock in the menus while off, then the switch on and a battle: not toasted later
    USER.gold = 6000; A.goldChanged()
    check(unlocked("ach_materialistic"), "switch off: Materialistic saved from the menus")
    MOD_ON["offline-achievements"] = true
    local game2, window2 = new_battle()
    A.waveStarted(game2, 3)
    check(toasts_in(window2) == 0, "unlocks made while off are not toasted later")
    A.waveQuit(3)
    -- a toast pending from the menus (on), then switched off before the battle: dropped for good
    USER.gold = 12000; A.goldChanged()
    MOD_ON["offline-achievements"] = false
    local game3, window3 = new_battle()
    A.waveStarted(game3, 3)
    check(toasts_in(window3) == 0, "pending toast dropped while off")
    A.waveQuit(3)
    MOD_ON["offline-achievements"] = true
    local game4, window4 = new_battle()
    A.waveStarted(game4, 3)
    check(toasts_in(window4) == 0, "dropped toast stays dropped after switching on")
    -- on again: a new unlock toasts as before, with its sound
    USER.gold = 60000; A.goldChanged()
    check(toasts_in(window4) == 1 and toast_name(window4, 1) == "Avaricious", "switch on: new unlock toasted")
    for _,c in ipairs(window4.children) do runActions(c) end
    check(toast_sounds() == 1, "switch on: the toast sound plays once")
    A.waveQuit(3)
    -- the list works while off and shows the unlocks
    MOD_ON["offline-achievements"] = false
    local menu = new_test_actor("Window"); menu.game = new_test_actor("Game"); menu.game.lua = {}
    A.showScreen(menu)
    local screen = menu.children[1]
    check(screen ~= nil and screen.lua ~= nil and screen.lua.m_page == 1, "switch off: list still opens")
    A.closeScreen()
    MOD_ON["offline-achievements"] = true
end

-- helpers for the toast timeline (mocks.lua runActions: a fake clock per actor)
local function live_toasts(window)
    local list = {}
    for _,c in ipairs(window.children) do
        if c.texture == "texture/UI/game/tutorial_box" and not c.destroyed then table.insert(list, c) end
    end
    return list
end
local function shown_interval(box) -- seconds from the spawn: shown (hidden_recursive false) until hidden again
    local from, to
    for _,e in ipairs(box.timeline) do
        if e.kind == "lua" and e.hidden == false and from == nil then from = e.t
        elseif e.kind == "lua" and e.hidden == true and from ~= nil then to = e.t end
    end
    return from, to
end

-- 9. a throw in mod code never escapes the game's callbacks
reset()
USER.wave = 3
do
    -- the toast switch throws (as if the Mods core were missing): the kill is still handled, the unlock saved
    local real_mod_on = aodd_mod_on
    aodd_mod_on = function() error("no Mods core") end
    local game = new_battle()
    A.waveStarted(game, 3)
    local ok = true
    for i = 1, 50 do ok = pcall(A.unitDied, "sword_skeleton", GameObject.TEAM_ENEMY, 2000, "") and ok end
    aodd_mod_on = real_mod_on
    check(ok, "a throwing toast switch does not escape unitDied")
    check(unlocked("ach_bone_crusher"), "a throwing toast switch: the unlock is still saved")
    A.waveQuit(3)

    -- a stale battle whose lua throws when read: the toast host is inside the toast's pcall, so the
    -- full upgrade still updates Shop Smart and typeUpgraded returns normally
    reset()
    USER.wave = 3
    local stale = new_test_actor("Game")
    stale.lua = setmetatable({}, { __index = function() error("stale game") end })
    A.waveStarted(stale, 3)
    USER.levels.peasant = MAX_LEVEL
    ok = pcall(A.typeUpgraded, "units", "peasant")
    check(ok, "a throwing toast host does not escape typeUpgraded")
    check(unlocked("ach_it_goes_to_eleven"), "a throwing toast host: the full upgrade is saved")
    check(SAVE["aodd_ach_ach_shop_smart"] == "5", "a throwing toast host: Shop Smart still counts it")
    A.waveQuit(3)

    -- the Back key: a throwing closeScreen falls back to the game's own exit prompt
    local real_close = A.closeScreen
    A.closeScreen = function() error("broken list") end
    LOG.exits = 0
    ok = pcall(MAINMENU.LuaMainMenuGame.onInputEvents, MAINMENU.LuaMainMenuGame, nil, new_input_events({ { type = AndroidEvent.AndroidEvent_BackButton } }))
    A.closeScreen = real_close
    check(ok, "a throwing closeScreen does not escape the Back handler")
    check(LOG.exits == 1, "a throwing closeScreen: Back still shows the exit prompt")
end

-- 10. the main menu hooks: the trophy button opens the list, Back closes it first, then exits as before
reset()
do
    local function new_menu()
        local window = new_test_actor("Window")
        window.game = new_test_actor("Game"); window.game.lua = {}
        TROPHY_BLOCK(window)
        local button
        for _,c in ipairs(window.children) do
            if c.kind == "Button" and c.texture == "texture/UI/menu/achievements_button" then button = c end
        end
        return window, button
    end
    local function back()
        MAINMENU.LuaMainMenuGame:onInputEvents(nil, new_input_events({ { type = AndroidEvent.AndroidEvent_BackButton } }))
    end
    local function list_open(window)
        for _,c in ipairs(window.children) do
            if c.lua ~= nil and c.lua.m_page ~= nil and not c.destroyed then return true end
        end
        return false
    end
    LOG.exits = 0
    local window, button = new_menu()
    check(button ~= nil, "trophy button on the main menu")
    button.on_release(button)
    check(list_open(window), "trophy button opens the list")
    MAINMENU.LuaMainMenuGame:onInputEvents(nil, new_input_events({ { type = 99 } }))
    check(LOG.exits == 0, "another key does nothing")
    back()
    check(LOG.exits == 0, "Back with the list open closes the list, no exit prompt")
    back()
    check(LOG.exits == 0, "the second half of the same press shows no exit prompt")
    for _, a in ipairs(window.actions) do if a.kind == "lua" and a.a == 0.45 then a.fn(window) end end
    back()
    check(LOG.exits == 1, "Back with the list closed shows the exit prompt")
    -- a list left open by an old menu (the menu was replaced): the new menu forgets it
    button.on_release(button)
    local window2, button2 = new_menu()
    button2.on_release(button2)
    check(list_open(window2), "a new main menu opens its own list")
    A.closeScreen()
end

-- 11. a toast whose build fails leaves no queue delay and no open resource group
reset()
USER.wave = 3
do
    local game, window = new_battle()
    window.lua.m_asset_group = "battle textures"
    A.waveStarted(game, 3)
    LOG.groups = 0
    local icon = assets.textures.achievements_button
    assets.textures.achievements_button = nil -- the toast's icon fails to build
    USER.gold = 6000
    local ok = pcall(A.goldChanged)
    assets.textures.achievements_button = icon
    check(ok and unlocked("ach_materialistic"), "failed toast: unlock saved, goldChanged returns")
    check(LOG.groups == 0, "failed toast: the resource group is removed again")
    check((window.lua.aodd_toasts or 0) == 0, "failed toast: the queue counter is not raised")
    check(#live_toasts(window) == 0, "failed toast: no half-built box left")
    USER.gold = 12000; A.goldChanged()
    local boxes = live_toasts(window)
    check(#boxes == 1, "next toast after a failed one")
    if boxes[1] then runActions(boxes[1]) end
    local from = boxes[1] and shown_interval(boxes[1])
    check(from == 0, "next toast after a failed one shows at once (no leaked delay)")
    check(LOG.groups == 0, "resource groups balanced after a good toast")
    A.waveQuit(3)
end

-- 12. toasts that unlock together play one after the other on the fake clock (a late unlock may
-- still overlap the queue by design; not tested); pending toasts of a reset save are dropped
reset()
USER.wave = 3
do
    local game, window = new_battle()
    A.waveStarted(game, 3)
    USER.gold = 60000; A.goldChanged()
    local boxes = live_toasts(window)
    check(#boxes == 3, "60000 gold: three toasts")
    local spans = {}
    for _,b in ipairs(boxes) do
        runActions(b)
        local from, to = shown_interval(b)
        table.insert(spans, {from = from, to = to, alpha = b.alpha})
    end
    table.sort(spans, function(x, y) return (x.from or -1) < (y.from or -1) end)
    local ordered = #spans == 3
    for i,sp in ipairs(spans) do
        ordered = ordered and sp.from ~= nil and sp.to ~= nil and sp.to > sp.from and sp.alpha == 0.0
        if i > 1 then ordered = ordered and spans[i - 1].to <= sp.from + 1e-6 end
    end
    check(ordered, "three toasts at once: shown one after the other, faded out")
    check(spans[2] and math.abs(spans[2].from - 3.65) < 1e-6 and math.abs(spans[3].from - 7.3) < 1e-6, "toast slots every 3.65 s")
    check(window.lua.aodd_toasts == 0, "queue counter back to 0")
    A.waveQuit(3)

    -- an unlock in the menus waits for the next battle; Reset Game clears the save first: no toast
    reset()
    USER.gold = 6000; A.goldChanged()
    check(unlocked("ach_materialistic"), "menu unlock saved, toast pending")
    for k in pairs(SAVE) do SAVE[k] = nil end -- UserData:reset()
    USER.gold = 0
    local game2, window2 = new_battle()
    USER.wave = 3
    A.waveStarted(game2, 3)
    check(toasts_in(window2) == 0, "pending toast of a reset save is dropped")
    A.waveQuit(3)
    -- without a reset the pending toast still shows
    USER.gold = 6000; A.goldChanged()
    local game3, window3 = new_battle()
    A.waveStarted(game3, 3)
    check(toasts_in(window3) == 1, "pending toast shows at the next battle")
    A.waveQuit(3)
end

-- 13. a type with fewer levels (the_pit: 1, as units.lua) is full at its own top level (hasNextLevel as load.lua)
reset()
do
    USER.levels.the_pit = max_level("the_pit")
    A.typeUpgraded("units", "the_pit")
    check(unlocked("ach_isnt_the_pit_wonderful"), "the_pit at its one and last level: full upgrade")
    USER.levels.peasant = max_level("peasant") - 1
    A.typeUpgraded("units", "peasant")
    check(not unlocked("ach_it_goes_to_eleven"), "peasant one level below its top: not full")
end

-- 13b. a castle item not bought yet is not upgraded (device FAIL ACH8 on 9a3cfb: after Reset Game, "Isn't the Pit
-- Wonderful?" was unlocked, Shop Smart 1 of 19): the engine reports level 1 for a type the save does not hold, and
-- the pit has one level, so only getLocked tells "not bought"; castlecell.lua buys by setLocked(false) first
reset()
do
    USER.wave = 36 -- the pit is on sale from wave 35
    for _,n in ipairs({"the_pit","inner_wall_archer","catapults"}) do USER.levels[n] = 1; USER.locked[n] = true end
    open_list_once()
    check(not unlocked("ach_isnt_the_pit_wonderful"), "a fresh save: the locked pit is not a full upgrade (catch-up)")
    check(SAVE["aodd_ach_ach_shop_smart"] == nil or SAVE["aodd_ach_ach_shop_smart"] == "0",
          "a fresh save: Shop Smart 0 of 19, got " .. tostring(SAVE["aodd_ach_ach_shop_smart"]))
    A.typeUpgraded("units", "the_pit")
    check(not unlocked("ach_isnt_the_pit_wonderful"), "the locked pit is not a full upgrade (typeUpgraded)")
    USER.locked.the_pit = false -- bought (castlecell.lua purchase)
    A.typeUpgraded("units", "the_pit")
    check(unlocked("ach_isnt_the_pit_wonderful"), "the pit bought: full upgrade")
end

-- 14. waves set by cheats never unlock wave achievements: the wave
-- achievements count aodd_max_won_wave, the highest wave won in play (seeded once from the save), not the stored
-- wave that the DEBUG "Endless Wave" and "+" buttons and demo-start set
local function open_list()
    local menu = new_test_actor("Window"); menu.game = new_test_actor("Game"); menu.game.lua = {}
    A.showScreen(menu)
    A.closeScreen()
end
reset()
do
    USER.wave = 10 -- a clean save: waves 1-9 won
    SAVE["ach_brute_force"] = "8"; SAVE["ach_protect_the_book"] = "8" -- a spell and book damage in wave 8
    A.forgetScreen() -- the first main menu seeds the value once
    check(SAVE["aodd_max_won_wave"] == "9", "first main menu seeds the won waves from the save: 9")
    USER.wave = 51 -- DEBUG "Endless Wave": setCurrentWave(51) without play
    open_list()
    check(not unlocked("ach_gonna_be_a_long_night"), "cheat wave 51, list opened: no Long Night")
    check(SAVE["aodd_ach_ach_he_who_is_prophesized"] == "18", "cheat wave 51, list opened: all 50 at 9 of 50 = 18%")
    check(not unlocked("ach_brute_force") and not unlocked("ach_protect_the_book"), "cheat wave 51, list opened: no streak unlock")
    local game = new_battle()
    A.waveStarted(game, 51)
    check(not unlocked("ach_gonna_be_a_long_night"), "cheat wave 51, wave start: no Long Night")
    A.waveEnded(51, true) -- an endless wave won after the cheat is not wave 50
    check(not unlocked("ach_he_who_is_prophesized") and not unlocked("ach_gonna_be_a_long_night"), "endless wave won after the cheat: no wave achievement")
    check(not unlocked("ach_brute_force") and not unlocked("ach_protect_the_book"), "endless wave won after the cheat: no streak unlock (51 - 8)")
    check(SAVE["aodd_max_won_wave"] == "9", "endless wave won after the cheat: won waves stay 9")
    USER.wave = 20 -- demo-start: wave 20 without play
    open_list()
    check(SAVE["aodd_max_won_wave"] == "9" and SAVE["aodd_ach_ach_he_who_is_prophesized"] == "18", "demo-start wave 20: won waves stay 9")
    -- a wave reached by the "+" button and then won in play counts, as in Backflip's own tracker
    USER.wave = 25
    game = new_battle()
    A.waveStarted(game, 25)
    A.waveEnded(25, true)
    check(SAVE["aodd_max_won_wave"] == "25", "wave 25 won in play: won waves 25")
    check(unlocked("ach_gonna_be_a_long_night"), "wave 25 won in play: Long Night")
    check(SAVE["aodd_ach_ach_he_who_is_prophesized"] == "50", "wave 25 won in play: all 50 at 50%")
    A.waveEnded(24, false) -- a lost wave never raises it
    check(SAVE["aodd_max_won_wave"] == "25", "a lost wave does not raise the won waves")
    A.waveEnded(2, true) -- waves 1-2 are not tracked by Backflip, but a win still never lowers the value
    check(SAVE["aodd_max_won_wave"] == "25", "a lower won wave does not lower the won waves")
end
reset()
do -- real play to wave 50, then endless: endless waves keep counting for the streaks, as in 1.1.1
    SAVE["aodd_max_won_wave"] = "49"
    SAVE["ach_brute_force"] = "46"
    USER.wave = 50
    local game = new_battle()
    A.waveStarted(game, 50)
    A.waveEnded(50, true)
    check(unlocked("ach_he_who_is_prophesized") and SAVE["aodd_max_won_wave"] == "50", "wave 50 won: He Who Is Prophesied, won waves 50")
    check(not unlocked("ach_brute_force"), "waves 47-50 without spells: 4, Brute Force still locked")
    USER.wave = 51
    game = new_battle()
    A.waveStarted(game, 51)
    A.waveEnded(51, true)
    check(unlocked("ach_brute_force"), "after a real wave 50, an endless wave without spells is the 5th: Brute Force")
    check(SAVE["aodd_max_won_wave"] == "50", "endless waves keep the won waves at 50")
end
reset()
do -- documented limit: a save cheated before the mod first ran seeds from the cheated wave, once
    USER.wave = 51
    open_list()
    check(SAVE["aodd_max_won_wave"] == "50" and unlocked("ach_he_who_is_prophesized"), "a save cheated before the first run unlocks once (seed)")
end

-- 15. arsenal on (archer 12 levels, catapults 6): the full upgrades still unlock at the 1.1.1 top levels
-- 10 and 5, in typeUpgraded and in the catch-up
reset()
do
    local units = engine.instance.chunks.units
    local function levels(n) local t = {}; for i = 1, n do t[i] = {} end; return t end
    local archer_111, catapults_111 = units.archer.level_stat, units.catapults.level_stat
    check(#archer_111 == 10 and #catapults_111 == 5, "mocks: archer 10 and catapults 5 levels as 1.1.1")
    units.archer.level_stat = levels(12); units.catapults.level_stat = levels(6)
    USER.levels.archer = 9; A.typeUpgraded("units", "archer")
    check(not unlocked("ach_archers_at_the_ready"), "arsenal on, archer 9: not full")
    USER.levels.archer = 10; A.typeUpgraded("units", "archer")
    check(unlocked("ach_archers_at_the_ready"), "arsenal on, archer 10: Archers at the Ready")
    USER.levels.catapults = 4; A.typeUpgraded("units", "catapults")
    check(not unlocked("ach_rock_and_roll"), "arsenal on, catapults 4: not full")
    USER.levels.catapults = 5; A.typeUpgraded("units", "catapults")
    check(unlocked("ach_rock_and_roll"), "arsenal on, catapults 5: Rock and Roll")
    -- a save that reached 10 / 5 with arsenal on before this fix: the catch-up grants them
    reset()
    USER.levels.archer = 10; USER.levels.catapults = 5
    open_list()
    check(unlocked("ach_archers_at_the_ready") and unlocked("ach_rock_and_roll"), "arsenal on, catch-up at archer 10 and catapults 5")
    reset()
    USER.levels.archer = 12; A.typeUpgraded("units", "archer")
    check(unlocked("ach_archers_at_the_ready"), "arsenal on, archer 12: still full")
    units.archer.level_stat, units.catapults.level_stat = archer_111, catapults_111
    reset() -- arsenal off: 1.1.1 tables, the same thresholds
    USER.levels.archer = 10; A.typeUpgraded("units", "archer")
    check(unlocked("ach_archers_at_the_ready"), "arsenal off, archer 10: Archers at the Ready")
end

-- 16. the message on the victory and defeat screen: at the top centre over the wave bar, at
-- 90 %, clear of the word; in the battle and in the upgrade screen it stays where it was
local function box_rect(box) -- painted part of the box, in units below the upper edge of the screen: top, bottom
    local s = (box.scale and box.scale.y) or 1
    local h, top = box.size.y * s, -box.anchor[3].y
    return top + h * 12 / 192, top + h * 181 / 192 -- tutorial_box.png, 192 px high: rows 12 to 181 have alpha >= 128
end
local function at_battle_spot(box)
    return box.anchor[1] == "Anchor_T" and box.anchor[2] == "Anchor_T" and box.anchor[3].x == 0 and box.anchor[3].y == -58
        and box.anchor[3].z == 480 and (box.scale == nil or (box.scale.x == 1 and box.scale.y == 1))
end
local function at_end_spot(box, y, scale)
    return box.anchor[1] == "Anchor_T" and box.anchor[2] == "Anchor_T" and box.anchor[3].x == 0 and box.anchor[3].y == y
        and box.anchor[3].z == 480 and box.scale ~= nil and box.scale.x == scale and box.scale.y == scale and box.scale.z == 1
end
local function movers(window) -- the helper actors that move a message: every other live child of the window
    local list = {}
    for _,c in ipairs(window.children) do
        if c.texture ~= "texture/UI/game/tutorial_box" and not c.destroyed then table.insert(list, c) end
    end
    return list
end
local function glide(helper, box, dt) -- frame by frame until the helper is gone: even movement?, frames that moved the box, time
    local y, s, even, steps, time = box.anchor[3].y, 1, true, 0, 0
    while helper and not helper.destroyed and time < 2 do
        frame(helper, dt)
        time = time + dt
        local ny, ns = box.anchor[3].y, box.scale.x
        even = even and ny >= y and ns <= s and ny - y < 59 * 1.6 * dt / 0.25 + 1e-6 and box.scale.y == ns
        steps = steps + (ny > y and 1 or 0)
        y, s = ny, ns
    end
    return even, steps, time
end
local function set_book(game, alive)
    local necro = { isDead = function() return not alive end }
    game.lua.m_necro = { get = function() return necro end }
end
local function battle(wave)
    reset()
    LOG.sounds = {}
    USER.wave = wave
    local game, window = new_battle()
    set_book(game, true)
    A.waveStarted(game, wave)
    return game, window
end
do
    -- a message in the battle and one in the upgrade screen: unchanged
    local game, window = battle(3)
    USER.gold = 6000; A.goldChanged()
    check(at_battle_spot(live_toasts(window)[1]), "battle: the message stands where it always stood, full size")

    -- unlocks at the victory appear at the new spot at once (waves 3+, also the one the award unlocks just before)
    USER.gold = 12000; A.goldChanged()
    A.waveEnded(3, true)
    local boxes = live_toasts(window)
    check(#boxes > 3, "victory: more messages")
    local all = true
    for i,b in ipairs(boxes) do all = all and at_end_spot(b, 1, 0.9) end
    check(all, "victory: new and waiting messages stand at the top, 90 %")
    check(#movers(window) == 0, "victory: nothing visible, so nothing glides")
    local spans = {}
    for i,b in ipairs(boxes) do
        runActions(b)
        spans[i] = shown_interval(b)
        check(math.abs(spans[i] - (i - 1) * 3.65) < 1e-6, "victory: message " .. i .. " keeps its slot")
    end
    check(toast_sounds() == #boxes, "victory: one sound per message")

    -- the next battle starts with messages at the old place
    reset(); USER.wave = 4
    local game2, window2 = new_battle()
    A.waveStarted(game2, 4)
    USER.gold = 6000; A.goldChanged()
    check(at_battle_spot(live_toasts(window2)[1]), "next battle: the old place again")

    -- quitting: the window closes with the battle, nothing moves
    A.waveQuit(4)
    check(at_battle_spot(live_toasts(window2)[1]) and #movers(window2) == 0, "quit: nothing moves")
end
do
    -- a visible message glides up, the waiting one behind it is placed at once
    local game, window = battle(2) -- also in waves 1 and 2, which the tracker ignores
    USER.gold = 12000; A.goldChanged()
    local boxes = live_toasts(window)
    boxes[1].actions[1].fn() -- its first action: visible from now on
    local left, sounds = #boxes[1].actions, toast_sounds()
    boxes[1].color = "unchanged"
    A.waveEnded(2, true)
    check(at_battle_spot(boxes[1]), "glide: starts where the message stands")
    check(at_end_spot(boxes[2], 1, 0.9), "glide: the waiting message is placed at once")
    local m = movers(window)
    check(#m == 1 and m[1].hidden == true and m[1].receive_input == false, "glide: one invisible helper that takes no taps")
    local smooth, steps, time = glide(m[1], boxes[1], 1 / 60)
    check(smooth and steps >= 12, "glide: a small step in one direction in every frame (" .. steps .. " steps)")
    check(time >= 0.2 and time <= 0.3, "glide: about 0.25 s at 60 frames a second")
    check(at_end_spot(boxes[1], 1, 0.9), "glide: ends exactly at the new spot")
    check(boxes[1].hidden_recursive == false and boxes[1].color == "unchanged" and #boxes[1].actions == left and toast_sounds() == sounds,
        "glide: no flicker, no second sound, the message keeps its time")
    check(m[1] and m[1].destroyed, "glide: the helper removes itself")
    for _,rate in ipairs({20, 120}) do -- the slowest frame the engine passes on, and a fast screen
        local _, w = battle(2)
        USER.gold = 12000; A.goldChanged()
        local b = live_toasts(w)[1]
        b.actions[1].fn()
        A.waveEnded(2, true)
        local even, _, took = glide(movers(w)[1], b, 1 / rate)
        check(even and took >= 0.2 and took <= 0.3 and at_end_spot(b, 1, 0.9), "glide: the same time at " .. rate .. " frames a second")
    end

    -- a message that ends while it glides, and one that ended before: not touched any more
    game, window = battle(3)
    USER.gold = 6000; A.goldChanged()
    local done = live_toasts(window)[1]
    runActions(done)
    check(done.destroyed, "a message that has ended is gone")
    USER.gold = 12000; A.goldChanged()
    local box = live_toasts(window)[1]
    box.actions[1].fn()
    A.waveEnded(3, false)
    check(at_battle_spot(done), "an ended message is not touched")
    local helper = movers(window)[1]
    check(helper ~= nil, "defeat: the visible message glides")
    for i = 1, 5 do frame(helper, 1 / 60) end
    check(box.anchor[3].y > -58 and box.anchor[3].y < 1, "defeat: the message is on its way after 5 frames")
    runActions(box)
    local where = box.anchor
    for i = 1, 30 do frame(helper, 1 / 60) end
    check(helper.destroyed and box.destroyed and box.anchor == where, "a message that ends while it glides is left alone")
end
do
    -- the message takes no tap
    local game, window = battle(3)
    USER.gold = 6000; A.goldChanged(); A.waveEnded(3, true)
    local box = live_toasts(window)[1]
    check(box.receive_input == false and box.children[1].receive_input == false, "victory: the message takes no taps")

    -- errors stay inside: no book to ask, a window that cannot spawn the helper, a box that cannot be moved
    game, window = battle(3)
    USER.gold = 6000; A.goldChanged()
    game.lua.m_necro = { get = function() error("no book") end }
    check(pcall(A.waveEnded, 3, true) and unlocked("ach_one_man_show"), "a throwing book: the wave still ends, unlocks saved")
    check(at_end_spot(live_toasts(window)[1], 1, 0.9), "a throwing book: the normal spot")
    game, window = battle(3)
    USER.gold = 6000; A.goldChanged()
    box = live_toasts(window)[1]
    box.actions[1].fn()
    local spawn = window.spawn
    window.spawn = function() error("no helper") end
    check(pcall(A.waveEnded, 3, true) and unlocked("ach_one_man_show"), "no helper: the wave still ends, unlocks saved")
    window.spawn = spawn
    check(at_end_spot(box, 1, 0.9), "no helper: the message jumps to the new spot")
end
do
    -- The word below the box: upper edge in units below the upper edge of a 320 unit screen. Painted: alpha >= 128 of
    -- victory.png and deadites_win.png. Typed: glyph tops of the language's Gothic_HD font, the text as high as
    -- max_width lets it be, its baseline half a text height below the centre (VICTOIRE: 55.6, on the phone 55.7).
    -- 10 units higher when the book is lost.
    local words = {
        painted = { victory = 52.2, defeat = 49.9 },
        de = { victory = 48.4, defeat = 56.0 }, es = { victory = 54.1, defeat = 56.0 }, fr = { victory = 54.1, defeat = 56.0 },
        it = { victory = 54.1, defeat = 56.0 }, pt = { victory = 47.7, defeat = 56.0 }, ja = { victory = 40.4, defeat = 55.1 },
        ko = { victory = 40.2, defeat = 53.2 }, zh = { victory = 41.1, defeat = 49.9 },
    }
    local function gap(lang, won, book, word)
        engine.instance.m_language = lang
        local game, window = battle(3)
        set_book(game, book)
        USER.gold = 6000; A.goldChanged()
        A.waveEnded(3, won)
        engine.instance.m_language = "en"
        local top, bottom = box_rect(live_toasts(window)[1])
        check(top >= 1, lang .. ": the frame of the message is on the screen")
        return word - bottom, live_toasts(window)[1]
    end
    for lang,w in pairs(words) do
        local code = lang == "painted" and "en" or lang
        for _,kind in ipairs({ { "victory", true, true }, { "defeat", false, true }, { "defeat", false, false } }) do
            for _,word in ipairs({ w, words.painted }) do -- original-lettering paints the words in every language
                local top = word[kind[1]] - (kind[3] and 0 or 10)
                local g = gap(code, kind[2], kind[3], top)
                check(g >= 1, string.format("%s %s%s: free of the word (%.1f units)", lang, kind[1], kind[3] and "" or ", book lost", g))
            end
        end
    end
    local _, box = gap("de", true, true, 0)
    check(at_end_spot(box, 1, 0.9), "90 %, where the word leaves the room")
    _, box = gap("en", false, true, 0)
    check(at_end_spot(box, 1, 0.9), "defeat with the book safe: 90 %")
end

-- 17. five waves in a row are five wins: a jump by Demo start or DEBUG "+" adds none
reset()
do
    A.forgetScreen() -- a fresh save: no wave won
    local function win(wave)
        USER.wave = wave
        local game = new_battle()
        A.waveStarted(game, wave)
        A.waveEnded(wave, true)
    end
    local function locked() return not unlocked("ach_brute_force") and not unlocked("ach_protect_the_book") end
    win(20)
    check(locked(), "Demo start, one win: both 5-in-a-row achievements stay locked")
    open_list_once()
    check(locked(), "Demo start, one win, list opened: still locked")
    win(21); win(22); win(23)
    check(locked(), "Demo start, four wins: still locked")
    win(24)
    check(unlocked("ach_brute_force") and unlocked("ach_protect_the_book"), "Demo start, five wins: both unlocked")
    reset()
    A.forgetScreen()
    for wave = 1, 6 do win(wave) end
    check(locked(), "played from wave 1: waves 3 to 6 are four, locked as in 1.1.1")
    win(7)
    check(unlocked("ach_brute_force") and unlocked("ach_protect_the_book"), "played from wave 1: unlocked after wave 7 as in 1.1.1")
    -- replaying a wave (a cheat back, or a lost wave won later) is no jump
    reset()
    SAVE["aodd_max_won_wave"] = "12"; SAVE["ach_brute_force"] = "9"
    win(13)
    check(SAVE["ach_brute_force"] == "9", "the next wave in order leaves the last skill wave alone")
end

-- 18. every message is shown exactly once: what the victory screen had no time for comes in
-- the upgrade screen, what that had no time for comes in the next battle
reset()
do
    LOG.sounds = {}
    USER.wave = 3
    local game, window = new_battle()
    A.waveStarted(game, 3)
    USER.gold = 60000; A.goldChanged()
    local boxes = live_toasts(window)
    check(#boxes == 3, "three messages queued in the battle")
    local first = toast_name(window, 1)
    runActions(boxes[1]) -- only the first is shown, then CONTINUE destroys the battle
    A.waveEnded(3, false)
    window:destroy()
    local shop = new_test_actor("Window"); shop.lua = {}
    A.upgradeScreenOpened(shop)
    check(toasts_in(shop) == 2, "the upgrade screen shows the two that were lost, got " .. toasts_in(shop))
    check(toast_name(shop, 1) ~= first and toast_name(shop, 2) ~= first, "the one already seen does not come again")
    local second = toast_name(shop, 1)
    runActions(live_toasts(shop)[1])
    check(toast_sounds("upgrade_01") == 1, "in the upgrade screen with its own sound")
    shop:destroy()
    USER.wave = 4
    local game2, window2 = new_battle()
    A.waveStarted(game2, 4)
    check(toasts_in(window2) == 1 and toast_name(window2, 1) ~= second, "the last one comes in the next battle")
    runActions(live_toasts(window2)[1])
    A.waveQuit(4)
    local shop2 = new_test_actor("Window"); shop2.lua = {}
    A.upgradeScreenOpened(shop2)
    check(toasts_in(shop2) == 0, "then none is left")
    -- gold is counted when the battle closes: the message comes in the upgrade screen, not in the next battle
    reset()
    USER.gold = 6000; A.goldChanged()
    local shop3 = new_test_actor("Window"); shop3.lua = {}
    A.upgradeScreenOpened(shop3)
    check(toasts_in(shop3) == 1 and toast_name(shop3, 1) == "Materialistic", "the gold message comes in the upgrade screen")
    MOD_ON["offline-achievements"] = false
    local shop4 = new_test_actor("Window"); shop4.lua = {}
    A.upgradeScreenOpened(shop4)
    MOD_ON["offline-achievements"] = true
    check(toasts_in(shop4) == 0, "switch off: the upgrade screen shows none")
    check(pcall(A.upgradeScreenOpened, nil), "a missing window raises nothing")
end

-- 18b. a message cut off while it fades in was read by nobody: it comes again; after a second and a half it does not
for _,case in ipairs({{3.65 + 0.2, 2, "after 0.2 s"}, {3.65 + 1.5, 1, "after 1.5 s"}}) do
    reset()
    USER.wave = 3
    local game, window = new_battle()
    A.waveStarted(game, 3)
    USER.gold = 60000; A.goldChanged()
    local boxes = live_toasts(window)
    local cut = toast_name(window, 2)
    runActions(boxes[1])
    for _ = 1, math.floor(case[1] / 0.05 + 0.5) do frame(boxes[2], 0.05) end
    check(boxes[2].hidden_recursive == false, "the second message is on the screen when the battle closes " .. case[3])
    A.waveEnded(3, false)
    window:destroy()
    local shop = new_test_actor("Window"); shop.lua = {}
    A.upgradeScreenOpened(shop)
    check(toasts_in(shop) == case[2], "cut off " .. case[3] .. ": " .. case[2] .. " in the upgrade screen, got " .. toasts_in(shop))
    check((toast_name(shop, 1) == cut) == (case[2] == 2), "cut off " .. case[3] .. ": the cut one comes again only if it was not readable")
end

-- 19. a message stays its time on the screen at 2x too: the box runs against the factor of
-- the battle, and all boxes of a battle change together, so their slots never overlap
reset()
do
    USER.wave = 3
    local game, window = new_battle()
    window.game, game.delta_time_factor = game, 2
    A.waveStarted(game, 3)
    USER.gold = 60000; A.goldChanged()
    local boxes = live_toasts(window)
    local function all(factor)
        local ok = #boxes == 3
        for _,b in ipairs(boxes) do ok = ok and b.delta_time_factor == factor end
        return ok
    end
    check(all(0.5), "at 2x every box runs at half the speed of the battle")
    game.delta_time_factor = 1 -- the player taps the plate; the next message that appears notices it
    runActions(boxes[1])
    check(all(1), "back at 1x: every box at normal speed")
    game.delta_time_factor = 2
    runActions(boxes[2])
    game.delta_time_factor = 1 -- fast-forward ends the battle at 1x
    A.waveEnded(3, true)
    check(boxes[3].delta_time_factor == 1, "victory: normal speed")
end

print(string.format("%d passed, %d failed", passes, fails))
return fails
