#!/usr/bin/env python3
"""One command that regenerates every generated mod diff and proves the shipped diffs equal what the generators write.

Every patches/lua/*.diff and patches/smali/*.diff is written by a generator script in tools/ (mk_*.py,
mkluadiffs.py, mkbacklogdiffs.py). Their docstrings say "edit the generator and regenerate; do not edit the .diff by
hand"; this tool checks that, and does the regenerating. patches/base/*.diff are not generated and not looked at.

Usage (stdlib only; run with python -I -B):
  regen.py --check [OPTIONS]    run every generator into a scratch folder; print "DIFFERS lua/x.diff (mk_x.py)" for
                                each shipped diff that is not byte-identical; exit 1 on any difference or ownership error
  regen.py --write [OPTIONS]    the same, then copy each differing or missing diff into patches/<lua|smali>/
                                atomically (NAME.diff.part, then os.replace). Never deletes: nothing is written while an
                                ownership error stands (orphan shipped diff, two generators for one file)
Options:
  --only MOD     only this mod's diff (repeatable); an unknown MOD is an error. The generators still run whole.
  --lua DIR      the unpatched scripts (default: the scripts of tools/paths.py)
  --decode DIR   the apktool decode of the original APK, for the smali diffs (default: the decode of
                 tools/paths.py when it is there; its path is never printed). Without one,
                 mk_msaa.py is skipped and mkbacklogdiffs.py writes its Lua mods only.

Ownership is derived, not listed: every generator runs as a subprocess (python -I -B) into its own empty scratch
folder, and what it writes there it owns. Errors (exit 1): two generators write the same file; a shipped diff that
no generator wrote (orphan); a generated diff with no shipped file (--write creates it instead). Only *.diff files
in the generator's lua/ and smali/ output folders count; anything else a generator writes is ignored (a generator
may write helper files, they are not shipped diffs). Without a decode, shipped smali diffs that no running generator
wrote are counted as "not checked", not as orphans.

THE RULE: a new generator script is added to GENERATORS below (the only place in the patcher that names them); a
new mod in an existing generator needs nothing here. Until it is added, its diffs show up as orphans.
"""
import hashlib, os, shutil, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
PATCHING = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import paths  # noqa: E402
from aodd_apply import Fail  # noqa: E402

# (script in tools/, argument template, decode need). Placeholders: {lua} unpatched scripts, {decode} apktool decode,
# {out_lua} {out_smali} the scratch folders the diffs go to, {out} their parent (the generator's "patches" folder),
# {work} the generator's own work folder. The decode need is None (not needed), 'required' (skipped without a decode) or 'optional' (gets "-" without one: the generator
# then writes its Lua mods only).
GENERATORS = [
    ('mkluadiffs.py', ['{lua}', '{out_lua}', '{work}'], None),
    ('mk_cut_ui.py', ['{lua}', '{out_lua}', '{work}'], None),
    ('mk_restorations_2.py', ['{lua}', '{out_lua}', '{work}'], None),
    ('mk_arsenal.py', ['{lua}', '{out_lua}', '{work}'], None),
    ('mk_cut_sounds.py', ['{lua}', '{out_lua}', '{work}'], None),
    ('mk_endless_2011.py', ['{lua}', '{out_lua}', '{work}'], None),
    ('mk_trailer_look.py', ['{lua}', '{out_lua}', '{work}'], None),
    ('mk_leaderboards.py', ['{lua}', '{out_lua}', '{work}'], None),
    ('mk_polished_look.py', ['{lua}', '{out_lua}', '{work}'], None),
    ('mk_mods_menu.py', ['{lua}', '{out_lua}', '{work}'], None),
    ('mkbacklogdiffs.py', ['{lua}', '{decode}', '{out}', '{work}'], 'optional'),
    ('mk_msaa.py', ['{decode}', '{out_smali}', '{work}'], 'required'),
    ('mk_offline_achievements.py', ['{lua}', '{out_lua}', '{work}'], None),
]
KINDS = ('lua', 'smali')


def sha(path):
    return hashlib.sha256(open(path, 'rb').read()).hexdigest()


def run_generator(script, template, decode_need, scratch, args):
    """Run one generator into scratch/NAME/out; return (script, {kind/NAME.diff: path}, error or None)."""
    base = os.path.join(scratch, script)
    out = os.path.join(base, 'out')
    for k in KINDS:
        os.makedirs(os.path.join(out, k))
    os.makedirs(os.path.join(base, 'work'))
    subst = {'lua': args.lua, 'decode': args.decode or '-', 'out': out, 'out_lua': os.path.join(out, 'lua'),
             'out_smali': os.path.join(out, 'smali'), 'work': os.path.join(base, 'work')}
    argv = [sys.executable, '-I', '-B', os.path.join(HERE, script)] + [a.format(**subst) for a in template]
    r = subprocess.run(argv, capture_output=True, text=True, errors='replace')
    if r.returncode != 0:
        return script, {}, '%s failed (exit %d): %s' % (script, r.returncode, (r.stderr or r.stdout).strip()[-400:])
    made = {}
    for k in KINDS:
        for fn in sorted(os.listdir(os.path.join(out, k))):
            if fn.endswith('.diff'):
                made['%s/%s' % (k, fn)] = os.path.join(out, k, fn)
    return script, made, None


