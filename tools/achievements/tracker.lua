-- aodd mod offline-achievements ---------------------------------------------------------------
-- Game Center / Google Play are gone (GameCenterService.get() is nil on Android 1.1.1), so every
-- report of the tracker lands in aodd_report instead: the best progress of each achievement is kept
-- in the game's own save (custom group, key "aodd_ach_<id>", 0 to 100, 100 = unlocked), an unlock
-- shows a toast, and the main menu trophy button opens the list (showScreen at the end of the file).
-- Names and descriptions: the Game Center list of the 2011 iOS game (typos fixed). The names stay English; every other
-- text of ours is German when the game runs in German (aodd_words), with the words of the game's own German texts.
local AODD_RETROACTIVE = true -- unlock what the save already proves (waves, counters, upgrades, gold) when the list opens or a wave starts
-- The Mods page switch "offline-achievements" (aodd_mod_on, mods-menu core) covers only the toasts and their
-- sound: off = an unlock is saved silently and never toasted later (the list shows it); tracking, the save
-- keys, the trophy button and the list stay on. Read at each unlock and when pending toasts are flushed.
local AODD_TOAST_TIME = 3.0   -- seconds a toast stays fully visible
local AODD_TOAST_SEEN = 1.0   -- after so many of them it counts as read
local AODD_KEY = "aodd_ach_"
local AODD_GOLD = colorf(0.93, 0.72, 0.26, 1.0)
local AODD_WHITE = colorf(1.0, 1.0, 1.0, 1.0)
local AODD_GREY = colorf(0.6, 0.6, 0.6, 1.0)
local AODD_TEXT_GREY = colorf(0.72, 0.72, 0.72, 1.0)

local function aodd_words(english, german) -- Android says "de" for every German (Locale.getLanguage)
    return engine.m_language == "de" and german or english
end

local function aodd_saved_number(key)
    return tonumber(UserData.instance():getValue(key)) or 0
end

local function aodd_percent(achievement_id)
    return aodd_saved_number(AODD_KEY .. achievement_id)
end

-- Waves won in play: the wave achievements count the highest wave won,
-- kept in the save key aodd_max_won_wave, not the stored current wave, which the DEBUG "Endless Wave" (51) and "+"
-- buttons and demo-start (20) set without play. Endless waves (id above the final wave) never raise it. A save
-- without the key (first run of the mod) is seeded once from its current wave: a save cheated before that unlocks
-- once from the seed (the first main menu seeds it, before Options can open the debug menu or the Mods page).
local AODD_MAX_WON_KEY = "aodd_max_won_wave"

local function aodd_completed_waves()
    local saved = tonumber(UserData.instance():getValue(AODD_MAX_WON_KEY))
    if saved == nil then
        local wave = tonumber(UserData.instance():getCurrentWave()) or 1
        saved = math.max(0, math.min(wave - 1, globals.final_wave))
        UserData.instance():setValue(AODD_MAX_WON_KEY, tostring(saved))
    end
    return saved
end

local function aodd_wave_won(wave_id) -- the won waves after a win of wave_id
    local won = aodd_completed_waves()
    wave_id = tonumber(wave_id) or 0
    if wave_id > won and wave_id <= globals.final_wave then
        won = wave_id
        UserData.instance():setValue(AODD_MAX_WON_KEY, tostring(won))
    end
    return won
end

-- "5 waves in a row" is the wave won minus the last wave with a skill (or damage to the book). A jump by Demo start or
-- DEBUG "+" would count the skipped waves as won, so a win beyond the next wave in order moves both to the wave before.
local function aodd_no_jump(wave_id)
    wave_id = tonumber(wave_id) or 0
    if wave_id > globals.final_wave or wave_id <= aodd_completed_waves() + 1 then
        return
    end
    for _,data in ipairs({complete_x_waves_without_using_spells, complete_x_waves_without_allowing_necro_damage}) do
        if util.getNumberValue(data.achievement_id, wave_to_start_tracking - 1) < wave_id - 1 then
            util.setNumberValue(data.achievement_id, wave_id - 1)
        end
    end
end

-- Progress functions: return have, need (shown as "have of need" or "have von need" in the list)
local function aodd_waves(num)
    return function() return aodd_completed_waves(), num end
end

local function aodd_count(data) -- the counter trackAchievement keeps under the achievement id
    return function() return aodd_saved_number(data.achievement_id), data.num end
end

