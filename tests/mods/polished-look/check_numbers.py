"""The mod damage-numbers in its two looks (Lua 5.1 via lupa).

Usage: python -I -B check_numbers.py

Runs the patched baseunit.lua and util.lua, alone and in the test build, on the mocks of check_polished_look.py:
  plain     Backflip's look: red and green, each hit alone, Backflip's size and way
  polished  added up, team colours, only the health really gained; the gate in a strong red with a dark edge, one number after the
            other, with Magic Words at every level of both
  off       nothing
Exit 0 when nothing fails.
"""
import os, pathlib, sys

sys.dont_write_bytecode = True
sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, next(str(d / 'tools') for d in pathlib.Path(__file__).resolve().parents if (d / 'tools' / 'paths.py').is_file()))
import paths  # noqa: E402
paths.use('polished-look')
import check_polished_look as P  # noqa: E402

NUMBERS = r'''
function unpack_actions(a)
    local out = {}
    local function add(x) table.insert(out, {kind = x.kind, args = x.args}); for _, y in ipairs(x.list or {}) do add(y) end end
    for _, x in ipairs(actions_of(a)) do add(x) end
    return out
end
game = {PartRenderIndex = 1}
function battle(save)
    SAVE = save
    SCENE = Window()
    local main = {lua = {}, getScene = function() return SCENE end}
    PartRenderIndex = function() return {get = function() return {render_actor = {getWorldLocation = function() return v3f(100, 50, 0) end}} end} end
    PartHealthIndex = function(index) return {get = function() return index:get().health_part end} end
    function UNIT(team, label, full)
        local object, hurt = {}, 0
        if full ~= 0 then
            object.health_part = {health = full or 100, getHealthRemaining = function(self) return self.health - hurt end,
                                  change = function(self, damage) hurt = math.max(0, math.min(self.health, hurt + damage)) end}
        end
        function object:getObjectIndex() return {get = function() return object end} end
        function object:getGame() return main end
        object.team, object.label, object.actions = team, label, {}
        function object:addAction(x) table.insert(self.actions, x) end
        return setmetatable({owner = object}, {__index = engine.instance.chunks.baseunit.LuaBaseUnit})
    end
end
LATE = false        -- true: the other order, the callback before the health changes
function hit(unit, damage)      -- as game::PartHealth::takeDamage: the health first, held between 0 and full, then the callback
    local part = unit.owner.health_part
    if part and not LATE then part:change(damage) end
    unit:aoddDamageNumber(damage)
    if part and LATE then part:change(damage) end
end
function new_numbers(unit, damages)     -- each change of health with its own number: the texts that came
    local before, out = #children_of(SCENE), {}
    for _, damage in ipairs(damages) do hit(unit, damage); wait(unit); wait(unit) end
    for i, t in ipairs(children_of(SCENE)) do if i > before then table.insert(out, text_of(t)) end end
    return out
end
-- Magic Words that fails ("Necktie!"), by Backflip's own castHeal: the last thing before the numbers is its takeDamage
function heal(unit)
    local words = engine.instance.chunks.magic_words_spell
    DamageInfo = setmetatable({MAGICAL_DAMAGE = 1}, {__call = function(_, damage) return {damage = damage} end})
    DamagePacket = function(_, info) return {damage_info = info} end
    engine.instance.chunks.util.showHealSign = function() end
    unit.owner.health_part.takeDamage = function(_, packet) hit(unit, packet.damage_info.damage) end
    local game = {getObjectsOnTeam = function() return {values = {unit.owner:getObjectIndex()}} end}
    words.castHeal({get = function() return {team = unit.owner.team, getMainGame = function() return game end} end}, "magic_words")
end
function wait(unit) local l = unit.owner.actions; unit.owner.actions = {}; for _, x in ipairs(l) do GAP = x.time; x.fn() end end
function numbers()
    local out = {}
    for _, t in ipairs(children_of(SCENE)) do
        local o, at = raw(t).options, raw(t).location
        local under = children_of(t)[1]
        table.insert(out, {text = text_of(t), height = o.height, under = under and {text = text_of(under), height = raw(under).options.height,
                           black = raw(under).options.font_color.r + raw(under).options.font_color.g + raw(under).options.font_color.b == 0,
                           x = raw(under).location.x, y = raw(under).location.y, z = raw(under).location.z}, r = o.font_color.r, g = o.font_color.g, b = o.font_color.b,
                           x = at.x, y = at.y, actions = unpack_actions(t)})
    end
    return out
end
'''


