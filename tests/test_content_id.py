"""The content id contract (tools/aodd_id.py): every input that changes the APK changes the id, nothing else does.

  python -I test_content_id.py

Runs on the live patcher folder (no setup). Mutations run on copies of patches/ and tools/ only, in one temp
folder removed in `finally`; the copy's local.conf holds the absolute paths of the live one (game files only).
The signing key and its password file are never copied (checked). No phone, no APK build.

Cases:
  C1  an edit of a build tool (registry writer, diff expansion, bpatch, Lua map, stubs) changes the fixes id; an
      edit of code that only plans or checks (aodd_mods.py, aodd_conf.py, check_lua_runtime.py, a generator)
      does not; v3 hashes the expansion and bpatch module but not the Mods page or the stubs; a tool a converter
      starts to import is followed into the id; the pipeline (aodd_build.py, unidiff.py) is hashed, and the planner
      alone prints the id of the build
  M1  the id does not depend on where the patcher lies, nor on how a source is passed or named (--src, --mod-src,
      another file name, local.conf with or without the key)
  S1  a converter edit changes the ids of the mods that run it
  O1  old-sounds from the caf masters and from the mp4 re-encode get different ids (needs ipa and apk110)
  rec record-id reproduces the plan id; a plan file with edited id lines is refused; the ffmpeg line; every
      existing record in local.conf's out folder keeps its id (the id in its file name)
  I1  the v4.2 plan text names Armbat 0.2.1, v3 does not
Cases that need the IPA or the 1.1.0 APK are skipped when local.conf lacks them.
"""
import os, re, shutil, subprocess, sys, tempfile, zipfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools'))
import paths  # noqa: E402

PT = paths.PATCHER
results = []


def check(name, ok, detail=''):
    results.append(ok)
    print('%s  %s%s' % ('PASS' if ok else 'FAIL', name, ('  (' + detail + ')') if detail else ''))


def run(pt, *args, ok=True):
    r = subprocess.run([sys.executable, '-I', os.path.join(pt, 'tools', 'aodd_mods.py')] + list(args),
                       capture_output=True, text=True)
    if ok and r.returncode:
        raise RuntimeError('aodd_mods %s failed: %s' % (' '.join(args), r.stderr.strip()))
    return r


def plan(pt, *args):
    out = run(pt, 'plan', os.path.join(pt, 'patches'), *args).stdout
    return re.search(r'^id\t(\w+)$', out, re.M).group(1), out


def conf(key):
    return run(PT, 'conf', PT, key).stdout.strip()


class Tree:
    """Copies of patches/ and tools/ under one temp folder, each with a local.conf of absolute paths."""

    def __init__(self, tmp, keys):
        self.tmp, self.keys, self.n = tmp, keys, 0

    def copy(self, tag, keys=None):
        self.n += 1
        d = os.path.join(self.tmp, '%02d-%s' % (self.n, tag), 'patching')
        for sub in ('patches', 'tools'):
            shutil.copytree(os.path.join(PT, sub), os.path.join(d, sub), ignore=shutil.ignore_patterns('__pycache__'))
        shutil.copy(os.path.join(PT, 'VERSION'), d)
        with open(os.path.join(d, 'local.conf'), 'w', encoding='utf-8', newline='\n') as f:
            for k, v in (self.keys if keys is None else keys).items():
                f.write('%s=%s\n' % (k, v))
        return d


def append(pt, tool, text='# content id test: an edit\n'):
    with open(os.path.join(pt, 'tools', tool), 'a', encoding='utf-8', newline='\n') as f:
        f.write(text)


def replace(pt, tool, old, new):
    path = os.path.join(pt, 'tools', tool)
    s = open(path, encoding='utf-8').read()
    assert s.count(old) == 1, '%s: %r not found once' % (tool, old)
    open(path, 'w', encoding='utf-8', newline='\n').write(s.replace(old, new))


def record(tmp, pt, plan_text, tag):
    """Write a build record for plan_text with stand-in APK files; return (record text, record-id)."""
    d = os.path.join(tmp, 'rec-' + tag)
    os.makedirs(d)
    pf, apk, orig = os.path.join(d, 'plan.tsv'), os.path.join(d, 'x.apk'), os.path.join(d, 'orig.apk')
    open(pf, 'w', encoding='utf-8', newline='\n').write(plan_text)
    open(apk, 'wb').write(b'stand-in apk')
    open(orig, 'wb').write(b'stand-in original')
    run(pt, 'record', apk, pf, pt, orig, 'apktool-test', 'jdk-test')
    rid = run(pt, 'record-id', apk + '.build.txt').stdout.split('\t')[0]
    return open(apk + '.build.txt', encoding='utf-8').read(), rid


