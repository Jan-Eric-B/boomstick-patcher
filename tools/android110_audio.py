"""Build the lossless sound-effect set from an Android 1.1.0 APK (mods `android110-audio`, `android110-audio-faded`).

build-armbat-apk.sh runs this for the generated-set mods (patches/gen/NAME.gen); it can also be run
alone as a dry run into a local folder. It is for people who own only the Android copies: no iOS IPA.

Android 1.1.0 ships 178 lossless 16-bit PCM WAV files next to its Ogg files; 175 of them are
byte-identical to the iOS sound effects (the 174 effects 1.1.1 has as Ogg, plus ash_wrong_book, which
1.1.1 only has as Ogg), the other 3 (hit_star_1..3) are AAC under a .wav name and are not used. This tool
takes those 175 WAV files from the 1.1.0 APK, checks each against android110-audio.tested.tsv (sha256 of
the 1.1.0 file, of the 1.1.1 file it replaces and of the iOS file it equals) and runs tools/ios_audio.py
on them unchanged: same WAV output under the same stored names, same options (--fade-ms, --lowpass ...),
so the effects are byte-identical to what `ios-audio` writes from an IPA.

Music is NOT touched: the 4 music tracks of 1.1.0 are byte-identical to 1.1.1's Ogg (checked), so there is
nothing better to take from 1.1.0. Android's music keeps its 48 ms start delay and 64 ms loop gap; only
the IPA (mods ios-audio, ios-audio-faded) fixes that.

  python -I android110_audio.py --ipa APK_OR_DIR --assets DECODE/assets/assets.archondb --out DIR [options]

  --ipa PATH          (the name build-armbat-apk.sh passes) the Android 1.1.0 APK ("AoD Defense 1.1.0 (2016,
                      32-bit, targetSdk 23).apk") or an extracted folder with assets/assets.archondb
  --tested FILE       the tested table (default: ../patches/gen/android110-audio.tested.tsv); it has the
                      columns of ios-audio.tested.tsv plus a110_stored, a110_sha256, a110_size
  --write-tested FILE maintainer use: write the table from --ipa and the iOS table given with --ios-tested
  --ios-tested FILE   the ios-audio.tested.tsv to build it from (default: ../patches/gen/ios-audio.tested.tsv)
  everything else     passed on to ios_audio.py (--assets, --out, --sfx, --fade-ms, --fade-scope, --lowpass,
                      --no-default-lowpass, --no-verify ...; run ios_audio.py --help)

Writes assets/assets.archondb/<name>.ogg (175 effects), ios-audio-report.tsv, ios-audio-build.txt (as
ios_audio.py) and android110-source.tsv (per file: the 1.1.0 member, its sha256, the check result).
Needs: Python 3 standard library; ffmpeg for the default pickup_gold low-pass (any build: the libvorbis
encoder is needed only for --sfx vorbis; the libvorbis decoder only for the loudness columns of the report).
Treat the APK as data: this script only reads bytes from it.
"""
import argparse, hashlib, os, re, shutil, sys, tempfile, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)  # python -I does not put the script folder on sys.path
import ios_audio as ia  # noqa: E402  (unchanged converter, used as a library)

GEN = os.path.join(os.path.dirname(HERE), 'patches', 'gen')
TESTED = os.path.join(GEN, 'android110-audio.tested.tsv')
IOS_TESTED = ia.TESTED
MEMBER = re.compile(r'(?:.*/)?assets/assets\.archondb/(.+)-[a-z0-9]{32}\.(wav|ogg)$')
EXTRA_COLS = ('a110_stored', 'a110_sha256', 'a110_size')
Fail = ia.Fail


class A110Source:
    """Android 1.1.0 APK (zip) or extracted folder. files: lower-case logical name -> [member of the WAV];
    oggs: name -> [member of the Ogg]. Same interface as ios_audio.Source (files, read)."""

    def __init__(self, path):
        self.path = path
        if os.path.isdir(path):
            names = []
            for d, _, fs in os.walk(path):
                names += [os.path.relpath(os.path.join(d, f), path).replace('\\', '/') for f in fs]
            self.read = lambda n: open(os.path.join(path, n), 'rb').read()
        elif zipfile.is_zipfile(path):
            z = zipfile.ZipFile(path)
            names = [i.filename for i in z.infolist() if not i.is_dir()]
            self.read = z.read
        else:
            raise Fail('--ipa %s: neither an APK (zip) nor a folder' % path)
        self.files, self.oggs = {}, {}
        for n in names:
            m = MEMBER.match(n)
            if m:
                (self.files if m.group(2) == 'wav' else self.oggs).setdefault(m.group(1).lower(), []).append(n)
        if not self.files:
            raise Fail('--ipa %s: no assets/assets.archondb/*.wav (this is not an Android 1.1.0 APK; '
                       'the iOS IPA goes to the ios-audio mods)' % path)


