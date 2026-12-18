"""Tests of the save tools (save-backup.sh and decode-save.py) against a stub adb. No phone is used.

  python -I tests/test_save_tools.py            (from any folder; needs bash and your own 1.1.1 APK)

Each test copies the two tools into a sandbox in the temp folder, with its own local.conf, an empty
backups/ folder and a fake phone: a folder that a stub `adb` script (written here) serves as
/storage/emulated/0/armbat, with a save made here (make_guest). Modes of the stub (env FAKE_MODE): zombie (force-stop does nothing),
corrupt-pull (a pulled save is damaged), corrupt-push (a pushed save is damaged), restart (Armbat starts
again during a pull), pullfail.
How local.conf is read: local_conf_test.py.
"""
import concurrent.futures
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools'))
import paths  # noqa: E402

PATCHING = paths.PATCHER
APK = paths.CONF.get('apk111')
PKG = 'com.backflipstudios.android.aodd'
SAVE = 'files/userdata/defaultuser'
BASH = shutil.which('bash')

STUB_ADB = r'''#!/usr/bin/env bash
# stub adb for test_save_tools.py: FAKE_PHONE plays /storage/emulated/0/armbat
set -u
P="$FAKE_PHONE"; export P
while [ "${1:-}" = "-s" ]; do shift 2; done
echo "adb $*" >>"$P/adb.log"
sub() { printf '%s' "${1//\/storage\/emulated\/0\/armbat/$P/armbat}"; }
has() { case ",${FAKE_MODE:-}," in *",$1,"*) return 0 ;; esac; return 1; }
cmd="$1"; shift
case "$cmd" in
  devices) printf 'List of devices attached\nFAKE0001\tdevice\n\n' ;;
  shell)
    c="$(sub "$*")"
    case "$c" in
      "am force-stop dev.armbat"*) has zombie || echo no >"$P/running"; exit 0 ;;
    esac
    ps() {
      echo "USER PID PPID VSZ RSS WCHAN ADDR S NAME"; echo "root 1 0 1 1 0 0 S init"
      if [ "$(cat "$P/running")" = yes ]; then echo "u0_a1 99 1 1 1 0 0 S dev.armbat:guest"; fi
    }
    bash -c "$(declare -f ps); $c" ;;
  pull)
    src="$(sub "$1")"; dest="$2"
    has pullfail && { echo "adb: error: pull failed" >&2; exit 1; }
    [ -e "$src" ] || { echo "adb: error: remote object '$1' does not exist" >&2; exit 1; }
    if [ -d "$src" ]; then cp -r "$src" "$dest"; else cp "$src" "$dest"; fi
    if has corrupt-pull; then f="$(find "$dest" -type f -name defaultuser | head -n 1)"; [ -z "$f" ] || echo x >>"$f"; fi
    if has restart; then echo yes >"$P/running"; fi
    echo "pulled" ;;
  push)
    dst="$(sub "$2")"
    cp "$1" "$dst" || exit 1
    if has corrupt-push && [ "$(basename "$dst")" = defaultuser ]; then echo x >>"$dst"; fi
    echo "1 file pushed" ;;
  *) echo "stub adb: unsupported: $cmd $*" >&2; exit 1 ;;
esac
'''


def fwd(path):
    return os.path.abspath(path).replace('\\', '/')


def msys(path):
    """C:/x/y -> /c/x/y (the Git Bash form of a drive path)."""
    p = fwd(path)
    return '/' + p[0].lower() + p[2:] if re.match(r'^[A-Za-z]:/', p) else p


def tree_hashes(root):
    out = {}
    for dp, _, files in os.walk(root):
        for f in files:
            full = os.path.join(dp, f)
            with open(full, 'rb') as fh:
                out[os.path.relpath(full, root).replace('\\', '/')] = hashlib.sha256(fh.read()).hexdigest()
    return out


def make_guest(root):
    """The data folder of a game that was played: a small save, with the checksum by the key in your own APK, and three files."""
    import importlib.util
    spec = importlib.util.spec_from_file_location('decode_save', os.path.join(PATCHING, 'decode-save.py'))
    d = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(d)
    d.set_libgame(APK)

    def field(number, value):       # protobuf: a number under 128, or bytes shorter than that
        return bytes([number << 3, value]) if isinstance(value, int) else bytes([number << 3 | 2, len(value)]) + value

    def group(name, key, variant):
        return field(2, field(1, name) + field(2, field(1, key) + field(2, variant)))
    payload = group(b'gold', b'gold', field(5, 100)) + group(b'wave', b'current_wave', field(5, 7))
    for name, data in ((SAVE, field(1, 100) + field(2, d.checksum(payload, 100)) + field(3, payload)), ('files/a file.txt', b'one'),
                       ('shared_prefs/prefs.xml', b'<map/>'), ('databases/a.db', bytes(5000))):
        path = os.path.join(root, *name.split('/'))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'wb') as f:
            f.write(data)


