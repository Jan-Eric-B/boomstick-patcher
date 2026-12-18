#!/usr/bin/env python3
"""Tests of the compact diff format.

Usage: python -I aodd_diff_test.py   (stdlib only; GNU diff and patch on PATH, as for the generators)
Exit code 1 if any case fails.

Cases:
  M3  a removed Lua comment line ("-- old<TAB>comment", diff line "--- old...") is a hunk body line: write_diff
      (compact_text) elides it with its run, expand_text restores it, and the expanded diff
      applies with patch -p1 --fuzz=0.
  M4  a CRLF diff is refused by expand and compact (functions and CLI) with a message naming the cause.
  N3  Manifest.resolve on a small built manifest (logical hit, constants_ fallback, no hit), used by
      `aodd_lua.py map` and `aodd_diff.py expand --lua`; and on the real decode's manifest.db if present.
  gen write_diff(compact=True) refuses (GenError, no file) a compactor whose output does not expand back.
"""
import os, shutil, subprocess, sys, tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools'))
import paths  # noqa: E402

TOOLS = paths.TOOLS
import aodd_diff, aodd_gen, aodd_lua  # noqa: E402

ORIGINAL = b'x\na\n-- old\tcomment\nb\ny\n'
PATCHED = b'x\ny\n'
SUFFIX = 'yvkcw7pgvacbf5hgc4w2itjprkbqu2h7'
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


def check(cond, msg):
    if not cond:
        raise AssertionError(msg)


def tool(*args):
    return subprocess.run([sys.executable, '-I'] + list(args), capture_output=True)


def comment_mod(work):
    """The plain and the compact diff of the fixture, both written by write_diff."""
    src = os.path.join(work, 'src')
    os.makedirs(src)
    with open(os.path.join(src, 't.lua'), 'wb') as f:
        f.write(ORIGINAL)
    files = {'t.lua': [aodd_gen.Sub('a\n-- old\tcomment\nb\n', '')]}
    plain = b'--- a/t.lua\n+++ b/t.lua\n@@ -1,5 +1,2 @@\n x\n-a\n--- old\tcomment\n-b\n y\n'
    packed = open(aodd_gen.write_diff('packed', files, src, os.path.join(work, 'out'), os.path.join(work, 'gen'),
                                      compact=True), 'rb').read()
    return src, plain, packed


@case('M3 removed "-- " comment line: part of its run in write_diff, compact, expand, patch -p1 --fuzz=0')
def _():
    work = tempfile.mkdtemp(prefix='aodd_diff_test_')
    try:
        src, plain, packed = comment_mod(work)
        check(aodd_diff.compact_text(plain) == packed, 'compact_text differs from write_diff(compact=True)')
        check(b'\n=elided 3 ' in packed and b'old' not in packed, 'not one elision of 3 lines: %r' % packed)
        back = aodd_diff.expand_text(packed, lambda p: open(os.path.join(src, p), 'rb').read())
        check(back == plain, 'expand_text does not give the plain diff back: %r' % back)
        cli = tool(os.path.join(TOOLS, 'aodd_diff.py'), 'expand', os.path.join(work, 'out', 'packed.diff'), src)
        check(cli.returncode == 0 and cli.stdout == plain, 'CLI expand: exit %d %r' % (cli.returncode, cli.stderr))
        tree = os.path.join(work, 'tree')
        os.makedirs(tree)
        shutil.copy(os.path.join(src, 't.lua'), tree)
        p = subprocess.run(['patch', '-p1', '--fuzz=0', '--binary'], cwd=tree, input=back, capture_output=True)
        check(p.returncode == 0, 'patch failed: %r' % (p.stdout + p.stderr))
        got = open(os.path.join(tree, 't.lua'), 'rb').read()
        check(got == PATCHED, 'patched file %r' % got)
    finally:
        shutil.rmtree(work, ignore_errors=True)


