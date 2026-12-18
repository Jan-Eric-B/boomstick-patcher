#!/usr/bin/env python3
"""Fast tests of tools/aodd_build.py, the one build pipeline: no decode, no apktool, no APK, no phone.

Usage: python -I -B aodd_build_test.py   (stdlib only; Git Bash for the wrapper case: env AODD_BASH, else bash)
Exit code = number of failed cases.

Cases:
  out names     check_out_name refuses the three historic names (any case), the v4 and historic new-form names,
                and accepts the names the patcher makes
  java order    find_java_bin with fake JDK folders: JAVA_HOME, then jdk in local.conf, then PATH; a JAVA_HOME
                without java falls through; none found is a BuildError
  plan args     the command line maps --ipa, --apk110, --mod-src NAME=FILE and --switch NAME=on|off (and the
                pass-through options) to the planner arguments of the old bash loop, in command-line order;
                bad forms are refused with the bash messages
  apktool       an explicit apktool (--apktool, $APKTOOL) that does not exist is refused, not skipped
  ffmpeg        only a plan with a converter that runs ffmpeg asks for it (text-fixes, the pages and the pictures do not)
  wrappers      build-armbat-apk.sh --plan, boomstick.py --plan and aodd_build.py --plan print the same content
                id for --preset fixes (one pipeline: the wrappers cannot drift)
"""
import os, re, shutil, subprocess, sys, tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools'))
import paths  # noqa: E402

PT = paths.PATCHER
sys.dont_write_bytecode = True
import aodd_build as B  # noqa: E402

BASH = os.environ.get('AODD_BASH') or shutil.which('bash')
CASES = []


def case(fn):
    CASES.append(fn)
    return fn


def refused(fn, *a):
    """The BuildError message of fn(*a), or None when it does not raise."""
    try:
        fn(*a)
    except B.BuildError as e:
        return str(e)
    return None


@case
def out_names(tmp):
    bad = []
    for n in B.PROTECTED:
        for v in (n, n.upper(), n.lower(), n.swapcase()):
            msg = refused(B.check_out_name, os.path.join(tmp, v))
            if not msg or 'refusing to overwrite' not in msg:
                bad.append('not refused: %r (%s)' % (v, msg))
    for v in ('AoD Defense 1.1.1 (Armbat patch v4, notch).apk', 'AODD 1.1.1 v4 full 2026-12-09 abcdef.apk',
              'AoDD 1.1.1 v1 x.apk', 'aodd 1.1.1 v2 x.apk', 'AoDD 1.1.1 v3 reference 2026-12-09 089ad9.apk'):
        if not refused(B.check_out_name, os.path.join(tmp, v)):
            bad.append('not refused: %r' % v)
    for v in ('AoDD 1.1.1 Boomstick 1.0.0 fixes 2026-12-18 70a802.apk', 'AoDD 1.1.1 v4.2 fixes 2026-12-12 70a802.apk', 'AoDD 1.1.1 v4.1 full 2026-12-10 abcdef.apk',
              'AoDD 1.1.1 v3 base 2026-12-12 6f5d0b.apk', 'fixes.apk'):
        msg = refused(B.check_out_name, os.path.join(tmp, v))
        if msg:
            bad.append('refused: %r (%s)' % (v, msg))
    return bad


def fake_jdk(root, name, java=True):
    d = os.path.join(root, name, 'bin')
    os.makedirs(d)
    if java:
        open(os.path.join(d, 'java' + B.EXE), 'w').close()
    return os.path.join(root, name)


@case
def java_order(tmp):
    home, conf_jdk, path_jdk = (fake_jdk(tmp, n) for n in ('home', 'conf', 'path'))
    empty = fake_jdk(tmp, 'empty', java=False)
    on_path = lambda name: os.path.join(path_jdk, 'bin', name + B.EXE) if name == 'java' else None  # noqa: E731
    nowhere = lambda name: None  # noqa: E731
    bin_of = lambda d: os.path.join(d, 'bin')  # noqa: E731
    want = [
        ('JAVA_HOME first', {'JAVA_HOME': home}, {'jdk': conf_jdk}, on_path, bin_of(home)),
        ('then local.conf jdk', {}, {'jdk': conf_jdk}, on_path, bin_of(conf_jdk)),
        ('then PATH', {}, {}, on_path, os.path.dirname(os.path.realpath(on_path('java')))),
        ('JAVA_HOME without java', {'JAVA_HOME': empty}, {'jdk': conf_jdk}, on_path, bin_of(conf_jdk)),
    ]
    bad = []
    for what, env, conf, which, exp in want:
        try:
            got = B.find_java_bin(conf, environ=env, which=which)
        except B.BuildError as e:
            got = 'BuildError: %s' % e
        if got != exp:
            bad.append('%s: %r, expected %r' % (what, got, exp))
    if not refused(B.find_java_bin, {}, {}, nowhere):
        bad.append('no JDK anywhere: no BuildError')
    return bad


