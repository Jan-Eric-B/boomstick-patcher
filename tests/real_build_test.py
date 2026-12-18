#!/usr/bin/env python3
"""Two real builds from the original APK, opened and compared: nothing is trusted because a step says so.

Usage: python -I -B real_build_test.py [--preset NAME]   (default full; about 40 s. Needs apk111 in local.conf, a JDK, apktool)

Both go into a temporary folder, signed with a key made for this run; your builds are not touched.
  key     without --keystore the key that local.conf names signs: when it is missing, the build stops before the slow part
  v3      profile v3 equals the reference APK of 2026-12-09 entry by entry: the pipeline still does what it
          did for the first build that ran
  preset  the APK of the preset against the original:
            files     exactly the files change that the plan's mods change; none is lost; every new one is named; a file taken
                      from another copy of the game has the sha256 of its .swap, a set with a table (the sounds) has every file
                      of that table. Any preset works, when the PC has its source files
            scripts   each Lua script is the one the test harnesses work with (aodd_tree.py), byte by byte; the game's
                      manifest still finds all of them; the registry of the Mods page holds the id of the build
            bytes     a binary patch changes its bytes and not one more
            Java      the code of each smali mod, of the stubs and of the base patch is in classes.dex, the launcher entry in
                      the manifest
            storage   no file is packed differently from the original (sounds must not be compressed)
            seal      the signature is valid; the record beside the APK has its sha256 and the id of the plan
Exit 1 when something fails, 77 (a skip) when the PC has no APK or no tools.
"""
import hashlib, io, os, re, shutil, subprocess, sys, tempfile, zipfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools'))
import paths  # noqa: E402
import aodd_build, aodd_lua, aodd_mods, aodd_tree  # noqa: E402,E401

PATCHES, TOOLS = paths.PATCHES, paths.TOOLS
SCRIPTS = 'assets/scripts.archondb/'
# what must be in classes.dex, by mod ('-': every v4.2 build)
JAVA = {'-': [b'aodd v4: offline build, network disabled', b'aodd v4: offline build, Google Play billing disabled',
              b'aodd v4: offline build, video ads disabled', b'aodd v4: offline build, advertising id disabled'],
        'skip-logos': [b'aodd_skip_logos', b'aoddSkipLogos'], 'touch-first': [b'aoddDrainEvents'], 'msaa': [b'aoddChooseMsaa']}
cases, fails = 0, []


def check(ok, what):
    global cases
    cases += 1
    if not ok:
        fails.append(what)
        print('FAIL ' + what)


def run_build(tmp, name, args):
    """The APK of a build, or None (the failure is reported)."""
    out = os.path.join(tmp, name + '.apk')
    r = subprocess.run([sys.executable, '-I', '-B', os.path.join(TOOLS, 'aodd_build.py'), '--out', out,
                        '--keystore', os.path.join(tmp, 'test.jks')] + args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                       env={k: v for k, v in os.environ.items() if k != 'AODD_STOREPASS'})
    text = r.stdout.decode('utf-8', 'replace')
    check(r.returncode == 0 and os.path.isfile(out), '%s: the build ends: %s' % (name, text[-800:]))
    return out if os.path.isfile(out) else None


def check_key(tmp, conf):
    here, home = os.path.join(tmp, 'patcher'), os.path.join(tmp, 'home')       # home: never the real key of this user
    for sub in ('patches', 'tools'):
        shutil.copytree(os.path.join(paths.PATCHER, sub), os.path.join(here, sub), ignore=shutil.ignore_patterns('__pycache__'))
    shutil.copy(os.path.join(paths.PATCHER, 'VERSION'), here)
    with open(os.path.join(here, 'local.conf'), 'w', encoding='utf-8') as f:
        f.write(''.join('%s=%s\n' % (k, conf[k]) for k in ('apk111', 'apktool', 'jdk') if k in conf) + 'keystore=gone.jks\n')
    r = subprocess.run([sys.executable, '-I', '-B', os.path.join(here, 'tools', 'aodd_build.py'), '--profile', 'v3', '--out', os.path.join(tmp, 'key.apk')],
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=dict(os.environ, APPDATA=home, XDG_CONFIG_HOME=home, HOME=home))
    text = r.stdout.decode('utf-8', 'replace')
    check(r.returncode == 1 and 'local.conf: keystore: not there' in text and 'Profile:' not in text and not os.path.exists(home),
          'key: the missing key of local.conf stops the build: %s' % text[-400:])


def entries(path):
    with zipfile.ZipFile(path) as z:
        check(z.testzip() is None, '%s: the archive is whole' % os.path.basename(path))
        return {i.filename: (i.CRC, i.file_size, i.compress_type) for i in z.infolist() if not aodd_mods.SIG_RE.match(i.filename)}


