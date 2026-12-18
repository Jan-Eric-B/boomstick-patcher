#!/usr/bin/env python3
"""The version number (VERSION, releases.tsv): nothing changes in a release without a new number.

  python -I -B version_test.py          the rules on the patcher as it is, and the rules themselves on changed copies
  python -I -B version_test.py --rows   the lines of releases.tsv for the number in VERSION (to paste at a release)

The rules (problems):
  VERSION without -dev   a release: its rows in releases.tsv hold the content ids that fixes, full and recommended plan now,
                         its row "all" the hash of everything a build can use (everything), so a mod that is in no preset
                         counts too, it is higher than every other release, and CHANGELOG.md, when there is one, has a
                         section "## NUMBER"
  VERSION with -dev      work towards the next one: higher than every release in releases.tsv
The three presets need no file of yours, so this runs on every PC. Stdlib only.
"""
import hashlib, os, re, shutil, sys, tempfile

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
PT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(PT, 'tools'))
import aodd_mods as MODS  # noqa: E402
from aodd_id import build_tools, rel_to, sha256, walk_files  # noqa: E402

PRESETS = ('fixes', 'full', 'recommended')
ROWS = PRESETS + ('all',)
HEAD = 'version\tpreset\tcontent id'


def number(version):
    return tuple(int(n) for n in version.removesuffix('-dev').split('.'))


def everything(here):
    """One hash over every file of patches/ and every tool that can write bytes of an APK, the converters included."""
    patches = os.path.join(here, 'patches')
    gens = [f for f in walk_files(os.path.join(patches, 'gen')) if f.endswith('.gen')]
    names = {l.split('|')[0] for f in gens for l in open(f, encoding='utf-8') if l.strip() and not l.startswith('#')}
    files = walk_files(patches) + build_tools(here, 'v4.2', True, [os.path.join(here, 'tools', n) for n in names])
    lines = sorted('%s %s\n' % (rel_to(here, f), sha256(f)) for f in files)
    return hashlib.sha256(''.join(lines).encode('utf-8')).hexdigest()[:6]


def planned(here):
    return dict({n: MODS.plan(os.path.join(here, 'patches'), preset=n).cid for n in PRESETS}, all=everything(here))


def releases(here):
    """{version: {preset: content id}} of releases.tsv."""
    out = {}
    lines = [l.rstrip('\n') for l in open(os.path.join(here, 'releases.tsv'), encoding='utf-8') if not l.startswith('#')]
    if lines[:1] != [HEAD]:
        raise MODS.Fail('releases.tsv: the first line must be %r' % HEAD)
    for line in lines[1:]:
        f = line.split('\t')
        if len(f) != 3 or not re.fullmatch(r'\d+\.\d+\.\d+', f[0]) or not re.fullmatch('[0-9a-f]{6}', f[2]) or f[1] in out.get(f[0], {}):
            raise MODS.Fail('releases.tsv: a wrong or double line: %r' % line)
        out.setdefault(f[0], {})[f[1]] = f[2]
    return out


def problems(here):
    version, out = MODS.version(here), []
    done = releases(here)
    dev = version.endswith('-dev')
    last = max((v for v in done if dev or v != version), key=number, default=None)
    if last and number(version) <= number(last):
        out.append('%s is released, %s must be higher' % (last, version))
    if dev:
        return out
    now = planned(here)
    if version not in done:
        out.append('%s has no rows in releases.tsv; add (version_test.py --rows), or set %s-dev' % (version, version))
    elif done[version] != now:
        out.append('%s is released, set the next version with -dev (VERSION): %s' % (version, ', '.join(
            '%s is %s now, released %s' % (n, now.get(n, '-'), done[version].get(n, '-'))
            for n in sorted(set(now) | set(done[version])) if now.get(n) != done[version].get(n))))
    log = os.path.join(here, 'CHANGELOG.md')
    if os.path.isfile(log) and not re.search(r'^## \[?%s\b' % re.escape(version), open(log, encoding='utf-8').read(), re.M):
        out.append('CHANGELOG.md has no section for %s' % version)
    return out