@case('write_diff stores a run of two removed lines as count and hash, a single line as it is')
def _():
    work = tempfile.mkdtemp(prefix='aodd_diff_test_')
    try:
        src = os.path.join(work, 'src')
        os.makedirs(src)
        with open(os.path.join(src, 't.lua'), 'wb') as f:
            f.write(b'one\n-- two\nthree\n4\n5\n6\n7\n8\nnine\n10\n')
        files = {'t.lua': [aodd_gen.Region('-- two\n', 'three\n', [aodd_gen.Replace('2\n')]), aodd_gen.Sub('nine\n', '9\n')]}
        made = open(aodd_gen.write_diff('m', files, src, os.path.join(work, 'out'), os.path.join(work, 'gen')), 'rb').read()
        check(b'\n=elided 2 ' in made and b'two' not in made and b'three' not in made, 'the run of two: %r' % made)
        check(b'\n-nine\n' in made, 'the single line: %r' % made)
        back = aodd_diff.expand_text(made, lambda p: open(os.path.join(src, p), 'rb').read())
        check(b'\n--- two\n-three\n+2\n' in back, 'the removed comment line comes back whole: %r' % back)
    finally:
        shutil.rmtree(work, ignore_errors=True)


@case('M3 hunk counts: a "+++ " added line and a "\\ No newline" line stay body lines')
def _():
    d = b'--- a/f\n+++ b/f\n@@ -1,2 +1,2 @@\n--- c\n-z\n\\ No newline at end of file\n+++ d\n+z\n'
    check(aodd_diff.hunk_body(aodd_diff.split_lines(d)) == [False] * 3 + [True] * 5, 'hunk_body mask')
    packed = aodd_diff.compact_text(d)
    check(packed.count(b'\n--- ') == 1 and b'--- c' in packed, 'a run before "\\ No newline" is kept: %r' % packed)
    check(aodd_diff.expand_text(packed, lambda p: b'-- c\nz') == packed, 'no elision: expands to itself')


@case('M4 a CRLF diff is refused by compact_text, expand_text and the CLI')
def _():
    work = tempfile.mkdtemp(prefix='aodd_diff_test_')
    try:
        src, plain, packed = comment_mod(work)
        for name, fn in (('compact_text', lambda d: aodd_diff.compact_text(d)),
                         ('expand_text', lambda d: aodd_diff.expand_text(d, lambda p: ORIGINAL))):
            for d in (plain, packed):
                try:
                    fn(d.replace(b'\n', b'\r\n'))
                    raise AssertionError('%s accepted a CRLF diff' % name)
                except aodd_diff.DiffError as e:
                    check('CRLF line ends' in str(e) and '.gitattributes' in str(e), '%s message: %s' % (name, e))
        crlf = os.path.join(work, 'crlf.diff')
        with open(crlf, 'wb') as f:
            f.write(packed.replace(b'\n', b'\r\n'))
        for args in (('expand', crlf, src), ('compact', crlf)):
            cli = tool(os.path.join(TOOLS, 'aodd_diff.py'), *args)
            check(cli.returncode == 1 and b'CRLF line ends' in cli.stderr, 'CLI %s: exit %d %r'
                  % (args[0], cli.returncode, cli.stderr))
    finally:
        shutil.rmtree(work, ignore_errors=True)


def build_manifest(strings, mapping):
    """A one-variant manifest.db: global strings {id: name}, mapping [(logical id, physical id)], all present."""
    ld = lambda f, b: aodd_lua.enc_varint(f << 3 | 2) + aodd_lua.enc_varint(len(b)) + b
    vi = lambda f, n: aodd_lua.enc_varint(f << 3) + aodd_lua.enc_varint(n)
    head = b''.join(ld(3, vi(1, i) + ld(2, s.encode('utf-8'))) for i, s in strings.items()) + vi(4, 1)
    body = (b''.join(ld(2, vi(1, p)) for _, p in mapping)
            + b''.join(ld(4, vi(1, lg) + vi(2, p)) for lg, p in mapping))
    return aodd_lua.enc_messages([head, vi(1, 0) + vi(2, 0), body])