local function aodd_streak(data) -- waves since the last spell / book damage (updateWaveEndedData)
    return function()
        local last = tonumber(UserData.instance():getValue(data.achievement_id)) or (wave_to_start_tracking - 1)
        return math.max(0, aodd_completed_waves() - last), data.num
    end
end

local function aodd_gold(num)
    return function() return tonumber(UserData.instance():getGold()) or 0, num end
end

local aodd_full_upgrade_ids = {} -- achievement id -> true, filled below from type_upgrade_list

-- Full upgrade at the 1.1.1 top level: the mod arsenal appends
-- archer levels 11-12 and catapult level 6, so hasNextLevel stays true at 10 / 5 while it is on; the two
-- achievements still unlock at the 1.1.1 top levels, with arsenal on or off. Every other type: hasNextLevel.
local AODD_TOP_LEVEL_111 = { archer = 10, catapults = 5 }
-- The castle items (upgradeunitmenuwindow.lua m_castle): bought with setLocked(false) before any level is
-- added (castlecell.lua), so one still locked is not bought, whatever level the engine reports (level 1 for a
-- type the save does not hold: after Reset Game the one-level pit counted as fully upgraded)
local AODD_CASTLE_ITEMS = { necronomicon = true, smithy = true, inner_wall_archer = true, catapults = true, the_pit = true }

local function aodd_is_full_upgrade(category, type_name, level)
    if AODD_CASTLE_ITEMS[type_name] and UserData.instance():getLocked(type_name) then
        return false
    end
    local top = AODD_TOP_LEVEL_111[type_name]
    if top ~= nil and level >= top then
        return true
    end
    return level >= 1 and load.hasNextLevel(category, type_name) == false
end

local function aodd_full_upgrades()
    local have, num = 0, 0
    for achievement_id,_ in pairs(aodd_full_upgrade_ids) do
        num = num + 1
        if aodd_percent(achievement_id) >= 100 then
            have = have + 1
        end
    end
    return have, num
end