def check_v3(tmp, conf):
    folder = conf.get('out') or ''
    reference = [f for f in (os.listdir(folder) if os.path.isdir(folder) else []) if re.match(r'AoDD 1\.1\.1 v3 reference .*\.apk$', f)]
    apk = run_build(tmp, 'v3', ['--profile', 'v3'])
    new = entries(apk) if apk else {}
    if apk and reference:
        old = entries(os.path.join(folder, reference[0]))
        bad = sorted(n for n in set(new) | set(old) if new.get(n) != old.get(n))
        check(not bad and len(new) > 1000, 'v3 equals the reference: %d of %d files differ, e.g. %s' % (len(bad), len(new), bad[:5]))
    if not reference:
        paths.left_out('v3 equals the reference', 'the reference APK of the maintainer in the folder of the key out')
    return new


def lines(path):
    return [l.rstrip('\n') for l in open(path, encoding='utf-8') if l.strip() and not l.startswith('#')]


def expected(mods):
    """What the mods with files of another copy of the game replace: {file: sha256 or None}, and the files they add."""
    replaced, new = {}, set()
    for mod in mods:
        swap, gen = os.path.join(PATCHES, 'files', mod + '.swap'), os.path.join(PATCHES, 'gen', mod + '.gen')
        for line in lines(swap) if os.path.isfile(swap) else []:
            target, _, sha = line.split('|')[:3]
            replaced[target] = None if sha == '-' else sha
        for line in lines(gen) if os.path.isfile(gen) else []:
            table = line.split('|')[3]
            if table.endswith('.tested.tsv'):
                head, *rows = [l.split('\t') for l in lines(os.path.join(PATCHES, 'gen', table))]
                column = head.index('stored' if 'stored' in head else 'android_stored')
                names = {'assets/assets.archondb/' + r[column] for r in rows}
                if 'stored' in head:        # the set that adds files: it also writes the two lists of all files
                    new |= names
                    names = {'assets/assets.archondb/manifest.db', 'assets/__asset_manifest.json'}
                replaced.update(dict.fromkeys(names))
    return replaced, new