@case('N3 Manifest.resolve on a built manifest; map and expand --lua use it')
def _():
    work = tempfile.mkdtemp(prefix='aodd_diff_test_')
    try:
        phys_c = 'constants-%s.lua' % SUFFIX
        data = build_manifest({1: 'menu/coin.lua', 2: 'coin-abc.lua', 3: 'platform/android/constants.lua',
                               4: phys_c, 5: 'menu/t.lua', 6: 't-xyz.lua'}, [(1, 2), (3, 4), (5, 6)])
        m = aodd_lua.Manifest(data)
        check(m.resolve('coin.lua') == {'coin-abc.lua'}, 'logical hit: %r' % m.resolve('coin.lua'))
        check(m.resolve('constants_%s.lua' % SUFFIX) == {phys_c}, 'constants_ fallback')
        check(m.resolve('constants_%s.lua' % ('z' * 32)) == set(), 'unknown constants_ suffix')
        check(m.resolve('nope.lua') == set(), 'no hit')
        db = os.path.join(work, 'archondb')
        os.makedirs(db)
        with open(os.path.join(db, 'manifest.db'), 'wb') as f:
            f.write(data)
        mp = os.path.join(db, 'manifest.db')
        r = tool(os.path.join(TOOLS, 'aodd_lua.py'), 'map', mp, 'constants_%s.lua' % SUFFIX)
        check(r.returncode == 0 and r.stdout.strip() == phys_c.encode(), 'map: %d %r' % (r.returncode, r.stdout))
        r = tool(os.path.join(TOOLS, 'aodd_lua.py'), 'map', mp, 'nope.lua')
        check(r.returncode == 2 and b'nope.lua maps to 0 physical files: []' in r.stderr, 'map miss: %r' % r.stderr)
        _, plain, packed = comment_mod(os.path.join(work, 'mod'))
        with open(os.path.join(db, 't-xyz.lua'), 'wb') as f:
            f.write(ORIGINAL)
        check(aodd_diff.expand_file(os.path.join(work, 'mod', 'out', 'packed.diff'), archondb=db) == plain,
              'expand_file --lua')
    finally:
        shutil.rmtree(work, ignore_errors=True)


@case('N3 Manifest.resolve on the game\'s manifest')
def _():
    if not paths.have('scripts'):
        return paths.left_out('N3 Manifest.resolve on the game\'s manifest', 'scripts')
    m = aodd_lua.Manifest(open(os.path.join(paths.SCRIPTS, 'manifest.db'), 'rb').read())
    check(m.resolve('coinstore.lua') == {'coinstore-cdzrszrqzhyuifgcbh3xptld2a5xkfzm.lua'}, 'coinstore.lua')
    check(m.resolve('constants_%s.lua' % SUFFIX) == {'constants-%s.lua' % SUFFIX}, 'Android constants')
    check(len(m.resolve('constants.lua')) == 4, 'constants.lua is ambiguous (4 platforms)')


@case('gen write_diff(compact=True) refuses a compact diff that does not expand back')
def _():
    real = aodd_diff.compact_text
    lossy = (('drops a context line', b'\n y\n', b'\n', 'does not expand: '),
             ('changes the old file name', b'--- a/t.lua', b'--- a/u.lua', 'does not expand back to the plain'))
    for what, old, new, msg in lossy:
        work = tempfile.mkdtemp(prefix='aodd_diff_test_')
        try:
            aodd_diff.compact_text = lambda d, min_run=1: real(d).replace(old, new, 1)
            try:
                comment_mod(work)
                raise AssertionError('write_diff accepted a compactor that %s' % what)
            except aodd_gen.GenError as e:
                check('packed: ' in str(e) and msg in str(e), '%s: message: %s' % (what, e))
            check(not os.path.exists(os.path.join(work, 'out', 'packed.diff')), '%s: packed.diff written' % what)
        finally:
            aodd_diff.compact_text = real
            shutil.rmtree(work, ignore_errors=True)


def main():
    for name, err in results:
        if err is None:
            print('PASS  %s' % name)
        else:
            print('FAIL  %s\n      %s' % (name, err))
    passed = sum(err is None for _, err in results)
    print('%d of %d passed' % (passed, len(results)))
    sys.exit(0 if passed == len(results) else 1)


if __name__ == '__main__':
    main()