def parse(argv):
    class A:
        mode, only, lua, decode = None, [], paths.SCRIPTS, None
    a, i, explicit_decode = A(), 0, False
    while i < len(argv):
        t = argv[i]
        if t in ('--check', '--write'):
            if a.mode:
                raise Fail('give one of --check and --write')
            a.mode = t[2:]
        elif t in ('--only', '--lua', '--decode'):
            i += 1
            if i >= len(argv):
                raise Fail('%s needs a value' % t)
            if t == '--only':
                a.only.append(argv[i])
            else:
                setattr(a, t[2:], os.path.abspath(argv[i]))
                explicit_decode = explicit_decode or t == '--decode'
        else:
            raise Fail('unknown argument %s\n%s' % (t, (__doc__ or '').split('Options:')[0]))
        i += 1
    if not a.mode:
        raise Fail('give --check or --write\n' + (__doc__ or '').split('Options:')[0])
    if not explicit_decode:
        a.decode = paths.DECODE if paths.have('decode') else None
    return a


def main(argv):
    a = parse(argv)
    if a.lua == paths.SCRIPTS:
        paths.need('scripts')
    patches = os.path.join(PATCHING, 'patches')
    for what, d in (('--lua', a.lua), ('--decode', a.decode)):
        if d and not os.path.isdir(d):
            raise Fail('%s: not a folder (%s)' % (what, os.path.basename(d)))
    shipped = {}
    for k in KINDS:
        d = os.path.join(patches, k)
        for fn in sorted(os.listdir(d)) if os.path.isdir(d) else []:
            if fn.endswith('.diff'):
                shipped['%s/%s' % (k, fn)] = os.path.join(d, fn)

    scratch = tempfile.mkdtemp(prefix='aodd-regen-')
    try:
        runnable = [g for g in GENERATORS if g[2] != 'required' or a.decode]
        skipped = [g[0] for g in GENERATORS if g not in runnable]
        with ThreadPoolExecutor(max_workers=min(8, len(runnable))) as ex:
            results = list(ex.map(lambda g: run_generator(*g, scratch, a), runnable))
        errors = [e for _, _, e in results if e]
        owner, made = {}, {}
        for script, files, _ in results:
            for rel, path in files.items():
                if rel in owner:
                    errors.append('%s is written by both %s and %s' % (rel, owner[rel], script))
                owner[rel], made[rel] = script, path
        partial = [g[0] for g in runnable if g[2] == 'optional' and not a.decode]
        unchecked = []
        for rel in shipped:
            if rel not in made:
                if not a.decode and rel.startswith('smali/'):
                    unchecked.append(rel)      # only a generator that needs the decode could have written it
                else:
                    errors.append('orphan shipped diff %s: no generator writes it (add its script to GENERATORS)' % rel)
        missing = sorted(rel for rel in made if rel not in shipped)
        if a.mode == 'check':
            errors += ['generated %s (%s) has no shipped file' % (rel, owner[rel]) for rel in missing]

        known = set(made) | set(shipped)
        names = {rel.split('/', 1)[1][:-5] for rel in known}
        for m in a.only:
            if m not in names:
                errors.append('--only %s: no such mod diff' % m)
        want = lambda rel: not a.only or rel.split('/', 1)[1][:-5] in a.only

        differ = [rel for rel in sorted(made) if rel in shipped and want(rel) and sha(made[rel]) != sha(shipped[rel])]
        for rel in differ:
            print('DIFFERS %s (%s)' % (rel, owner[rel]))
        for e in errors:
            print('ERROR', e)
        if skipped or partial or unchecked:
            parts = skipped + ['%s (smali part)' % s for s in partial]
            paths.left_out('%s, %d diffs' % (', '.join(parts), len(unchecked)), 'decode')

        changed = 0
        if a.mode == 'write' and not errors:
            for rel in sorted(differ + [m for m in missing if want(m)]):
                dst = os.path.join(patches, rel)
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                part = dst + '.part'
                shutil.copyfile(made[rel], part)
                os.replace(part, dst)
                print('wrote %s (%s)' % (rel, owner[rel]))
                changed += 1
            print('%d changed' % changed)
        elif a.mode == 'write':
            print('nothing written: fix the errors above first')
        total = len([r for r in made if want(r)])
        print('%d diffs, %d generators, %d differ' % (total, len(runnable), len(differ)))
        return 1 if errors or (a.mode == 'check' and differ) else 0
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


if __name__ == '__main__':
    try:
        sys.exit(main(sys.argv[1:]))
    except Fail as e:
        print(e)
        sys.exit(1)
