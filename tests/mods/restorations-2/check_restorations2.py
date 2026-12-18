"""Offline checks of the survey pass 2 Lua mods (tools/mk_restorations_2.py), Lua 5.1 via lupa, on the real scripts.

Usage: python -I check_restorations2.py [LUA_DIFF_DIR]
  (Python with lupa; LUA_DIFF_DIR default: patches/lua)

Each check runs the game's own code (pristine lua-1.1.1 and the same file with the mod's diff applied the build's
way, patch -p1 --fuzz=0). Mocks stand in only for engine members Backflip's code itself uses there.
  boss-music        findSongByPathName resolves every waves.lua song (in_game_2 on 11 waves); pristine: nil
  no-rating-prompt  the victory path no longer calls showRatingDialog / events.on_ratings_dialog
  endless-roster    spawnFillerWave / spawnPushBack: switch off = the 1.1.1 spawn log and math.random stream for
                    the same seeds; on = witch 9-10, flute 8, drummer 5-7 and push-back drummer/flute 50/50;
                    with endless-2011 in both apply orders (identical file) and all four switch combinations
  flying-books      util.createUnitOnPath: off = the original walk-in orders; on = the book starts neutral, the
                    game counts it in the air, the landing action makes it an enemy and uncounts it; the victory
                    check of maingame.lua waits while a book is in the air
  battle-gold       LuaMainGameWindow:created() run for real under permissive engine mocks with a strict Text
                    (.text takes an lstring only, as libgame 1.1.1 binds it): off and on, alone and with
                    tablet-hud + no-rating-prompt, created() reaches its end (enemy progress bar, necro icon,
                    blood overlay, texture group removed); the label shows lstring("stat") = the gold, the
                    refresh action updates it, a raising getGold ends neither (pcall). The first version
                    of the mod failed here on a phone: it gave the label a plain string.
  tablet-hud        created() with real sizes and places: off = 1.1.1, on = the untouched script on an iPad, on four widths
  battle-gold       ... and the counter: on the screen with six digits, clear of its neighbours, nothing else moves
The pristine runs are the failing baseline (no flute ever, no in_game_2, a book never flies).
"""
import atexit, collections, os, pathlib, re, shutil, sys, tempfile

sys.path.insert(0, next(str(d / 'tools') for d in pathlib.Path(__file__).resolve().parents if (d / 'tools' / 'paths.py').is_file()))
import paths  # noqa: E402
paths.need('lupa', 'scripts')
from lupa import lua51  # noqa: E402
import aodd_tree  # noqa: E402
import engine_model  # noqa: E402
from paths import TEST_BUILD_ARGS  # noqa: E402

SRC = paths.SCRIPTS
DIFFS = sys.argv[1] if len(sys.argv) > 1 else aodd_tree.LUA_DIFFS
fails = []


def check(ok, what):
    print('%s %s' % ('ok  ' if ok else 'FAIL', what))
    if not ok:
        fails.append(what)


_trees = {}   # tuple(mods) -> the patched tree (a scratch folder, removed at exit)


def patched(mods, name):
    """name (a lua-1.1.1 basename) after applying the mods' diffs in order; text. Every diff must apply to the
    whole tree, not only to this file (tools/aodd_tree.py)."""
    key = tuple(mods)
    if key not in _trees:
        d = tempfile.mkdtemp(prefix='restorations2-')
        _trees[key] = d
        try:
            aodd_tree.lua_tree(d, mods, diff_dir=DIFFS)
        except aodd_tree.ApplyError as e:
            raise SystemExit('cannot apply %s to %s: %s' % (' + '.join(mods), name, e))
    return open(os.path.join(_trees[key], name), encoding='latin-1').read()


@atexit.register
def _drop_trees():
    for d in _trees.values():
        shutil.rmtree(d, ignore_errors=True)


def pristine(name):
    return open(os.path.join(SRC, name), encoding='latin-1').read()


def function_text(src, header):
    """The text of one top-level function: the line starting with header through the next line 'end'."""
    a = src.index(header)
    b = src.index('\nend\n', a) + 5
    return src[a:b]


# ---------------------------------------------------------------- boss-music
def songs(src_assets):
    lua = lua51.LuaRuntime()
    music = function_text(src_assets, 'function findSongByPathName')
    block = src_assets[src_assets.index('music = {}'):src_assets.index('function findSongByPathName')]
    lua.execute(block + music)
    waves = pristine('waves.lua')
    names = re.findall(r'^\tsong = "([^"]+)",', waves, re.M)
    find = lua.globals().findSongByPathName
    return names, [(n, find(n)['uri'] if find(n) else None) for n in names]


names, orig = songs(pristine('assets.lua'))
check(len(names) == 11 and set(names) == {'in_game_2'}, 'waves.lua asks for in_game_2 on 11 waves (%d)' % len(names))
check(all(u is None for _, u in orig), 'pristine: every lookup fails (the bug; battles fall back to in_game_1)')
_, fixed = songs(patched(['boss-music'], 'assets.lua'))
check(all(u == '?://music/in_game_2' for _, u in fixed), 'boss-music: all 11 resolve to ?://music/in_game_2')

# ---------------------------------------------------------------- no-rating-prompt
mgw = patched(['no-rating-prompt'], 'maingamewindow.lua')


def rating_calls(src):
    """The lines that still call the rating dialog or its GameBridge event (comments and the definition left out)."""
    code = [l.split('--')[0].strip() for l in src.split('\n')]
    return [l for l in code if re.search(r'\b(showRatingDialog|on_ratings_dialog)\s*\(', l) and 'function' not in l]


check(len(rating_calls(pristine('maingamewindow.lua'))) == 2, 'pristine: two live calls (rating dialog, GameBridge event)')
check(not rating_calls(mgw), 'no-rating-prompt: no live call left: %r' % rating_calls(mgw))

