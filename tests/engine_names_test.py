#!/usr/bin/env python3
"""Every name a Lua mod uses on an object must exist: in the engine, in Backflip's scripts or in our own code.

Usage: python -I -B engine_names_test.py   (stdlib only)

A property the engine does not have (label.outline_width) compiles, but on the phone it ends the script at that line
without a message. The strict mocks find it only where a test runs the line; this check reads every added line of every
Lua mod (the build's own apply step, several plans so that each variant is seen):
  names    each X.name and X:name is in lua-bindings.tsv, in a 1.1.1 script, in the Lua library, or
           defined by our code (a function, a key of a table, a field of self, _G or textures), or stands in PROVEN with its proof
  classes  a local variable that holds a new Text, Window, Button, ScrollView or Scrollbar (made in the same function) uses
           only what its class has (engine_model.py), reading and writing apart. Our own fields cannot be put on an actor
  files    each picture and sound that an added line names ("texture/...", "sound/...", "?://music/...") is in the game
           (index.tsv): a missing sound is silent, a missing picture is an error without a message
The cases at the end are faults written in on purpose: each must be found. Exit 1 when anything fails.
"""
import os, re, sys, tempfile

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools'))
import paths  # noqa: E402
paths.need('scripts', 'bindings', 'index')
paths.use('mods-menu/harness')
import aodd_mods, aodd_page, aodd_tree, check_engine_calls, engine_model  # noqa: E402,E401
import check_lua_runtime as runtime  # noqa: E402
from paths import TEST_BUILD, test_build  # noqa: E402

PLANS = (TEST_BUILD, test_build(want=['aspect', 'free-coins']), test_build(want=['aspect-16x9']),
         dict(preset='fixes'))
# engine names that neither the table nor a 1.1.1 script shows, with the proof
PROVEN = {
    'wrap': 'TextureResource.wrap, read in the decompiled binder (msaa)',
    'Wrap_ClampToEdge': 'TextureResource.Wrap_ClampToEdge, the same',
}
LIBRARY = set('abs ceil floor max min random randomseed huge pi sqrt sin cos byte char find format gmatch gsub len lower match '
              'rep reverse sub upper concat insert remove sort maxn time date clock'.split())
OWN = re.compile(r'function\s+[\w.:]*?(\w+)\s*\(|(?<![\w.:])(\w+)\s*=(?!=)|(?:self|_G|textures)\.(\w+)\s*=(?!=)')
KEY = re.compile(r'\[\s*["\'](\w+)["\']\s*\]\s*=(?!=)')
USE = re.compile(r'(?=((?<!\w)[A-Za-z_]\w*|[)\]])\s*[.:]\s*([A-Za-z_]\w*))')     # overlapping: a.b:c is two uses
WRITE = re.compile(r'\s*=(?!=)')
MADE = re.compile(r'\blocal\s+(\w+)\s*=\s*(?:[\w.]+:spawn\(\s*)?(Text|Window|Button|ScrollView|Scrollbar)\(\)')
BUTTON = re.compile(r'\blocal\s+(\w+)(?:\s*,\s*(\w+))?\s*=\s*(?:chunks\.)?util\.(createButtonWith\w+)\(')


def spaced(code):
    """Dots that are not a member access taken out: concatenations, varargs and numbers."""
    return re.sub(r'\.\.+', lambda m: ' ' * len(m.group()), re.sub(r'(?<![\w)\]])\.?\d[\d.]*', lambda m: '0' * len(m.group()), code))


def own_names(code, raw):
    out = {n for line in code for m in OWN.finditer(line) for n in m.groups() if n}
    return out | {n for line in raw for n in KEY.findall(line)}


