"""unidiff.py vs GNU patch (-p1 --fuzz=0 --binary) on every shipped diff, pristine and with shifted lines.

Usage: python -I -B test_unidiff.py   (needs the decode of paths.py: the base patch is applied here, as in the build)
Compact diffs (patcher tools/aodd_diff.py) are expanded from the unpatched files first, as the build does.
"""
import atexit, os, shutil, subprocess, sys, glob, tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools'))
import paths  # noqa: E402
paths.need('decode', 'patch')
import unidiff  # noqa: E402
import aodd_diff  # noqa: E402

PATCHER, DEC, W = paths.PATCHER, paths.DECODE, tempfile.mkdtemp(prefix='unidiff-')
atexit.register(shutil.rmtree, W, ignore_errors=True)
# the smali mods start from the v4.2 base (v3 without the intro video helper); v3.diff is tested too
BASE = os.path.join(PATCHER, 'patches', 'base', 'v4.2.diff')
BASE_V3 = os.path.join(PATCHER, 'patches', 'base', 'v3.diff')


def diff_targets(d):
    return [aodd_diff.target(l) for l in open(d, 'rb').read().split(b'\n') if l.startswith(b'+++ ')]


def mapname(base):
    return subprocess.run([sys.executable, '-I', '-B', os.path.join(PATCHER, 'tools', 'aodd_lua.py'), 'map',
        os.path.join(DEC, 'assets/scripts.archondb/manifest.db'), base], capture_output=True, text=True, check=True).stdout.strip()


def lf(path):
    return open(path, 'rb').read().replace(b'\r\n', b'\n')


# the smali tree the smali mods start from: the decode with the base patch (LF)
v3 = os.path.join(W, 'v3-base')
shutil.rmtree(v3, ignore_errors=True)
for t in diff_targets(BASE):
    os.makedirs(os.path.dirname(os.path.join(v3, t)), exist_ok=True)
    open(os.path.join(v3, t), 'wb').write(lf(os.path.join(DEC, t)))
full_base = os.path.join(W, 'v3.full.diff')
open(full_base, 'wb').write(aodd_diff.expand_file(BASE, root=v3))
unidiff.apply_diff(full_base, v3)


def source(kind, d, t):
    if kind == 'lua':
        return open(os.path.join(DEC, 'assets/scripts.archondb', mapname(t)), 'rb').read()
    if kind != 'base' and os.path.isfile(os.path.join(v3, t)):
        return open(os.path.join(v3, t), 'rb').read()
    return lf(os.path.join(DEC, t))


ok = bad = 0
diffs = [('base', BASE), ('base', BASE_V3)] + [(k, d) for k in ('lua', 'smali')
                            for d in sorted(glob.glob(os.path.join(PATCHER, 'patches', k, '*.diff')))]
for kind, d in diffs:
    for shift in (0, 1):
        root_g, root_p, root_o = (os.path.join(W, x) for x in ('g', 'p', 'o'))
        for r in (root_g, root_p, root_o):
            shutil.rmtree(r, ignore_errors=True); os.makedirs(r)
        for t in diff_targets(d):
            data = source(kind, d, t)
            os.makedirs(os.path.dirname(os.path.join(root_o, t)), exist_ok=True)
            open(os.path.join(root_o, t), 'wb').write(data)   # unshifted: the elided lines are read from here
            if shift:   # 7 extra lines at the top: every hunk must be found 7 lines later
                data = b''.join(b'-- shift %d\n' % i for i in range(7)) + data
            for r in (root_g, root_p):
                os.makedirs(os.path.dirname(os.path.join(r, t)), exist_ok=True)
                open(os.path.join(r, t), 'wb').write(data)
        full = os.path.join(W, 'full.diff')
        open(full, 'wb').write(aodd_diff.expand_file(d, root=root_o))
        g = subprocess.run(['patch', '-p1', '-d', root_g, '--fuzz=0', '--binary', '--no-backup-if-mismatch', '-s', '-i', full], capture_output=True)
        try:
            unidiff.apply_diff(full, root_p); pe = None
        except unidiff.PatchError as e:
            pe = e
        same = all(open(os.path.join(root_g, t), 'rb').read() == open(os.path.join(root_p, t), 'rb').read() for t in diff_targets(d))
        status = (g.returncode == 0) == (pe is None) and (pe is not None or same)
        ok += status; bad += not status
        print('%-5s %-26s shift %d  gnu %d  py %s  same %s  %s' % (kind, os.path.basename(d), shift, g.returncode, 'ok' if pe is None else 'FAIL', same, 'PASS' if status else 'MISMATCH'))
print('pass %d, mismatch %d' % (ok, bad))
sys.exit(1 if bad or not ok else 0)