# ---------------------------------------------------------------- endless-roster
ENDLESS_MOCKS = r'''
local log, switches = {}, {}
rnd_calls = 0
local real_random = math.random
math.random = function(...) rnd_calls = rnd_calls + 1; return real_random(...) end
function aodd_mod_on(name) return switches[name] == true end
function set_switch(name, v) switches[name] = v end
function get_log() return log end
function clear_log() log = {}; rnd_calls = 0 end
function lstring(s) return {arg = function() end} end
function LuaAction(t, fn) return fn end
local util = {createUnitOnPath = function(game, unit, level) table.insert(log, unit .. ":" .. tostring(level)); return {} end}
engine = {instance = {chunks = {util = util, pool = {}, class = {new = function(t) return t end}}}}
function require() end
function module() end
print = function() end
'''


def endless_runtime(src):
    lua = lua51.LuaRuntime()
    lua.execute(ENDLESS_MOCKS)
    lua.execute(src.replace('module(...,package.seeall)', '', 1))
    lua.execute(r'''
function run_endless(seed, groups, challenge, gen2011)
    math.randomseed(seed)
    clear_log()
    local queued = {}
    local w = setmetatable({m_challenge = challenge, m_spawn_timer = 0, m_total_spawn_time = 0, m_enemy_count = 0,
        m_aodd_2011 = gen2011, m_game = {},
        m_wave = {addAction = function(_, fn) table.insert(queued, fn) end}}, {__index = EndlessWave})
    w.checkForGateCamping = function() return 0 end   -- push-back ends after one group
    for g = 1, groups do
        queued = {}
        if g % 2 == 0 then w:spawnPushBack() else w:spawnFillerWave() end
        for i = 1, #queued - (g % 2 == 0 and 1 or 0) do queued[i]() end
    end
    return table.concat(get_log(), " "), rnd_calls
end''')
    return lua


def runs(lua, roster, gen2011, seeds=range(1, 41), groups=60, challenge=6):
    lua.globals().set_switch('endless-roster', roster)
    out = []
    for s in seeds:
        log, n = lua.globals().run_endless(s, groups, challenge, gen2011)
        out.append((log, n))
    return out


def support_counts(results):
    c = collections.Counter()
    for log, _ in results:
        for u in log.split():
            c[u.split(':')[0]] += 1
    return c


orig = endless_runtime(pristine('endless.lua'))
base = runs(orig, False, False)
check(support_counts(base)['flute_skeleton'] == 0, 'pristine endless: no flute skeleton ever (the dice bug)')
alone = patched(['endless-roster'], 'endless.lua')
r = endless_runtime(alone)
check(runs(r, False, False) == base, 'roster off: spawn log and math.random count identical to 1.1.1 (40 seeds)')
on = support_counts(runs(r, True, False, seeds=range(1, 201)))
check(on['flute_skeleton'] > 0, 'roster on: flute skeletons spawn (%d)' % on['flute_skeleton'])
# filler: witch 2, flute 1, drummer 3 of 10; push-back: drummer 1, flute 1 of 5 rolls (r = 4); expected
# per (filler + push-back) pair: witch 0.2 + 0.2, flute 0.1 + 0.1, drummer 0.3 + 0.1
ratio = on['drummer_skeleton'] / float(on['flute_skeleton'])
check(1.6 < ratio < 2.4, 'roster on: drummer : flute about 2 : 1 (%.2f)' % ratio)
wf = on['witch'] / float(on['flute_skeleton'])
check(1.6 < wf < 2.4, 'roster on: witch : flute about 2 : 1 (%.2f)' % wf)
both_a = patched(['endless-2011', 'endless-roster'], 'endless.lua')
both_b = patched(['endless-roster', 'endless-2011'], 'endless.lua')
check(both_a == both_b, 'endless-2011 and endless-roster: same endless.lua in both apply orders')
b = endless_runtime(both_a)
check(runs(b, False, False) == base, 'both mods, both switches off: identical to 1.1.1')
for roster in (False, True):
    for g in (False, True):
        res = runs(b, roster, g, seeds=range(1, 101))
        c = support_counts(res)
        ok = (c['flute_skeleton'] > 0) == roster
        check(ok, 'both mods, roster %s, 2011 %s: runs, flutes %d%s' % (
            'on' if roster else 'off', 'on' if g else 'off', c['flute_skeleton'],
            ', horsebacks %d' % c['horseback_skeleton'] if g else ''))

# ---------------------------------------------------------------- endless-2011 (patched endless.lua, run for real)
E11_MOCKS = r"""
local switches, log, uid = {}, {}, 0
function aodd_mod_on(name) return switches[name] == true end
function set_switch(name, v) switches[name] = v end
function get_log() return log end
function lstring(s) return {arg = function() end} end
function LuaAction(t, fn) return {t = t, fn = fn} end
function SleepAction(t) return {t = t} end
print = function() end
function require() end
function module() end
GameObject = {TEAM_ALLY = 1, TEAM_ENEMY = 2}
Anchor = {Anchor_T = 1}
assets = {textures = {coin_box = 1}}
function Text() return {} end
function colorf() return {} end
function v3f() return {} end
local V3 = {}
V3.__add = function(a, b) return setmetatable({}, V3) end
local V2 = {}
V2.__sub = function(a, b) return setmetatable({}, V2) end
local pool = {get_v3f = function(x, y, z) return setmetatable({}, V3) end,
              get_v2f = function(x, y) return setmetatable({}, V2) end}
local util = {
    createUnitOnPath = function(game, unit, level)
        uid = uid + 1
        table.insert(log, unit .. ":" .. tostring(level))
        return {id = uid, name = unit, level = level}
    end,
    createWindowWithTexture = function(parent, tex, flag)
        return {size = setmetatable({}, V2),
                spawn = function(self, what) return {location = setmetatable({}, V3)} end}
    end,
}
engine = {instance = {chunks = {util = util, pool = pool, class = {new = function(t) return t end}}}}
-- UserData as the original endless.lua uses it: string best score, getValue/setValue (default.lua:38,137)
store, ud_calls = {}, {}
local ud = {
    getEndlessWaveScore = function() return store.endless or "0" end,
    setEndlessWaveScore = function(_, v) store.endless = v; table.insert(ud_calls, "setEndlessWaveScore") end,
    getValue = function(_, k) return store[k] end,
    setValue = function(_, k, v) store[k] = v; table.insert(ud_calls, "setValue:" .. k) end,
}
UserData = {instance = function() return ud end}
"""