def faults(name, orig, new, known, own, classes):
    """The faults of one script's added lines."""
    out, code = [], [spaced(l) for l in runtime.code_lines(new)]
    in_func, holds, func = runtime.function_map(code), {}, None
    added = {no for no, _ in runtime.added_lines(orig, new)}
    for no, line in enumerate(code, 1):
        if in_func[no] != func:
            func, holds = in_func[no], {}
        for m in MADE.finditer(line):
            holds[m.group(1)] = m.group(2)
        for m in BUTTON.finditer(line):
            holds[m.group(1)] = 'Button'
            if m.group(2):
                holds[m.group(2)] = 'Text'
        for v in re.findall(r'\blocal\s+(\w+)', line) + re.findall(r'\bfor\s+(\w+)', line):     # the name means something else now
            if not MADE.search(line) and not BUTTON.search(line):
                holds.pop(v, None)
        if no not in added:
            continue
        for m in USE.finditer(line):
            thing, member = m.groups()
            write = bool(WRITE.match(line[m.end(2):]))
            where = '%s:%d: %s.%s' % (name, no, thing, member)
            if thing in holds and member not in classes[holds[thing]]['write' if write else 'read']:
                out.append('%s: a %s has no such %s property' % (where, holds[thing], 'writable' if write else 'readable'))
            elif member not in known and member not in own and 'aodd' not in member.lower():
                out.append('%s: not in the engine, not in a 1.1.1 script, not in our code' % where)
    return out


def build_tree(dest, args):
    """(the patched scripts of a plan with the registry of its Mods page, its Lua mods)"""
    plan = aodd_mods.plan(aodd_tree.PATCHES, **args)
    mods = [m.name for m in plan.sel]
    aodd_tree.lua_tree(dest, mods, skip_missing=True)
    switches = aodd_page.load_switches(aodd_tree.PATCHES, aodd_mods.load(aodd_tree.PATCHES))
    block = aodd_page.registry_block(aodd_page.registry_rows(switches, mods, dict(plan.switches)), 'a1b2c3', plan.version)
    util = os.path.join(dest, 'util.lua')
    with open(util, encoding='latin-1', newline='') as f:
        text = f.read()
    start, end = aodd_page.registry_span(text)
    with open(util, 'w', encoding='latin-1', errors='replace', newline='') as f:
        f.write(text[:start] + block.rstrip('\n') + '\n' + text[end:])
    return {m for m in mods if os.path.isfile(os.path.join(aodd_tree.LUA_DIFFS, m + '.diff'))}


FILE = re.compile(r'"((?:\?://)?(?:texture|sound|music)/[^"]*)"')


def game_files():
    """The names of the game's pictures, sounds and songs, as its scripts write them."""
    out = set()
    for line in open(paths.INDEX, encoding='utf-8'):
        kind, name = line.split('\t')[:2]
        if kind == 'image':
            out.add('texture/' + name)
        elif kind == 'audio':
            name = os.path.splitext(name)[0]
            out.add(name if name.startswith('music/') else 'sound/' + name)
    return out


def missing_files(name, orig, new, files):
    out = []
    for no, line in runtime.added_lines(orig, new):
        for text in FILE.findall(re.sub(r'--.*', '', line)):
            for one in text.split(';'):
                one = one.replace('?://', '')
                if one not in files and not one.endswith('/'):      # "?://music/" .. name: the name is checked elsewhere
                    out.append('%s:%d: "%s" is not a file of the game' % (name, no, one))
    return out


def check_trees(trees, known, classes, files, orig_dir=aodd_tree.LUA_SRC):
    out, lines = [], 0
    for tree in trees:
        changed = {}
        for f in sorted(os.listdir(tree)):
            o, n = os.path.join(orig_dir, f), os.path.join(tree, f)
            if f.endswith('.lua') and os.path.isfile(o):
                a, b = runtime.read_lines(o), runtime.read_lines(n)
                if a != b:
                    changed[f] = (a, b)
        own = set()
        for a, b in changed.values():
            code, added = runtime.code_lines(b), [no for no, _ in runtime.added_lines(a, b)]
            own |= own_names([code[no - 1] for no in added], [b[no - 1] for no in added])
            lines += len(added)
        for f, (a, b) in changed.items():
            out += faults(f, a, b, known, own, classes) + missing_files(f, a, b, files)
    return sorted(set(out)), lines


