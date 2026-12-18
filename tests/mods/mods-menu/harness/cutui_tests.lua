-- Tests of the cut-ui mods' patched code (run_harness.py with a DIR).
-- run_harness.py cuts each mod's code out of DIR's scripts and hands it over as functions in CUT (nil when the mod is
-- not applied): downgrade (the block of LuaInfoWindow:setNameAndChunkName) with the shop cells' own unpurchase
-- functions (troopcell, spellcell, ashcell, castlecell), fast-forward (aoddCreateSpeedButton, aoddSetSpeed and its
-- hook lines in created, gameOver, showHidePauseWindow, destroy), restart-button (aoddAddRestartButton and its hook in
-- delayedGameOver), enemy-catch-up (startDifficultyTracking and the spawn lines that set the wave clock) and free-coins
-- (iap.lua offlinePurchase). They run against mocks.lua and the game's own data scripts (units, spells, load).
-- demo-start runs as the action block run_harness.py loads (AODD_MOD_ACTIONS, HAVE_DEMO), outside the page.
-- Switches are set through the Mods core (aodd_mod_set); a mod that is not in the registry is skipped.
local fails, checks = 0, 0
local function check(cond, what)
    checks = checks + 1
    if not cond then fails = fails + 1; print("FAIL cut-ui " .. what) end
end
local E = engine.instance
local C = E.chunks
local A = C.assets
local function in_registry(name)
    for _, m in ipairs(AODD_MODS) do if m.name == name and m.state == "switch" then return true end end
    return false
end
local function tap(b)
    if b.on_enter then b.on_enter(b) end
    b.on_release(b)
    if b.on_exit then b.on_exit(b) end
end
local function texts(root)
    local out = {}
    for _, t in ipairs(live(root, "Text")) do table.insert(out, t) end
    return out