E11_DRIVERS = r"""
local function new_wave(challenge, gen2011, ratio)
    local calls = {}
    local w = setmetatable({m_challenge = challenge, m_spawn_timer = 0, m_total_spawn_time = 0, m_enemy_count = 0,
        m_ally_count = 1, m_aodd_2011 = gen2011, m_game = {}, m_score = BigNum.new(0), m_score_timer = 0,
        m_score_label = {}, m_pushing_back = true, m_last_group = "x", m_dead = false,
        m_should_evaluate = false, m_should_spawn_boss = false,
        m_wave = {addAction = function() end}}, {__index = EndlessWave})
    w.calls = calls
    w.checkForGateCamping = function() return ratio end
    w.spawnTankAndSpank = function(self, c) table.insert(calls, "tank:" .. tostring(c)) end
    w.spawnFillerWave = function() table.insert(calls, "filler") end
    w.spawnPushBack = function() table.insert(calls, "push") end
    w.spawnBaseSmattering = function() table.insert(calls, "smattering") end
    return w
end

-- n frames of tick at a front line ratio: final challenge and the group calls
function tick_run(challenge, gen2011, ratio, n)
    local w = new_wave(challenge, gen2011, ratio)
    for i = 1, n do w:tick(nil, 0.01) end
    return w.m_challenge, table.concat(w.calls, ",")
end

-- one boss pick with math.random forced to r: the range asked, the spawn log, the stored boss
function boss_run(challenge, gen2011, r)
    local w = new_wave(challenge, gen2011, 0)
    w.m_should_spawn_boss = true
    local real, asked = math.random, nil
    math.random = function(n) asked = n; return r end
    for k in pairs(get_log()) do get_log()[k] = nil end
    w:tick(nil, 0.01)
    math.random = real
    return asked, table.concat(get_log(), ","), w.m_boss and w.m_boss.name, w.m_last_unit_spawned and w.m_last_unit_spawned.name,
        w.m_should_spawn_boss
end

-- one push-back group from the queue of wave actions: the spawn log and the m_enemy_count it adds
function push_run(seed, challenge, gen2011)
    math.randomseed(seed)
    for _ = 1, 8 do math.random() end   -- Lua 5.1 first draws of small seeds are alike
    for k in pairs(get_log()) do get_log()[k] = nil end
    local queued = {}
    local w = new_wave(challenge, gen2011, 0)
    w.spawnPushBack = EndlessWave.spawnPushBack
    w.m_wave = {addAction = function(_, a) table.insert(queued, a) end}
    w:spawnPushBack()
    for _, a in ipairs(queued) do a.fn() end
    return table.concat(get_log(), " "), w.m_enemy_count
end

-- created() with the switch in the given state, then the switch flipped: the run keeps its generator
function created_run(on_at_created, on_later)
    set_switch("endless-2011", on_at_created)
    local game = {lua = {m_game_window = {lua = {m_enemy_progress_bar_container = {}}}}}
    local owner = {getGame = function() return game end}
    local w = setmetatable({}, {__index = EndlessWave})
    w:created(owner)
    set_switch("endless-2011", on_later)
    return w.m_aodd_2011, w.m_challenge
end

-- gameOver: result, the two stored bests and the writes
function gameover_run(gen2011, score, team, endless_best, best_2011, key)
    store, ud_calls = {endless = endless_best}, {}
    if best_2011 ~= false then store[key] = best_2011 end
    local w = setmetatable({m_aodd_2011 = gen2011, m_score = BigNum.new(score), m_dead = false}, {__index = EndlessWave})
    local ret = w:gameOver(team)
    return ret, store.endless, store[key], table.concat(ud_calls, ",")
end
"""


def e11_runtime(src):
    lua = lua51.LuaRuntime()
    lua.execute(E11_MOCKS)
    lua.execute(open(os.path.join(SRC, 'BigNum.lua'), encoding='latin-1').read())
    lua.execute(src.replace('module(...,package.seeall)', '', 1))
    lua.execute(E11_DRIVERS)
    return lua


def e11_options_score(text):
    """The best-score lines of the Options hunk, run: returns f(switch_on, stored 2016 best, stored 2011 best)."""
    m = re.search(r'^[ \t]*local aodd_best = .*?^[ \t]*local score = BigNum\.new\(aodd_best\)\n', text, re.M | re.S)
    if not m:
        return None
    lua = lua51.LuaRuntime()
    lua.execute(E11_MOCKS)
    lua.execute(open(os.path.join(SRC, 'BigNum.lua'), encoding='latin-1').read())
    lua.globals().SCORE_KEY = E11_KEY
    lua.execute('function opt_score(on, best_2016, best_2011)\n'
                '  store, ud_calls = {endless = best_2016, [SCORE_KEY] = best_2011}, {}\n'
                '  set_switch("endless-2011", on)\n' + m.group(0) +
                '  return tostring(score), table.concat(ud_calls, ",")\nend\n')
    return lua


E11_KEY = 'aodd_endless_2011_score'
E11_CHALLENGES = (1, 3, 4, 6, 8, 9, 10, 12)


