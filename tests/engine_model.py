"""The engine binding model of the Lua harnesses: which members of an engine class libgame 1.1.1 binds.

Sources: lua-bindings.tsv (generated from libgame, one of the engine tables of paths.py) plus SCRIPT_MEMBERS, the few members Backflip's
own 1.1.1 scripts use that the tsv lacks (script_member_faults proves each one in lua-1.1.1). Stdlib only; no mod
runtime Lua lives here.

Users:
  - mods-menu/harness/check_engine_calls.py (static check of the Mods page) and run_harness.py (hands class_members
    to its mocks) import bindings, CHAIN, SCRIPT_MEMBERS, class_members and script_member_faults through it;
  - declared_faults(declared) is the startup check of a strict mock (arsenal, restorations-2): the harness reads
    the member lists its Lua mock declares and every member the engine does not bind is a fault, so a mock cannot
    offer more than the device does (docs/add-a-mod.md: harness mocks only offer real bindings).
Without the engine tables a strict mock cannot be judged: declared_faults and mock_members say so in a line "skip: ...".

Usage as a script: python -I -B engine_model.py   (prints the faults of SCRIPT_MEMBERS; exit 1 if any)
"""
import os, re, sys

sys.dont_write_bytecode = True

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools'))
import paths  # noqa: E402

TSV, LUA_111 = paths.BINDINGS, paths.SCRIPTS

# engine classes and their bases (the lua-bindings.tsv class names), as the type information in libgame.so names them
# (_ZTIN6engine4TextE and so on): a Button, a Text and a ScrollView are Controls, a plain Window is not
CHAIN = {
    'Window': ('engine::ActorBase', 'engine::Window'),
    'Button': ('engine::ActorBase', 'engine::Window', 'engine::Control'),
    'Text': ('engine::ActorBase', 'engine::Window', 'engine::Control', 'engine::Text'),
    'ScrollView': ('engine::ActorBase', 'engine::Window', 'engine::Control', 'engine::ScrollView'),
    'Scrollbar': ('engine::ActorBase', 'engine::Window', 'engine::Scrollbar'),
}
# members the 1.1.1 scripts use that lua-bindings.tsv does not list (script_member_faults checks each in lua-1.1.1)
SCRIPT_MEMBERS = {
    'engine::ActorBase': {'read': ('size', 'anchor', 'spawn'), 'write': ('size', 'anchor', 'texture')},
    'engine::Text': {'read': ('options',), 'write': ('text', 'options', 'fx')},
    'engine::ScrollView': {'read': ('setVerticalScrollPercent',), 'write': ()},
    # MainGame: the tsv lists getScene under its base engine::BasicGame, and no row gives MainGame the `lua` table
    # (the Lua object of the game). getScene: arrow_volley_ammo.lua:25 (game = owner:getMainGame(); game:getScene()),
    # explosive_arrow_ammo.lua:19, util.lua:915; lua: ash.lua:235, enemyunit.lua:73 (getMainGame().lua:addGold)
    'game::MainGame': {'read': ('getScene', 'lua'), 'write': ()},
}


def bindings():
    """{tsv class: {'read': set, 'write': set}}: a lua_name_1.1.1 that differs from the C++ member is a property
    (CallMfn writes it, callConst reads it); one equal to the member is a method (readable)."""
    out = {}
    with open(TSV, encoding='utf-8') as f:
        head = f.readline().rstrip('\n').split('\t')
        ik, ic, im, il = (head.index(h) for h in ('kind', 'class_or_scope', 'member', 'lua_name_1.1.1'))
        for line in f:
            c = line.rstrip('\n').split('\t')
            if not c[il]:
                continue
            rw = out.setdefault(c[ic], {'read': set(), 'write': set()})
            if c[il] == c[im] or c[ik] == 'callConst':
                rw['read'].add(c[il])
            elif c[ik] == 'CallMfn':
                rw['write'].add(c[il])
    return out


def class_members(kind, tsv=None):
    """{'read': set, 'write': set} of an engine class of CHAIN with its bases."""
    tsv = tsv or bindings()
    out = {'read': set(), 'write': set()}
    for cls in CHAIN[kind]:
        for src in (tsv.get(cls, {}), SCRIPT_MEMBERS.get(cls, {})):
            for k in ('read', 'write'):
                out[k] |= set(src.get(k, ()))
    return out


def mock_members():
    """{class of CHAIN: class_members} for the mocks of the Mods page harness; {} without the engine tables: they allow every
    member then."""
    if not paths.have('bindings'):
        paths.left_out('members that the engine does not have', 'bindings')
        return {}
    tsv = bindings()
    return {kind: class_members(kind, tsv) for kind in CHAIN}


def script_member_faults():
    """The SCRIPT_MEMBERS that lua-1.1.1 never uses so (a write `.m =`, a read `.m` or `:m`)."""
    d = LUA_111
    text = ''.join(open(os.path.join(d, f), encoding='latin-1').read() for f in sorted(os.listdir(d)) if f.endswith('.lua'))
    bad = []
    for cls, rw in SCRIPT_MEMBERS.items():
        bad += ['%s.%s written' % (cls, k) for k in rw['write'] if not re.search(r'[\w\])]\.%s\s*=[^=]' % k, text)]
        bad += ['%s.%s read' % (cls, k) for k in rw['read'] if not re.search(r'[\w\])][.:]%s\b(?!\s*=[^=])' % k, text)]
    return bad


def declared_faults(declared, tsv=None, actor=False):
    """The declared mock members the engine does not bind, as fault strings.

    declared: {class: {'read': iterable, 'write': iterable}}. class is a CHAIN kind ('Text', with its bases) or a
    tsv class name ('engine::ParticleSystem', 'game::UserData'). A method counts as a read. A member is known when
    the tsv lists it for the class (with `actor`, also for engine::ActorBase, the base of every actor class) or
    SCRIPT_MEMBERS does. Another class name than those of the tsv and CHAIN is itself a fault."""
    if tsv is None and not paths.have('bindings'):
        paths.left_out('members that the mocks declare and the engine does not have', 'bindings')
        return []
    tsv = tsv or bindings()
    faults = []
    for cls in sorted(declared):
        if cls in CHAIN:
            known, where = class_members(cls, tsv), CHAIN[cls]
        else:
            where = ('engine::ActorBase', cls) if actor else (cls,)
            known = {'read': set(), 'write': set()}
            for c in where:
                for src in (tsv.get(c, {}), SCRIPT_MEMBERS.get(c, {})):
                    for k in ('read', 'write'):
                        known[k] |= set(src.get(k, ()))
            if cls not in tsv and cls not in SCRIPT_MEMBERS:
                faults.append("%s: not a class of lua-bindings.tsv" % cls)
                continue
        for mode in ('read', 'write'):
            for name in sorted(set(declared[cls].get(mode, ()))):
                if name not in known[mode]:
                    faults.append("%s.%s '%s': not in lua-bindings.tsv for %s, not in SCRIPT_MEMBERS"
                                  % (cls, mode, name, '/'.join(where)))
    return faults


if __name__ == '__main__':
    bad = script_member_faults()
    for b in bad:
        print('FAIL SCRIPT_MEMBERS %s, but lua-1.1.1 never does' % b)
    print('SCRIPT_MEMBERS: %d faults' % len(bad))
    sys.exit(1 if bad else 0)