CASES = [   # a mod's line, the text its fault must hold (None: no fault)
    ('local label = window:spawn(Text())\n\tlabel.outline_width = 3', 'a Text has no such writable'),
    ('self.owner.outline_width = 3', 'not in the engine'),
    ('local w = Window()\n\tw.enabled = false', 'a Window has no such writable'),
    ('local b = util.createButtonWithText(window, "x")\n\tb.enabled = false', None),
    ('local b, t = util.createButtonWithText(window, "x")\n\tt.aodd_mark = 1', 'a Text has no such writable'),
    ('local t = window:spawn(Text())\n\tlocal s = t.text', 'a Text has no such readable'),
    ('self.owner:setFrobnicate(3)', 'not in the engine'),
    ('self.m_aodd_count = 1\n\tlocal x = "a.b.frob" .. 1.5 -- c.frob', None),
    ('local made = {frob = 1}\n\tmade.frob = made.frob + 1', None),
    ('local s = "sound/fx/vortex_03;sound/fx/vortex_033"', '"sound/fx/vortex_033" is not a file'),
    ('local s = "?://texture/UI/menu/leaderboards_button"', None),
    ('local t = window:spawn(Text())\n\tt.fx = {drop_shadow = true}\n\tt:destroy()', None),
]


def main():
    files = game_files()
    tsv, src = check_engine_calls.known_members()
    known = set(tsv) | set(src) | LIBRARY | set(PROVEN)
    for f in os.listdir(aodd_tree.LUA_SRC):
        if f.endswith('.lua'):
            lines = runtime.read_lines(os.path.join(aodd_tree.LUA_SRC, f))
            known |= own_names(runtime.code_lines(lines), lines)
    classes = {k: engine_model.class_members(k) for k in engine_model.CHAIN}
    for c in classes.values():       # the Lua object of an actor (class.lua:74)
        c['read'].add('lua')
        c['write'].add('lua')
    bad = 0
    with tempfile.TemporaryDirectory(prefix='engine-names-') as tmp:
        trees, mods = [], set()
        for i, plan in enumerate(PLANS):
            trees.append(os.path.join(tmp, 'plan%d' % i))
            mods |= build_tree(trees[-1], plan)
        missing = sorted({f[:-5] for f in os.listdir(aodd_tree.LUA_DIFFS) if f.endswith('.diff')} - mods)
        if missing:
            bad += 1
            print('FAIL no plan here holds the Lua mods %s: add one to PLANS' % ', '.join(missing))
        found, lines = check_trees(trees, known, classes, files)
        bad += len(found)
        for f in found:
            print('FAIL ' + f)
        text = ''.join(open(os.path.join(t, f), encoding='latin-1').read() for t in trees for f in os.listdir(t) if f.endswith('.lua'))
        for n in PROVEN:
            if not re.search(r'\.%s\b' % n, text):
                bad += 1
                print('FAIL PROVEN: no mod uses %s any more' % n)
        for i, (body, want) in enumerate(CASES):
            orig, new = (os.path.join(tmp, '%s%d' % (k, i)) for k in ('orig', 'new'))
            for d, b in ((orig, '\treturn 1'), (new, '\t' + body + '\n\treturn 1')):
                os.makedirs(d)
                with open(os.path.join(d, 'popup.lua'), 'w', newline='\n') as f:
                    f.write('function LuaThing:created(window)\n%s\nend\n' % b)
            got, _ = check_trees([new], known, classes, files, orig)
            if (want is None and got) or (want and not (len(got) == 1 and want in got[0])):
                bad += 1
                print('FAIL case %d (%r): expected %s, got %s' % (i, body, want or 'nothing', got))
    print('%d added lines of %d mods, %d cases, %d failed' % (lines, len(mods), len(CASES), bad))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
