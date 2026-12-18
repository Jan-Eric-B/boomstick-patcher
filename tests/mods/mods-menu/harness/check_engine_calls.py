"""Static check of the Mods page: every member or method the page code and its util.lua core use on engine objects
must be one the 1.1.1 scripts themselves use or that the engine table lua-bindings.tsv lists (stdlib only). The engine class
model is tests/engine_model.py (CHAIN, SCRIPT_MEMBERS, class_members), the one the desktop mocks use too.

Usage: python -I check_engine_calls.py [DIR] [-v]
  DIR  a patched Lua dir (the page function of optionsmenuwindow.lua and the core of util.lua); without it the text
       of tools/mk_mods_menu.py (PAGE, UTIL_CORE) is checked.
  -v   list every member with where it was found.
Each `x.member` and `x:method(` of the code (comments and strings removed) is looked up:
  - receivers of a known class (RECEIVER_CLASS: the scroll view, the scroll bar, labels, buttons, windows): the
    member must be one of that class or its bases (class_members: lua-bindings.tsv plus SCRIPT_MEMBERS);
  - other engine receivers by name: in the lua_name_1.1.1 and member columns of lua-bindings.tsv, else as `.member`
    / `:member` in the game's scripts;
  - members of the page's own Lua tables (OWN_RECEIVERS: the registry row m, the tab records, the colour table) are
    listed apart and not looked up.
SCRIPT_MEMBERS themselves must be used so in lua-1.1.1. Exit 1 when a member is found nowhere: the device would
raise "attempted to access non-readable property" (or ignore the write) where the desktop mocks might not.
"""
import os, pathlib, re, sys

sys.path.insert(0, next(str(d / 'tools') for d in pathlib.Path(__file__).resolve().parents if (d / 'tools' / 'paths.py').is_file()))
import paths  # noqa: E402
paths.need('bindings', 'scripts')
import mk_mods_menu as gen  # noqa: E402
from engine_model import bindings, CHAIN, SCRIPT_MEMBERS, class_members, script_member_faults  # noqa: E402

OWN_RECEIVERS = {
    'm': 'a registry row', 'aodd_m': 'a registry row', 'AODD_MODS': 'the registry', 'x': 'a registry row',
    't': 'a tab record', 'u': 'a tab record', 'aodd_c': 'the colour table', 'string': 'Lua string library',
    'math': 'Lua math library', 'table': 'Lua table library', '_G': 'Lua globals', 'tabs': 'the tab records',
}
# the page's receivers whose class is known (names as in tools/mk_mods_menu.py PAGE)
RECEIVER_CLASS = {
    'view': 'ScrollView', 'bar': 'Scrollbar', 'label': 'Text', 'word': 'Text', 'status': 'Text',
    'layer': 'Window', 'page': 'Window', 'over': 'Window', 'box': 'Window', 'region': 'Window', 'content': 'Window',
    'top': 'Window', 'right': 'Window', 'bottom': 'Window', 'active': 'Window', 'check': 'Window',
    'button': 'Button', 'inactive': 'Button', 'back': 'Button', 'mods_button': 'Button',
}
SEP_RE = re.compile(r'([.:])\s*([A-Za-z_]\w*)')
RECV_RE = re.compile(r'([A-Za-z_]\w*|\)|\])\s*$')


def members(line):
    """(receiver, separator, name) of each member access of a line; receiver is the identifier, ) or ] before it."""
    out = []
    for m in SEP_RE.finditer(line):
        r = RECV_RE.search(line[:m.start()])
        if r:
            out.append((r.group(1), m.group(1), m.group(2)))
    return out


def strip(code):
    """Lua code without comments and string literals (enough for these scripts: no long strings)."""
    out = []
    for line in code.split('\n'):
        line = re.sub(r'"(?:\\.|[^"\\])*"', '""', line)
        line = re.sub(r"'(?:\\.|[^'\\])*'", "''", line)
        line = line.split('--', 1)[0]
        out.append(line.replace('..', ' ~ '))
    return '\n'.join(out)


def known_members():
    tsv = {}
    with open(paths.BINDINGS, encoding='utf-8') as f:
        head = f.readline().rstrip('\n').split('\t')
        ci, cm, cn = head.index('class_or_scope'), head.index('member'), head.index('lua_name_1.1.1')
        for line in f:
            c = line.rstrip('\n').split('\t')
            for name in (c[cn], c[cm]):
                if name:
                    tsv.setdefault(name, c[ci])
    src = {}
    d = paths.SCRIPTS
    for fn in sorted(os.listdir(d)):
        if fn.endswith('.lua'):
            text = strip(open(os.path.join(d, fn), encoding='latin-1').read())
            for i, line in enumerate(text.split('\n'), 1):
                for _r, _s, name in members(line):
                    src.setdefault(name, '%s:%d' % (fn, i))
    return tsv, src


def page_code(src_dir):
    if not src_dir:
        return gen.UTIL_CORE + gen.PAGE + gen.PAGE_CALL, 'tools/mk_mods_menu.py'
    util = open(os.path.join(src_dir, 'util.lua'), encoding='latin-1').read()
    opt = open(os.path.join(src_dir, 'optionsmenuwindow.lua'), encoding='latin-1').read()
    head = 'local function %s(window)\n' % gen.PAGE_FUNCTION
    a = opt.index(head)
    return util[util.index('-- aodd v4 mod mods-menu: run-time switches'):] + opt[a:opt.index('\nend\n', a) + 5], src_dir


def main(argv):
    verbose = '-v' in argv
    args = [a for a in argv[1:] if a != '-v']
    code, where = page_code(args[0] if args else None)
    tsv, src = known_members()
    classes = {k: class_members(k) for k in CHAIN}
    used = {}
    bad, own, ok = [], [], []
    for line in strip(code).split('\n'):
        for recv, sep, name in members(line):
            kind = RECEIVER_CLASS.get(recv)
            if kind is None:
                used.setdefault((name, sep), set()).add(recv)
                continue
            # a write when the member is assigned (x.m = ...), else a read or a call
            rest = line[line.index(sep + name, line.index(recv)) + len(sep + name):] if sep + name in line else ''
            mode = 'write' if sep == '.' and re.match(r'\s*=[^=]', rest) else 'read'
            entry = '%s%s on %s (%s, %s)' % (sep, name, recv, kind, mode)
            (ok if name in classes[kind][mode] else bad).append(entry)
    bad += ['SCRIPT_MEMBERS %s, but lua-1.1.1 never does' % f for f in script_member_faults()]
    ok, bad = sorted(set(ok)), sorted(set(bad))
    for (name, sep), recvs in sorted(used.items()):
        engine_recvs = sorted(r for r in recvs if r not in OWN_RECEIVERS)
        if not engine_recvs:
            own.append('%s%s on %s' % (sep, name, ', '.join(sorted(recvs))))
            continue
        found = []
        if name in tsv:
            found.append('bindings (%s)' % tsv[name])
        if name in src:
            found.append('1.1.1 %s' % src[name])
        line = '%s%-28s on %-44s %s' % (sep, name, ', '.join(engine_recvs)[:44], '; '.join(found) or 'NOT FOUND')
        (ok if found else bad).append(line)
    print('Mods page engine members (%s): %d found, %d own-table members, %d not found' % (where, len(ok), len(own), len(bad)))
    if verbose:
        for line in ok:
            print('  ' + line)
        print('own tables: ' + '; '.join(own))
    for line in bad:
        print('FAIL ' + line)
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