end
local function failing() return function() error("injected mod fault") end end
-- the save for a case: SAVE replaced, then the switches the tests set put back (a key not in the save would give the
-- build's start state)
local SWITCHES = {}
local function switch(name, on) SWITCHES[name] = on; aodd_mod_set(name, on) end
local function save(t)
    SAVE = t or {}
    for name, on in pairs(SWITCHES) do aodd_mod_set(name, on) end
end
local ran = {}
local LATIN = {en = true, fr = true, de = true, it = true, es = true, pt = true}   -- the generator's LATIN pattern

-- downgrade ----------------------------------------------------------------------------------------------------------
-- For every shop item the info window offers DOWNGRADE exactly where the mod says (level > 1, or a bought castle part
-- that the battle checks: wall archers, catapults, pit; never weapons, never locked), the refund shown is what the
-- cell's own unpurchase pays, one tap sells one level, a second tap sells nothing.
if CUT.downgrade and in_registry("downgrade") then
    table.insert(ran, "downgrade")
    local CELL = {units = CUT.troopcell, spells = CUT.spellcell}
    local function cell_unpurchase(cell, name)
        local self = {m_name = name, updateText = function() end,
                      m_main_window = {lua = {updateText = function() end, m_weapon_cells = {}}}}
        local achievements = {typeUpgraded = function() end, goldChanged = function() end}
        return cell(self, name, achievements, function() end)
    end
    -- open the info window's downgrade part as setNameAndChunkName does; returns the button, the refund label
    local function open(name, chunk_name, cell, must_be_bought)
        local ud = UserData.instance()
        local level = ud:getTypeLevel(name)
        local unlock_wave = C.load.getStat(chunk_name, name, "unlock_wave")
        local locked = unlock_wave and unlock_wave > ud:getCurrentWave()
        local unbought = (must_be_bought and ud:getLocked(name))
        local win = {m_upgrade_window = Window(), owner = Window()}
        CUT.downgrade(win, name, chunk_name, cell and cell_unpurchase(cell, name), must_be_bought, level, locked,
                      unbought, 1.25, "Helvetica-Bold", 16, "Helvetica-Bold", 14)
        local button = live(win.m_upgrade_window, "Button")[1]
        local refund
        if button then
            for _, t in ipairs(texts(button)) do
                if string.match(text_of(t) or "", "^%+%d+$") then refund = t end
            end
        end
        return button, refund
    end
    switch("downgrade", true)
    if in_registry("polished-look") then switch("polished-look", false) end -- its question: check_questions.py
    local items = {{"units", "ash", CUT.ashcell}}
    for _, u in ipairs(C.util.getValidUnits()) do table.insert(items, {"units", u.name, CUT.troopcell}) end
    for _, sp in ipairs(C.util.getValidSpells()) do table.insert(items, {"spells", sp.name, CUT.spellcell}) end
    local wrong, sold = {}, 0
    for _, it in ipairs(items) do
        local chunk_name, name, cell = it[1], it[2], it[3]
        for level = 1, #C[chunk_name][name].level_stat do
            save({wave = "100", gold = "100000", ["level_" .. name] = tostring(level)})
            local button, refund = open(name, chunk_name, cell)
            if level == 1 then
                if button then table.insert(wrong, name .. " level 1 has a button") end
            elseif not button or not refund then
                table.insert(wrong, name .. " level " .. level .. ": no button or no refund")
            else
                local want = math.floor(C.load.getStat(chunk_name, name, "cost", level) * C.globals.downgrade_gold_return)
                local shown = tonumber(text_of(refund))
                tap(button)
                local got = tonumber(SAVE.gold) - 100000
                tap(button)
                local again = tonumber(SAVE.gold) - 100000
                if shown ~= want or got ~= shown or SAVE["level_" .. name] ~= tostring(level - 1) or again ~= got then
                    table.insert(wrong, string.format("%s level %d: shown %s, want %d, paid %d, then %d, level now %s",
                        name, level, tostring(shown), want, got, again, tostring(SAVE["level_" .. name])))
                end
                sold = sold + 1
            end
        end
    end
    check(#wrong == 0, "downgrade: refund shown = unpurchase's payment, one level per window, none at level 1: "
          .. table.concat(wrong, "; "))
    check(sold >= 30, "downgrade: sold levels of Ash, troops and spells, got " .. sold)
    -- castle parts at level 1: sold back to locked only where the battle checks the lock
    for _, c in ipairs({{"inner_wall_archer", true}, {"catapults", true}, {"the_pit", true}, {"smithy", false},
                        {"necronomicon", false}}) do
        if C.units[c[1]] then
            save({wave = "100", gold = "0", locked_inner_wall_archer = "0", locked_catapults = "0", locked_the_pit = "0",
                  locked_smithy = "0", locked_necronomicon = "0"})
            local button = open(c[1], "units", CUT.castlecell, true)
            if c[2] then
                local paid = math.floor(C.load.getStat("units", c[1], "cost", 1) * C.globals.downgrade_gold_return)
                if button then tap(button) end
                check(button ~= nil and SAVE["locked_" .. c[1]] == "1" and SAVE.gold == tostring(paid),
                      "downgrade: bought " .. c[1] .. " at level 1 sells back to locked for " .. paid)
            else
                check(button == nil, "downgrade: " .. c[1] .. " at level 1 has no button (never bought)")
            end
        end
    end
    save({wave = "100", ["level_" .. "archer_bow"] = "3", locked_archer_bow = "0"})
    if C.weapons.archer_bow then
        check(open("archer_bow", "weapons", CUT.troopcell, true) == nil, "downgrade: weapons have no button")
    end
    save({wave = "1", level_henry = "3"})
    if C.units.henry then
        check(open("henry", "units", CUT.troopcell) == nil, "downgrade: a locked troop (unlock wave above) has no button")
    end
    -- the refund number per language: Debug Font, whose list has the plus in every language
    for _, lang in ipairs(LANGS) do
        E.m_language = lang
        save({wave = "100", gold = "0", level_ash = "3"})
        local _, refund = open("ash", "units", CUT.ashcell)
        local set = refund and GLYPH_SETS[lang][raw(refund).style] or ""
        local missing = refund and string.gsub("+0123456789", "[" .. string.gsub(set, "%p", "%%%0") .. "]", "") or "?"
        check(refund ~= nil and raw(refund).style == "Debug Font", "downgrade " .. lang .. ": refund in Debug Font")
        check(refund ~= nil and missing == "", "downgrade " .. lang .. ": the plus and all ten digits drawable in "
              .. tostring(refund and raw(refund).style) .. ", missing " .. tostring(missing))
    end
    E.m_language = "en"
    switch("downgrade", false)
    save({wave = "100", gold = "0", level_ash = "3"})
    check(open("ash", "units", CUT.ashcell) == nil, "downgrade: switch off, no button (as 1.1.1)")
    -- the shop row after a sale: the real cells, opened at the top level, sold, bought back.
    -- The plate shows exactly while there is something to buy; its price container never draws a quad of its own.
    local function row(cell, class, set, name)
        local self = setmetatable({owner = Button()}, {__index = C[cell][class]})
        self.m_main_window = {lua = {updateText = function() end, m_weapon_cells = {}}}
        self[set](self, name, 1, 100)
        return self
    end
    local function plate_shown(self)
        local b = self.m_upgrade_button
        return b ~= nil and not raw(b).hidden_recursive and raw(b).receive_input ~= false
            and raw(self.m_cost_label:getOwner()).hidden == true
    end
    local function rows(on, what)
        switch("downgrade", on)
        for _, it in ipairs({{"troopcell", "LuaTroopCell", "setTroop", "units", "archer"},
                             {"spellcell", "LuaSpellCell", "setSpell", "spells", "vortex"},
                             {"castlecell", "LuaCastleCell", "setCastle", "units", "catapults"},
                             {"ashcell", "LuaAshCell", "setAsh", "units", "ash"}}) do
            local cell, class, set, chunk, name = it[1], it[2], it[3], it[4], it[5]
            local top = 1   -- the shop's own top level: arsenal adds levels that count only while its switch is on
            while C.load.hasNextLevel(chunk, name, top) do top = top + 1 end
            save({wave = "100", gold = "0", ["level_" .. name] = tostring(top), ["locked_" .. name] = "0"})
            local self = row(cell, class, set, name)
            check(not plate_shown(self), what .. ": " .. name .. " at the top level has no plate")
            UserData.instance():setTypeLevel(name, top - 1)
            self:updateText()
            check(plate_shown(self) == on, what .. ": " .. name .. " sold from the top level " .. (on and "shows" or "does not show") .. " the plate")
            if on then
                check(text_of(self.m_cost_label) == tostring(C.load.getStat(chunk, name, "cost", top)), what .. ": " .. name .. " shows its price again")
            end
            UserData.instance():setTypeLevel(name, top)
            self:updateText()
            check(not plate_shown(self), what .. ": " .. name .. " bought back to the top hides the plate")
        end
        -- the pit has one level: it goes back to locked, and the plate says BUY
        save({wave = "100", gold = "0", level_the_pit = "1", locked_the_pit = "0"})
        local pit = row("castlecell", "LuaCastleCell", "setCastle", "the_pit")
        check(not plate_shown(pit), what .. ": the bought pit has no plate")
        UserData.instance():setLocked("the_pit", true)
        pit:updateText()
        check(plate_shown(pit) == on, what .. ": the sold pit " .. (on and "shows" or "does not show") .. " the plate")
        if on then check(localized_id(pit.m_next_label) == "BUY", what .. ": the sold pit says BUY") end
    end
    rows(true, "downgrade on")
    rows(false, "downgrade off (as 1.1.1)")
    save()
end

-- fast-forward -------------------------------------------------------------------------------------------------------
-- A battle starts at the speed chosen last (save key aodd_speed; 1x on a fresh save); the plate toggles 2x (game factor
-- 2, engine cap halved). The pause window and the end of the battle run at 1x, resuming and the next battle go back to
-- the chosen speed; destroy restores the engine cap unless a newer battle owns it; a fault in the mod's functions never escapes Backflip's functions.
if CUT.ff_created and in_registry("fast-forward") then
    table.insert(ran, "fast-forward")
    local CAP = E.platform.constants.delta_time_cap
    local function battle()
        local game = {delta_time_factor = 1}
        local self = setmetatable({owner = {getGame = function() return game end}}, {__index = LuaMainGameWindow})
        local window = Window()
        window.size = v2f(568.9, 320)
        E.owner.delta_time_cap = CAP
        CUT.ff_created(self, window)
        return self, game, window
    end
    local function runs(game, speed)
        return game.delta_time_factor == speed and math.abs(E.owner.delta_time_cap - CAP / speed) < 1e-9
    end
    local function at(self, game, speed)
        return runs(game, speed) and self.m_aodd_speed == speed
            and text_of(self.m_aodd_speed_label) == (speed == 2 and "2x" or "1x")
    end
    save()
    switch("fast-forward", true)
    local self, game = battle()
    local b = self.m_aodd_speed_button
    check(b ~= nil and at(self, game, 1) and text_of(self.m_aodd_speed_label) == "1x", "fast-forward: on a fresh save the battle starts at 1x")
    -- one arrow at 1x, two at 2x, each a stack of copies; only the arrows of the current speed are drawn
    local arrows = self.m_aodd_speed_arrows or {{}, {}}
    local flipped, left, right = true, math.huge, 0
    for speed, stack in ipairs(arrows) do
        for _, arrow in ipairs(stack) do
            flipped = flipped and raw(arrow).scale.x == -1 and raw(arrow).anchor[1] == "Anchor_C"
            if speed == 2 then
                left = math.min(left, raw(arrow).anchor[3].x - raw(arrow).size.x / 2)
                right = math.max(right, raw(arrow).anchor[3].x + raw(arrow).size.x / 2)
            end
        end
    end
    check(flipped and #arrows == 2 and #arrows[1] > 0 and #arrows[2] == 2 * #arrows[1],
          "fast-forward: one and two arrows, all flipped to point right, anchored by their centre (cut-ui F1)")
    local function drawn(speed)
        local all = true
        for s, stack in ipairs(arrows) do
            for _, arrow in ipairs(stack) do all = all and (not raw(arrow).hidden) == (s == speed) end
        end
        return all
    end
    check(drawn(1), "fast-forward: 1x draws the single arrow only")
    if b then
        -- the plate beside PAUSE (assets.lua: 87 x 80 px; maingamewindow.lua created(): (1, -45) from the top left)
        local plate, px = raw(b), 480 / 1024
        check(plate.size.y == 80 * px and plate.anchor[3].y == -45, "fast-forward: as high as PAUSE, same row")
        check(plate.anchor[3].x >= 1 + 87 * px + 4, "fast-forward: 4 units between the two tap areas")
        local label = raw(self.m_aodd_speed_label)
        check(left >= 8 and right + 2 <= label.anchor[3].x - 8, "fast-forward: the pair stands off the left edge and the text")
        tap(b)
        check(drawn(2), "fast-forward: 2x draws the pair only")
        check(at(self, game, 2) and text_of(self.m_aodd_speed_label) == "2x", "fast-forward: a tap gives 2x, cap halved")
        CUT.ff_gameover(self)
        check(runs(game, 1) and not_drawn(b) and b.enabled == false, "fast-forward: gameOver runs at 1x, plate gone")
        self, game = battle()
        check(at(self, game, 2), "fast-forward: the next battle starts at the remembered 2x")
        CUT.ff_pause(self)
        check(runs(game, 1) and self.m_aodd_speed == 2, "fast-forward: the pause window runs at 1x, 2x stays chosen")
        CUT.ff_resume(self)
        check(at(self, game, 2), "fast-forward: resuming goes back to 2x")
        -- restart from the pause menu: the new battle may be there before the old one is destroyed
        local old = self
        E.owner.delta_time_cap = CAP
        local new_game = {delta_time_factor = 1}
        local new = setmetatable({owner = {getGame = function() return new_game end}}, {__index = LuaMainGameWindow})
        CUT.ff_created(new, Window())
        CUT.ff_destroy(old)
        check(at(new, new_game, 2), "fast-forward: destroying the old battle leaves the new one at 2x")
        CUT.ff_destroy(new)
        check(math.abs(E.owner.delta_time_cap - CAP) < 1e-9, "fast-forward: leaving the battle restores the engine cap")
        self, game = battle()
        tap(self.m_aodd_speed_button)
        check(at(self, game, 1), "fast-forward: a tap at 2x gives 1x")
        self, game = battle()
        check(at(self, game, 1), "fast-forward: 1x is remembered too")
    end
    -- the "1x" label in every language: Helvetica-Bold in the Latin languages, Debug Font elsewhere (cut-ui F2)
    for _, lang in ipairs(LANGS) do
        E.m_language = lang
        local s = battle()
        local l = s.m_aodd_speed_label
        local set = l and GLYPH_SETS[lang][raw(l).style] or ""
        local ok = l ~= nil
        for _, t in ipairs({"1x", "2x"}) do
            for i = 1, #t do ok = ok and string.find(set, string.sub(t, i, i), 1, true) ~= nil end
        end
        check(ok, "fast-forward " .. lang .. ": 1x and 2x drawable in " .. tostring(l and raw(l).style))
        check(l ~= nil and raw(l).style == (LATIN[lang] and "Helvetica-Bold" or "Debug Font"),
              "fast-forward " .. lang .. ": label in " .. (LATIN[lang] and "Helvetica-Bold" or "Debug Font"))
    end
    E.m_language = "en"
    -- faults inside the mod stay inside its pcall (cut-ui X2/F3)
    local set_speed, create = LuaMainGameWindow.aoddApplySpeed, LuaMainGameWindow.aoddCreateSpeedButton
    self, game = battle()
    LuaMainGameWindow.aoddApplySpeed = failing()
    check(pcall(CUT.ff_gameover, self), "fast-forward: a fault in aoddApplySpeed does not stop gameOver")
    check(pcall(CUT.ff_pause, self), "fast-forward: a fault in aoddApplySpeed does not stop the pause window")
    check(pcall(CUT.ff_resume, self), "fast-forward: a fault in aoddApplySpeed does not stop the resume")
    LuaMainGameWindow.aoddApplySpeed = set_speed
    LuaMainGameWindow.aoddCreateSpeedButton = failing()
    check(pcall(battle), "fast-forward: a fault in aoddCreateSpeedButton does not stop the battle HUD")
    LuaMainGameWindow.aoddCreateSpeedButton = create
    -- switch off: no plate, factor and cap untouched
    switch("fast-forward", false)
    self, game = battle()
    E.owner.delta_time_cap = 0.123
    CUT.ff_gameover(self); CUT.ff_pause(self); CUT.ff_resume(self); CUT.ff_destroy(self)
    check(self.m_aodd_speed_button == nil and game.delta_time_factor == 1 and E.owner.delta_time_cap == 0.123,
          "fast-forward: switch off, no plate, factor and engine cap untouched (as 1.1.1)")
    E.owner.delta_time_cap = CAP
    save()
end

-- restart-button -----------------------------------------------------------------------------------------------------
if CUT.restart and in_registry("restart-button") then
    table.insert(ran, "restart-button")
    local spawns = 0
    E.spawnMainGame = function() spawns = spawns + 1 end
    local self = setmetatable({}, {__index = LuaMainGameWindow})
    local function defeat(team)
        local w = Window()
        w.size = v2f(568.9, 320)
        CUT.restart(self, team, w)
        return live(w, "Button")[1]
    end
    switch("restart-button", true)
    local b = defeat(GameObject.TEAM_ENEMY)
    check(b ~= nil and raw(b).texture == "?://" .. A.textures.restart_button.path, "restart-button: the defeat screen has the plate")
    if b then tap(b); tap(b) end
    check(spawns == 1, "restart-button: two taps start the wave once, got " .. spawns)
    check(defeat(GameObject.TEAM_ALLY) == nil, "restart-button: no plate on the victory screen")
    local create = C.util.createButtonWithTexture
    C.util.createButtonWithTexture = failing()
    check(pcall(defeat, GameObject.TEAM_ENEMY), "restart-button: a fault in the plate does not stop the defeat screen")
    C.util.createButtonWithTexture = create
    switch("restart-button", false)
    check(defeat(GameObject.TEAM_ENEMY) == nil, "restart-button: switch off, no plate (as 1.1.1)")
    E.spawnMainGame = nil
    save()
end

-- enemy-catch-up -----------------------------------------------------------------------------------------------------
-- ON (the original): base from the saved front lines, up to 5x at the gate. OFF: factor 1 at every spawn.
if CUT.cu_start and in_registry("enemy-catch-up") then
    table.insert(ran, "enemy-catch-up")
    local function factors(on)
        switch("enemy-catch-up", on)
        local key = SAVE.aodd_mod_enemy_catch_up
        SAVE = {wave = "2", wave_1_front_line_total = "0.95", wave_1_front_line_count = "1",
                wave_2_front_line_total = "0.95", wave_2_front_line_count = "1", aodd_mod_enemy_catch_up = key}
        local main = {}
        CUT.cu_start(main)
        local out = {}
        for _, r in ipairs({0, 0.5, 0.9, 1}) do
            local actor = {delta_time_factor = 0}
            CUT.cu_spawn(main, r * 100, 0, 100, actor)
            table.insert(out, actor.delta_time_factor)
        end
        return out, main
    end
    local on, main = factors(true)
    local base = 1 + 4 * ((0.95 - 0.5) * 2) ^ 3
    check(math.abs(on[1] - base) < 1e-6 and math.abs(on[4] - 5) < 1e-6 and on[3] > on[2],
          string.format("enemy-catch-up ON: base %.3f from the saved front lines, 5x at the gate (got %.3f .. %.3f)", base, on[1], on[4]))
    check(SAVE.aodd_mod_enemy_catch_up == "1", "enemy-catch-up ON stores 1 in aodd_mod_enemy_catch_up")
    local off = factors(false)
    check(off[1] == 1 and off[2] == 1 and off[3] == 1 and off[4] == 1, "enemy-catch-up OFF: the wave clock stays 1x at every front line")
    check(SAVE.aodd_mod_enemy_catch_up == "0", "enemy-catch-up OFF stores 0 in aodd_mod_enemy_catch_up")
    save()
end

-- free-coins (store-ads F8) ------------------------------------------------------------------------------------------
-- offlinePurchase grants the tier's gold at once (not as paid gold) and calls the store's success callback one action
-- later, on the store window.
if CUT.offline_purchase then
    table.insert(ran, "free-coins")
    save({gold = "250"})
    local owner = Window()
    local called = 0
    CUT.offline_purchase(1000, owner, function() called = called + 1 end)
    local acts = actions_of(owner)
    check(SAVE.gold == "1250" and SAVE.GoldFromIAP == nil, "free-coins: offlinePurchase adds the tier's gold, not as paid gold")
    check(called == 0 and #acts == 1 and acts[1].kind == "LuaAction", "free-coins: the success callback waits for one action")
    if acts[1] and acts[1].fn then acts[1].fn() end
    check(called == 1, "free-coins: the action calls the store's success callback once")
    save()
end

-- demo-start ---------------------------------------------------------------------------------------------------------
-- START reports its result through done(text), the action's second argument (CONTRACT.md): "Demo start applied.", or
-- a failure note when the save write raises; CANCEL and the Back key report nothing. Without done (an older page core)
-- START still applies, and a done that raises does not escape START. Every reported character is in the Debug Font
-- set (the page draws a text its style cannot draw in Debug Font).
if HAVE_DEMO and AODD_MOD_ACTIONS["demo-start"] then
    table.insert(ran, "demo-start")
    local said = {}
    local function note(text) table.insert(said, text) end
    -- open the action in a fresh layer (as the page does) and press the button whose label is `press` (START, or the
    -- lstring id CANCEL); the layer and the button (nil if none)
    local function open_and(done, press)
        local layer = Window()
        AODD_MOD_ACTIONS["demo-start"](layer, done)
        local found
        for _, b in ipairs(live(layer, "Button")) do
            for _, c in ipairs(children_of(b)) do
                if text_of(c) == press or localized_id(c) == press or press == "START" and text_of(c) == "Start" then found = b end
            end
        end
        if found then tap(found) end
        return layer, found
    end
    local function last_sound() return LOG.sounds[#LOG.sounds] end
    local function safe(text)
        for i = 1, #text do
            local ch = string.sub(text, i, i)
            if ch ~= " " and string.find(SAFE, ch, 1, true) == nil then return false end
        end
        return true
    end
    save({})
    local layer, start = open_and(note, "START")
    check(start ~= nil and is_destroyed(layer), "demo-start: START closes the panel")
    check(#said == 1 and said[1] == "Demo start applied.", "demo-start: START reports Demo start applied., got " .. table.concat(said, " | "))
    check(SAVE.wave == "20" and SAVE.gold == "10000", "demo-start: START applies (wave 20, 10000 gold)")
    -- the halved unlock waves, as Backflip's demo code: at once, after an app start (the main
    -- menu calls the global again), never halved twice, and gone after Reset Game
    local function unlock(chunk, name) return C[chunk][name].unlock_wave end
    local all = {}
    for _, u in ipairs(C.util.getValidUnits()) do table.insert(all, {"units", u.name}) end
    for _, sp in ipairs(C.util.getValidSpells()) do table.insert(all, {"spells", sp.name}) end
    local function halved(half)
        local ok = #all > 10
        for _, it in ipairs(all) do
            local want = UNLOCK_111[it[1]][it[2]]
            if half then want = math.floor(want / 2) end
            ok = ok and unlock(it[1], it[2]) == want
        end
        return ok
    end
    check(halved(true), "demo-start: START halves the unlock waves")
    aodd_demo_unlocks(); aodd_demo_unlocks()
    check(halved(true), "demo-start: more main menu visits halve nothing twice")
    local open = true
    for _, it in ipairs(all) do open = open and unlock(it[1], it[2]) <= 20 end
    check(open, "demo-start: every troop and skill is open at wave 20")
    local demo_save = SAVE
    SAVE = {}
    aodd_demo_unlocks()
    check(halved(false), "demo-start: after Reset Game the unlock waves of 1.1.1 are back")
    SAVE = demo_save
    aodd_demo_unlocks()
    check(halved(true), "demo-start: the next app start halves them again")
    SAVE = {wave = "20", gold = "10000"}
    aodd_demo_unlocks()
    said = {}
    save({})
    local cancel
    layer, cancel = open_and(note, "CANCEL")
    check(cancel ~= nil and is_destroyed(layer) and #said == 0 and SAVE.wave == nil, "demo-start: CANCEL closes, reports nothing, writes nothing")
    layer = open_and(note, "none")
    check(aodd_back() == true and is_destroyed(layer) and #said == 0, "demo-start: the Back key closes, reports nothing")
    -- a failing save write: the error sound and the failure note
    local instance = UserData.instance
    UserData.instance = function()
        local ud = instance()
        ud.setGold = function() error("injected save fault") end
        return ud
    end
    local tapped, err = pcall(open_and, note, "START")
    UserData.instance = instance
    check(tapped and #said == 1 and said[1] == "Demo start failed: the save may be partly written."
          and last_sound() == A.sounds.error.path,
          "demo-start: a failing save write reports the failure: " .. tostring(err) .. " " .. table.concat(said, " | "))
    local all_safe = true
    for _, text in ipairs({"Demo start applied.", said[1] or ""}) do all_safe = all_safe and safe(text) end
    check(all_safe, "demo-start: the reports use the Debug Font glyph set only")
    -- an older page core (no done) and a done that raises
    save({})
    tapped, err = pcall(open_and, nil, "START")
    check(tapped and SAVE.wave == "20" and last_sound() == A.sounds.upgrade.path, "demo-start: without done START still applies: " .. tostring(err))
    save({})
    tapped, err = pcall(open_and, failing(), "START")
    check(tapped and SAVE.wave == "20" and last_sound() == A.sounds.upgrade.path, "demo-start: a done that raises does not escape START: " .. tostring(err))
    save()
end

-- a mod of the build whose tests did not run (its code was not found by its text) is a fault, not a pass
for _, name in ipairs(MUST_RUN) do
    local found = false
    for _, r in ipairs(ran) do found = found or r == name end
    check(found, name .. ": in the plan of this build, but its tests did not run")
end

print(string.format("cut-ui: %d checks, %d failed (%s; mods: %s)", checks, fails, HARNESS_LABEL,
    #ran > 0 and table.concat(ran, " ") or "none applied"))
return fails == 0
