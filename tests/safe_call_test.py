"""The safe call of the mods (tools/aodd_try.py): an error in a mod stays inside it and leaves a note.

  python -I -B safe_call_test.py      (a Python with lupa, paths.py)

  the template   run in Lua 5.1: results pass through, the first error of each mod is kept in AODD_ERRORS and in the save
                 (aodd_err_<mod>: the build id, a space, the text), a note of another build is replaced, two copies of the
                 template are one, and it works without the Mods page, without a save and with a save that fails
  the diffs      every Lua mod that calls aodd_try carries the template itself, once, names itself in the call, and uses no
                 bare pcall; so each mod works alone and no new pcall swallows an error unseen
"""
import os, re, sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools'))
import paths  # noqa: E402
paths.need('lupa', 'scripts')
from lupa.lua51 import LuaRuntime  # noqa: E402
import aodd_diff  # noqa: E402
from aodd_tree import LUA_DIFFS, LUA_SRC  # noqa: E402
from aodd_try import SAFE_CALL  # noqa: E402

results = []


def check(name, ok, detail=''):
    results.append(bool(ok))
    if not ok:
        print('FAIL  %s  %s' % (name, detail))


SAVE_MOCK = '''
SAVE, WRITES = {}, 0
UserData = {instance = function() return {
    getValue = function(_, k) return SAVE[k] or "" end,
    setValue = function(_, k, v) WRITES = WRITES + 1; SAVE[k] = v end} end}
'''


def template():
    def lua(before, copies=1):
        rt = LuaRuntime(unpack_returned_tuples=True)
        rt.execute(before)
        for _ in range(copies):
            rt.execute(SAFE_CALL)
        return rt
    rt = lua(SAVE_MOCK + 'AODD_MODS = {build = "a1b2c3"}', copies=2)
    ok = rt.execute('''
        local ok, a, b, c = aodd_try("fast-forward", function(x, y) return x, nil, y end, 1, 3)
        return ok == true and a == 1 and b == nil and c == 3 and WRITES == 0 and next(AODD_ERRORS) == nil''')
    check('a call without an error: arguments and results pass, nothing is written', ok)
    ok = rt.execute('''
        local ok, err = aodd_try("fast-forward", function() error("first") end)
        aodd_try("fast-forward", function() error("second") end)
        aodd_try("arsenal", nil)
        return ok == false and string.find(err, "first", 1, true) ~= nil''')
    check('an error comes back as from pcall', ok)
    g = rt.globals()
    check('the first error of each mod is kept', 'first' in g.AODD_ERRORS['fast-forward'] and g.AODD_ERRORS['arsenal'] and g.WRITES == 2, g.WRITES)
    note = g.SAVE['aodd_err_fast_forward']
    check('the note in the save: build id, space, text', note.startswith('a1b2c3 ') and 'first' in note, note)
    rt.execute(SAFE_CALL)
    check('a later copy of the template keeps the notes', 'first' in g.AODD_ERRORS['fast-forward'])
    rt = lua(SAVE_MOCK + 'AODD_MODS = {build = "a1b2c3"}; SAVE.aodd_err_arsenal = "a1b2c3 older"; SAVE.aodd_err_downgrade = "ffffff old build"')
    rt.execute('aodd_try("arsenal", error, "new"); aodd_try("downgrade", error, string.rep("x", 900))')
    g = rt.globals()
    check('after a restart the first note of this build stays', g.SAVE['aodd_err_arsenal'] == 'a1b2c3 older', g.SAVE['aodd_err_arsenal'])
    check('a note of another build is replaced, at most 240 characters',
          g.SAVE['aodd_err_downgrade'] == ('a1b2c3 ' + 'x' * 240)[:240], g.SAVE['aodd_err_downgrade'])
    for what, before in (('without the Mods page', SAVE_MOCK), ('without a save', ''),
                         ('with a save that fails', 'UserData = {instance = function() error("no save") end}')):
        rt = lua(before)
        check('the safe call works ' + what, rt.execute('return aodd_try("arsenal", error, "oops") == false and AODD_ERRORS["arsenal"] == "oops"'))
    rt = lua(SAVE_MOCK)
    rt.execute('aodd_try("arsenal", function() error({}) end); aodd_try("arsenal", function() error() end)')
    check('an error that is no text is kept as text', isinstance(rt.globals().AODD_ERRORS['arsenal'], str))


def diffs():
    marker = SAFE_CALL.strip().split('\n')
    users = 0
    for fn in sorted(os.listdir(LUA_DIFFS)):
        mod = fn[:-5]
        text = aodd_diff.expand_file(os.path.join(LUA_DIFFS, fn), root=LUA_SRC).decode('latin-1')
        added = [l[1:] for l in text.split('\n') if l.startswith('+') and not l.startswith('+++ ')]
        whole = '\n'.join(added)
        code = whole.replace(SAFE_CALL.strip(), '')
        lines = [re.sub(r'--.*$', '', l) for l in code.split('\n')]
        calls = [m.group(1) for l in lines for m in re.finditer(r'\baodd_try\(([^,)]*)', l)]
        bare = [l.strip() for l in lines if re.search(r'(?<![\w.:])x?pcall\s*\(', l)]
        check('%s: no bare pcall' % mod, not bare, ' | '.join(bare))
        if calls:
            users += 1
            check('%s carries the safe call, once' % mod, whole.count(marker[0]) == 1 and whole.count(SAFE_CALL.strip()) == 1)
            names = {c.strip() for c in calls}
            if mod != 'mods-menu':   # the page also calls the actions of other mods
                check('%s names itself in each safe call' % mod, names == {'"%s"' % mod}, ' '.join(sorted(names)))
    check('mods with a safe call were found', users > 10, users)
    return users


def main():
    template()
    users = diffs()
    print('%d of %d passed, %d mods with the safe call' % (sum(results), len(results), users))
    return 0 if all(results) else 1


if __name__ == '__main__':
    sys.exit(main())