def load_table(path):
    """Rows of a tested table by name, full field lists (header and # lines skipped)."""
    rows = {}
    for line in open(path, encoding='utf-8'):
        if line.startswith('#') or line.startswith('name\t') or not line.strip():
            continue
        f = line.rstrip('\n').split('\t')
        rows[f[0]] = f
    return rows


def check_source(src, rows):
    """Check the 1.1.0 files against the table: returns (report lines, problems)."""
    rep, problems = [], []
    for k in sorted(rows):
        r = rows[k]
        kind, a111_sha, ios_sha = r[2], r[3], r[4]
        stored, sha, size = r[11], r[12], int(r[13])
        pool = src.files if kind == 'sfx' else src.oggs
        members = pool.get(k, [])
        if len(members) != 1:
            problems.append('%s: %d matching %s files in the 1.1.0 source (want 1)' % (k, len(members), 'WAV' if kind == 'sfx' else 'Ogg'))
            rep.append((k, kind, stored, '-', '-', 'missing'))
            continue
        b = src.read(members[0])
        got = hashlib.sha256(b).hexdigest()
        ok = members[0].rsplit('/', 1)[-1] == stored and got == sha and len(b) == size
        # the relation the mod relies on: sfx WAV == iOS file, music Ogg == the 1.1.1 file
        rel = (r[4] if kind == 'sfx' else r[3])
        if sha != rel:
            problems.append('%s: table row inconsistent (1.1.0 sha is not the %s sha)' % (k, 'iOS' if kind == 'sfx' else '1.1.1'))
        if not ok:
            problems.append('%s: the 1.1.0 file differs from the tested one (%s)' % (k, stored))
        rep.append((k, kind, stored, got, 'iOS file' if kind == 'sfx' else '1.1.1 file', 'ok' if ok else 'DIFFERENT'))
    return rep, problems


def write_table(dest, src, ios_table):
    rows = load_table(ios_table)
    out = []
    for k in sorted(rows):
        r = rows[k][:11]
        pool = src.files if r[2] == 'sfx' else src.oggs
        if len(pool.get(k, [])) != 1:
            raise Fail('%s: not exactly one %s in the 1.1.0 source' % (k, 'WAV' if r[2] == 'sfx' else 'Ogg'))
        m = pool[k][0]
        b = src.read(m)
        sha = hashlib.sha256(b).hexdigest()
        want = r[4] if r[2] == 'sfx' else r[3]
        if sha != want:
            raise Fail('%s: the 1.1.0 file is not byte-identical to the %s file' % (k, 'iOS' if r[2] == 'sfx' else '1.1.1'))
        out.append(r + [m.rsplit('/', 1)[-1], sha, str(len(b))])
    with open(dest, 'w', encoding='utf-8', newline='\n') as o:
        o.write('# android110-audio: tested inputs. One row per Android sound in assets/assets.archondb (the same rows as\n'
                '# ios-audio.tested.tsv, columns 1 to 11), plus the Android 1.1.0 file each one is taken from or matched to:\n'
                '# sfx: the 1.1.0 .wav, sha256 equal to ios_sha256; music: the 1.1.0 .ogg, sha256 equal to android_sha256.\n'
                '# Contains names, sizes and hashes only, no game audio.\n')
        o.write('name\tandroid_stored\tkind\tandroid_sha256\tios_sha256\trate\tch\tandroid_samples\tios_samples\t'
                'android_size\tios_size\t' + '\t'.join(EXTRA_COLS) + '\n')
        for r in out:
            o.write('\t'.join(r) + '\n')
    n = sum(1 for r in out if r[2] == 'sfx')
    print('wrote %s (%d rows: %d sfx from 1.1.0 WAV, %d music identical to 1.1.1); 1.1.0 WAV not used: %s'
          % (dest, len(out), n, len(out) - n, ', '.join(sorted(k for k in src.files if k not in rows)) or '-'))


def opt(argv, name):
    """Value of --name VALUE or --name=VALUE in argv, or None."""
    for i, a in enumerate(argv):
        if a == name and i + 1 < len(argv):
            return argv[i + 1]
        if a.startswith(name + '='):
            return a[len(name) + 1:]
    return None