class Sandbox:
    def __init__(self, pad=0):
        self.top = tempfile.mkdtemp(prefix='sbt-')
        base = os.path.join(self.top, 'p' * pad) if pad else self.top
        os.makedirs(base, exist_ok=True)
        self.base = base
        self.patching = os.path.join(base, 'patching')
        self.backups = os.path.join(base, 'backups')
        self.phone = os.path.join(base, 'phone')
        self.stub = os.path.join(base, 'stub')
        for d in (self.patching, self.backups, self.stub):
            os.makedirs(d)
        for f in ('save-backup.sh', 'decode-save.py'):
            shutil.copy(os.path.join(PATCHING, f), self.patching)
        shutil.copytree(paths.TOOLS, os.path.join(self.patching, 'tools'), ignore=shutil.ignore_patterns('__pycache__', 'mk*', 'achievements'))
        self.guest = os.path.join(self.phone, 'armbat', 'android', 'data', PKG)
        make_guest(self.guest)
        with open(os.path.join(self.phone, 'running'), 'w') as f:
            f.write('yes\n')
        with open(os.path.join(self.stub, 'adb'), 'w', newline='\n') as f:
            f.write(STUB_ADB)
        os.chmod(os.path.join(self.stub, 'adb'), 0o755)
        lines = ['# test conf', 'apk111=' + fwd(APK), 'adb=' + msys(os.path.join(self.stub, 'adb')), 'backups=../backups']
        self.conf(lines)

    def conf(self, lines):
        with open(os.path.join(self.patching, 'local.conf'), 'w', encoding='utf-8', newline='\n') as f:
            f.write('\n'.join(lines) + '\n')

    def run(self, *args, mode='', env=None):
        home = os.path.join(self.base, 'home')       # the config folder of the user, never your real one
        e = dict(os.environ, FAKE_PHONE=fwd(self.phone), FAKE_MODE=mode, APPDATA=home, XDG_CONFIG_HOME=home, HOME=home)
        e.pop('ADB', None)
        e.pop('PYTHON', None)
        e.pop('ANDROID_SERIAL', None)
        e.update(env or {})
        p = subprocess.run([BASH, fwd(os.path.join(self.patching, 'save-backup.sh')), *args], env=e,
                           capture_output=True, text=True, encoding='utf-8', errors='replace')
        return p.returncode, p.stdout + p.stderr

    def adb_log(self):
        try:
            with open(os.path.join(self.phone, 'adb.log'), encoding='utf-8') as fh:
                return fh.read()
        except FileNotFoundError:
            return ''

    def backup_dirs(self):
        return sorted(os.listdir(self.backups))

    def close(self):
        shutil.rmtree(self.top, ignore_errors=True)


class Base(unittest.TestCase):
    pad = 0

    def setUp(self):
        self.sb = Sandbox(self.pad)
        self.addCleanup(self.sb.close)


class Adb(Base):
    def test_save_backup_uses_msys_adb_line(self):
        """adb=/c/... (set up by the sandbox) must be found by save-backup.sh."""
        rc, out = self.sb.run('backup')
        self.assertEqual(rc, 0, out)
        self.assertIn('VERIFIED', out)

    def test_save_backup_finds_adb_on_path_without_conf_line(self):
        """No adb line and no ADB: the adb program on PATH, not the script's own adb() wrapper (command -v once
        named the function, so the wrapper called itself until bash died: "adb devices failed")."""
        self.sb.conf(['# test conf', 'apk111=' + fwd(APK), 'backups=../backups'])
        rc, out = self.sb.run('backup', env={'PATH': self.sb.stub + os.pathsep + os.environ.get('PATH', '')})
        self.assertEqual(rc, 0, out)
        self.assertIn('VERIFIED', out)