def e11_checks(label, src, horseback_rows, pristine_g):
    lua = e11_runtime(src)
    g = lua.globals()
    g.SCORE_KEY = E11_KEY
    ok = True

    def rep(cond, what):
        check(cond, 'endless-2011 [%s]: %s' % (label, what))

    # tick: the escalation (1.0.1 L170-172) is one level per frame, right after the c+2 tank group, no cap
    c, calls = g.tick_run(5, True, 0.85, 1)
    rep((c, calls) == (6, 'tank:7'), 'front line > 80%%: tank group at c+2, then challenge +1 (%s, %s)' % (c, calls))
    c, calls = g.tick_run(10, True, 0.85, 20)
    rep(c == 30 and calls == ','.join('tank:%d' % (10 + i + 2) for i in range(20)),
        'front line > 80%% for 20 frames from challenge 10: +1 per frame, past 10 (%s)' % c)
    c, calls = g.tick_run(5, True, 0.5, 10)
    rep(c == 5 and calls == ','.join(['tank:nil'] * 10), 'front line 40-80%%: no rise (%s)' % c)
    c, calls = g.tick_run(5, False, 0.85, 10)
    rep(c == 5 and calls == ','.join(['tank:7'] * 10), 'switch off: the 1.1.1 tick, challenge never rises (%s)' % c)

    # tick: the boss pick (1.0.1 L188-196) for every r and challenge
    bad = []
    for c in range(1, 14):
        for r in range(1, 8):
            asked, log, boss, last, flag = g.boss_run(c, True, r)
            if 10 - r > c:
                want = 'evil_sheila:1'
            else:
                want = 'evil_ash:1' + (',evil_sheila:1' if 10 - r > c / 2.0 else '')
            first = want.split(',')[0].split(':')[0]
            if (asked, log, boss, last, flag) != (7, want, first, first, False):
                bad.append((c, r, asked, log, boss))
    rep(not bad, 'boss pick math.random(7), Sheila if 10-r > c, else Ash and Sheila too if 10-r > c/2; '
        'only the first is the boss (%s)' % (bad[:2],))
    bad = []
    for c in range(1, 11):
        for r in range(1, 16):
            asked, log, boss, last, flag = g.boss_run(c, False, r)
            want = 'evil_sheila:1' if 10 - r > c else 'evil_ash:1'
            if (asked, log, flag) != (15, want, False):
                bad.append((c, r, asked, log))
    rep(not bad, 'switch off: boss pick math.random(15), one boss, as 1.1.1 (%s)' % (bad[:2],))

    # created(): the run reads the switch once
    on, ch = g.created_run(True, False)
    off, _ = g.created_run(False, True)
    rep(on is True and off is False and ch == 1,
        'created() reads the switch once per run (on then off: %s, off then on: %s)' % (on, off))
    asked, log, boss, last, flag = g.boss_run(5, True, 3)
    g.set_switch('endless-2011', False)
    rep(asked == 7, 'a run keeps its generator when the switch changes mid-run (random(%s))' % asked)

    # spawnPushBack (1.0.1 L824-857): lead, enemy count, horseback levels, 20/30/50 ranged pick
    loop_names = ('sword_skeleton', 'spear_skeleton', 'crossbow_skeleton', 'horseback_skeleton')
    bad, mix, lv = [], collections.Counter(), collections.defaultdict(collections.Counter)
    for c in E11_CHALLENGES:
        for seed in range(1, 10001 if c in (4, 6, 8) else 1501):   # rows 4, 6, 8 differ from 1.1.1 by a few %
            log, delta = g.push_run(seed, c, True)
            units = log.split()
            loops = [u for u in units[1:] if u.split(':')[0] in loop_names]
            if units[0] != 'horseback_skeleton:2' or delta - 1 != len(loops):
                bad.append((c, seed, units[0], delta, len(loops)))
            for u in loops:
                name, level = u.split(':')
                if name != 'sword_skeleton':
                    mix[name] += 1
                if name == 'horseback_skeleton':
                    lv[c][int(level)] += 1
    rep(not bad, 'every push-back group leads with horseback_skeleton:2 and m_enemy_count rises by the group size '
        '+ 1 (%s)' % (bad[:2],))
    n = float(sum(mix.values()))
    frac = dict((k, mix[k] / n) for k in mix)
    rep(abs(frac['spear_skeleton'] - 0.2) < 0.05 and abs(frac['crossbow_skeleton'] - 0.3) < 0.05
        and abs(frac['horseback_skeleton'] - 0.5) < 0.05,
        'ranged picks about spear 20%% / crossbow 30%% / horseback 50%% (%s)' %
        ', '.join('%s %.0f%%' % (k.split('_')[0], 100 * v) for k, v in sorted(frac.items())))
    bad = []
    for c in E11_CHALLENGES:
        row = horseback_rows[min(c, 10)]
        tot = float(sum(lv[c].values()))
        want2 = row.count(2) / float(len(row))
        got2 = lv[c][2] / tot
        sd = (want2 * (1 - want2) / tot) ** 0.5
        if set(lv[c]) - set(row) or abs(got2 - want2) > max(4 * sd, 0.001):
            bad.append((c, row, dict(lv[c]), round(got2, 3)))
    rep(not bad, 'horseback levels follow the 1.0.1 row of the challenge, capped at row 10 (%s)' % (bad[:1],))
    # off: the same group as 1.1.1, same enemy count
    bad = [(c, s) for c in (1, 6, 10) for s in range(1, 201)
           if tuple(g.push_run(s, c, False)) != tuple(pristine_g.push_run(s, c, False))]
    rep(not bad, 'switch off: push-back log and enemy count equal to 1.1.1 (%s)' % (bad[:1],))

    # gameOver: which best the run writes (the score is a BigNum string past 2^31)
    big = '123456789012'
    cases = [
        ('2011 best missing', (True, '500', 2, '999', False), (True, '999', '500', 'setValue:' + E11_KEY)),
        ('2011 best missing, getValue empty', (True, '500', 2, '999', ''), (True, '999', '500', 'setValue:' + E11_KEY)),
        ('2011 beaten', (True, big, 2, '999', '1000'), (True, '999', big, 'setValue:' + E11_KEY)),
        ('2011 not beaten', (True, '500', 2, '999', '1000'), (True, '999', '1000', '')),
        ('2011 equal', (True, '1000', 2, '999', '1000'), (True, '999', '1000', '')),
        ('2011, 2016 best would be beaten', (True, '5000', 2, '999', '1000'), (True, '999', '5000', 'setValue:' + E11_KEY)),
        ('off, beaten', (False, '500', 2, '100', False), (True, '500', None, 'setEndlessWaveScore')),
        ('off, not beaten', (False, '500', 2, '1000', '77'), (True, '1000', '77', '')),
        ('off, big', (False, big, 2, '1000', False), (True, big, None, 'setEndlessWaveScore')),
        ('2011, allies win', (True, '5000', 1, '999', '1'), (False, '999', '1', '')),
        ('off, allies win', (False, '5000', 1, '999', '1'), (False, '999', '1', '')),
    ]
    for what, args, want in cases:
        got = tuple(g.gameover_run(args[0], args[1], args[2], args[3], args[4], E11_KEY))
        rep(got == want, 'gameOver %s: (result, 2016 best, 2011 best, writes) %s' % (what, got))
    return lua


