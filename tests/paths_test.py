#!/usr/bin/env python3
"""Tests of tools/paths.py, where the tests find the game's files, and of tools/dev_setup.py, which makes them.

Usage: python -I -B paths_test.py   (stdlib only)
  defaults   a patcher without local.conf looks into work/; what is missing is named, and need() ends with the code of a skip
  engine     the key engine of local.conf is used; when its folder is gone everything stops, never with a skip
  shell      the variables for the shell scripts come through with a space in the path
  setup      the scripts and the fonts that dev_setup.py takes from a decode are those the tests work with, byte by byte; it writes a
             local.conf when there is none, with and without --apktool, and leaves one that is there alone
"""
import os, shutil, subprocess, sys, tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools'))
import paths  # noqa: E402

cases, fails = 0, 0


def check(ok, what):
    global cases, fails
    cases += 1
    fails += not ok
    print('%s %s' % ('ok  ' if ok else 'FAIL', what.replace('\n', ' / ')))   # a line of its own would count as a skip


def patcher(tmp, name, conf=None):
    """A patcher folder with nothing in it but what paths.py needs."""
    here = os.path.join(tmp, name)
    for sub, files in (('tests', []), ('tools', ['paths.py', 'aodd_conf.py', 'aodd_apply.py', 'aodd_page.py'])):
        os.makedirs(os.path.join(here, sub))
        for f in files:
            shutil.copy(os.path.join(paths.PATCHER, sub, f), os.path.join(here, sub))
    if conf is not None:
        write(os.path.join(here, 'local.conf'), conf)
    return here


def write(path, text=''):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write(text)


def ask(here, code):
    """(exit code, output) of a little test in that patcher."""
    r = subprocess.run([sys.executable, '-I', '-B', '-c', 'import sys; sys.path.insert(0, sys.argv[1]); import paths\n' + code,
                        os.path.join(here, 'tools')], capture_output=True, text=True)
    return r.returncode, (r.stdout + r.stderr).strip()


def same(a, b):
    return os.path.normcase(os.path.realpath(a)) == os.path.normcase(os.path.realpath(b))


def check_defaults(tmp):
    here = patcher(tmp, 'plain')
    code, out = ask(here, "print(paths.SCRIPTS); paths.need('scripts', 'decode')")
    check(code == 77 and same(out.split('\n')[0], os.path.join(here, 'work', 'scripts'))
          and out.endswith('skip: needs the scripts of the game, the decode of the original APK'), 'defaults: nothing there: %s' % out[-90:])
    for f in ('chunks.lua', 'manifest.db'):
        write(os.path.join(here, 'work', 'scripts', f))
    code, out = ask(here, "paths.need('scripts'); print(paths.have('decode')); paths.left_out('a part', 'decode')")
    check((code, out) == (0, 'False\nskip: a part (needs the decode of the original APK)'), 'defaults: the scripts are there: %s' % out)


def check_engine(tmp):
    write(os.path.join(tmp, 'a game', 'function-map', 'lua-bindings.tsv'))
    code, out = ask(patcher(tmp, 'engine', 'engine=../a game\n'), "paths.need('bindings'); paths.need('index')")
    check((code, out) == (77, "skip: needs the list of the game's files"), 'engine: used, and only what is missing is named: %s' % out)
    code, out = ask(patcher(tmp, 'gone', 'engine=../secret place\n'), 'print(1)')
    check(code == 1 and out == 'local.conf: the folder of the key engine is not there', 'engine: the key names no folder: %s' % out)


def check_shell(tmp):
    if not paths.have('bash'):
        return paths.left_out('shell', 'bash')
    here = patcher(tmp, 'a name with a space')
    r = subprocess.run([shutil.which('bash'), '-c', 'eval "$("$0" -I -B "$1/tools/paths.py" sh)" && [ -f "$TOOLS/aodd_conf.py" ] && "$PY" -I -B "$1/tools/paths.py" need scripts',
                        sys.executable.replace('\\', '/'), here.replace('\\', '/')], capture_output=True, text=True)
    check((r.returncode, r.stdout) == (77, 'skip: needs the scripts of the game\n'), 'shell: %s' % (r.stdout + r.stderr).strip())


def check_setup(tmp):
    import dev_setup
    from aodd_conf import local_conf
    for name, apktool, want in (('plain', None, ['apk111']), ('with', 'apktool.jar', ['apk111', 'apktool'])):
        here = os.path.join(tmp, 'setup-' + name)
        os.makedirs(here)
        dev_setup.write_conf(here, 'my.apk', apktool)
        check(sorted(local_conf(here)) == want and same(local_conf(here)['apk111'], 'my.apk'), 'setup: local.conf, %s: %s' % (name, sorted(local_conf(here))))
        dev_setup.write_conf(here, 'other.apk', None)
        check(same(local_conf(here)['apk111'], 'my.apk'), 'setup: a local.conf that is there stays')
    for what, make, want, need in (('scripts', dev_setup.write_scripts, paths.SCRIPTS, 'scripts'), ('fonts', dev_setup.write_fonts, paths.FONTS, 'fonts')):
        if not paths.have('decode', need):
            paths.left_out('setup: the ' + what, 'decode')
            continue
        out = os.path.join(tmp, 'made-' + what)
        make(paths.DECODE, out)
        names = sorted(os.listdir(out))
        lost = [f for f in os.listdir(want) if f.endswith(('.lua', '.ttf')) and f not in names]
        differ = [f for f in names if not os.path.isfile(os.path.join(want, f)) or dev_setup.read(os.path.join(out, f)) != dev_setup.read(os.path.join(want, f))]
        check(len(names) > 5 and not lost and not differ, 'setup: %d files of the %s as here; differ: %s, lost: %s' % (len(names), what, differ, lost))


def main():
    with tempfile.TemporaryDirectory(prefix='aodd-paths-') as tmp:
        for part in (check_defaults, check_engine, check_shell, check_setup):
            part(tmp)
    print('%d cases, %d failed' % (cases, fails))
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