@case
def plan_args(tmp):
    ipa, apk110, src = (os.path.join(tmp, n) for n in ('my.ipa', 'my110.apk', 'other src.ipa'))
    for f in (ipa, apk110, src):
        open(f, 'w').close()
    fw = lambda f: os.path.abspath(f).replace('\\', '/')  # noqa: E731
    argv = ['--preset', 'full', '--ipa', ipa, '--switch', 'arsenal=off', '--add', 'msaa', '--apk110', apk110,
            '--mod-src', 'old-sounds=' + src, '--switch', 'all=on', '--no-mod', 'tower-top', '--mod', 'x',
            '--no-default-mods', '--label', 'test', '--profile', 'v4.2', '--apk', 'orig.apk', '--out', 'o.apk']
    # the old bash loop (build-armbat-apk.sh before 2026-12-12, lines 137-163): each option in turn, --ipa and
    # --apk110 as --src ROLE FILE, --mod-src NAME=FILE split, --switch NAME=on|off split; --apk and --out apart
    want = ['--preset', 'full', '--src', 'ipa', fw(ipa), '--switch', 'arsenal', 'off', '--add', 'msaa',
            '--src', 'apk110', fw(apk110), '--mod-src', 'old-sounds', fw(src), '--switch', 'all', 'on',
            '--no-mod', 'tower-top', '--mod', 'x', '--no-default-mods', '--label', 'test', '--profile', 'v4.2']
    bad = []
    a = B.parse_args(argv)
    if a.plan_args != want:
        bad.append('plan args %r\n     expected %r' % (a.plan_args, want))
    if a.apk != 'orig.apk' or a.out != 'o.apk':
        bad.append('apk %r, out %r' % (a.apk, a.out))
    if B.parse_args([ipa]).apk != ipa:
        bad.append('the positional APK is not the original APK')
    for argv, msg in ((['--switch', 'fx=maybe'], '--switch needs NAME=on|off'),
                      (['--switch', 'Fx=on'], '--switch needs NAME=on|off'),
                      (['--mod-src', 'old-sounds'], '--mod-src needs NAME=FILE'),
                      (['--mod-src', '=' + src], '--mod-src needs NAME=FILE'),
                      (['--ipa', os.path.join(tmp, 'missing.ipa')], '--ipa needs an existing file'),
                      (['--apk110', os.path.join(tmp, 'missing.apk')], '--apk110 needs an existing file'),
                      (['--bogus'], 'see --help'),
                      (['--preset'], 'see --help')):
        got = refused(B.parse_args, argv)
        if not got or msg not in got:
            bad.append('%r: %r, expected a refusal with %r' % (argv, got, msg))
    return bad


@case
def apktool_explicit(tmp):
    bad = []
    missing = os.path.join(tmp, 'no-apktool.jar')
    if not refused(B.find_apktool, missing, 'java', {}):
        bad.append('--apktool to a missing jar: not refused')
    old = os.environ.get('APKTOOL')
    os.environ['APKTOOL'] = missing
    try:
        jar = os.path.join(tmp, 'conf-apktool.jar')
        open(jar, 'w').close()
        if not refused(B.find_apktool, None, 'java', {'apktool': jar}):
            bad.append('$APKTOOL to a missing jar: not refused (fell through to local.conf)')
    finally:
        if old is None:
            del os.environ['APKTOOL']
        else:
            os.environ['APKTOOL'] = old
    return bad


@case
def ffmpeg(tmp):
    bad = []
    for tool, want in (('ios_audio.py', True), ('android110_audio.py', True), ('old_sounds.py', True),
                       ('text_fixes.py', False), ('offline_pages.py', False), ('trailer_look.py', False)):
        if B.needs_ffmpeg({'a-mod': (os.path.join(PT, 'tools', tool), 'assets', '-', '-', '-')}) != want:
            bad.append('%s: expected %s' % (tool, want))
    if B.needs_ffmpeg({}):
        bad.append('a plan without converters needs no ffmpeg')
    return bad


@case
def wrappers(tmp):
    cmds = {'aodd_build.py': [sys.executable, '-I', '-B', os.path.join(PT, 'tools', 'aodd_build.py')],
            'boomstick.py': [sys.executable, '-I', '-B', os.path.join(PT, 'boomstick.py')]}
    if BASH:
        cmds['build-armbat-apk.sh'] = [BASH, os.path.join(PT, 'build-armbat-apk.sh')]
    else:
        paths.left_out('build-armbat-apk.sh', 'bash')
    ids, bad = {}, []
    for n, c in cmds.items():
        r = subprocess.run(c + ['--preset', 'fixes', '--plan'], capture_output=True, text=True, errors='replace')
        m = re.search(r'^Content id: (\w+)$', r.stdout, re.M)
        if r.returncode or not m:
            bad.append('%s --plan: exit %d, %s' % (n, r.returncode, (r.stdout + r.stderr).strip()[-300:]))
        else:
            ids[n] = m.group(1)
        want = 'Boomstick %s, ' % open(os.path.join(PT, 'VERSION'), encoding='utf-8').read().strip()
        for args in (['--version'], ['--list-mods'], ['--help'], ['--preset', 'fixes', '--plan']):
            r = subprocess.run(c + args, capture_output=True, text=True, errors='replace')
            if r.returncode or not r.stdout.startswith(want) or (args == ['--version']) != (r.stdout.count('\n') == 1):
                bad.append('%s %s: the first line must be the version: %r' % (n, args[-1], r.stdout[:80]))
    if len(set(ids.values())) > 1:
        bad.append('different content ids: %r' % ids)
    return bad


def main():
    failed = 0
    root = tempfile.mkdtemp(prefix='aodd-build-test-')
    try:
        for i, fn in enumerate(CASES):
            tmp = os.path.join(root, str(i))
            os.makedirs(tmp)
            bad = fn(tmp)
            if bad:
                failed += 1
                print('FAIL %s:\n     %s' % (fn.__name__, '\n     '.join(bad)))
            else:
                print('ok   %s' % fn.__name__)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print('%d cases, %d failed' % (len(CASES), failed))
    return failed


if __name__ == '__main__':
    sys.exit(main())