def e11_options_checks(label, text):
    lua = e11_options_score(text)
    check(lua is not None, 'endless-2011 [%s]: optionsmenuwindow.lua has the best-score hunk' % label)
    if lua is None:
        return
    f = lua.globals().opt_score
    cases = [('off', (False, '700', '12'), ('700', '')), ('on', (True, '700', '12'), ('12', '')),
             ('on, no 2011 best', (True, '700', None), ('0', '')), ('on, empty 2011 best', (True, '700', ''), ('0', ''))]
    for what, args, want in cases:
        got = tuple(f(*args))
        check(got == want, 'endless-2011 [%s]: Options score box %s shows the right best %s' % (label, what, got))
    # the whole box: filled when Options opens, filled again when the Mods page reports a change, never after closing
    block = re.search(r'^ *local aodd_show_score = .*?^ *AODD_MOD_CHANGED\["endless-2011"\] = aodd_show_score[^\n]*\n', text, re.M | re.S)
    check(block is not None, 'endless-2011 [%s]: the score box registers with the Mods page' % label)
    if block is None:
        return
    lua.execute('lstring = function() local s = {}; function s:arg(_, v) self.v = v end; return s end\n'
                'AODD_MOD_CHANGED = {}; closed = false\n'
                'score_label = {isDestroyed = function() return closed end}\n'
                'store = {endless = "700", [SCORE_KEY] = "12"}; set_switch("endless-2011", false)\n' + block.group(0) +
                'shown = function() return (string.gsub(score_label.text.v, " ", "")) end\n'
                'first = shown(); set_switch("endless-2011", true); AODD_MOD_CHANGED["endless-2011"](); second = shown()\n'
                'closed = true; set_switch("endless-2011", false); AODD_MOD_CHANGED["endless-2011"](); third = shown()')
    g = lua.globals()
    got = [str(int(x)) for x in (g.first, g.second, g.third)]
    check(got == ['700', '12', '12'], 'endless-2011 [%s]: the box follows the switch at once, not after closing: %s' % (label, got))


def e11_horseback_rows():
    """1.0.1 horseback level rows: the 1.1.1 table with rows 4, 6 and 8 as in the iPhone 1.0.1 bytecode
    (read out of it by hand)."""
    lua = endless_runtime(pristine('endless.lua'))
    t = lua.globals().EndlessWave.units.horseback_skeleton.levels
    rows = dict((i, [t[i][j] for j in range(1, len(t[i]) + 1)]) for i in range(1, 11))
    rows[4], rows[6], rows[8] = [1, 1, 2], [1, 2, 2], [1, 2, 2, 2, 2]
    return rows


e11_pristine_g = e11_runtime(pristine('endless.lua')).globals()
rows = e11_horseback_rows()
t11 = patched(['endless-2011'], 'endless.lua')
e11_checks('2011 alone', t11, rows, e11_pristine_g)
e11_options_checks('2011 alone', patched(['endless-2011'], 'optionsmenuwindow.lua'))
e11_checks('with endless-roster', patched(['endless-2011', 'endless-roster'], 'endless.lua'), rows, e11_pristine_g)

# ---------------------------------------------------------------- flying-books
FLY_MOCKS = r'''
TEAM = {ENEMY = 2, ALLY = 1, NEUTRAL = 0}
GameObject = {TEAM_ENEMY = TEAM.ENEMY, TEAM_ALLY = TEAM.ALLY, TEAM_NEUTRAL = TEAM.NEUTRAL}
local switches = {}
function aodd_mod_on(name) return switches[name] == true end
function set_switch(name, v) switches[name] = v end
local v3 = {}
v3.__add = function(a, b) return setmetatable({x = a.x + b.x, y = a.y + b.y, z = a.z + b.z}, v3) end
v3.__sub = function(a, b) return setmetatable({x = a.x - b.x, y = a.y - b.y, z = a.z - b.z}, v3) end
pool = {get_v3f = function(x, y, z) return setmetatable({x = x, y = y, z = z}, v3) end}
Map = {get = function() return {getFirstPoint = function(_, team) return pool.get_v3f(1000, 0, 0) end} end}
chunks = {load = {getStat = function(kind, label, field, level) return nil end, playNextSpawnSound = function() end}}
function PartRenderIndex(i) return {get = function() return nil end} end
function MoveAction(t, interp, loc) return {kind = "move", t = t, loc = loc} end
InterpAction = {Lerp = 1}
function LuaAction(t, fn) return {kind = "lua", fn = fn} end
function MoveOrder(loc) return {kind = "moveorder", setBlocking = function() end} end
function ScaleOffsetOrder() return {kind = "scaleorder"} end
PartOrders = {QUEUE_END = 1}
local orders_added
function PartOrdersIndex(i) return {get = function() return {addOrder = function(_, o) table.insert(orders_added, o.kind) end} end} end
function PartLogicIndex(i) return {get = function() return {requestProcess = function() end} end} end
function spawn(label, on)
    switches["flying-books"] = on
    orders_added = {}
    local unit = {label = label, team = TEAM.ENEMY, actions = {}}
    unit.getLevel = function() return 1 end
    unit.addAction = function(self, a) table.insert(self.actions, a) end
    unit.getObjectIndex = function() return {} end
    local game = {lua = {}}
    game.createGameObject = function() return {get = function() return unit end} end
    createUnitOnPath(game, label, 1)
    return unit, game.lua, orders_added
end
'''