def check_numbers(tmp):
    for name, args in (('test build', paths.TEST_BUILD), ('alone', dict(want=['damage-numbers']))):
        lua, _, mods = P.buttons.build(tmp, 'numbers ' + name, args)
        lua.execute(P.SETUP + NUMBERS)
        g = lua.globals()
        tree = os.path.join(tmp, ('numbers ' + name).replace(' ', '-'))
        lua.execute('engine.instance.platform.constants.game_camera = {scene = {clipping_planes = {x = 1000}}}')
        g.load_module('baseunit', P.harness.read(os.path.join(tree, 'baseunit.lua')))
        g.load_module('magic_words_spell', P.harness.read(os.path.join(paths.SCRIPTS, 'magic_words_spell.lua')))
        ally, enemy = lua.eval('GameObject.TEAM_ALLY'), lua.eval('GameObject.TEAM_ENEMY')
        looks = {'0': (12, 0.2, (1, 0, 0), (1, 0, 0), (0, 1, 0))}
        if 'polished-look' in mods:
            looks['1'] = (13, 0.35, (1, 0.95, 0.75), (1, 0.3, 0.25), (0.4, 1, 0.4))
        for look, (height, gap, on_enemy, on_ally, heal) in looks.items():
            what = 'numbers, %s, polished %s: ' % (name, look)
            g.battle(lua.table_from({'aodd_mod_damage_numbers': '1', 'aodd_mod_polished_look': look}))
            foe, friend = g.UNIT(enemy, 'sword_skeleton'), g.UNIT(ally, 'archer')
            for unit, damage in ((foe, 12.4), (friend, 7), (friend, -3), (foe, 0), (foe, 5)):
                g.hit(unit, damage)
            first = P.to_py(g.numbers())
            P.check([n['text'] for n in first] == ['-12', '-7'], what + 'the first hits at once: %s' % [n['text'] for n in first])
            g.wait(foe)
            g.wait(friend)
            all_ = P.to_py(g.numbers())
            P.check([n['text'] for n in all_] == ['-12', '-7', '-5', '+3'] and g.GAP is not None and abs(g.GAP - gap) < 1e-9,
                    what + 'the next ones after %s s: %s' % (g.GAP, [n['text'] for n in all_]))
            colours = [(n['r'], n['g'], n['b']) for n in all_]
            P.check(colours == [on_enemy, on_ally, on_enemy, heal], what + 'colours %s' % colours)
            P.check(all(n['height'] == height for n in all_), what + 'height')
            moves = [x['args'] for x in all_[0]['actions'] if x['kind'] == 'MoveOffsetAction']
            if look == '0':     # Backflip's showBubbleText: from the unit's own point 100 units up in 0.65 s, then it fades
                P.check((all_[0]['x'], all_[0]['y']) == (100, 50) and abs(moves[0][0] - 0.65) < 1e-9, what + "Backflip's way")
            else:
                P.check(94 <= all_[0]['x'] <= 106 and all_[0]['y'] > 60, what + 'over the unit')
            g.hit(foe, 0.05)        # with our polish 0.4 of the hits before is still waiting
            g.wait(foe)
            P.check(len(g.numbers()) == 4, what + 'less than half a point is no number')
            g.wait(friend)
            for damage in (1, 9, -8):       # the first at once, then a hit and a heal in one moment
                g.hit(friend, damage)
                if damage == 1:
                    count = len(g.numbers())
            g.wait(friend)
            pair = P.to_py(g.numbers())[count:]
            P.check([n['text'] for n in pair[-2:]] == ['-9', '+8'] and pair[-1]['y'] - pair[-2]['y'] >= 12,
                    what + 'a hit and a heal together do not cover each other: %s' % [(n['text'], n['y']) for n in pair])
            gate = g.UNIT(ally, 'necronomicon', 1000)
            count = len(g.numbers())
            g.hit(gate, 300)
            over = P.to_py(g.numbers())[count:]
            # its health bar is 8 high, 55 over the gate; the speed button and the gold counter begin above it
            P.check(over[0]['y'] == 50 if look == '0' else 60 <= over[0]['y'] and over[0]['y'] + 26 + height / 2 <= 50 + 55 - 4,
                    what + 'the number of the gate starts at %.0f: it rises 26, under its bar' % (over[0]['y'] - 50))
            if look == '1':
                gate_numbers(g, ally, what)
            P.check(look == '1' or over[0].get('under') is None, what + "no dark edge in Backflip's look")
            # healing: with our polish only what was really gained, and not the steady healing of Ash and the gate
            ours = look == '1'
            regen = lua.eval('engine.instance.chunks.load.getStat("units", "ash", "regen_rate")')
            for who, team, label, full, damages, plain, polished in (
                    ('at full health', ally, 'archer', 100, (-25,), ['+25'], []),
                    ('when hurt', ally, 'archer', 100, (-5, 30, -10), ['+5', '-30', '+10'], ['-30', '+10']),
                    ('beyond full health', enemy, 'sword_skeleton', 100, (8, -25, -25), ['-8', '+25', '+25'], ['-8', '+8']),
                    ('in two steps beyond full', ally, 'archer', 100, (30, -20, -20), ['-30', '+20', '+20'], ['-30', '+20', '+10']),
                    ("Ash's own tick", ally, 'ash', 500, (90, -regen, -regen), ['-90'] + 2 * ['+%d' % regen], ['-90']),
                    ('Ash by Magic Words', ally, 'ash', 500, (90, -regen, -125), ['-90', '+%d' % regen, '+125'], ['-90', '+%d' % (90 - regen)]),
                    ('the tick of another unit', ally, 'archer', 100, (9, -regen), ['-9', '+%d' % regen], ['-9', '+%d' % regen]),
                    ('the gate, a tick', ally, 'necronomicon', 1000, (90, -2, -49), ['-90', '+2', '+49'], ['-90']),
                    ('the gate by Magic Words', ally, 'necronomicon', 1000, (400, -2, -250), ['-400', '+2', '+250'], ['-400', '+250']),
                    ('without a health part', ally, 'archer', 0, (7, -5), ['-7', '+5'], ['-7'])):
                found = list(g.new_numbers(g.UNIT(team, label, full), lua.table_from(damages)).values())
                P.check(found == (polished if ours else plain), what + 'healing %s: %s' % (who, found))
            for first, want in ((5, ['-5', '-3']), (None, ['-1', '-2'] if ours else [])):     # burning: a part of a point in every frame
                foe = g.UNIT(enemy, 'sword_skeleton', 100)
                count = len(g.numbers())
                for damage in ([first] if first else []) + 10 * [0.3]:
                    g.hit(foe, damage)
                g.wait(foe)
                found = [n['text'] for n in P.to_py(g.numbers())[count:]]
                P.check(found == want, what + 'burning after a hit of %s: %s' % (first, found))
            if ours:        # ten seconds of a steady fire at 60 frames: the rests after rounding are not lost
                for strength in (5, 7, 10):
                    foe, count = g.UNIT(enemy, 'sword_skeleton', 1000), len(g.numbers())
                    for frame in range(1, 601):
                        g.hit(foe, strength / 60)
                        if frame % 21 == 0:
                            g.wait(foe)
                    g.wait(foe)
                    total = -sum(int(n['text']) for n in P.to_py(g.numbers())[count:])
                    P.check(abs(total - 10 * strength) <= 1, what + 'a fire of %d a second for ten seconds shows %d' % (strength, total))
            if ours:        # should the callback come before the change of health: a number too few, never a wrong one
                lua.execute('LATE = true')
                for damages, allowed in (((-25,), []), ((30, -10), ['-30']), ((30, -10, -10), ['-30', '+10']), ((8, -25, -25), ['-8', '+8'])):
                    found = list(g.new_numbers(g.UNIT(ally, 'archer', 100), lua.table_from(damages)).values())
                    P.check(found == allowed, what + 'the other order, %s: %s' % (damages, found))
                lua.execute('LATE = false')
        g.battle(lua.table_from({'aodd_mod_damage_numbers': '0', 'aodd_mod_polished_look': '1'}))
        unit = g.UNIT(enemy, 'sword_skeleton')
        g.hit(unit, 10)
        P.check(len(g.numbers()) == 0, 'numbers, %s: off: no number' % name)