class Backup(Base):
    def test_backup_verified(self):
        rc, out = self.sb.run('backup', '--label', 'first')
        self.assertEqual(rc, 0, out)
        (d,) = self.sb.backup_dirs()
        b = os.path.join(self.sb.backups, d)
        self.assertTrue(d.endswith('-first'))
        self.assertTrue(os.path.isfile(os.path.join(b, 'backup.info')))
        self.assertFalse(os.path.exists(os.path.join(b, 'backup.incomplete')))
        self.assertEqual(tree_hashes(os.path.join(b, 'android', 'data', PKG)), tree_hashes(self.sb.guest))
        self.assertRegex(out, r'checksum: [0-9a-f]{32}  OK')
        self.assertNotIn(' rm ', self.sb.adb_log())                    # nothing deleted on the phone

    def test_backup_with_stop(self):
        rc, out = self.sb.run('backup', '--stop')
        self.assertEqual(rc, 0, out)
        self.assertIn('Armbat is stopped', out)

    def test_pull_damaged_stays_incomplete(self):
        rc, out = self.sb.run('backup', mode='corrupt-pull')
        self.assertNotEqual(rc, 0)
        self.assertIn('VERIFY FAILED', out)
        self.assertNotIn('VERIFIED', out)
        (d,) = self.sb.backup_dirs()
        b = os.path.join(self.sb.backups, d)
        self.assertTrue(os.path.exists(os.path.join(b, 'backup.incomplete')))
        self.assertFalse(os.path.exists(os.path.join(b, 'backup.info')))

    def test_pull_failure(self):
        rc, out = self.sb.run('backup', mode='pullfail')
        self.assertNotEqual(rc, 0)
        (d,) = self.sb.backup_dirs()
        self.assertTrue(os.path.exists(os.path.join(self.sb.backups, d, 'backup.incomplete')))

    def test_dry_run_changes_nothing(self):
        rc, out = self.sb.run('--dry-run', 'backup', '--label', 'x')
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.sb.backup_dirs(), [])
        self.assertEqual(self.sb.adb_log(), '')                        # no adb call at all
        self.assertIn('DRY-RUN: adb', out)

    def test_label_limit(self):
        ok = 'a' * 40
        rc, out = self.sb.run('--dry-run', 'backup', '--label', ok)
        self.assertEqual(rc, 0, out)
        rc, out = self.sb.run('--dry-run', 'backup', '--label', 'a' * 41)
        self.assertEqual(rc, 1)
        self.assertIn('at most 40', out)


class LabelBudget(Base):
    pad = 0

    def make(self, room):
        """A sandbox whose backups folder leaves `room` characters for -label."""
        fixed = 1 + 17 + 1 + 7 + 1 + 4 + 1 + len(PKG) + 1 + 69
        want_root = 259 - 1 - room - fixed
        probe = Sandbox(1)
        pad = 1 + want_root - len(fwd(probe.backups))
        probe.close()
        self.sb.close()
        self.sb = Sandbox(pad)
        self.addCleanup(self.sb.close)
        self.assertEqual(len(fwd(self.sb.backups)), want_root)

    def test_tight_budget(self):
        self.make(20)
        rc, out = self.sb.run('--dry-run', 'backup', '--label', 'b' * 20)
        self.assertEqual(rc, 0, out)
        rc, out = self.sb.run('--dry-run', 'backup', '--label', 'b' * 21)
        self.assertEqual(rc, 1)
        self.assertIn('at most 20', out)

    def test_no_room_for_safety_label(self):
        self.make(10)
        for args in (('backup',), ('restore', 'x')):
            rc, out = self.sb.run('--dry-run', *args)
            self.assertEqual(rc, 1)
            self.assertIn('path is too long', out)