def fly_runtime(src):
    lua = lua51.LuaRuntime()
    lua.execute(FLY_MOCKS)
    lua.execute(function_text(src, 'function createUnitOnPath'))
    return lua


def fly(lua, label, on):
    unit, game, orders = lua.globals().spawn(label, on)
    acts = [unit.actions[i + 1]['kind'] for i in range(len(unit.actions))]
    return unit, game, list(orders.values()), acts


lo = fly_runtime(pristine('util.lua'))
u, g, orders, acts = fly(lo, 'flying_book', True)
check(orders == ['moveorder', 'scaleorder'] and u.team == 2, 'pristine: the book walks in (move + scale orders, enemy)')
lp = fly_runtime(patched(['flying-books'], 'util.lua'))
u, g, orders, acts = fly(lp, 'flying_book', False)
check(orders == ['moveorder', 'scaleorder'] and u.team == 2 and not acts, 'flying-books off: as 1.1.1')
u, g, orders, acts = fly(lp, 'sword_skeleton', True)
check(orders == ['moveorder', 'scaleorder'] and u.team == 2, 'flying-books on: other units unchanged')
u, g, orders, acts = fly(lp, 'flying_book', True)
check(u.team == 0 and acts == ['move', 'lua'] and not orders and g.m_aodd_books_in_air == 1,
      'flying-books on: neutral, 225 up, move 3 s then land; counted in the air (%s)' % g.m_aodd_books_in_air)
check(u.location.y == 225, 'flying-books on: starts 225 units up')
u.actions[2]['fn'](u)
check(u.team == 2 and g.m_aodd_books_in_air == 0, 'flying-books on: landing makes it an enemy and uncounts it')
mg = patched(['flying-books'], 'maingame.lua')
check('and (self.m_aodd_books_in_air or 0) == 0 then' in mg, 'maingame.lua: the victory check waits for books in the air')

# ---------------------------------------------------------------- battle-gold (LuaMainGameWindow:created, run for real)
# Engine objects are permissive stand-ins (any member exists, any call works), except the two this mod depends on:
# Text.text takes an lstring only (libgame 1.1.1 binds it as Text::setText(engine::localization::lstring const&),
# lua-bindings.tsv 0x005539b8; a Lua string or number raises a Lua error, which ends created() silently:
# seen on a phone), and lstring("stat") is "%1" in all
# ten languages. created() reaching its end = the enemy progress bar, the necro icon and the blood overlay exist and
# the texture group is removed again.
MGW_MOCKS = r'''
local Auto = {}
local function auto() return setmetatable({}, Auto) end
local function spawn(parent, child) return child or auto() end   -- parent:spawn(child) returns the child
Auto.__index = function(t, k)
    local v = k == "spawn" and spawn or auto()
    rawset(t, k, v)
    return v
end
Auto.__newindex = function(t, k, v)
    if k == "anchor" and type(v) == "table" then v = {v[1], v[2], v[3], offset = v[3]} end
    rawset(t, k, v)
end
Auto.__call = function() return auto() end
for _, op in ipairs({"__add", "__sub", "__mul", "__div", "__unm"}) do Auto[op] = function() return auto() end end

-- lstring: a key and its arguments; render() gives the text the engine would draw ("stat" = "%1")
LSTRINGS = {stat = "%1"}
local LS = {}
LS.__index = LS
function LS:arg(i, v) self.args[i] = v end
function LS:render()
    local s = LSTRINGS[self.key] or self.key
    return (s:gsub("%%(%d)", function(i) return tostring(self.args[tonumber(i)]) end))
end
lstring = setmetatable({format = function(s) return setmetatable({key = s, args = {}}, LS) end},
    {__call = function(_, key) return setmetatable({key = key, args = {}}, LS) end})
function is_lstring(v) return getmetatable(v) == LS end

texts = {}
local TextMT = {}
TextMT.__index = Auto.__index
TextMT.__call = Auto.__call
STRICT_TEXT_LSTRING = {text = true}   -- the Text properties that take an lstring only (engine_model checks them)
TextMT.__newindex = function(t, k, v)
    if STRICT_TEXT_LSTRING[k] and not is_lstring(v) then
        error("Text.text: lstring expected, got " .. type(v), 2)
    end
    Auto.__newindex(t, k, v)
end
function Text() local t = setmetatable({}, TextMT); table.insert(texts, t); return t end

actions = {}
function LuaAction(t, fn) local a = auto(); rawset(a, "t", t); rawset(a, "fn", fn); table.insert(actions, a); return a end

local switches = {}
function aodd_mod_on(name) return switches[name] == true end
function set_switch(name, v) switches[name] = v end

gold, gold_fails = 1234, false
local ud = auto()
rawset(ud, "getCurrentWave", function() return 20 end)
rawset(ud, "getGold", function() if gold_fails then error("getGold failed") end return gold end)
UserData = {instance = function() return ud end}

removed_group = false
local res = auto()
rawset(res, "removeResourceGroup", function() removed_group = true end)
Resources = {get = function() return res end}

engine = auto()
local chunks = engine.instance.chunks
chunks.class = {new = function(t) return t end, spawner = function() end}
chunks.globals = {selected_units_id = "units", selected_spells_id = "spells"}
chunks.load = {getStat = function(kind, name, field) if field == "unlock_wave" then return 1 end end}
local util = auto()
rawset(util, "loadStringList", function(id)
    return id == "units" and {"sword_skeleton", "spear_skeleton"} or {"vortex", "super_boomstick_blast"} end)
rawset(util, "getNumSpellSlotsUnlocked", function() return 2 end)
rawset(util, "getCurrentWaveData", function() return {unit_stat = {{tag = "push"}, {tag = "x"}}} end)
rawset(util, "getNumUnitsInCurrentWave", function() return 10 end)
chunks.util = util
setmetatable(_G, {__index = function(_, k) -- Window, Button, Anchor, pool members, ...; not our own names: the engine has none
    if not string.find(tostring(k), "^[aA][oO][dD][dD]_") then return auto() end
end})

-- created() on a fresh window: ok, error, and what it made
function run_created(on)
    set_switch("battle-gold", on)
    texts, actions, removed_group = {}, {}, false
    local self = setmetatable({owner = auto()}, {__index = LuaMainGameWindow})
    local ok, err = pcall(LuaMainGameWindow.created, self, auto())
    return ok, tostring(err), rawget(self, "m_enemy_progress_bar") ~= nil, rawget(self, "m_necro_warning_icon") ~= nil,
        rawget(self, "m_blood_overlay_base") ~= nil, removed_group
end

-- the gold label (the Text with style "Debug Font") and what it shows
function gold_text()
    for _, t in ipairs(texts) do
        if rawget(t, "style") == "Debug Font" then
            local v = rawget(t, "text")
            return true, is_lstring(v), is_lstring(v) and v.key or nil, is_lstring(v) and v:render() or nil
        end
    end
    return false, false, nil, nil
end

-- the black shadow of that label (readable in front of the moon)
function gold_shadow()
    for _, t in ipairs(texts) do
        if rawget(t, "style") == "Debug Font" then
            local fx = rawget(t, "fx")
            return type(fx) == "table" and fx.drop_shadow == true and fx.shadow_color ~= nil and fx.shadow_offset ~= nil
        end
    end
    return false
end

-- run the 0.25 s LuaAction callbacks (the gold refresh loop; the necro icon's are 0.0) once: how many, all ok
function tick_actions()
    local n = 0
    for _, a in ipairs(actions) do
        if a.t == 0.25 then
            n = n + 1
            if not pcall(a.fn, auto()) then return false end
        end
    end
    return n == 1
end
'''


