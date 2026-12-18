#!/usr/bin/env python3
"""Fast tests of the two build drivers.

Usage: python -I driver_test.py   (stdlib only; Git Bash for the bash driver: env AODD_BASH, else bash on PATH)
No decode, no apktool, no phone: every case stops before the slow build. Exit code = number of failed cases.

Cases:
  N2  both drivers refuse the three historic output names (v1, v2, v3), in any case, even with --force.
      The tool lookups point at a missing apktool, so a driver that wrongly accepts the name stops there.
  M5  build-armbat-apk.sh --push-only APK with a stubbed adb (env ADB): it force-stops Armbat, pushes a copy
      from a short path and compares the phone copy's sha256 with the PC file; a different phone copy or a
      failing sha256sum on the phone stops with exit 1.
  python  every bash script of the patcher takes $PYTHON, else python, else python3 (Ubuntu has only that one).
Full builds: real_build_test.py.
"""
import os, shutil, subprocess, sys, tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools'))
import paths  # noqa: E402

BASH_DRIVER = os.path.join(paths.PATCHER, 'build-armbat-apk.sh')
CLI = os.path.join(paths.PATCHER, 'boomstick.py')
BASH = os.environ.get('AODD_BASH') or shutil.which('bash')
PHONE_APK = '/storage/emulated/0/armbat/com.backflipstudios.android.aodd-1.1.1.apk'
PROTECTED = [
    'AoD Defense 1.1.1 (Armbat patch, starts GameActivity directly).apk',
    'AoD Defense 1.1.1 (Armbat patch v2, GameActivity + no restricted-profile check).apk',
    'AoD Defense 1.1.1 (Armbat patch v3, + intro video fix).apk',
]

# adb stand-in: records each call in $STUB_DIR/calls.txt, keeps the "phone" file in $STUB_DIR/phone.apk.
# STUB_MODE: ok, corrupt (the pushed copy gets one extra byte), nosha (sha256sum fails on the phone).
ADB_STUB = r'''#!/usr/bin/env bash
printf '%s\n' "$*" >> "$STUB_DIR/calls.txt"
case "$1 $2" in
  "shell am") exit 0 ;;
  "shell sha256sum")
    [ "$STUB_MODE" != nosha ] || { echo "sha256sum: not found" >&2; exit 127; }
    [ -f "$STUB_DIR/phone.apk" ] || exit 1
    printf '%s  %s\r\n' "$(sha256sum "$STUB_DIR/phone.apk" | cut -d' ' -f1)" "$3"; exit 0 ;;
esac
if [ "$1" = push ]; then
  cp "$2" "$STUB_DIR/phone.apk" || exit 1
  [ "$STUB_MODE" != corrupt ] || printf 'x' >> "$STUB_DIR/phone.apk"
  echo "$2: 1 file pushed"; exit 0
fi
echo "adb stub: unexpected call: $*" >&2; exit 1
'''

CASES = []


def case(fn):
    CASES.append(fn)
    return fn


def run(cmd, env=None):
    e = dict(os.environ)
    e.update(env or {})
    r = subprocess.run(cmd, capture_output=True, text=True, env=e, errors='replace')
    return r.returncode, r.stdout + r.stderr


def bash(args, env=None):
    return run([BASH, BASH_DRIVER] + args, env)


def cli(args, env=None):
    return run([sys.executable, '-I', CLI] + args, env)


@case
def n2_bash_refuses_historic_names(tmp):
    bad = []
    for name in PROTECTED + [PROTECTED[2].upper()]:
        code, out = bash(['--preset', 'fixes', '--force', '--out', os.path.join(tmp, name)],
                         {'APKTOOL': os.path.join(tmp, 'no-apktool.jar')})
        if code == 0 or 'refusing to overwrite' not in out:
            bad.append('%s: exit %d, %s' % (name, code, out.strip().splitlines()[-1:]))
    return bad


@case
def n2_cli_refuses_historic_names(tmp):
    bad = []
    for name in PROTECTED + [PROTECTED[2].upper()]:
        code, out = cli([os.path.join(tmp, 'no.apk'), '--preset', 'fixes', '--force', '--out',
                         os.path.join(tmp, name), '--apktool', os.path.join(tmp, 'no-apktool.jar')])
        if code == 0 or 'refusing to overwrite' not in out:
            bad.append('%s: exit %d, %s' % (name, code, out.strip().splitlines()[-1:]))
    return bad


def push_case(tmp, mode):
    stub = os.path.join(tmp, 'adb-stub')
    with open(stub, 'w', newline='\n') as f:
        f.write(ADB_STUB)
    os.chmod(stub, 0o755)
    # a long name, as a --out APK may have: the driver must push a short-path copy
    apk = os.path.join(tmp, 'AoDD 1.1.1 Boomstick 1.0.0 full +a +b +c test push ' + 'x' * 40 + ' 2026-12-12 abcdef.apk')
    with open(apk, 'wb') as f:
        f.write(os.urandom(4096))
    code, out = bash(['--push-only', apk], {'ADB': stub, 'STUB_DIR': tmp, 'STUB_MODE': mode})
    calls_file = os.path.join(tmp, 'calls.txt')
    calls = open(calls_file).read().splitlines() if os.path.isfile(calls_file) else []
    return code, out, calls, apk