def swap_opt(argv, name, value):
    out, skip = [], False
    for i, a in enumerate(argv):
        if skip:
            skip = False
        elif a == name:
            skip = True
            out += [name, value]
        elif a.startswith(name + '='):
            out.append('%s=%s' % (name, value))
        else:
            out.append(a)
    return out


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0], add_help=False)
    ap.add_argument('-h', '--help', action='store_true')
    ap.add_argument('--ipa')
    ap.add_argument('--assets')
    ap.add_argument('--tested', default=TESTED)
    ap.add_argument('--no-verify', action='store_true')
    ap.add_argument('--write-tested')
    ap.add_argument('--ios-tested', default=IOS_TESTED)
    a, _ = ap.parse_known_args(argv)
    if a.help:
        print(__doc__)
        return 0
    if not a.ipa:
        raise Fail('--ipa (the Android 1.1.0 APK) is required')
    src = A110Source(a.ipa)
    if a.write_tested:
        write_table(a.write_tested, src, a.ios_tested)
        return 0
    if not a.assets or not opt(argv, '--out'):
        raise Fail('--assets and --out are required')
    if any(x.startswith('--music') for x in argv):
        raise Fail('--music does not apply: this tool leaves the music of 1.1.1 as it is (identical to 1.1.0)')

    rows = load_table(a.tested) if os.path.exists(a.tested) else {}
    if not rows and not a.no_verify:
        raise Fail('%s is missing (or pass --no-verify)' % a.tested)
    rep = []
    if rows:
        if len(next(iter(rows.values()))) != 14:
            raise Fail('%s: not an android110 table (14 columns expected)' % a.tested)
        rep, problems = check_source(src, rows)
        if problems and not a.no_verify:
            raise Fail('1.1.0 source check failed:\n  ' + '\n  '.join(problems))
        # the 1.1.1 music we leave untouched must be the tested bytes too
        for k, r in sorted(rows.items()):
            if r[2] == 'music':
                p = os.path.join(a.assets, r[1])
                if not os.path.isfile(p) or hashlib.sha256(open(p, 'rb').read()).hexdigest() != r[3]:
                    if not a.no_verify:
                        raise Fail('%s: the 1.1.1 music file in --assets is not the tested one (%s)' % (k, r[1]))

    # ios_audio.py wants a source file for every Android sound in --assets, and the 4 music tracks have
    # none here: give it a view of --assets with the sound effects only (copies, removed afterwards).
    view = tempfile.mkdtemp(prefix='a110-assets-')
    try:
        if rows:
            names = [r[1] for r in rows.values() if r[2] == 'sfx']
        else:
            names = [f for f in os.listdir(a.assets) if ia.STORED.match(f)]
            names = [f for f in names if f.rsplit('-', 1)[0].lower() in src.files]
        for f in names:
            if not os.path.isfile(os.path.join(a.assets, f)):
                raise Fail('%s is not in --assets (the 1.1.1 decode)' % f)
            shutil.copyfile(os.path.join(a.assets, f), os.path.join(view, f))
        ia.Source = A110Source
        sub = swap_opt(argv, '--assets', view) + ['--music', 'keep']  # no music rows in the view anyway
        rc = ia.main(sub)
    finally:
        shutil.rmtree(view, ignore_errors=True)
    out = opt(argv, '--out')
    if rc == 0 and rep:
        with open(os.path.join(out, 'android110-source.tsv'), 'w', encoding='utf-8', newline='\n') as o:
            o.write('name\tkind\ta110_member\ta110_sha256\tmatches\tcheck\n')
            for r in rep:
                o.write('\t'.join(r) + '\n')
        with open(os.path.join(out, 'ios-audio-build.txt'), 'a', encoding='utf-8', newline='\n') as o:
            o.write('source: Android 1.1.0 APK (tools/android110_audio.py), not an IPA: the "ipa:" line above is the APK; '
                    '"assets:" is a temporary sound-effect-only copy of the 1.1.1 decode; music not processed '
                    '(identical in 1.1.0 and 1.1.1)\n')
        print('android110-audio: %d sound effects from %s, checked against %s; music left as in 1.1.1 '
              '(its 4 files are byte-identical in 1.1.0)' % (sum(1 for r in rep if r[1] == 'sfx'), a.ipa, os.path.basename(a.tested)))
    return rc


if __name__ == '__main__':
    try:
        sys.exit(main(sys.argv[1:]))
    except Fail as e:
        print('android110_audio: ' + str(e), file=sys.stderr)
        sys.exit(1)