def mgw_runtime(src):
    lua = lua51.LuaRuntime()
    lua.execute(MGW_MOCKS)
    lua.execute(src.replace('module(...,package.seeall)', '', 1))
    return lua


def created_ends(lua, on):
    ok, err, bar, necro, blood, removed = lua.globals().run_created(on)
    return ok and bar and necro and blood and removed, err


def mock_check(lua):
    """The strict Text's declared members (STRICT_TEXT_LSTRING in MGW_MOCKS, written only) must be ones the engine
    binds (tests/engine_model.py); prints one summary line."""
    props = sorted(lua.globals().STRICT_TEXT_LSTRING.keys())
    faults = engine_model.declared_faults({'Text': {'read': [], 'write': props}})
    for fault in faults:
        check(False, 'mock: ' + fault)
    print('mock members: %d declared, %d not bound' % (len(props), len(faults)))


def gold_checks(label, src):
    lua = mgw_runtime(src)
    g = lua.globals()
    # the strict Text mock itself: a plain string or a number is rejected, as on the device
    t = g.Text()
    assign = lua.eval('function(t, v) return (pcall(function() t.text = v end)) end')
    rejected = not assign(t, '1234') and not assign(t, 1234) and assign(t, g.lstring('stat'))
    check(rejected, 'battle-gold [%s]: the Text mock rejects a plain string and a number for .text, takes an '
          'lstring' % label)
    for on in (False, True):
        ends, err = created_ends(lua, on)
        check(ends, 'battle-gold [%s] %s: created() reaches its end (enemy progress bar, necro icon, blood overlay, '
              'resource group removed)%s' % (label, 'on' if on else 'off', '' if ends else ': ' + err))
    g.run_created(True)
    found, is_ls, key, shown = g.gold_text()
    check(found and is_ls and key == 'stat' and shown == '1234',
          'battle-gold [%s] on: the label shows the gold as lstring("stat") "%%1" = %r' % (label, shown))
    check(g.gold_shadow(), 'battle-gold [%s] on: the digits have a drop shadow' % label)
    g.gold = 1300
    ticked = g.tick_actions()
    shown = g.gold_text()[3]
    check(ticked and shown == '1300', 'battle-gold [%s] on: the refresh action shows new gold (%r)' % (label, shown))
    g.gold_fails = True
    ticked = g.tick_actions()
    ends, err = created_ends(lua, True)
    g.gold_fails = False
    check(ticked and ends, 'battle-gold [%s] on, getGold raising: the refresh action and created() still end '
          '(pcall)%s' % (label, '' if ends else ': ' + err))


lua_pristine = mgw_runtime(pristine('maingamewindow.lua'))
mock_check(lua_pristine)
ends, err = created_ends(lua_pristine, False)
check(ends, 'pristine maingamewindow.lua: created() reaches its end under the mocks%s' % ('' if ends else ': ' + err))
gold_checks('alone', patched(['battle-gold'], 'maingamewindow.lua'))
gold_checks('with tablet-hud, no-rating-prompt',
            patched(['no-rating-prompt', 'tablet-hud', 'battle-gold'], 'maingamewindow.lua'))
added = set(patched(['battle-gold'], 'maingamewindow.lua').split('\n')) - set(pristine('maingamewindow.lua').split('\n'))
bad = [l.strip() for l in added if not l.strip().startswith('--')
       and (re.search(r'\.text\s*=\s*(tostring\s*\(|["\']|\[\[)', l) or re.search(r'\.text\s*=.*\.\.', l))]
check(not bad, 'battle-gold: no added .text assignment of tostring(), a string literal or a concatenation %s' % bad)