@case
def m5_push_ok_is_verified(tmp):
    code, out, calls, apk = push_case(tmp, 'ok')
    bad = []
    if code != 0 or 'sha256 verified' not in out:
        bad.append('exit %d, output %r' % (code, out.strip()))
    want = ['shell am force-stop dev.armbat', 'push', 'shell sha256sum ' + PHONE_APK]
    if [c if not c.startswith('push ') else 'push' for c in calls] != want:
        bad.append('adb calls %r, expected %r' % (calls, want))
    push = [c for c in calls if c.startswith('push ')]
    if push:
        local = push[0][len('push '):].rsplit(' ' + PHONE_APK, 1)[0]
        if os.path.basename(apk) in local or len(local) >= 200:
            bad.append('pushed from %r, not from a short-path copy' % local)
        if not push[0].endswith(' ' + PHONE_APK):
            bad.append('pushed to %r' % push[0])
    phone = os.path.join(tmp, 'phone.apk')
    if not os.path.isfile(phone) or open(phone, 'rb').read() != open(apk, 'rb').read():
        bad.append('the phone copy is missing or differs from the APK')
    return bad


@case
def m5_push_corrupt_copy_fails(tmp):
    code, out, calls, _ = push_case(tmp, 'corrupt')
    if code != 1 or 'differs' not in out:
        return ['exit %d (expected 1, "differs"), output %r' % (code, out.strip())]
    return []


@case
def m5_push_sha_unavailable_fails(tmp):
    code, out, calls, _ = push_case(tmp, 'nosha')
    if code != 1 or 'sha256' not in out:
        return ['exit %d (expected 1, a sha256 error), output %r' % (code, out.strip())]
    return []


@case
def python_of_the_scripts(tmp):
    here, scripts = os.path.join(tmp, 'patcher'), ('build-armbat-apk.sh', 'save-backup.sh', 'tests/check-all.sh',
                                                   'tests/mods/mods-menu/apply-check.sh', 'tests/mods/mods-menu/check-combos.sh')
    for sub in ('tools', 'patches'):
        shutil.copytree(os.path.join(paths.PATCHER, sub), os.path.join(here, sub), ignore=shutil.ignore_patterns('__pycache__'))
    for f in scripts + ('VERSION',):
        os.makedirs(os.path.dirname(os.path.join(here, f)), exist_ok=True)
        shutil.copy(os.path.join(paths.PATCHER, f), os.path.join(here, f))
    with open(os.path.join(here, 'local.conf'), 'w') as f:
        f.write('nokey=x\n')      # every script stops at this line, once a Python reads it
    # a PATH without a Python: only the folder of the usual commands, and ours in front
    usual = os.path.dirname(subprocess.run([BASH, '-c', 'cygpath -w /usr/bin/env 2>/dev/null || command -v env'], capture_output=True, text=True).stdout.strip())
    bad = []
    for has, env, want in ((['python3'], '', 'python3'), (['python', 'python3'], '', 'python'), (['python', 'python3', 'mine'], 'mine', 'mine')):
        if want == 'python3' and shutil.which('python', path=usual):
            paths.left_out('a PATH with python3 only', 'a system without a command python beside the usual ones')
            continue
        folder = os.path.join(tmp, 'bin-' + want)
        os.makedirs(folder)
        for name in has:
            with open(os.path.join(folder, name), 'w', newline='\n') as f:
                f.write('#!/bin/sh\necho %s >> "$SEEN"\nexec "%s" "$@"\n' % (name, sys.executable.replace('\\', '/')))
            os.chmod(os.path.join(folder, name), 0o755)
        for script in scripts:
            seen = os.path.join(tmp, 'seen-%s-%s' % (want, os.path.basename(script)))
            code, out = run([BASH, os.path.join(here, script).replace('\\', '/')] + {'save-backup.sh': ['list'], 'build-armbat-apk.sh': ['--plan']}.get(script, []),
                            {'PATH': folder + os.pathsep + usual, 'PYTHON': env, 'SEEN': seen.replace('\\', '/')})
            used = set(open(seen).read().split()) if os.path.isfile(seen) else set()
            if used != {want} or 'no key nokey' not in out or code == 0:
                bad.append('%s with %s: used %s, exit %d, %s' % (script, has, sorted(used), code, out.strip()[-200:]))
    return bad


def main():
    if not BASH:
        paths.need('bash')      # env AODD_BASH names another one
    failed = 0
    root = tempfile.mkdtemp(prefix='drv-')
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