def dark_edge(n):
    under = n.get('under') or {}
    return (under.get('text') == n['text'] and under['black'] and under['height'] == n['height'] and under['z'] < 0
            and (under['x'], under['y']) == (-1, 1))


def gate_numbers(g, ally, what):
    """The gate with our polish: red with a dark edge on its orange and purple, one number after the other, and Magic Words."""
    def play(full, *events):        # events: a hit, 'heal', or 'wait' (the gap goes by); the numbers that came
        gate, count = g.UNIT(ally, 'necronomicon', full), len(g.numbers())
        for e in events:
            g.wait(gate) if e == 'wait' else g.heal(gate) if e == 'heal' else g.hit(gate, e)
        g.wait(gate)
        return P.to_py(g.numbers())[count:]
    one = play(5000, 12)[0]
    P.check((one['r'], one['g'], one['b']) == (1, 0.1, 0.1), what + 'the gate in a strong red')
    P.check(dark_edge(one), what + 'black letters behind it, opposite to the shadow: %s' % one.get('under'))
    life = max(x['args'][0] for x in one['actions'] if x['kind'] == 'MoveOffsetAction')
    quick = play(5000, 12, 14, 'wait', 50, 62, 'wait')
    P.check([n['text'] for n in quick] == ['-12', '-14', '-112'] and g.GAP >= life, what + 'one number is gone when the next starts: %s, %s s of %s'
            % ([n['text'] for n in quick], g.GAP, life))
    for full in (250, 1000, 5000, 10000):       # the four levels of the gate
        part, hit, green_text = full // 4, full // 25, '+%d' % int(full * 0.25 + 0.5)
        for level in range(1, 11):              # Magic Words gives the same at each
            g.SAVE['level_magic_words'] = str(level)
            for name, events, want in (
                    ('hits before, during and after', (2 * part, hit, 'wait', hit, 'heal', hit, 'wait', hit, 'wait'),
                     ['-%d' % (2 * part), '-%d' % hit, '-%d' % (2 * hit), green_text, '-%d' % hit]),
                    ('in the gap of a hit', (2 * part, 'heal'), ['-%d' % (2 * part), green_text]),
                    ('nearly full', (10, 'wait', 'heal'), ['-10', '+10']),
                    ('full', ('heal',), [])):
                got = play(full, *events)
                texts = [n['text'] for n in got]
                green = [n for n in got if n['text'][0] == '+']
                P.check(texts == want and all((n['r'], n['g'], n['b']) == (0.4, 1, 0.4) and dark_edge(n) for n in green),
                        what + 'Magic Words %d, gate of %d, %s: %s, expected %s' % (level, full, name, texts, want))
    pair = play(1000, 500, 100, 'heal')[1:]
    P.check([n['text'] for n in pair] == ['-100', '+250'] and pair[1]['y'] - pair[0]['y'] == 14
            and all(n['y'] - 50 >= 0 and n['y'] + 26 + n['height'] / 2 <= 50 + 55 - 4 for n in pair),
            what + 'a hit and a heal at once: one above the other, both rise under the bar: %s' % [(n['text'], n['y']) for n in pair])


if __name__ == '__main__':
    sys.exit(P.main((check_numbers,)))