-- The list, in display order (52 entries)
local aodd_list = {
    { id = complete_x_waves.achievement_id, name = "It's Gonna Be a Long Night", text = "Complete 25 waves", de = "Überstehe 25 Wellen", progress = aodd_waves(complete_x_waves.num) },
    { id = complete_all_waves, name = "He Who Is Prophesied", text = "Complete all 50 waves", de = "Überstehe alle 50 Wellen", progress = aodd_waves(globals.final_wave) },
    { id = complete_x_waves_without_using_spells.achievement_id, name = "Brute Force", text = "Complete 5 waves in a row without using a special ability", de = "Überstehe 5 Wellen in Folge, ohne eine Fertigkeit einzusetzen", progress = aodd_streak(complete_x_waves_without_using_spells) },
    { id = complete_x_waves_without_allowing_necro_damage.achievement_id, name = "Protect the Book", text = "Complete 5 waves in a row without allowing any damage to the Necronomicon", de = "Überstehe 5 Wellen in Folge ohne Schaden am Necronomicon", progress = aodd_streak(complete_x_waves_without_allowing_necro_damage) },
    { id = ash_complete_wave_without_using_weapons.achievement_id, name = "Stay with the Book", text = "Beat a wave without using Ash to attack", de = "Überstehe eine Welle, ohne mit Ash anzugreifen" },
    { id = complete_wave_without_spawning_units.achievement_id, name = "One Man Show", text = "Beat a wave without summoning any allies", de = "Überstehe eine Welle, ohne Verbündete zu beschwören" },
    { id = defend_the_castle.achievement_id, name = "Defend the Castle", text = "Finish a wave without allowing any enemies past the courtyard", de = "Lass eine Welle lang keinen Gegner bis in den Burghof kommen" },
    { id = "ach_cavalry", name = "Cavalry", text = "Complete a wave using only Horsemen or Henry the Red", de = "Überstehe eine Welle nur mit Reitern oder Henry dem Roten" },
    { id = "ach_tank_n_spank", name = "Tank 'N Spank", text = "Beat a wave using only Armored Guards, Archers and Spearmen", de = "Überstehe eine Welle nur mit Wachen, Bogenschützen und Speerkämpfern" },
    { id = "ach_sword_boy", name = "SWOOORD BOOOOY!", text = "Beat a wave using only Peasants and the Sword-boy", de = "Überstehe eine Welle nur mit Bauern und dem Schwertknappen" },
    { id = "ach_bend_my_bow", name = "I'll Bend My Bow", text = "Beat a wave using only Archers", de = "Überstehe eine Welle nur mit Bogenschützen" },
    { id = "ach_you_have_my_shteel", name = "You Have My Shteel", text = "Beat a wave using only Swordsmen", de = "Überstehe eine Welle nur mit Schwertkämpfern" },
    { id = knock_sheila_into_pit_id, name = "Faithful Reenactment", text = "Knock Evil Sheila into the pit", de = "Stoße die böse Sheila in die Grube" },
    { id = ash_kills_sheila_id, name = "Honey, You Got Real Ugly", text = "Ash strikes the killing blow on Evil Sheila", de = "Lass Ash der bösen Sheila den Todesstoß versetzen" },
    { id = ash_kills_evil_ash_id, name = "Self Destruction", text = "Ash strikes the killing blow on Evil Ash", de = "Lass Ash dem bösen Ash den Todesstoß versetzen" },
    { id = kill_x_skeletons_data.achievement_id, name = "Bone Crusher", text = "Kill 50 Skeletons", de = "Erledige 50 Skelette", progress = aodd_count(kill_x_skeletons_data) },
    { id = kill_x_crossbow_skeletons_data.achievement_id, name = "Ground Defense", text = "Kill 20 Crossbow Skeletons", de = "Erledige 20 Armbrust-Skelette", progress = aodd_count(kill_x_crossbow_skeletons_data) },
    { id = kill_x_min_ashes_data.achievement_id, name = "London Bridge is Falling Down", text = "Kill 10 Mini Ashes", de = "Erledige 10 Mini-Ashs", progress = aodd_count(kill_x_min_ashes_data) },
    { id = kill_x_pit_monsters_data.achievement_id, name = "Monster Basher", text = "Kill 20 Pit Monsters", de = "Erledige 20 Grubenmonster", progress = aodd_count(kill_x_pit_monsters_data) },
    { id = kill_x_units_with_weapon_list.chainsaw.achievement_id, name = "Bonesaw", text = "Kill 100 Deadites with the Chainsaw", de = "Erledige 100 Untote mit der Kettensäge", progress = aodd_count(kill_x_units_with_weapon_list.chainsaw) },
    { id = kill_x_units_with_weapon_list.iron_fist.achievement_id, name = "Skull Crusher", text = "Kill 100 Deadites with the Iron Fist", de = "Erledige 100 Untote mit der Eisenfaust", progress = aodd_count(kill_x_units_with_weapon_list.iron_fist) },
    { id = kill_x_units_with_boomstick.achievement_id, name = "This... Is My BOOM-stick", text = "Kill 100 Deadites with the Boomstick", de = "Erledige 100 Untote mit dem Zauberstab", progress = aodd_count(kill_x_units_with_boomstick) },
    { id = kill_x_units_with_weapon_list.deathcoaster.achievement_id, name = "Plenty for Everybody", text = "Kill 250 Deadites with the Deathcoaster ability", de = "Erledige 250 Untote mit dem Todesschlitten", progress = aodd_count(kill_x_units_with_weapon_list.deathcoaster) },
    { id = upgrade_x_units_with_swordboy.achievement_id, name = "Poor Man's Army", text = "Upgrade 25 Peasants with the Sword-boy", de = "Rüste mit dem Schwertknappen 25 Bauern aus", progress = aodd_count(upgrade_x_units_with_swordboy) },
    { id = upgrade_x_units_with_torchboy.achievement_id, name = "Burn, Baby", text = "Upgrade 25 Archers with the Torch-boy", de = "Rüste mit dem Fackelknappen 25 Bogenschützen aus", progress = aodd_count(upgrade_x_units_with_torchboy) },
    { id = get_necktie_from_magic_words_x_times.achievement_id, name = "Definitely the Necktie", text = "Get the necktie from the Magic Words ability 25 times", de = "Versprich dich 25-mal bei der Zauberformel", progress = aodd_count(get_necktie_from_magic_words_x_times) },
    { id = ash_healed_from_x_percent_health.achievement_id, name = "It's a Miracle!", text = "Come back from the brink of death: heal Ash from under 10% to full health", de = "Dem Tod entronnen: Heile Ash von unter 10 % auf volle Lebenspunkte" },
    { id = upgrade_smith_to_highest_level_id, name = "Iron Constitution", text = "Reach the highest Smithy level in a battle", de = "Bring den Schmied in einem Kampf auf die höchste Stufe" },
    { id = summon_every_possible_unit_id, name = "Who's with me!?", text = "Summon every possible unit", de = "Beschwöre jede Einheit mindestens einmal", progress = function() return #util.loadStringList(summon_every_possible_unit_id), #globals.ally_units end },
    { id = "ach_materialistic", name = "Materialistic", text = "Save up 5,000 gold without spending it", de = "Spare 5 000 Gold an, ohne es auszugeben", progress = aodd_gold(5000) },
    { id = "ach_hoarder", name = "Hoarder", text = "Save up 10,000 gold without spending it", de = "Spare 10 000 Gold an, ohne es auszugeben", progress = aodd_gold(10000) },
    { id = "ach_avaricious", name = "Avaricious", text = "Save up 50,000 gold without spending it", de = "Spare 50 000 Gold an, ohne es auszugeben", progress = aodd_gold(50000) },
}

-- Full upgrades (type_upgrade_list), in display order: type name, achievement name, description, the same in German
local aodd_upgrade_names = {
    { "peasant", "It Goes to Eleven", "Upgrade the Peasants to level 11", "Verbessere die Bauern auf Stufe 11" },
    { "swordsman", "Build a Better Foot Soldier", "Fully upgrade the Swordsmen", "Verbessere die Schwertkämpfer vollständig" },
    { "spearman", "Stabby-Stabby, FTW", "Fully upgrade the Spearmen", "Verbessere die Speerkämpfer vollständig" },
    { "archer", "Archers at the Ready", "Fully upgrade the Archers", "Verbessere die Bogenschützen vollständig" },
    { "arthur", "King of this Land", "Fully upgrade Arthur", "Verbessere Arthur vollständig" },
    { "wiseman", "Spinach Chin", "Fully upgrade the Wiseman", "Verbessere den Weisen vollständig" },
    { "armored_guard", "Like a Brick House", "Fully upgrade the Armored Guards", "Verbessere die Gepanzerten Wachen vollständig" },
    { "horseman", "Equestrian Elite", "Fully upgrade the Horsemen", "Verbessere die Reiter vollständig" },
    { "henry", "Lord of the Northlands", "Fully upgrade Henry the Red", "Verbessere Henry den Roten vollständig" },
    { "necronomicon", "Last Defense", "Fully upgrade the Necronomicon", "Verbessere das Necronomicon vollständig" },
    { "inner_wall_archer", "Walls of Doom", "Fully upgrade the Wall Archers", "Verbessere die Mauer-Bogenschützen vollständig" },
    { "catapults", "Rock and Roll", "Fully upgrade the Wall Catapults", "Verbessere die Mauerkatapulte vollständig" },
    { "smithy", "Oh, the Irony", "Fully upgrade the Smithy", "Verbessere den Schmied vollständig" },
    { "the_pit", "Isn't the Pit Wonderful?", "Fully upgrade the Pit", "Verbessere die Grube vollständig" },
    { "vortex", "Wrong Book", "Fully upgrade The Wrong Book", "Verbessere das falsche Buch vollständig" },
    { "arrow_volley", "Rain on My Parade", "Fully upgrade the Arrow Volley ability", "Verbessere den Pfeilhagel vollständig" },
    { "magic_words", "Every Last Syllable", "Fully upgrade the Magic Words ability", "Verbessere die Zauberformel vollständig" },
    { "catapults_spell", "Rain of Death", "Fully upgrade the Catapult Volley ability", "Verbessere die Katapultsalve vollständig" },
    { "deathcoaster_spell", "Say Hello to the 21st Century", "Fully upgrade the Deathcoaster ability", "Verbessere den Todesschlitten vollständig" },
}
for _,v in ipairs(aodd_upgrade_names) do
    local achievement_id = type_upgrade_list[v[1]].full_upgrade_achievement_id
    aodd_full_upgrade_ids[achievement_id] = true
    table.insert(aodd_list, { id = achievement_id, name = v[2], text = v[3], de = v[4], type_name = v[1] })
end
table.insert(aodd_list, { id = shop_smart_achievement_id, name = "Shop Smart", text = "Fully upgrade every unit, castle part and ability above", de = "Verbessere alle Einheiten, Burgteile und Fertigkeiten vollständig", progress = aodd_full_upgrades })

local aodd_by_id = {}
for _,entry in ipairs(aodd_list) do
    aodd_by_id[entry.id] = entry
end

-- Fonts are subsets and each language has its own styles file: a style draws only the characters
-- pre-rendered for it. ASCII glyphs per style and language, from localization/styles of the APK
-- (the styles file of each language); a space needs no glyph. A text that a style
-- cannot draw in the current language falls back to "Debug Font" (the same Roboto Bold as
-- Helvetica-Bold, in every language), minus the characters its font file lacks. So does every text in Chinese,
-- which has no row: Android says "zh" for every Chinese. German has its letters beyond ASCII too, for our German texts;
-- the font has no capital O umlaut.
local AODD_GLYPHS = {
    ["Helvetica-Bold"] = {
        ["en"] = "!%&'(),-.0123456789:?ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz",
        ["fr"] = "!%&'(),-.0123456789:?ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz",
        ["de"] = "!%&(),-.0123456789:?ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyzÄÜßäöü",
        ["it"] = "!%&'(),-./0123456789:?ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghiklmnopqrstuvwxyz",
        ["es"] = "!%&(),-.0123456789:?ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz",
        ["pt"] = "!%&(),-.0123456789:?ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz",
        ["ko"] = "!%&(),-.0123456789:?ABCDEFGHIJKLMNOPQRSTVWYZabcdefghiklmnopqrstuvwxyz",
        ["ja"] = "%&(),-.0123456789:?ABCDEFGHIJKLMNOPQRSTVWYZabcdefghiklmnopqrstuvwxyz",
    },
    ["Georgia Bold"] = {
        ["en"] = "!$%'*,-.0123456789:?ABCDEFGHIKLMNOPRSTUVWXYabcdefghijklmnopqrstuvwy",
        ["fr"] = "!$%'*,-.0123456789:?ABCDEFGHIJKLMNOPQRSTUVXabcdefghilmnopqrstuvxyz",
        ["de"] = "!$%*,-.0123456789:?ABCDEFGHIJKLMNOPRSTUVWXZabcdefghiklmnoprstuvwyz",
        ["it"] = "!$%'*,-.0123456789:?ABCDEFGHIKLMNOPQRSTUVXZabcdefghilmnopqrstuvyz",
        ["es"] = "!$%*,-.0123456789:?ACDEGHIJLMNOPQRSTUVXabcdefghijlmnopqrstuvxyz",
        ["pt"] = "!$%*,-.0123456789:?ACDEFGHIJKLMNOPRSTUVXabcdefghilmnopqrstuvxyz",
        ["ko"] = "!$%*,-.0123456789:?Llv",
        ["ja"] = "$%*,-.0123456789:KO",
    },
}
local AODD_SAFE_STYLE = "Debug Font"
local AODD_SAFE_GLYPHS = "!%&'()+,-./0123456789:?ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"

local AODD_LETTER = "[%z\1-\127\194-\244][\128-\191]*" -- one letter in UTF-8
local function aodd_fits(text, glyphs)
    for c in string.gmatch(text, AODD_LETTER) do
        if c ~= " " and string.find(glyphs, c, 1, true) == nil then
            return false
        end
    end
    return true
end

-- The style and text to draw in the current language (unknown language: the safe style)
local function aodd_style_for(style, text)
    local sets = AODD_GLYPHS[style]
    local glyphs = sets and sets[engine.m_language or "en"]
    if glyphs ~= nil and aodd_fits(text, glyphs) then
        return style, text
    end
    local safe = ""
    for c in string.gmatch(text, AODD_LETTER) do
        if c ~= " " and string.find(AODD_SAFE_GLYPHS, c, 1, true) == nil then
            c = "" -- no name of the list has such a sign
        end
        safe = safe .. c
    end
    safe = string.gsub(safe, "  +", " ")
    return AODD_SAFE_STYLE, safe
end

-- A text label with any string (lstring "stat" is the game's own pass-through string)
local function aodd_text(parent, text, style, height, color, max_width, align, extra)
    local label = parent:spawn(Text())
    style, text = aodd_style_for(style, text)
    label.style = style
    local options = {height = height, font_color = color, max_width = max_width, align = align or TextAlign.Left}
    for k,v in pairs(extra or {}) do
        options[k] = v
    end
    label.options = options
    local text_string = lstring("stat")
    text_string:arg(1, text)
    label.text = text_string
    return label
end

-- Toasts: in a battle on the main game window, in the upgrade screen on its window; anywhere else
-- the toast waits for the next of the two that opens. Several toasts play one after the other.
-- aodd_waiting holds every toast nobody has read yet; an id leaves it when its box stood there for a second. So a toast
-- that still waited or had just appeared when its screen closed (CONTINUE after a win) comes on the next one.
-- The host decides the sound. The unlock sound is 5 to 10 dB below the hits and yells of a battle and no binding makes
-- it louder (FMOD clamps a volume at 1.0), so a battle plays the louder upgrade sound. The upgrade screen keeps the
-- unlock sound: there the purchase that fills the last level plays the upgrade sound itself.
local aodd_waiting = {} -- achievement ids whose toast nobody read yet, oldest first

local function aodd_wait(achievement_id)
    for _,id in ipairs(aodd_waiting) do
        if id == achievement_id then return end
    end
    table.insert(aodd_waiting, achievement_id)
end

local function aodd_wait_over(achievement_id)
    for i,id in ipairs(aodd_waiting) do
        if id == achievement_id then
            table.remove(aodd_waiting, i)
            return
        end
    end
end

local function aodd_toast_host()
    if m_game ~= nil then
        local window = m_game.lua and m_game.lua.m_game_window
        if window ~= nil and window.lua ~= nil then
            return window, window.lua, 480.0, assets.sounds.upgrade
        end
        return nil
    end
    local root = engine.m_root_game
    if root ~= nil and root:getNumOwned() > 0 then
        local top = root:getOwned(0)
        local window = top and top.lua and top.lua.m_main_window -- only the upgrade screen has one
        if window ~= nil and window.lua ~= nil then
            return window, window.lua, 400.0, assets.sounds.unlock
        end
    end
    return nil
end

-- Where a toast stands: y = its offset from the upper edge of the screen, scale = its size. During a battle and in the
-- upgrade screen AODD_SPOT. On the victory and defeat screen at the top centre over the wave bar, clear of the word
-- below it: at 90 %, and smaller where the word reaches higher, which is the typed victory of Japanese,
-- Korean and Chinese and every defeat with the book lost.
local AODD_SPOT = {y = -58.0, scale = 1.0}
local AODD_SPOT_END = {y = 1.0, scale = 0.9} -- y above 0: only the empty rim of the picture leaves the screen
local AODD_SPOT_END_SMALL = {y = 1.5, scale = 0.75}
local AODD_TALL_WORD = {ja = true, ko = true, zh = true}
local AODD_GLIDE_TIME = 0.25

local function aodd_place_toast(box, z, y, scale)
    box.scale = v3f(scale, scale, 1.0)
    box.anchor = {Anchor.Anchor_T, Anchor.Anchor_T, v3f(0.0, y, z)}
end

-- The toast box, hidden until its actions show it (made.box: the box as soon as it exists)
local function aodd_build_toast(made, host, host_lua, z, name)
    local box = util.createWindowWithTexture(host, assets.textures.tutorial_window)
    made.box = box
    box.size = v2f(250.0, 56.0)
    local spot = host_lua.aodd_toast_spot or AODD_SPOT
    aodd_place_toast(box, z, spot.y, spot.scale)
    box.hidden_recursive = true

    local icon = util.createWindowWithTexture(box, assets.textures.achievements_button)
    icon.size = v2f(34.0, 34.0)
    icon.anchor = {Anchor.Anchor_L, Anchor.Anchor_L, v3f(12.0, 0.0, 1.0)}

    local head = aodd_text(box, aodd_words("Achievement unlocked", "Erfolg freigeschaltet"), "Helvetica-Bold", 11.0, AODD_GOLD, 175.0)
    head.anchor = {Anchor.Anchor_TL, Anchor.Anchor_TL, v3f(54.0, -10.0, 1.0)}

    local label = aodd_text(box, name, "Helvetica-Bold", 15.0, AODD_WHITE, 180.0)
    label.anchor = {Anchor.Anchor_BL, Anchor.Anchor_BL, v3f(54.0, 16.0, 1.0)} -- both lines centred in the inner frame
    return box
end

-- The boxes run in real time: fast-forward doubles everything in the battle, a message included, so each box runs at the
-- inverse of the battle's factor. All boxes of a host change together, so their slots stay one after the other.
local function aodd_real_time(host, host_lua)
    local game = host:getGame()
    local factor = game and tonumber(game.delta_time_factor) or 1
    for toast,_ in pairs(host_lua.aodd_live_toasts or {}) do
        toast.box.delta_time_factor = 1 / (factor > 0 and factor or 1)
    end
end

-- Queue the box behind the toasts still playing on this host. host_lua.aodd_live_toasts lists the boxes that still
-- wait or show, for the end of the battle (aodd_battle_over); a box leaves it before it is destroyed.
local function aodd_play_toast(box, host, host_lua, z, sound, achievement_id)
    local toast = {box = box, z = z, shown = false}
    local queued = host_lua.aodd_toasts or 0
    if queued > 0 then
        box:addAction(SleepAction(queued * (AODD_TOAST_TIME + 0.65)))
    end
    box:addAction(LuaAction(0, function()
        toast.shown = true
        aodd_try("offline-achievements", aodd_real_time, host, host_lua)
        box.color = colorf(1.0, 1.0, 1.0, 0.0)
        box.hidden_recursive = false
        util.playSoundAtCamera("?://" .. sound.path) -- as Backflip plays every 2D sound in a battle
    end))
    box:addAction(AlphaAction(0.25, InterpAction.Smooth, 1.0))
    box:addAction(SleepAction(AODD_TOAST_SEEN))
    box:addAction(LuaAction(0, function() aodd_wait_over(achievement_id) end))
    box:addAction(SleepAction(AODD_TOAST_TIME - AODD_TOAST_SEEN))
    box:addAction(AlphaAction(0.4, InterpAction.Lerp, 0.0))
    box:addAction(LuaAction(0, function()
        host_lua.aodd_live_toasts[toast] = nil
        box.hidden_recursive = true
        host_lua.aodd_toasts = math.max(0, (host_lua.aodd_toasts or 1) - 1)
    end))
    box:addAction(DestroyAction(0.0))
    host_lua.aodd_toasts = queued + 1 -- only once every action is queued (the last one lowers it again)
    host_lua.aodd_live_toasts = host_lua.aodd_live_toasts or {}
    host_lua.aodd_live_toasts[toast] = true
    aodd_try("offline-achievements", aodd_real_time, host, host_lua)
end

local function aodd_spawn_toast(host, host_lua, z, sound, name, achievement_id)
    local group = host_lua.m_asset_group
    if group then
        Resources.get():addResourceGroup(group)
    end
    local made = {}
    local ok, err = aodd_try("offline-achievements", aodd_build_toast, made, host, host_lua, z, name)
    if group then
        Resources.get():removeResourceGroup(group) -- also when the build failed
    end
    if ok then
        ok, err = aodd_try("offline-achievements", aodd_play_toast, made.box, host, host_lua, z, sound, achievement_id)
    end
    if not ok then -- no half-built or half-queued box stays behind
        if made.box ~= nil then
            aodd_try("offline-achievements", function() made.box:destroy() end)
        end
        error(err, 0)
    end
end

local function aodd_show_toast(achievement_id, find_host)
    aodd_wait(achievement_id)
    local host, host_lua, z, sound = find_host()
    if host == nil then
        return
    end
    local entry = aodd_by_id[achievement_id]
    aodd_spawn_toast(host, host_lua, z, sound, entry and entry.name or achievement_id, achievement_id)
end

local function aodd_toast(achievement_id, find_host)
    -- a toast is decoration: an error here (finding the host included) must never break the game
    aodd_try("offline-achievements", aodd_show_toast, achievement_id, find_host or aodd_toast_host)
end

local function aodd_end_spot(won)
    local ok, book_lost = aodd_try("offline-achievements", function() -- as LuaMainGameWindow:gameOver, which then draws the word 10 units higher
        local book = m_game.lua.m_necro:get()
        return book == nil or book:isDead() == true
    end)
    if ok and book_lost then
        return AODD_SPOT_END_SMALL
    end
    if won and AODD_TALL_WORD[string.sub(engine.m_language or "en", 1, 2)] then
        return AODD_SPOT_END_SMALL
    end
    return AODD_SPOT_END
end

-- Move the visible toasts to the end spot. Their own actions run one after another and time the toast, so a separate
-- invisible actor moves them; a toast keeps its time, its fade and its place in the queue. The engine scales that actor
-- from 1 to 2 over the glide, and a loop, which runs once a frame, puts the toasts where its scale says. (A row of
-- short actions is no glide: the engine runs all actions shorter than a frame in the same frame.)
local function aodd_glide_toasts(host, host_lua, toasts, spot)
    local function place(y, scale)
        for _,toast in ipairs(toasts) do
            if host_lua.aodd_live_toasts[toast] then -- not ended meanwhile
                aodd_place_toast(toast.box, toast.z, y, scale)
            end
        end
    end
    local mover = host:spawn(Window())
    mover.hidden = true
    mover.receive_input = false
    mover.scale = v3f(1.0, 1.0, 1.0)

    local glide = SequenceAction()
    glide:addAction(ScaleAction(AODD_GLIDE_TIME, InterpAction.Smooth, v3f(2.0, 2.0, 1.0)))
    glide:addAction(LuaAction(0, function() place(spot.y, spot.scale) end))
    glide:addAction(DestroyAction(0.0))
    local follow = LoopAction()
    follow:addAction(LuaAction(0, function()
        local t = mover.scale.x - 1.0
        place(AODD_SPOT.y + (spot.y - AODD_SPOT.y) * t, AODD_SPOT.scale + (spot.scale - AODD_SPOT.scale) * t)
    end))
    local both = SplitAction()
    both:addAction(glide)
    both:addAction(follow)
    mover:addAction(both)
end

-- The battle is won or lost and the word stands on the screen: from now on toasts stand above it (aodd_toast_spot).
-- The waiting ones are placed at once, the visible one glides there (a jump if the glide cannot start).
local function aodd_battle_over(won)
    local host, host_lua = aodd_toast_host()
    if host == nil then
        return
    end
    local spot = aodd_end_spot(won)
    host_lua.aodd_toast_spot = spot

    local visible = {}
    for toast,_ in pairs(host_lua.aodd_live_toasts or {}) do
        if toast.shown then
            table.insert(visible, toast)
        else
            aodd_place_toast(toast.box, toast.z, spot.y, spot.scale)
        end
    end
    aodd_try("offline-achievements", aodd_real_time, host, host_lua) -- fast-forward is back at 1x here
    if #visible > 0 and not aodd_try("offline-achievements", aodd_glide_toasts, host, host_lua, visible, spot) then
        for _,toast in ipairs(visible) do
            aodd_place_toast(toast.box, toast.z, spot.y, spot.scale)
        end
    end
end

local function aodd_toasts_on()
    return aodd_mod_on("offline-achievements")
end

-- A battle or the upgrade screen has just opened: the toasts nobody saw yet
local function aodd_flush_toasts(find_host)
    local ids = aodd_waiting
    aodd_waiting = {}
    if not aodd_toasts_on() then -- switched off while toasts waited: drop them (the list shows the unlocks)
        return
    end
    for _,achievement_id in ipairs(ids) do
        if aodd_percent(achievement_id) >= 100 then -- Reset Game since the unlock: not unlocked any more
            aodd_toast(achievement_id, find_host)
        end
    end
end

-- The upgrade screen (upgradeunitmenu.lua): its window exists, but the engine does not list the screen as open yet
function upgradeScreenOpened(window)
    aodd_try("offline-achievements", aodd_flush_toasts, function()
        return window, window.lua, 400.0, assets.sounds.unlock
    end)
end

local function aodd_report(achievement_id, progress, silent)
    local entry = aodd_by_id[achievement_id]
    if entry == nil then
        return
    end

    local key = AODD_KEY .. achievement_id
    local old = aodd_saved_number(key)
    local new = math.floor(math.min(100.0, math.max(0.0, progress or 0.0)))
    if new <= old then
        return
    end

    UserData.instance():setValue(key, tostring(new))
    if new >= 100 then
        if not silent and aodd_toasts_on() then
            aodd_toast(achievement_id)
        end
        if aodd_full_upgrade_ids[achievement_id] then -- Shop Smart counts distinct full upgrades
            local have, num = aodd_full_upgrades()
            aodd_report(shop_smart_achievement_id, (have / num) * 100.0, silent)
        end
    end
end

-- Unlock what the save already proves (silently)
local function aodd_catch_up()
    if not AODD_RETROACTIVE then
        return
    end

    for _,entry in ipairs(aodd_list) do
        if entry.progress ~= nil and entry.id ~= shop_smart_achievement_id then
            local have, need = entry.progress()
            if need > 0 then
                aodd_report(entry.id, (have / need) * 100.0, true)
            end
        end
    end

    for _,v in ipairs(aodd_upgrade_names) do
        local type_name = v[1]
        local category = "units"
        if chunks.spells[type_name] ~= nil then
            category = "spells"
        end
        local level = tonumber(UserData.instance():getTypeLevel(type_name)) or 0
        if chunks[category][type_name] ~= nil and aodd_is_full_upgrade(category, type_name, level) then
            aodd_report(type_upgrade_list[type_name].full_upgrade_achievement_id, 100.0, true)
        end
    end

    local have, num = aodd_full_upgrades()
    aodd_report(shop_smart_achievement_id, (have / num) * 100.0, true)
end