def check_preset(tmp, conf, preset, v3):
    plan = aodd_mods.plan(PATCHES, preset=preset)
    mods = [m.name for m in plan.sel]
    kinds = {}
    for mod in mods:
        for kind, ext in (('lua', '.diff'), ('smali', '.diff'), ('bin', '.bpatch'), ('gen', '.gen')):
            f = os.path.join(PATCHES, kind, mod + ext)
            if os.path.isfile(f):
                kinds.setdefault(kind, {})[mod] = f
    apk = run_build(tmp, preset, ['--preset', preset])
    if not apk:
        return
    old, new = entries(conf['apk111']), entries(apk)
    with zipfile.ZipFile(conf['apk111']) as a, zipfile.ZipFile(apk) as b:
        manifest = aodd_lua.Manifest(a.read(SCRIPTS + 'manifest.db'))
        (carrier,) = manifest.resolve('credits.lua')       # the pages' generators add their lines to this script
        scripts = {}
        for f in kinds['lua'].values():
            for base in aodd_build.diff_targets(f):
                scripts[base], = manifest.resolve(base)
        patched = {}
        for f in kinds.get('bin', {}).values():
            for line in open(f, encoding='utf-8'):
                if line.strip() and not line.startswith('#'):
                    t, at, was, now = line.rstrip('\n').split('|')[:4]
                    patched.setdefault(t, []).append((int(at, 16), bytes.fromhex(was), bytes.fromhex(now)))

        # files
        # (apktool writes the Android layouts new in every build: v3, without mods, has the same ones)
        changed = {n for n in old if n in new and old[n][:2] != new[n][:2] and not (n.startswith('res/') and v3.get(n) == new[n])}
        allowed = {'classes.dex', 'AndroidManifest.xml', 'resources.arsc'} | set(patched) | {SCRIPTS + p for p in scripts.values()}
        replaced, want_new = expected(mods)
        check(set(replaced) <= changed, '%s: every file of another copy is in: %s' % (preset, sorted(set(replaced) - changed)[:5]))
        for n, sha in replaced.items():
            check(sha is None or hashlib.sha256(b.read(n)).hexdigest() == sha, '%s: %s is the tested file' % (preset, n))
        allowed |= set(replaced)
        made = {n for n in changed - allowed if n == SCRIPTS + carrier or n.startswith('assets/assets.archondb/')}
        check(set(old) <= set(new), '%s: no file is lost: %s' % (preset, sorted(set(old) - set(new))[:5]))
        check(changed <= allowed | made, '%s: no other file changes: %s' % (preset, sorted(changed - allowed - made)[:8]))
        check(set(patched) | {SCRIPTS + p for p in scripts.values()} <= changed, '%s: every file of the plan changes: %s'
              % (preset, sorted((set(patched) | {SCRIPTS + p for p in scripts.values()}) - changed)))
        check(bool(made) == bool(kinds.get('gen')) and len(made) < 60, '%s: %d files from the generated sets' % (preset, len(made)))
        added = sorted(set(new) - set(old))
        check(set(added) == want_new, '%s: new files: %s' % (preset, sorted(set(added) ^ want_new)[:5]))

        # scripts
        tree = aodd_tree.lua_tree(os.path.join(tmp, 'lua'), [m for m in mods if m in kinds['lua']])
        plan_file = os.path.join(tmp, 'plan.tsv')
        with open(plan_file, 'w', encoding='utf-8', newline='\n') as f:
            f.write(aodd_build.plan_tsv(PATCHES, ['--preset', preset]))
        aodd_build.captured(aodd_mods.cmd_mods_registry, [PATCHES, plan_file, os.path.join(tree, 'util.lua')])
        differ = [base for base, p in sorted(scripts.items()) if b.read(SCRIPTS + p) != open(os.path.join(tree, base), 'rb').read()]
        check(not differ and len(scripts) > 5, '%s: the scripts are those of the tests: %s differ' % (preset, differ))
        lost = [n for n in os.listdir(aodd_tree.LUA_SRC) if n.endswith('.lua') and not any(SCRIPTS + p in new for p in manifest.resolve(n))]
        check(not lost and b.read(SCRIPTS + 'manifest.db') == a.read(SCRIPTS + 'manifest.db'), '%s: the manifest finds every script: %s' % (preset, lost))
        check(plan.cid.encode() in b.read(SCRIPTS + scripts['util.lua']), '%s: the Mods page shows the id %s' % (preset, plan.cid))
        check(b'version = "%s"' % plan.version.encode() in b.read(SCRIPTS + scripts['util.lua']), '%s: the Mods page shows the version' % preset)

        # bytes
        for t, edits in sorted(patched.items()):
            was, now, want = a.read(t), b.read(t), None
            want = bytearray(was)
            for at, before, after in edits:
                check(was[at:at + len(before)] == before != after and len(before) == len(after), '%s at %x: the original bytes' % (t, at))
                want[at:at + len(after)] = after
            check(now == bytes(want), '%s: the patched bytes and not one more' % t)

        # Java
        dex, dex_old = b.read('classes.dex'), a.read('classes.dex')
        for mod, words in JAVA.items():
            for w in words:
                check((w in dex) == (mod == '-' or mod in mods) and w not in dex_old, '%s: %s in classes.dex' % (preset, w.decode()))
        launcher = 'android.intent.category.LAUNCHER'
        first = lambda z: z.read('AndroidManifest.xml')
        check(launcher.encode('utf-16-le') in first(b) or launcher.encode() in first(b), '%s: the game has a launcher entry' % preset)

        # storage
        packed = sorted(n for n in old if n in new and old[n][2] != new[n][2])
        check(not packed, '%s: packed as in the original: %s' % (preset, packed[:5]))

    # seal
    jbin = aodd_build.find_java_bin(conf)
    r = subprocess.run([aodd_build.jdk_tool(jbin, 'jarsigner'), '-verify', apk], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    check(r.returncode == 0 and b'jar verified' in r.stdout, '%s: the signature: %s' % (preset, r.stdout.decode('utf-8', 'replace')[:300]))
    record = open(apk + '.build.txt', encoding='utf-8').read()
    sha = hashlib.sha256(open(apk, 'rb').read()).hexdigest()
    check(sha in record and plan.cid in record and conf['apk111'].replace('\\', '/') not in record.replace('\\', '/'),
          '%s: the record names this APK and this id, and no folder of this PC' % preset)
    print('%s: %d scripts, %d binary files, %d from another copy, %d generated, %d new files'
          % (preset, len(scripts), len(patched), len(replaced), len(made), len(added)))


def main(argv):
    preset = argv[argv.index('--preset') + 1] if '--preset' in argv else 'full'
    conf = paths.CONF
    paths.need('scripts', 'apk')
    try:
        aodd_build.find_apktool(None, os.path.join(aodd_build.find_java_bin(conf), 'java'), conf)
    except aodd_build.BuildError as e:
        print('skip: needs the build tools: %s' % e)
        return paths.SKIP
    with tempfile.TemporaryDirectory(prefix='real-build-', ignore_cleanup_errors=True) as tmp:
        check_key(tmp, conf)
        v3 = check_v3(tmp, conf)
        check_preset(tmp, conf, preset, v3)
    print('%d cases, %d failed' % (cases, len(fails)))
    return 1 if fails else 0


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.exit(main(sys.argv[1:]))