def cases(tmp):
    """The rules on copies: [(what, problem found, words of the problem expected or None)]."""
    def write(here, name, text):
        with open(os.path.join(here, name), 'w', encoding='utf-8', newline='\n') as f:
            f.write(text)

    def copy(tag, version, released=(), ids=None):
        here = os.path.join(tmp, tag)
        os.makedirs(here)
        for sub in ('patches', 'tools'):
            shutil.copytree(os.path.join(PT, sub), os.path.join(here, sub), ignore=shutil.ignore_patterns('__pycache__'))
        write(here, 'VERSION', version + '\n')
        ids = ids or planned(here)
        write(here, 'releases.tsv', '# a comment\n%s\n%s' % (HEAD, ''.join('%s\t%s\t%s\n' % (v, n, ids[n]) for v in released for n in ROWS)))
        return here
    yield 'before the first release', problems(copy('a', '1.0.0-dev')), None
    yield 'work on the next one', problems(copy('b', '1.0.1-dev', ['1.0.0', '0.9.0'])), None
    yield 'work under the number of a release', problems(copy('c', '1.0.0-dev', ['1.0.0'])), '1.0.0 is released, 1.0.0-dev must be higher'
    yield 'numbers, not letters', problems(copy('d', '1.10.0-dev', ['1.9.0'])), None
    yield 'a release below the last one', problems(copy('g', '0.9.0', ['1.0.0', '0.9.0'])), '1.0.0 is released, 0.9.0 must be higher'
    for i, (what, name) in enumerate((('a mod that is in no preset', 'patches/lua/free-coins.diff'), ('a page', 'patches/gen/offline-pages.txt'),
                                      ('a converter', 'tools/offline_pages.py'))):
        here = copy('h%d' % i, '1.0.0', ['1.0.0'])
        with open(os.path.join(here, *name.split('/')), 'a', encoding='utf-8', newline='\n') as f:
            f.write('# an edit\n')
        yield 'an edit of %s after the release' % what, problems(here), '1.0.0 is released, set the next version with -dev (VERSION): all is'
    yield 'a release without rows', problems(copy('e', '1.0.0')), '1.0.0 has no rows in releases.tsv'
    here = copy('f', '1.0.0', ['1.0.0'])
    yield 'a release as it was', problems(here), None
    write(here, 'CHANGELOG.md', '# Changes\n\n## 0.9.0\n')
    yield 'a release that the list of changes does not name', problems(here), 'CHANGELOG.md has no section for 1.0.0'
    write(here, 'CHANGELOG.md', '# Changes\n\n## 1.0.0 (a day)\n')
    yield 'a release in the list of changes', problems(here), None
    with open(os.path.join(here, 'patches', 'switches.conf'), 'a', encoding='utf-8', newline='\n') as f:
        f.write('# an edit\n')
    yield 'an edit after the release', problems(here), '1.0.0 is released, set the next version with -dev'
    for text in ('', '1.0', 'v1.0.0', '1.0.0-beta'):
        write(here, 'VERSION', text + '\n')
        try:
            yield 'VERSION with %r' % text, problems(here), 'a refusal'
        except MODS.Fail as e:
            yield 'VERSION with %r' % text, [str(e)], 'VERSION holds'


def main(argv):
    sys.stdout.reconfigure(newline='\n')
    if argv == ['--rows']:
        version = MODS.version(PT).removesuffix('-dev')
        if version != MODS.version(PT):
            sys.exit('VERSION says %s-dev: take -dev away first, the number is part of the content id' % version)
        print('\n'.join('%s\t%s\t%s' % (version, n, cid) for n, cid in planned(PT).items()))
        return 0
    if argv:
        sys.exit(__doc__)
    bad = ['the patcher: ' + t for t in problems(PT)]
    n = 1
    with tempfile.TemporaryDirectory(prefix='aodd-version-') as tmp:
        for what, got, want in cases(tmp):
            n += 1
            if bool(got) != bool(want) or want and (len(got) != 1 or want not in got[0]):
                bad.append('%s: %s, expected %s' % (what, got, want))
    for b in bad:
        print('FAIL ' + b)
    print('version %s, %d cases, %d failed' % (MODS.version(PT), n, len(bad)))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
