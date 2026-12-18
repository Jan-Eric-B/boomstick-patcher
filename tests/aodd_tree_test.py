#!/usr/bin/env python3
"""Tests of tools/aodd_tree.py: the one "apply mod diffs to a scratch Lua tree" step of the harnesses.

Usage: python -I -B aodd_tree_test.py   (stdlib only; temp folders only)
Exit code 1 if any case fails.

Cases:
  1  a plain diff (boss-music) applies: its target file changes, the others stay as in lua-1.1.1
  2  a compact diff (downgrade, has =elided lines) applies: same result as the diff expanded by hand
  3  a diff whose context is broken in the tree raises ApplyError
  4  a target file missing from the tree raises ApplyError
  5  lua_tree(endless-2011, endless-roster) and the reverse order give the same endless.lua
"""
import os, shutil, sys, tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools'))
import paths  # noqa: E402
paths.need('scripts')
import aodd_diff, aodd_tree  # noqa: E402

LUA_SRC, LUA_DIFFS = aodd_tree.LUA_SRC, aodd_tree.LUA_DIFFS
results = []


def case(name):
    def run(fn):
        try:
            fn()
            results.append((name, None))
        except Exception as e:    # a failed check or a crash: both are a FAIL of this case
            results.append((name, '%s: %s' % (type(e).__name__, e)))
        return fn
    return run


def read(*p):
    with open(os.path.join(*p), 'rb') as f:
        return f.read()


class Work:
    """A temp folder, removed on exit."""
    def __enter__(self):
        self.d = tempfile.mkdtemp(prefix='aodd-tree-test-')
        return self.d

    def __exit__(self, *a):
        shutil.rmtree(self.d, ignore_errors=True)


def must_raise(fn):
    try:
        fn()
    except aodd_tree.ApplyError as e:
        return e
    raise AssertionError('no ApplyError')


@case('plain diff applies (boss-music)')
def _():
    with Work() as w:
        aodd_tree.lua_tree(w, ['boss-music'])
        assert read(w, 'assets.lua') != read(LUA_SRC, 'assets.lua'), 'assets.lua unchanged'
        same = [f for f in os.listdir(LUA_SRC) if f.endswith('.lua') and f != 'assets.lua']
        assert same and all(read(w, f) == read(LUA_SRC, f) for f in same), 'another file changed'


@case('compact diff applies (downgrade)')
def _():
    diff = os.path.join(LUA_DIFFS, 'downgrade.diff')
    assert read(diff).count(b'\n=elided ') > 0, 'downgrade.diff is no longer compact'
    with Work() as w:
        aodd_tree.lua_tree(w, ['downgrade'])
        assert read(w, 'infowindow.lua') != read(LUA_SRC, 'infowindow.lua'), 'infowindow.lua unchanged'
        with Work() as w2:   # the same diff, expanded by hand and applied as a plain diff
            expanded = os.path.join(w2, 'expanded.diff')
            with open(expanded, 'wb') as f:
                f.write(aodd_diff.expand_file(diff, root=LUA_SRC))
            tree = os.path.join(w2, 'tree')
            aodd_tree.lua_tree(tree, [])
            aodd_tree.apply_diff(expanded, tree, LUA_SRC)
            assert read(tree, 'infowindow.lua') == read(w, 'infowindow.lua')


@case('broken context raises ApplyError')
def _():
    with Work() as w:
        aodd_tree.lua_tree(w, [])
        p = os.path.join(w, 'assets.lua')
        with open(p, 'wb') as f:
            f.write(b'-- not the game\n' + read(LUA_SRC, 'assets.lua').replace(b'\n', b'\n--\n'))
        e = must_raise(lambda: aodd_tree.apply_diff(os.path.join(LUA_DIFFS, 'boss-music.diff'), w, LUA_SRC))
        assert e.mod == 'boss-music' and 'patch failed' in e.reason, e


@case('missing target file raises ApplyError')
def _():
    with Work() as w:
        aodd_tree.lua_tree(w, [])
        os.remove(os.path.join(w, 'assets.lua'))
        e = must_raise(lambda: aodd_tree.apply_diff(os.path.join(LUA_DIFFS, 'boss-music.diff'), w, LUA_SRC))
        assert 'assets.lua is missing' in e.reason, e
        e = must_raise(lambda: aodd_tree.lua_tree(os.path.join(w, 'again'), ['no-such-mod']))
        assert e.mod == 'no-such-mod', e
        aodd_tree.lua_tree(os.path.join(w, 'skip'), ['no-such-mod'], skip_missing=True)


@case('endless-2011 and endless-roster: either order, same endless.lua')
def _():
    with Work() as a, Work() as b:
        aodd_tree.lua_tree(a, ['endless-2011', 'endless-roster'])
        aodd_tree.lua_tree(b, ['endless-roster', 'endless-2011'])
        assert read(a, 'endless.lua') == read(b, 'endless.lua')
        assert read(a, 'endless.lua') != read(LUA_SRC, 'endless.lua')


def main():
    for name, err in results:
        print('PASS  %s' % name if err is None else 'FAIL  %s\n      %s' % (name, err))
    passed = sum(err is None for _, err in results)
    print('%d of %d passed' % (passed, len(results)))
    sys.exit(0 if passed == len(results) else 1)


if __name__ == '__main__':
    main()
