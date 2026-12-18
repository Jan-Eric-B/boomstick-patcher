#!/usr/bin/env python3
"""Fixture tests for tools/regen.py: the check that every shipped lua/ and smali/
diff equals what its generator writes, and the writer that restores it.

Usage: python -I -B regen_test.py   (stdlib only; about 5 seconds)
Each case works on its own temp copy of patches/ and tools/ (never the real folder, never local.conf,
keys or the stores), runs the copied tool as a subprocess with the real lua-1.1.1, and checks the
exit code and output. No decode is passed: the copy has no local.conf, so the smali diffs are "not checked" and the
rest (every diff of patches/lua) is compared, which keeps a run short.
Prints one line per case and "N of M passed"; exit code 1 if any case failed.

Cases: 1 a clean copy has 0 differ; 2 a changed line in a shipped diff: DIFFERS and exit 1; 3 an orphan
patches/lua/zzz.diff: an ownership error and exit 1; 4 --write restores the file of case 2 (and --check passes); 5
--only with an unknown mod: exit 1 (and --only on an unchanged mod passes while another diff differs).
"""
import os, shutil, subprocess, sys, tempfile

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools'))
import paths  # noqa: E402
paths.need('scripts')
import regen as REGEN  # noqa: E402

PATCHING, LUA = paths.PATCHER, paths.SCRIPTS
VICTIM = 'lua/arsenal.diff'     # the diff the cases edit (written by mk_arsenal.py)
OTHER = 'lua/tower-top.diff'    # a diff left alone (written by mkluadiffs.py)
# what a run without a decode compares: every diff in patches/lua, and the generators that do not need a decode
LUA_DIFFS = sum(f.endswith('.diff') for f in os.listdir(os.path.join(PATCHING, 'patches', 'lua')))
RUN = sum(need != 'required' for _, _, need in REGEN.GENERATORS)


def make_copy(root):
    """A patcher in root/ with copies of patches/ and tools/, without bytecode."""
    for sub in ('patches', 'tools'):
        shutil.copytree(os.path.join(PATCHING, sub), os.path.join(root, sub), ignore=shutil.ignore_patterns('__pycache__'))
    return root


def regen(copy, *args):
    tool = os.path.join(copy, 'tools', 'regen.py')
    r = subprocess.run([sys.executable, '-I', '-B', tool, '--lua', LUA] + list(args), capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


def damage(copy, rel=VICTIM):
    path = os.path.join(copy, 'patches', rel)
    data = open(path, 'rb').read()
    assert b'\n+' in data
    open(path, 'wb').write(data.replace(b'\n+', b'\n+ hand edit ', 1))


def expect(out, code, want_code, has=(), lacks=()):
    bad = []
    if code != want_code:
        bad.append('exit %d, expected %d' % (code, want_code))
    bad += ['missing %r' % h for h in has if h not in out]
    bad += ['unexpected %r' % l for l in lacks if l in out]
    return bad


def case1(copy):
    code, out = regen(copy, '--check')
    return expect(out, code, 0, has=['%d diffs, %d generators, 0 differ' % (LUA_DIFFS, RUN)], lacks=['DIFFERS', 'ERROR'])


def case2(copy):
    damage(copy)
    code, out = regen(copy, '--check')
    return expect(out, code, 1, has=['DIFFERS %s (mk_arsenal.py)' % VICTIM, '%d diffs, %d generators, 1 differ' % (LUA_DIFFS, RUN)],
                  lacks=['ERROR'])


def case3(copy):
    shutil.copyfile(os.path.join(copy, 'patches', OTHER), os.path.join(copy, 'patches', 'lua', 'zzz.diff'))
    code, out = regen(copy, '--check')
    bad = expect(out, code, 1, has=['ERROR orphan shipped diff lua/zzz.diff'])
    damage(copy)       # a write must refuse while an ownership error stands
    code, out = regen(copy, '--write')
    return bad + expect(out, code, 1, has=['nothing written'], lacks=['wrote '])


def case4(copy):
    damage(copy)
    code, out = regen(copy, '--write')
    bad = expect(out, code, 0, has=['wrote %s (mk_arsenal.py)' % VICTIM, '1 changed'])
    shipped = os.path.join(copy, 'patches', VICTIM)
    real = os.path.join(PATCHING, 'patches', VICTIM)
    if open(shipped, 'rb').read() != open(real, 'rb').read():
        bad.append('%s differs from the real shipped diff after --write' % VICTIM)
    if [f for f in os.listdir(os.path.dirname(shipped)) if f.endswith('.part')]:
        bad.append('a .part file was left behind')
    code, out = regen(copy, '--check')
    bad += expect(out, code, 0, has=['0 differ'])
    code, out = regen(copy, '--write')
    return bad + expect(out, code, 0, has=['0 changed'])


def case5(copy):
    code, out = regen(copy, '--check', '--only', 'no-such-mod')
    bad = expect(out, code, 1, has=['ERROR --only no-such-mod'])
    damage(copy)
    code, out = regen(copy, '--check', '--only', 'tower-top')
    bad += expect(out, code, 0, has=['1 diffs, %d generators, 0 differ' % RUN], lacks=['DIFFERS'])
    code, out = regen(copy, '--check', '--only', 'arsenal')
    return bad + expect(out, code, 1, has=['DIFFERS %s' % VICTIM])


CASES = [
    ('1 a clean copy: 0 differ', case1),
    ('2 a changed line in a shipped diff: DIFFERS, exit 1', case2),
    ('3 an orphan lua/zzz.diff: ownership error, exit 1, --write refuses', case3),
    ('4 --write restores the changed diff, --check then passes', case4),
    ('5 --only: unknown mod exit 1, a known mod is checked alone', case5),
]


def main():
    failed = 0
    root = tempfile.mkdtemp(prefix='regen-test-')
    try:
        for i, (name, fn) in enumerate(CASES):
            copy = make_copy(os.path.join(root, str(i)))
            bad = fn(copy)
            if bad:
                failed += 1
                print('FAIL %s: %s' % (name, '; '.join(bad)))
            else:
                print('ok   %s' % name)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print('%d of %d passed' % (len(CASES) - failed, len(CASES)))
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