def members_folder(tmp, src, tag):
    d = os.path.join(tmp, tag)
    with zipfile.ZipFile(src) as z:
        for n in z.namelist():
            if 'hit_star_' in n.lower() and '__macosx' not in n.lower() and not n.endswith('/'):
                dst = os.path.join(d, *n.split('/'))
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                open(dst, 'wb').write(z.read(n))
    return d


def same_file_other_name(tmp, src, name):
    dst = os.path.join(tmp, name)
    try:
        os.link(src, dst)   # the same bytes under another name (no copy of a large IPA)
    except OSError:
        shutil.copyfile(src, dst)
    return dst


def c1_cases(t):
    fixes = plan(t.copy('ref'), '--preset', 'fixes')[0]
    v3 = plan(t.copy('ref3'), '--profile', 'v3')[0]
    check('M1 the copy plans the live ids (the patcher folder location is not in the id)',
          fixes == plan(PT, '--preset', 'fixes')[0] and v3 == plan(PT, '--profile', 'v3')[0], fixes + ' ' + v3)
    # registry writer: a real code change (no hint field in the registry rows)
    pt = t.copy('registry')
    replace(pt, 'aodd_page.py', "'title', 'info', 'hint', 'origin')", "'title', 'info')")
    check('C1 editing registry_block (aodd_page.py) changes the fixes id', plan(pt, '--preset', 'fixes')[0] != fixes)
    check('C1 ... and not the v3 id (no Mods page)', plan(pt, '--profile', 'v3')[0] == v3)
    for tool, what, in_v3 in (('aodd_diff.py', 'expand_text', True), ('aodd_apply.py', 'cmd_bpatch', True),
                              ('aodd_lua.py', 'the Lua map', False), ('stubify.py', 'the stubs', False),
                              ('aodd_gen.py', 'the stub engine', False)):
        pt = t.copy(tool)
        append(pt, tool)
        check('C1 editing %s (%s) changes the fixes id' % (tool, what), plan(pt, '--preset', 'fixes')[0] != fixes)
        if in_v3:
            check('C1 ... and the v3 id', plan(pt, '--profile', 'v3')[0] != v3)
    for tool in ('aodd_mods.py', 'aodd_conf.py', 'check_lua_runtime.py', 'mk_arsenal.py'):
        pt = t.copy(tool)
        if tool == 'aodd_mods.py':   # a comment in the conf-validate code
            replace(pt, tool, 'def cmd_conf_validate(args):\n', 'def cmd_conf_validate(args):\n    # an edit\n')
        else:
            append(pt, tool)
        check('C1 editing %s leaves the fixes id unchanged' % tool, plan(pt, '--preset', 'fixes')[0] == fixes)
    # the pipeline and the applier it imports: hashed as files, without the planner they import
    for tool in ('aodd_build.py', 'unidiff.py'):
        pt = t.copy(tool)
        append(pt, tool)
        check('C1 editing %s (the pipeline) changes the fixes id' % tool, plan(pt, '--preset', 'fixes')[0] != fixes)
        check('C1 ... and the v3 id', plan(pt, '--profile', 'v3')[0] != v3)
    pt = t.copy('version')
    with open(os.path.join(pt, 'VERSION'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('9.9.9\n')
    cid, text = plan(pt, '--preset', 'fixes')
    check('the version number is in the id of a build whose Mods page shows it', cid != fixes and 'idline\tversion 9.9.9\n' in text)
    check('... in the name, with the id last', re.search(r'^outname\tAoDD 1\.1\.1 Boomstick 9\.9\.9 fixes \d{4}-\d\d-\d\d %s\.apk$' % cid, text, re.M) is not None)
    check('... and not in the v3 id (its APK does not hold the number)', plan(pt, '--profile', 'v3')[0] == v3)
    for args in (('--preset', 'fixes'), ('--profile', 'v3')):
        r = subprocess.run([sys.executable, '-I', '-B', os.path.join(PT, 'tools', 'aodd_build.py'), '--plan'] + list(args),
                           capture_output=True, text=True)
        want = plan(PT, *args)[0]
        check('C1 the build plans the id the planner prints (%s)' % args[1],
              'Content id: %s\n' % want in r.stdout, '%s in %r' % (want, r.stdout[-200:] + r.stderr[-200:]))


def converter_cases(t, have):
    if 'apk110' not in have:
        return paths.left_out('S1 and closure cases', 'apk110 in local.conf')
    if 'ipa' not in have:
        return paths.left_out('S1 and closure cases', 'ipa in local.conf')
    ref = t.copy('conv-ref')
    base = {m: plan(ref, '--mod', m)[0] for m in ('android110-audio', 'android110-audio-faded', 'ios-audio')}
    fixes = plan(ref, '--preset', 'fixes')[0]
    pt = t.copy('ios_audio')
    append(pt, 'ios_audio.py')
    for m in base:
        check('S1 editing ios_audio.py changes the id of %s' % m, plan(pt, '--mod', m)[0] != base[m])
    check('S1 editing ios_audio.py leaves --preset fixes unchanged', plan(pt, '--preset', 'fixes')[0] == fixes)
    pt = t.copy('closure-before')
    append(pt, 'old_sounds.py')
    check('C1 old_sounds.py is not in the id of android110-audio while nothing imports it',
          plan(pt, '--mod', 'android110-audio')[0] == base['android110-audio'])
    pt = t.copy('closure')
    append(pt, 'android110_audio.py', 'import old_sounds  # content id test: a new import\n')
    a = plan(pt, '--mod', 'android110-audio')[0]
    append(pt, 'old_sounds.py')
    check('C1 a tool the converter starts to import is followed: editing it changes the id',
          plan(pt, '--mod', 'android110-audio')[0] != a)


def m1_cases(t, have):
    if 'ipa' not in have:
        return paths.left_out('M1 source naming cases', 'ipa in local.conf')
    pt = t.copy('m1')
    other = same_file_other_name(t.tmp, have['ipa'], 'my game copy.ipa')
    ids = {'default (local.conf ipa)': plan(pt, '--mod', 'old-sounds')[0],
           '--src ipa OTHER-NAME': plan(pt, '--mod', 'old-sounds', '--src', 'ipa', other)[0],
           '--mod-src old-sounds OTHER-NAME': plan(pt, '--mod', 'old-sounds', '--mod-src', 'old-sounds', other)[0]}
    no_ipa = t.copy('m1-noipa', {k: v for k, v in t.keys.items() if k != 'ipa'})
    ids['--mod-src, local.conf without ipa'] = plan(no_ipa, '--mod', 'old-sounds', '--mod-src', 'old-sounds', other)[0]
    check('M1 the same IPA under two names and three ways to pass it gives one old-sounds id',
          len(set(ids.values())) == 1, ', '.join('%s %s' % kv for kv in ids.items()))
    a = plan(pt, '--mod', 'ios-audio')[0]
    b = plan(no_ipa, '--mod', 'ios-audio', '--src', 'ipa', other)[0]
    check('M1 ... and one ios-audio id', a == b, '%s vs %s' % (a, b))


def record_cases(t, have):
    pt = t.copy('records')
    pid, ptext = plan(pt, '--preset', 'fixes')
    rtext, rid = record(t.tmp, pt, ptext, 'fixes')
    check('rec record-id reproduces the plan id (fixes)', rid == pid, '%s vs %s' % (rid, pid))
    version = open(os.path.join(PT, 'VERSION'), encoding='utf-8').read().strip()
    check('rec the record names the version above the id', '\nversion: %s\ncontent id: %s\n' % (version, pid) in rtext)
    check('rec the record holds the plan id lines verbatim',
          all(('  ' + l[len('idline\t'):]) in rtext.split('\n') for l in ptext.split('\n') if l.startswith('idline\t')))
    check('rec a record without a generated-set source (text-fixes has none) has no ffmpeg: line',
          re.search(r'^ffmpeg:', rtext, re.M) is None)
    check('rec ... and names no source of text-fixes, but its table and converter are in the id',
          'source of text-fixes' not in rtext and 'patches/gen/text-fixes.tsv' in rtext
          and 'tools/text_fixes.py' in rtext)
    r = run(pt, 'plan', os.path.join(pt, 'patches'), '--mod-src', 'text-fixes', os.path.join(pt, 'patches', 'mods.conf'), ok=False)
    check('rec a source file for text-fixes is refused', r.returncode != 0 and 'has no source file' in r.stderr,
          r.stderr.strip()[-120:])
    bad = re.sub(r'^(idline\tmod no-iap-warning)$', r'\1x', ptext, flags=re.M)
    d = os.path.join(t.tmp, 'rec-bad')
    os.makedirs(d)
    pf, apk = os.path.join(d, 'plan.tsv'), os.path.join(d, 'x.apk')
    open(pf, 'w', encoding='utf-8', newline='\n').write(bad)
    open(apk, 'wb').write(b'x')
    r = run(pt, 'record', apk, pf, pt, apk, 'a', 'j', ok=False)
    check('rec a plan file whose id lines do not give its id is refused', r.returncode != 0
          and not os.path.exists(apk + '.build.txt'), r.stderr.strip()[-120:])
    if 'ipa' not in have:
        paths.left_out('rec the record of ios-audio', 'ipa in local.conf')
    else:
        pid, ptext = plan(pt, '--mod', 'ios-audio')
        rtext, rid = record(t.tmp, pt, ptext, 'ios')
        check('rec record-id reproduces the plan id (ios-audio)', rid == pid)
        check('rec a record with a generated-set mod has an ffmpeg: line', re.search(r'^ffmpeg: \S', rtext, re.M)
              is not None)
    out = have.get('out')
    recs = sorted(f for f in os.listdir(out) if f.endswith('.apk.build.txt')) if out and os.path.isdir(out) else []
    if not recs:
        return paths.left_out('rec existing records', 'build records in the folder of the key out')
    got = run(PT, 'record-id', *[os.path.join(out, f) for f in recs]).stdout.split('\n')
    wrong = [l for l in got if l and not l.split('\t')[1].endswith(' %s.apk.build.txt' % l.split('\t')[0])]
    check('rec record-id gives every existing record the id in its file name (%d records)' % len(recs), not wrong,
          '; '.join(wrong[:3]))


def o1_cases(t, have):
    if not {'ipa', 'apk110'} <= set(have):
        return paths.left_out('O1', 'ipa and apk110 in local.conf')
    pt = t.copy('o1')
    caf_dir = members_folder(t.tmp, have['ipa'], 'caf-only')      # the iPhone 1.0.1 masters, another archive
    mp4_dir = members_folder(t.tmp, have['apk110'], 'mp4-only')   # the re-encode, given as --ipa
    id_ipa = plan(pt, '--mod', 'old-sounds')[0]
    id_caf = plan(pt, '--mod', 'old-sounds', '--src', 'ipa', caf_dir)[0]
    id_mp4, mp4_text = plan(pt, '--mod', 'old-sounds', '--src', 'ipa', mp4_dir)
    check('O1 an mp4 source given as the ipa role gets another id than the caf IPA', id_mp4 != id_ipa)
    check('O1 another archive with the same caf masters keeps the IPA id', id_caf == id_ipa)
    rtext, rid = record(t.tmp, pt, mp4_text, 'o1')
    check('O1 record-id reproduces the plan id of the mp4 build', rid == id_mp4)
    check('O1 the record names the source kind', re.search(r'^source kinds of old-sounds: .*mp4', rtext, re.M)
          is not None)


def main():
    have = {k: conf(k) for k in ('ipa', 'apk110', 'out')}
    have = {k: v for k, v in have.items() if v and os.path.exists(v)}
    tmp = tempfile.mkdtemp(prefix='aodd-id-')
    try:
        t = Tree(tmp, {k: v for k, v in have.items() if k != 'out'})
        c1_cases(t)
        converter_cases(t, have)
        m1_cases(t, have)
        record_cases(t, have)
        o1_cases(t, have)
        t42 = run(PT, 'plan', os.path.join(PT, 'patches'), '--text', '--preset', 'fixes').stdout
        t3 = run(PT, 'plan', os.path.join(PT, 'patches'), '--text', '--profile', 'v3').stdout
        check('I1 the v4.2 plan text names Armbat 0.2.1, the v3 one does not', 'Armbat 0.2.1' in t42
              and 'Armbat 0.2.1' not in t3)
        keys = [os.path.join(dp, f) for dp, _, fs in os.walk(tmp) for f in fs
                if f.endswith('.jks') or f.endswith('.storepass')]
        check('C6 no signing key or password file in the temp folder', not keys, ' '.join(keys[:2]))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    check('C6 temp folder removed', not os.path.exists(tmp))
    print('\n%d of %d passed' % (sum(results), len(results)))
    return 0 if all(results) else 1


if __name__ == '__main__':
    sys.exit(main())
