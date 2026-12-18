#!/usr/bin/env python3
"""Apply the Lua mod diffs to a scratch copy of the game's Lua scripts: the one apply step of the test harnesses.

Test code only: no hashed build tool imports or names this module, so it is not part of any content id. (The
build's own byte-writing code is tools/aodd_apply.py; this module is the harnesses' "patched tree" step.)

  apply_diff(diff_path, tree, original_root)
      Expand the diff (tools/aodd_diff.py, a compact diff gets its removed lines from original_root, the
      unpatched tree) and apply it to TREE with the build's applier, tools/unidiff.py (as GNU patch -p1 --fuzz=0
      --binary). ApplyError (.mod, .reason) when a target file is missing from TREE or
      a hunk does not apply (reason "patch failed: ...").
      original_root is a folder today; a later build use may pass a function that reads an original by name.
  lua_tree(dest, mods, diff_dir=..., lua_src=..., skip_missing=False)
      Copy every *.lua of lua_src (default: the scripts of tools/paths.py) into dest, then apply the diffs of the mods in order.
      A mod without a diff in diff_dir is an error, or skipped with skip_missing (smali and file mods have none).
  planned_lua_mods(plan_args)
      The Lua mods, in apply order, of `aodd_mods.py plan PATCHES PLAN_ARGS...` (e.g. ['--preset', 'full']).

Command line (stdlib only). Exit 1 with "FAIL apply MOD: reason":
  python -I -B aodd_tree.py lua-tree DEST [--skip-missing] MOD...
  python -I -B aodd_tree.py lua-tree DEST [--skip-missing] --plan PLAN_ARGS...
"""
import os, shutil, subprocess, sys, tempfile

sys.dont_write_bytecode = True
TOOLS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TOOLS)
from paths import PATCHES, SCRIPTS as LUA_SRC  # noqa: E402
import aodd_diff  # noqa: E402
import unidiff  # noqa: E402

LUA_DIFFS = os.path.join(PATCHES, 'lua')


class ApplyError(Exception):
    """A diff that does not apply: .mod is the diff's file name (without .diff), the message says why."""

    def __init__(self, mod, reason):
        super().__init__('%s.diff: %s' % (mod, reason))
        self.mod, self.reason = mod, reason


def apply_diff(diff_path, tree, original_root):
    """Apply one (possibly compact) diff to tree, in place."""
    name = os.path.basename(diff_path)
    mod = name[:-5] if name.endswith('.diff') else name
    try:
        expanded = aodd_diff.expand_file(diff_path, root=original_root)
        lines = aodd_diff.split_lines(expanded)
        in_body = aodd_diff.hunk_body(lines)
    except (aodd_diff.DiffError, OSError) as e:
        raise ApplyError(mod, e)
    for line, body in zip(lines, in_body):
        if not body and line.startswith(b'+++ '):
            path = aodd_diff.target(line)
            if path != 'dev/null' and not os.path.isfile(os.path.join(tree, path)):
                raise ApplyError(mod, 'target %s is missing from the tree' % path)
    fd, tmp = tempfile.mkstemp(suffix='.diff')
    try:
        with os.fdopen(fd, 'wb') as f:
            f.write(expanded)
        unidiff.apply_diff(tmp, tree)
    except unidiff.PatchError as e:
        raise ApplyError(mod, 'patch failed: %s' % e)
    finally:
        os.remove(tmp)


def lua_tree(dest, mods, diff_dir=LUA_DIFFS, lua_src=LUA_SRC, skip_missing=False):
    """dest = a copy of the *.lua of lua_src with the diffs of mods applied in order; returns dest."""
    os.makedirs(dest, exist_ok=True)
    for fn in os.listdir(lua_src):
        if fn.endswith('.lua'):
            shutil.copy(os.path.join(lua_src, fn), dest)
    for m in mods:
        diff = os.path.join(diff_dir, m + '.diff')
        if not os.path.isfile(diff):
            if skip_missing:
                continue
            raise ApplyError(m, 'no such diff in %s' % diff_dir)
        apply_diff(diff, dest, lua_src)
    return dest


def planned_lua_mods(plan_args, patches=PATCHES):
    """The Lua mods of the build plan for plan_args, in apply order (the plan's "patch NAME lua" lines)."""
    r = subprocess.run([sys.executable, '-I', '-B', os.path.join(TOOLS, 'aodd_mods.py'), 'plan', patches]
                       + list(plan_args), capture_output=True, text=True)
    if r.returncode:
        raise ApplyError('plan', r.stderr.strip())
    rows = [l.split('\t') for l in r.stdout.splitlines()]
    return [c[1] for c in rows if len(c) >= 3 and c[0] == 'patch' and c[2] == 'lua']


def main(a):
    if len(a) < 2 or a[0] != 'lua-tree':
        sys.exit(__doc__)
    dest, rest, skip = a[1], a[2:], False
    if rest[:1] == ['--skip-missing']:
        skip, rest = True, rest[1:]
    try:
        if rest[:1] == ['--plan']:
            rest = planned_lua_mods(rest[1:])
        lua_tree(dest, rest, skip_missing=skip)
    except ApplyError as e:
        sys.exit('FAIL apply %s: %s' % (e.mod, e.reason))


if __name__ == '__main__':
    main(sys.argv[1:])