class Place(Base):
    """Where the backups lie: the key backups of local.conf, else beside the signing key of the user."""
    def conf(self, *lines):
        self.sb.conf(['apk111=' + fwd(APK), 'adb=' + msys(os.path.join(self.sb.stub, 'adb'))] + list(lines))

    def test_beside_the_signing_key_without_the_key(self):
        self.conf()
        rc, out = self.sb.run('backup', '--label', 'here')
        self.assertEqual(rc, 0, out)
        (here,) = [dp for dp, ds, _ in os.walk(os.path.join(self.sb.base, 'home')) if 'backups' in ds]
        self.assertEqual([d[-5:] for d in os.listdir(os.path.join(here, 'backups'))], ['-here'])
        self.assertFalse(os.path.exists(os.path.join(self.sb.patching, 'backups')))
        self.assertEqual(self.sb.backup_dirs(), [])
        rc, out = self.sb.run('list')
        self.assertEqual(rc, 0, out)
        self.assertIn('1 save backup(s)', out)

    def test_elsewhere_with_the_key(self):
        other = os.path.join(self.sb.top, 'my saves', 'aodd')
        os.makedirs(other)
        for value in (fwd(other), msys(other), '../my saves/aodd'):       # drive path, Git Bash path, relative to local.conf
            self.conf('backups=' + value)
            before = os.listdir(other)
            rc, out = self.sb.run('backup', '--label', 'n%d' % len(before))
            self.assertEqual(rc, 0, out)
            self.assertIn('my saves/aodd', out)
            self.assertEqual(len(os.listdir(other)), len(before) + 1, value)
            rc, out = self.sb.run('list')
            self.assertEqual(rc, 0, out)
            self.assertIn('%d save backup(s)' % (len(before) + 1), out)
        self.assertEqual(self.sb.backup_dirs(), [])
        self.assertFalse(os.path.exists(os.path.join(self.sb.patching, 'backups')))

    def test_a_folder_that_is_not_there_stops(self):
        self.conf('backups=../gone')
        for command in (['backup'], ['list']):
            rc, out = self.sb.run(*command)
            self.assertEqual(rc, 1, out)
            self.assertIn('local.conf: backups: not there', out)
        self.assertFalse(os.path.exists(os.path.join(self.sb.base, 'gone')))
        self.assertNotIn('pull', self.sb.adb_log())


class ListCmd(Base):
    def test_only_save_backups(self):
        b = self.sb.backups
        rc, out = self.sb.run('backup', '--label', 'real')
        self.assertEqual(rc, 0, out)
        os.makedirs(os.path.join(b, '2026-01-01-before-something', 'patching', 'tools'))
        open(os.path.join(b, '2026-01-01-before-something', 'patching', 'tools', 'x.py'), 'w').close()
        os.makedirs(os.path.join(b, '2026-01-02-handoffs'))
        open(os.path.join(b, 'loose-file.txt'), 'w').close()
        inc = os.path.join(b, '2026-01-03-failed')
        os.makedirs(inc)
        open(os.path.join(inc, 'backup.incomplete'), 'w').close()
        rc, out = self.sb.run('list')
        self.assertEqual(rc, 0, out)
        self.assertIn('-real', out)
        self.assertIn('2026-01-03-failed', out)
        self.assertIn('INCOMPLETE', out)
        self.assertNotIn('before-something', out)
        self.assertNotIn('handoffs', out)
        self.assertNotIn('loose-file', out)
        self.assertIn('2 save backup(s); 2 other folder(s)', out)

    def test_helper_layout_still_listed(self):
        root = os.path.join(self.sb.backups, '2026-01-04-helper', 'armbat-android', 'data')
        os.makedirs(root)
        shutil.copytree(self.sb.guest, os.path.join(root, PKG))
        rc, out = self.sb.run('list')
        self.assertIn('2026-01-04-helper', out)
        self.assertIn('checksum=OK', out)