# ---------------------------------------------------------------- tablet-hud and battle-gold: where things stand
# The same created(), with real places: assets.lua gives the sizes, the anchors are worked out as the engine does (the
# child's point on the parent's point plus the offset). The iPad layout is Backflip's own branch of 1.1.1, so the
# reference for tablet-hud is the untouched script on the device "ipad".
HUD_MOCKS = r'''
local vec = {}
local function new(x, y, z) return setmetatable({x = x, y = y, z = z or 0}, vec) end
local function each(f) return function(a, b)
    if type(a) == "number" then a = new(a, a, a) elseif type(b) == "number" then b = new(b, b, b) end
    return new(f(a.x, b.x), f(a.y, b.y), f(a.z, b.z))
end end
vec.__mul, vec.__add, vec.__sub = each(function(a, b) return a * b end), each(function(a, b) return a + b end), each(function(a, b) return a - b end)
function v2f(x, y) return type(x) == "table" and x or new(x, y, 1) end
function v3f(x, y, z) return type(x) == "table" and x or new(x, y, z) end
Anchor = setmetatable({}, {__index = function(_, k) return k end})
local c = engine.instance.chunks
c.pool.get_v2f, c.pool.get_v3f = v2f, v3f
local function real()       -- a Window or Button that remembers its children
    local w = auto_actor()
    rawset(w, "kids", {})
    rawset(w, "spawn", function(self, child) child = child or real_actor() table.insert(self.kids, child) return child end)
    return w
end
real_actor = real
Window, Button = real, real
function load_assets(chunk)
    local e = setmetatable({}, {__index = _G})
    setfenv(chunk, e)()
    c.assets.textures = e.textures      -- in place: the script holds this table since it was loaded
    c.assets.setTexture = function(w, t) w.size = t.size rawset(w, "picture", t.path) end
end
function hud(width, device, on, gold_shown)
    engine.instance.platform.device = device
    engine.instance.platform.constants.game_camera.window.world_size = v2f(width, 320)
    for _, m in ipairs({"tablet-hud", "battle-gold", "fast-forward"}) do set_switch(m, false) end
    for m in on:gmatch("%S+") do set_switch(m, true) end
    gold = gold_shown
    local units = 0
    c.cooldown_button.spawn = function()
        local b = real()
        b.size = v2f(57, 57)
        b.lua = {setUnit = function() units = units + 1 rawset(b, "picture", "unit " .. units) end, setSpell = function(_, s) rawset(b, "picture", "spell " .. s) end}
        return b
    end
    c.util.createButtonWithTexture = function(w, t) local b = w:spawn(Button()) c.assets.setTexture(b, t) return b end
    local top = real()
    rawset(top, "kids", {})
    local ok, err = pcall(LuaMainGameWindow.created, setmetatable({owner = top}, {__index = LuaMainGameWindow}), top)
    if not ok then return nil, tostring(err) end
    local out = {}
    local function corner(name)     -- "Anchor_TL" -> -1, 1: from the centre, in halves of the size
        local n = name:sub(8)
        return (n:find("L") and -1 or n:find("R") and 1 or 0), (n:find("T") and 1 or n:find("B") and -1 or 0)
    end
    for _, w in ipairs(top.kids) do
        local a, size, picture = rawget(w, "anchor"), rawget(w, "size"), rawget(w, "picture")
        if a and size and picture then
            local cx, cy = corner(a[1])
            local px, py = corner(a[2])
            local x = px * width / 2 + a[3].x - cx * size.x / 2
            local y = py * 160 + a[3].y - cy * size.y / 2
            table.insert(out, {picture = picture, x0 = x - size.x / 2, y0 = y - size.y / 2, x1 = x + size.x / 2, y1 = y + size.y / 2})
        end
    end
    return out
end
'''


def hud_runtime(src):
    lua = mgw_runtime(src)
    lua.execute('auto_actor = Window')
    lua.execute(HUD_MOCKS)
    lua.globals().load_assets(lua.eval('function(s) return assert(loadstring(s)) end')(
        pristine('assets.lua').replace('module(...,package.seeall)', '', 1)))
    return lua


def hud(lua, width, device='android', on='', gold=1234):
    out = lua.globals().hud(width, device, on, gold)
    if isinstance(out, tuple):
        check(False, 'the battle window ends: %s' % out[1])
        return {}
    return {w['picture'].split('/')[-1]: tuple(round(w[k], 2) for k in ('x0', 'y0', 'x1', 'y1')) for w in out.values()}


hud_1_1_1 = hud_runtime(pristine('maingamewindow.lua'))
test_build = aodd_tree.planned_lua_mods(TEST_BUILD_ARGS)
for label, mods in (('tablet-hud alone', ['tablet-hud']), ('tablet-hud + battle-gold', ['tablet-hud', 'battle-gold']),
                    ('test build', test_build)):
    lua = hud_runtime(patched(mods, 'maingamewindow.lua'))
    for width in (480, 512, 569, 764):
        what = '%s, %d wide: ' % (label, width)
        phone, ipad = hud(hud_1_1_1, width), hud(hud_1_1_1, width, 'ipad')
        check(len(phone) >= 8 and phone != ipad, what + 'the places of 1.1.1 are there: %d' % len(phone))
        check(hud(lua, width) == phone, what + 'tablet-hud off: every place as in 1.1.1')
        tablet = hud(lua, width, on='tablet-hud')
        check(tablet == ipad, what + "tablet-hud on: Backflip's places of the iPad %s" % sorted(set(tablet.items()) ^ set(ipad.items())))
        check(all(b[0] >= -width / 2 - 1 and b[2] <= width / 2 + 1 and b[1] >= -161 and b[3] <= 161 for b in tablet.values()),
              what + 'tablet-hud on: all on the screen')
        if 'battle-gold' not in mods:
            continue
        for on in ('battle-gold', 'battle-gold tablet-hud') + (('battle-gold fast-forward',) if 'fast-forward' in mods else ()):
            got = hud(lua, width, on=on)
            coin = got.pop('coin', None)
            check(coin is not None, what + on + ': the coin is there')
            if not coin:
                continue
            check(got == hud(lua, width, on=on.replace('battle-gold', '').strip()), what + on + ': nothing else moves')
            # with six digits in Debug Font (0.57 of the height each) right of the coin
            area = (coin[0], coin[1], coin[2] + 2 + 6 * 0.57 * 17, coin[3])
            check(area[0] >= -width / 2 and area[2] <= width / 2 and area[3] <= 160, what + on + ': on the screen')
            for other, b in got.items():    # empty rims: 4 units at most, 9 above the plate of 1x/2x
                rim = 9 if other.startswith('button_') or 'blank' in other else 4
                deep = min(area[2] - b[0], b[2] - area[0], area[3] - b[1], b[3] - area[1])
                check(deep <= rim, what + on + ': clear of %s (%.1f)' % (other, deep))

print('%d failed' % len(fails))
sys.exit(1 if fails else 0)
