#!/usr/bin/env python3
"""Tests of the one reader of local.conf (tools/aodd_conf.py local_conf and yours), asked as the scripts ask it.

Usage: python -I -B local_conf_test.py   (stdlib only)
  forms      how a path may be written: drive, Git Bash, relative to local.conf, with a byte order mark; the last line of a key wins;
             an empty value is the same as no line
  refused    a key nobody reads, a line without =, another encoding, a Unix path on Windows: each stops every command, with a message
             that names it, the known keys and the likely one, never with a traceback
  yours      the signing key and the save backups: the place that local.conf names, which has to be there, else one for this user
"""
import os, shutil, subprocess, sys, tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools'))
import paths  # noqa: E402
import aodd_conf  # noqa: E402

cases = fails = 0


def check(ok, what):
    global cases, fails
    cases += 1
    fails += not ok
    print('%s %s' % ('ok  ' if ok else 'FAIL', what.replace('\n', ' / ')))


def write(here, *lines, encoding='utf-8', newline='\n'):
    with open(os.path.join(here, 'local.conf'), 'w', encoding=encoding, newline=newline) as f:
        f.write('\n'.join(lines) + '\n')


def run(*cmd, env=None):
    r = subprocess.run(list(cmd), capture_output=True, text=True, encoding='utf-8', errors='replace', env=dict(os.environ, **env or {}))
    return r.returncode, (r.stdout + r.stderr).strip()


def ask(here, key, env=None):
    return run(sys.executable, '-I', '-B', os.path.join(here, 'tools', 'aodd_mods.py'), 'conf', here, key, env=env)


def forms(here, fwd):
    write(here, '# c', '', 'adb=/c/Program Files/a tool/adb.exe', 'apktool=C:/x/y.jar', r'jdk=C:\x\jdk', 'apk111=sub/f.apk', 'ipa = ../up/f.ipa',
          'out=1', 'out=2', 'presets=', encoding='utf-8-sig', newline='\r\n')
    for key, want in (('adb', 'C:/Program Files/a tool/adb.exe' if os.name == 'nt' else '/c/Program Files/a tool/adb.exe'),
                      ('apktool', 'C:/x/y.jar' if os.name == 'nt' else fwd + '/C:/x/y.jar'), ('apk111', fwd + '/sub/f.apk'),
                      ('ipa', os.path.dirname(fwd) + '/up/f.ipa'), ('out', fwd + '/2'), ('presets', ''), ('apk110', '')):
        check(ask(here, key) == (0, want), 'forms: %s: %s' % (key, ask(here, key)))
    os.remove(os.path.join(here, 'local.conf'))
    check(ask(here, 'adb') == (0, ''), 'forms: no local.conf')


def refused(here):
    build = [sys.executable, '-I', '-B', os.path.join(here, 'tools', 'aodd_build.py'), '--plan']
    commands = [('build', build), ('decode-save', [sys.executable, '-I', '-B', os.path.join(here, 'decode-save.py'), '--raw', os.path.join(here, 'VERSION')]),
                ('tests', [sys.executable, '-I', '-B', os.path.join(here, 'tools', 'paths.py'), 'sh'])]
    if shutil.which('bash'):
        commands.append(('save-backup', [shutil.which('bash'), os.path.join(here, 'save-backup.sh').replace('\\', '/'), 'list']))
    else:
        paths.left_out('refused: save-backup.sh', 'bash')
    for line, want, encoding in (
            ('keystroe=my.jks', ['keystroe', 'do you mean keystore?', 'legal-page', 'engine'], 'utf-8'),
            ('backup=../saves', ['backup', 'do you mean backups?'], 'utf-8'),
            ('something=x', ['something', 'apk111', 'your original 1.1.1 APK'], 'utf-8'),
            ('keystore my.jks', ['keystore my.jks', 'KEY=PATH'], 'utf-8'),
            ('# f\u00fcr mich', ['UTF-8'], 'cp1252')) + ((('adb=/tmp/adb', ['Unix-style path'], 'utf-8'),) if os.name == 'nt' else ()):
        write(here, line, encoding=encoding)
        for name, command in commands:
            code, out = run(*command, env={'AODD_LIBGAME': ''})
            check(code not in (0, 77) and 'Traceback' not in out and all(w in out for w in want + ['local.conf']), 'refused by %s: %s: %s' % (name, line, out[-700:]))


def yours(here, fwd, tmp):
    home = os.path.join(tmp, 'home')
    env = {'APPDATA': home, 'XDG_CONFIG_HOME': home, 'HOME': home}
    write(here, '# nothing')
    (_, key), (_, saves) = ask(here, 'keystore', env), ask(here, 'backups', env)
    # the whole path: with another name every player gets a new key and an empty list of backups, without a message
    config = home.replace('\\', '/') + ('/Library/Application Support' if sys.platform == 'darwin' else '') + '/boomstick-patcher'
    check((key, saves) == (config + '/aodd-local.jks', config + '/backups'), 'yours: without a line both in the folder of this user: %s, %s' % (key, saves))
    write(here, 'keystore=my.jks', 'backups=my saves')
    for name, what in (('keystore', 'my.jks'), ('backups', 'my saves')):
        code, out = ask(here, name, env)
        check(code == 1 and 'local.conf: %s: not there' % name in out, 'yours: %s names nothing: %s' % (name, out))
        check(not os.path.exists(os.path.join(here, what)) and not os.path.exists(home), 'yours: nothing is created')
        if name == 'keystore':
            os.mkdir(os.path.join(here, what))
            code, out = ask(here, name, env)
            check(code == 1 and 'local.conf: keystore: not a file' in out, 'yours: a folder is no signing key: %s' % out)
            os.rmdir(os.path.join(here, what))
            open(os.path.join(here, what), 'w').close()
        else:
            os.mkdir(os.path.join(here, what))
        check(ask(here, name, env) == (0, fwd + '/' + what), 'yours: %s is the one local.conf names' % name)


def main():
    with tempfile.TemporaryDirectory(prefix='aodd-local-') as tmp:
        here = os.path.join(os.path.realpath(tmp), 'patcher')
        for sub in ('tools', 'patches'):
            shutil.copytree(os.path.join(paths.PATCHER, sub), os.path.join(here, sub), ignore=shutil.ignore_patterns('__pycache__'))
        for f in ('VERSION', 'save-backup.sh', 'decode-save.py'):
            shutil.copy(os.path.join(paths.PATCHER, f), os.path.join(here, f))
        fwd = here.replace('\\', '/')
        forms(here, fwd)
        refused(here)
        yours(here, fwd, tmp)
    print('%d cases, %d failed' % (cases, fails))
    return 1 if fails else 0


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.exit(main())