class Restore(Base):
    def take(self, label='orig'):
        rc, out = self.sb.run('backup', '--label', label)
        self.assertEqual(rc, 0, out)
        return [d for d in self.sb.backup_dirs() if d.endswith('-' + label)][0]

    def change_phone(self):
        save = os.path.join(self.sb.guest, *SAVE.split('/'))
        with open(save, 'rb') as fh:
            data = fh.read()
        with open(save, 'wb') as f:
            f.write(data[:-1] + bytes([data[-1] ^ 0xff]))
        extra = os.path.join(self.sb.guest, 'files', 'only-on-phone.txt')
        with open(extra, 'w') as f:
            f.write('keep me')
        return extra

    def test_roundtrip(self):
        name = self.take()
        before = tree_hashes(self.sb.guest)
        extra = self.change_phone()
        self.assertNotEqual(tree_hashes(self.sb.guest), before)
        rc, out = self.sb.run('restore', name)
        self.assertEqual(rc, 0, out)
        self.assertIn('VERIFIED', out)
        now = tree_hashes(self.sb.guest)
        rel = os.path.relpath(extra, self.sb.guest).replace('\\', '/')
        self.assertIn(rel, now)                                         # never deleted on the phone
        now.pop(rel)
        self.assertEqual(now, before)
        safeties = [d for d in self.sb.backup_dirs() if d.endswith('pre-restore')]
        self.assertEqual(len(safeties), 1)
        sb_dir = os.path.join(self.sb.backups, safeties[0])
        self.assertTrue(os.path.isfile(os.path.join(sb_dir, 'backup.info')))   # the safety backup is verified
        self.assertIn(rel, tree_hashes(os.path.join(sb_dir, 'android', 'data', PKG)))   # and holds the phone's files
        self.assertIn('kept on phone', out)
        self.assertNotIn(' rm ', self.sb.adb_log())

    def test_pushed_file_damaged_is_reported(self):
        name = self.take()
        self.change_phone()
        rc, out = self.sb.run('restore', name, mode='corrupt-push')
        self.assertEqual(rc, 1)
        self.assertIn('VERIFY FAILED', out)
        self.assertNotIn('restored, sha256 identical', out)
        self.assertTrue([d for d in self.sb.backup_dirs() if d.endswith('pre-restore')])   # safety backup exists

    def test_armbat_that_does_not_stop_changes_nothing(self):
        name = self.take()
        self.change_phone()
        before = tree_hashes(self.sb.guest)
        rc, out = self.sb.run('restore', name, mode='zombie')
        self.assertEqual(rc, 1)
        self.assertIn('still has a running process', out)
        self.assertEqual(tree_hashes(self.sb.guest), before)
        self.assertEqual([d for d in self.sb.backup_dirs() if d.endswith('pre-restore')], [])

    def test_armbat_restarting_during_safety_backup_changes_nothing(self):
        name = self.take()
        self.change_phone()
        before = tree_hashes(self.sb.guest)
        rc, out = self.sb.run('restore', name, mode='restart')
        self.assertEqual(rc, 1)
        self.assertIn('started again', out)
        self.assertEqual(tree_hashes(self.sb.guest), before)

    def test_damaged_backup_refused_before_the_phone_is_touched(self):
        name = self.take()
        save = os.path.join(self.sb.backups, name, 'android', 'data', PKG, *SAVE.split('/'))
        with open(save, 'ab') as f:
            f.write(b'x')
        self.sb.adb_log()
        log_before = len(self.sb.adb_log())
        rc, out = self.sb.run('restore', name)
        self.assertEqual(rc, 1)
        self.assertIn('differ from its local.sha256', out)
        self.assertEqual(len(self.sb.adb_log()), log_before)             # no adb call after the check

    def test_incomplete_and_unverified_refused(self):
        name = self.take()
        b = os.path.join(self.sb.backups, name)
        open(os.path.join(b, 'backup.incomplete'), 'w').close()
        rc, out = self.sb.run('restore', name)
        self.assertEqual(rc, 1)
        self.assertIn('did not finish', out)
        os.remove(os.path.join(b, 'backup.incomplete'))
        os.remove(os.path.join(b, 'backup.info'))
        rc, out = self.sb.run('restore', name)
        self.assertEqual(rc, 1)
        self.assertIn('never verified', out)

    def test_dry_run_restore_runs_no_adb(self):
        name = self.take()
        self.change_phone()
        before = tree_hashes(self.sb.guest)
        n = len(self.sb.adb_log())
        rc, out = self.sb.run('--dry-run', 'restore', name)
        self.assertEqual(rc, 0, out)
        self.assertEqual(len(self.sb.adb_log()), n)
        self.assertEqual(tree_hashes(self.sb.guest), before)


class PythonLookup(Base):
    def test_bad_env_python_refused(self):
        rc, out = self.sb.run('list', env={'PYTHON': 'no-such-python-xyz'})
        self.assertEqual(rc, 1)
        self.assertIn('env PYTHON is not usable', out)


def main():
    """Every test on its own thread (each starts bash and the stub adb many times and has its own sandbox), in order."""
    paths.need('bash', 'apk')
    suite = unittest.defaultTestLoader.loadTestsFromModule(sys.modules['__main__'])
    tests = [t for group in suite for t in group]

    def run(test):
        result = unittest.TestResult()
        test.run(result)
        return result
    with concurrent.futures.ThreadPoolExecutor(int(os.environ.get('JOBS') or 6)) as pool:
        results = list(pool.map(run, tests))
    bad = 0
    for test, result in zip(tests, results):
        faults = result.failures + result.errors
        bad += bool(faults)
        print('%s  %s' % ('FAIL' if faults else 'ok  ', test.id().split('.', 1)[1]))
        for _, trace in faults:
            print(trace)
    print('%d tests, %d failed' % (len(tests), bad))
    return 1 if bad or not tests else 0


if __name__ == '__main__':
    if len(sys.argv) > 1:
        unittest.main(verbosity=2)      # test_save_tools.py Class.test_name
    sys.exit(main())
