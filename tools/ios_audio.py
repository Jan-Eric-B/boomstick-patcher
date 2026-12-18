"""Build the iOS audio replacement set for the Android game (mods `ios-audio`, `ios-audio-faded`; also run by android110_audio.py for `android110-audio*`).

build-armbat-apk.sh runs this for the generated-set mods (patches/gen/NAME.gen); it can also be run
alone as a dry run into a local folder.

Takes the 179 sounds from the user's own iOS IPA at build time and writes, for every Android
sound in assets/assets.archondb, a replacement file under the SAME stored name (Name-<hash>.ogg).
No game audio is stored in the repository: only names, sizes and sha256 values (ios-audio.tested.tsv).

  python -I ios_audio.py --ipa IPA_OR_DIR --assets DECODE/assets/assets.archondb --out DIR [options]

  --ipa PATH          the iPhone 1.0.1 IPA ("AoD Defense 1.0.1 (iOS, iPhone, armv6-armv7).ipa") or the iPad HD 1.1.1
                      IPA, as the .ipa (zip) or an extracted folder that contains Payload/. The 179
                      files used are byte-identical in both.
  --assets DIR        assets/assets.archondb of the apktool decode of the original 1.1.1 APK (target
                      names, and the originals for the checks and the loudness report)
  --out DIR           output folder (must be empty or missing); gets assets/assets.archondb/<name>.ogg,
                      ios-audio-report.tsv and ios-audio-build.txt
  --sfx wav|vorbis    sound effects as lossless PCM WAV under the .ogg name (default; FMOD detects the
                      format by content), or re-encoded with libvorbis
  --sfx-quality Q     libvorbis quality for --sfx vorbis (default 8)
  --music vorbis|keep music (4 AAC tracks): re-encode with libvorbis (default) or keep Android's .ogg
  --music-quality Q   libvorbis quality for the music (default 8)
  --fade-ms N         raised-cosine fade over the last N ms of sound effects whose tail is not
                      already silent (default 0 = off; 60 is the length of the audio-endings A/B files)
  --fade-scope S      voices (default: the 129 voice lines) or all (the sound effects except the two the
                      game loops, deathcoaster_special_attack_loop and gallop-1: a fade would dip at every wrap)
  --lowpass NAME=HZ   low-pass one sound effect (ffmpeg resample to 2*HZ and back, same length);
                      repeatable. Default: pickup_gold=18000 (its iOS master has about 30 % of its
                      energy at 21.5 kHz, an artefact Android's Vorbis encode removed; the audible part
                      is unchanged)
  --no-default-lowpass  play pickup_gold exactly as in the iOS master
  --tested FILE       the tested table (default: ../patches/gen/ios-audio.tested.tsv)
  --no-verify         do not check the sources and targets against the tested table
  --write-tested FILE write the tested table from the current inputs (maintainer use) and stop

Needs: Python 3 standard library; ffmpeg on PATH (or env FFMPEG) unless --sfx wav --music keep
--no-default-lowpass, with the libvorbis encoder for --sfx vorbis or --music vorbis (the low-pass alone
needs none). The loudness columns of the report need the libvorbis decoder; without it they are "-".
The music and the low-passed files depend on the ffmpeg build: their output sha256 for the default
options are in TESTED_FFMPEG_OUT, and a difference is reported as a warning (as old_sounds.py does).
Treat the IPA as data: this script only reads bytes from it.
"""
import argparse, array, hashlib, io, math, os, re, struct, subprocess, sys, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
TESTED = os.path.join(os.path.dirname(HERE), 'patches', 'gen', 'ios-audio.tested.tsv')
FFMPEG = os.environ.get('FFMPEG', 'ffmpeg')
VOICE_PREFIXES = ('ash_', 'arthur_', 'blacksmith_', 'deadite_', 'evilash_', 'goldtooth_', 'henry_',
                  'peasant_', 'sheila_', 'soldier_', 'villager_', 'wiseman_', 'witch_')
LOOPED = ('deathcoaster_special_attack_loop', 'gallop-1')  # looped by the game (deathcoaster.lua, mainmenuwindow.lua)
DEFAULT_LOWPASS = {'pickup_gold': 18000}
STORED = re.compile(r'(.+)-[a-z0-9]{32}\.ogg$')
# Output sha256 of the files ffmpeg makes, for the default options (music: libvorbis q8; pickup_gold: low-pass
# 18000 Hz, WAV, no fade), as built with "ffmpeg version 2025-07-23-git-829680f96a-essentials_build-www.gyan.dev"
# (the first APKs with it). Another ffmpeg build may give other bytes: a warning, not an error.
TESTED_FFMPEG = 'ffmpeg version 2025-07-23-git-829680f96a-essentials_build-www.gyan.dev'
TESTED_FFMPEG_OUT = {
    ('in_game_1', 'music q8'): 'e8f5c22f3f4a18fadea6b89c61545ef1ac1bc0b48053556d11938b56b8cc403f',
    ('in_game_2', 'music q8'): '57ab829875474470c42c3d2a0098a34ba9b5e54eb4e8f8268ac2f1196d33b0db',
    ('loop', 'music q8'): 'b0faea057e1cbfd4c98e5f69168bca835ac5b6505fd6a74e8486f86f65a1ea83',
    ('prologue', 'music q8'): '7c94c3c30ae0b7aa33beb4e03bff004a2f4e18b35a67f32a41e87695aae6d961',
    ('pickup_gold', 'wav lowpass 18000 Hz'): 'b6a2910b87d95f924c531820e8929bc8299345ece57ceb4c3d51cd2a6bfec5f2',
}


class Fail(Exception):
    pass


def sha256(b):
    return hashlib.sha256(b).hexdigest()


# ---------------------------------------------------------------- sources (IPA zip or folder)

class Source:
    """Reads the iOS audio members. iPhone 1.0.1: Payload/aod.app/sounds/**/X.wav, music/X.m4a.
    iPad HD 1.1.1: Payload/aodhd.app/hd.archondb/sound/**/X.wav/en/ipad.wav, music/X.m4a/en/iphone.m4a."""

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
            raise Fail('--ipa %s: neither an IPA (zip) nor a folder' % path)
        self.files = {}  # key (lower-case base name) -> member path
        for n in names:
            low = n.lower()
            if not (low.endswith('.wav') or low.endswith('.m4a')) or '/__macosx/' in low:
                continue
            parts = n.split('/')
            if not (('/sounds/' in low or '/sound/' in low or '/music/' in low) and low.startswith('payload/')):
                continue
            b = parts[-1]
            if re.match(r'(ipad|iphone)\.(wav|m4a)$', b, re.I) and len(parts) >= 3:
                b = parts[-3]  # hd.archondb layout: <name>.wav/en/ipad.wav
            key = os.path.splitext(b)[0].lower()
            self.files.setdefault(key, []).append(n)
        if not self.files:
            raise Fail('--ipa %s: no Payload/*.app sound or music files found' % path)


# ---------------------------------------------------------------- formats

def wav_parse(b):
    """RIFF/WAVE PCM: returns (rate, channels, bits, pcm bytes). Other chunks (LIST, smpl, cue, bext) are dropped."""
    if b[:4] != b'RIFF' or b[8:12] != b'WAVE':
        raise Fail('not a RIFF/WAVE file')
    i, fmt, data = 12, None, None
    while i + 8 <= len(b):
        cid, sz = b[i:i + 4], struct.unpack_from('<I', b, i + 4)[0]
        if cid == b'fmt ':
            fmt = struct.unpack_from('<HHIIHH', b, i + 8)
        elif cid == b'data':
            data = b[i + 8:i + 8 + sz]
        i += 8 + sz + (sz & 1)
    if fmt is None or data is None:
        raise Fail('WAV without fmt or data chunk')
    tag, ch, rate, _, align, bits = fmt
    if tag != 1 or bits != 16 or align != 2 * ch:
        raise Fail('WAV is not 16-bit PCM (tag %d, %d bits)' % (tag, bits))
    return rate, ch, bits, data


def wav_write(rate, ch, pcm):
    """Canonical 44-byte-header PCM WAV: RIFF, fmt (16 bytes, tag 1), data."""
    return (b'RIFF' + struct.pack('<I', 36 + len(pcm)) + b'WAVE' +
            b'fmt ' + struct.pack('<IHHIIHH', 16, 1, ch, rate, rate * ch * 2, ch * 2, 16) +
            b'data' + struct.pack('<I', len(pcm)) + pcm + (b'\0' if len(pcm) & 1 else b''))


def ogg_info(b):
    """Vorbis stream in Ogg: (rate, channels, final granule = sample count)."""
    if b[:4] != b'OggS':
        raise Fail('not an Ogg file')
    nseg = b[26]
    p = 27 + nseg
    if b[p:p + 7] != b'\x01vorbis':
        raise Fail('Ogg without a Vorbis identification header')
    ch, rate = b[p + 11], struct.unpack_from('<I', b, p + 12)[0]
    last = b.rfind(b'OggS')
    return rate, ch, struct.unpack_from('<q', b, last + 6)[0]


def itunsmpb(b):
    """(priming, padding, valid samples) from the iTunes gapless tag of an .m4a."""
    i = b.find(b'iTunSMPB')
    if i < 0:
        raise Fail('m4a without iTunSMPB gapless tag')
    j = b.find(b'data', i)
    f = b[j + 12:j + 12 + 120].decode('ascii', 'replace').split()
    return int(f[1], 16), int(f[2], 16), int(f[3], 16)


def m4a_format(b):
    """(rate, channels) from the mp4a sample entry in the stsd box of an .m4a (AudioSampleEntry:
    channelcount at +20 from the 'mp4a' type, samplerate 16.16 at +28)."""
    s = b.find(b'stsd')
    j = b.find(b'mp4a', s) if s >= 0 else -1
    if j < 0 or j + 32 > len(b):
        raise Fail('m4a without an mp4a sample entry')
    return struct.unpack_from('>I', b, j + 28)[0] >> 16, struct.unpack_from('>H', b, j + 20)[0]


def run(cmd, data=None):
    r = subprocess.run(cmd, input=data, capture_output=True)
    if r.returncode != 0:
        raise Fail('%s failed: %s' % (cmd[0], r.stderr.decode('utf-8', 'replace')[-400:]))
    return r.stdout


def ffmpeg_check(need_encoder):
    """(version line, has the libvorbis decoder). Fails without ffmpeg, and without the libvorbis
    encoder when need_encoder (Vorbis output); the low-pass alone needs only ffmpeg."""
    try:
        enc = run([FFMPEG, '-hide_banner', '-encoders']).decode('utf-8', 'replace')
        dec = run([FFMPEG, '-hide_banner', '-decoders']).decode('utf-8', 'replace')
    except (OSError, Fail) as e:
        raise Fail('ffmpeg not found (%s); install it or set FFMPEG, or use --sfx wav --music keep --no-default-lowpass' % e)
    if need_encoder and not re.search(r'^\s*A\S*\s+libvorbis\s', enc, re.M):
        raise Fail('this ffmpeg has no libvorbis encoder (the native "vorbis" encoder is not used)')
    return (run([FFMPEG, '-hide_banner', '-version']).decode('utf-8', 'replace').splitlines()[0],
            bool(re.search(r'^\s*A\S*\s+libvorbis\s', dec, re.M)))


def decode_f32(path_or_bytes, ch, lib_vorbis=False, suffix='.ogg', tmpdir=None, frames=None):
    """Decode to interleaved float32 with ffmpeg. Ogg: the libvorbis decoder, cut to `frames` (the
    final granule): ffmpeg does not apply the end trim, so it returns up to about 2000 extra samples
    at the end (start alignment checked: lag 0 against the WAV masters for all 175).
    Input bytes go through a temp file (m4a needs seeking)."""
    tmp = None
    if isinstance(path_or_bytes, bytes):
        tmp = os.path.join(tmpdir, '_in' + suffix)
        open(tmp, 'wb').write(path_or_bytes)
        path = tmp
    else:
        path = path_or_bytes
    try:
        cmd = [FFMPEG, '-v', 'error'] + (['-c:a', 'libvorbis'] if lib_vorbis else []) + \
              ['-i', path, '-f', 'f32le', '-ac', str(ch), '-']
        a = array.array('f')
        a.frombytes(run(cmd))
        if sys.byteorder != 'little':
            a.byteswap()
        if frames is not None:
            a = a[:frames * ch]
            if len(a) < frames * ch:
                a.extend([0.0] * (frames * ch - len(a)))
        return a
    finally:
        if tmp:
            os.remove(tmp)


def lowpass(a16, rate, ch, hz, tmpdir):
    """Band-limit to below hz: resample to 2*hz and back to rate (ffmpeg swr), same frame count."""
    if sys.byteorder != 'little':
        a16 = array.array('h', a16); a16.byteswap()
    out = run([FFMPEG, '-v', 'error', '-f', 's16le', '-ar', str(rate), '-ac', str(ch), '-i', '-',
               '-af', 'aresample=%d,aresample=%d' % (2 * hz, rate), '-f', 's16le', '-'], a16.tobytes())
    b = array.array('h')
    b.frombytes(out)
    if sys.byteorder != 'little':
        b.byteswap()
    n = len(a16)
    b = b[:n]
    if len(b) < n:
        b.extend([0] * (n - len(b)))
    return b


def encode_vorbis(f32, rate, ch, q, tmpdir):
    out = os.path.join(tmpdir, '_out.ogg')
    run([FFMPEG, '-v', 'error', '-y', '-f', 'f32le', '-ar', str(rate), '-ac', str(ch), '-i', '-',
         '-c:a', 'libvorbis', '-q:a', str(q), '-map_metadata', '-1', '-fflags', '+bitexact',
         '-flags:a', '+bitexact', out], f32.tobytes())
    b = open(out, 'rb').read()
    os.remove(out)
    return b


# ---------------------------------------------------------------- levels and fades

def levels(x, ch):
    """(RMS dBFS, peak dBFS) over all samples of an interleaved float sequence."""
    if not len(x):
        return -120.0, -120.0
    s = math.fsum(v * v for v in x)
    pk = max(max(x), -min(x))
    return (10 * math.log10(s / len(x)) if s > 0 else -120.0), (20 * math.log10(pk) if pk > 0 else -120.0)


def s16_to_f(pcm):
    a = array.array('h')
    a.frombytes(pcm)
    if sys.byteorder != 'little':
        a.byteswap()
    return array.array('f', (v / 32768.0 for v in a)), a


def tail_class(m, rate):
    """Same classes as in our study of the voice lines, on the mono WAV (floats)."""
    w = rate // 100
    n = len(m) // w
    if n == 0:
        return 'silent-end', -120.0

    def rms(seg):
        return math.sqrt(math.fsum(v * v for v in seg) / len(seg)) if len(seg) else 0.0
    peak = max(rms(m[i * w:(i + 1) * w]) for i in range(n))
    last = rms(m[len(m) - w:])
    thr = 10 ** (-60 / 20)
    trail = 0
    for v in reversed(m):
        if abs(v) >= thr:
            break
        trail += 1
    trail_ms = trail * 1000.0 / rate
    db = lambda v: 20 * math.log10(v) if v > 0 else -120.0
    rel = db(last) - db(peak)
    if trail_ms >= 20 or rel < -60:
        return 'silent-end', rel
    if rel < -40:
        return 'decayed', rel
    if rel < -25:
        return 'soft-cut', rel
    return 'hard-cut', rel


def fade_end(a16, rate, ch, ms):
    """Raised-cosine fade over the last `ms` of an int16 array, reaching 0 at the last sample.
    Same length; only the last frames change."""
    frames = len(a16) // ch
    k = min(frames, max(1, int(rate * ms / 1000.0)))
    out = array.array('h', a16)
    for i in range(k):
        g = 0.5 * (1 + math.cos(math.pi * (i + 1) / k))
        f = frames - k + i
        for c in range(ch):
            out[f * ch + c] = int(round(out[f * ch + c] * g))
    return out


# ---------------------------------------------------------------- mapping

def android_targets(assets):
    t = {}
    for f in sorted(os.listdir(assets)):
        m = STORED.match(f)
        if m:
            k = m.group(1).lower()
            if k in t:
                raise Fail('two Android sounds with the name %s' % k)
            t[k] = f
    if not t:
        raise Fail('--assets %s: no Name-<hash>.ogg files' % assets)
    return t


def load_tested(path):
    rows = {}
    if not os.path.exists(path):
        return rows
    for line in open(path, encoding='utf-8'):
        if line.startswith('#') or line.startswith('name\t') or not line.strip():
            continue
        f = line.rstrip('\n').split('\t')
        rows[f[0]] = f
    return rows


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--ipa', required=True)
    ap.add_argument('--assets', required=True)
    ap.add_argument('--out')
    ap.add_argument('--sfx', choices=('wav', 'vorbis'), default='wav')
    ap.add_argument('--sfx-quality', type=float, default=8)
    ap.add_argument('--music', choices=('vorbis', 'keep'), default='vorbis')
    ap.add_argument('--music-quality', type=float, default=8)
    ap.add_argument('--fade-ms', type=float, default=0)
    ap.add_argument('--fade-scope', choices=('voices', 'all'), default='voices')
    ap.add_argument('--lowpass', action='append', default=[])
    ap.add_argument('--no-default-lowpass', action='store_true')
    ap.add_argument('--tested', default=TESTED)
    ap.add_argument('--no-verify', action='store_true')
    ap.add_argument('--write-tested')
    a = ap.parse_args(argv)
    if not a.out and not a.write_tested:
        raise Fail('--out is required')
    if not 0 <= a.fade_ms <= 500:
        raise Fail('--fade-ms must be 0 to 500')

    lp = {} if a.no_default_lowpass else dict(DEFAULT_LOWPASS)
    for v in a.lowpass:
        m = re.match(r'([A-Za-z0-9_\-]+)=(\d+)$', v)
        if not m or not 4000 <= int(m.group(2)) <= 22000:
            raise Fail('--lowpass %s: want NAME=HZ (4000 to 22000)' % v)
        lp[m.group(1).lower()] = int(m.group(2))
    src = Source(a.ipa)
    tgt = android_targets(a.assets)
    tested = {} if a.no_verify or a.write_tested else load_tested(a.tested)
    if not a.no_verify and not a.write_tested and not tested:
        raise Fail('%s is missing (or pass --no-verify)' % a.tested)

    # 1. mapping and content checks (name, rate, channels, sample count)
    missing = sorted(k for k in tgt if k not in src.files)
    if missing:
        raise Fail('no iOS file for %d Android sounds: %s' % (len(missing), ', '.join(missing[:10])))
    extra = sorted(k for k in src.files if k not in tgt)
    rows, problems = [], []
    for k in sorted(tgt):
        members = src.files[k]
        blobs = {m: src.read(m) for m in members}
        if len({sha256(b) for b in blobs.values()}) != 1:
            raise Fail('%s: several different iOS files: %s' % (k, members))
        member = members[0]
        ib = blobs[member]
        ob = open(os.path.join(a.assets, tgt[k]), 'rb').read()
        orate, och, ogran = ogg_info(ob)
        row = dict(name=k, stored=tgt[k], ios_member=member, ios_sha=sha256(ib), apk_sha=sha256(ob),
                   apk_size=len(ob), rate=orate, ch=och, apk_samples=ogran, ios_bytes=ib)
        if member.lower().endswith('.wav'):
            rate, ch, bits, pcm = wav_parse(ib)
            row.update(kind='sfx', ios_rate=rate, ios_ch=ch, ios_samples=len(pcm) // (2 * ch))
        else:
            pri, pad, valid = itunsmpb(ib)
            rate, ch = m4a_format(ib)
            row.update(kind='music', ios_rate=rate, ios_ch=ch, ios_samples=valid, priming=pri, padding=pad)
        if row['ios_rate'] != orate or row['ios_ch'] != och:
            problems.append('%s: rate/channels %s/%s vs Android %s/%s' % (k, row['ios_rate'], row['ios_ch'], orate, och))
        if row['kind'] == 'sfx' and row['ios_samples'] != ogran:
            problems.append('%s: %d samples vs Android %d' % (k, row['ios_samples'], ogran))
        if tested:
            t = tested.get(k)
            if t is None:
                problems.append('%s: not in the tested table' % k)
            else:
                if t[1] != tgt[k] or t[3] != row['apk_sha']:
                    problems.append('%s: Android file differs from the tested one (%s)' % (k, tgt[k]))
                if t[4] != row['ios_sha']:
                    problems.append('%s: iOS file differs from the tested one (%s)' % (k, member))
        rows.append(row)
    if problems:
        raise Fail('mapping check failed:\n  ' + '\n  '.join(problems))

    if a.write_tested:
        with open(a.write_tested, 'w', encoding='utf-8', newline='\n') as o:
            o.write('# ios-audio: tested inputs. One row per Android sound in assets/assets.archondb.\n'
                    '# ios_sha256 is the same in the iPhone 1.0.1 and the iPad HD 1.1.1 IPA (byte-identical files).\n'
                    '# Contains names, sizes and hashes only, no game audio.\n')
            o.write('name\tandroid_stored\tkind\tandroid_sha256\tios_sha256\trate\tch\tandroid_samples\tios_samples\tandroid_size\tios_size\n')
            for r in rows:
                o.write('\t'.join(map(str, (r['name'], r['stored'], r['kind'], r['apk_sha'], r['ios_sha'], r['rate'],
                                            r['ch'], r['apk_samples'], r['ios_samples'], r['apk_size'], len(r['ios_bytes'])))) + '\n')
        print('wrote %s (%d rows); iOS files not used: %s' % (a.write_tested, len(rows), ', '.join(extra) or '-'))
        return 0

    unknown = sorted(set(lp) - set(tgt))
    if unknown:
        raise Fail('--lowpass: unknown sound(s) %s' % ', '.join(unknown))
    need_enc = a.sfx == 'vorbis' or a.music == 'vorbis'
    if need_enc or lp:
        ffver, report = ffmpeg_check(need_enc)
    else:
        try:
            ffver, report = ffmpeg_check(False)  # only for the loudness report
        except Fail:
            ffver, report = None, False
    if os.path.exists(a.out) and os.listdir(a.out):
        raise Fail('--out %s exists and is not empty' % a.out)
    dest = os.path.join(a.out, 'assets', 'assets.archondb')
    os.makedirs(dest, exist_ok=True)
    tmp = os.path.join(a.out, '_tmp')
    os.makedirs(tmp, exist_ok=True)

    # 2. convert, 3. loudness and tail report
    rep, ff_checked, ff_differ = [], 0, []
    for r in rows:
        k = r['name']
        orig_path = os.path.join(a.assets, r['stored'])
        fade_note = '-'
        made = None  # how ffmpeg made this file, the key of TESTED_FFMPEG_OUT
        if r['kind'] == 'sfx':
            rate, ch, _, pcm = wav_parse(r['ios_bytes'])
            xf, a16 = s16_to_f(pcm)
            mono = xf if ch == 1 else array.array('f', (sum(xf[i:i + ch]) / ch for i in range(0, len(xf), ch)))
            cls, rel = tail_class(mono, rate)
            if k in lp:
                a16 = lowpass(a16, rate, ch, lp[k], tmp)
                xf = array.array('f', (v / 32768.0 for v in a16))
                fade_note = 'lowpass %d Hz' % lp[k]
            scope = (a.fade_scope == 'all' and k not in LOOPED) or k.startswith(VOICE_PREFIXES)
            if a.fade_ms > 0 and scope and cls != 'silent-end':
                a16 = fade_end(a16, rate, ch, a.fade_ms)
                xf = array.array('f', (v / 32768.0 for v in a16))
                fade_note = ('%g ms' % a.fade_ms) if fade_note == '-' else fade_note + ', fade %g ms' % a.fade_ms
            if a.sfx == 'wav':
                if sys.byteorder != 'little':
                    a16.byteswap()
                out = wav_write(rate, ch, a16.tobytes())
                if fade_note.startswith('lowpass') and ',' not in fade_note:
                    made = (k, 'wav ' + fade_note)
            else:
                out = encode_vorbis(xf, rate, ch, a.sfx_quality, tmp)
        else:
            cls, rel = 'music', 0.0
            if a.music == 'keep':
                out = open(orig_path, 'rb').read()
            else:
                ch = r['ch']
                x = decode_f32(r['ios_bytes'], ch, suffix='.m4a', tmpdir=tmp)
                frames = len(x) // ch
                # ffmpeg drops the priming but keeps the end padding; trim to the gapless length.
                if frames == r['ios_samples'] + r['padding']:
                    start = 0
                elif frames == r['ios_samples'] + r['padding'] + r['priming']:
                    start = r['priming']
                else:
                    raise Fail('%s: AAC decoded to %d frames, expected %d (+%d padding)'
                               % (k, frames, r['ios_samples'], r['padding']))
                xf = x[start * ch:(start + r['ios_samples']) * ch]
                out = encode_vorbis(xf, r['rate'], ch, a.music_quality, tmp)
                made = (k, 'music q%g' % a.music_quality)
        open(os.path.join(dest, r['stored']), 'wb').write(out)
        if made in TESTED_FFMPEG_OUT:
            ff_checked += 1
            if sha256(out) != TESTED_FFMPEG_OUT[made]:
                ff_differ.append(k)
                print('ios_audio: warning: %s output differs from the tested one (other ffmpeg build? tested: %s; '
                      'this: %s)' % (k, TESTED_FFMPEG, ffver), file=sys.stderr)

        # levels: Android original vs replacement, both decoded the same way
        o_rms = o_pk = n_rms = n_pk = None
        n_frames = None
        if report:
            xo = decode_f32(orig_path, r['ch'], lib_vorbis=True, frames=r['apk_samples'])
            o_rms, o_pk = levels(xo, r['ch'])
            if out[:4] == b'RIFF':
                _, ch2, _, pcm2 = wav_parse(out)
                xn, _ = s16_to_f(pcm2)
            else:
                xn = decode_f32(out, r['ch'], lib_vorbis=True, tmpdir=tmp, frames=ogg_info(out)[2])
            n_rms, n_pk = levels(xn, r['ch'])
            n_frames = len(xn) // r['ch']
        rep.append((k, r['stored'], r['kind'], 'WAV PCM16' if out[:4] == b'RIFF' else 'Vorbis', r['rate'], r['ch'],
                    r['apk_samples'], r['ios_samples'], n_frames, r['apk_size'], len(out), o_rms, n_rms,
                    None if o_rms is None else n_rms - o_rms, o_pk, n_pk, None if o_pk is None else n_pk - o_pk,
                    cls, round(rel, 1), fade_note, sha256(out)))
        want = r['apk_samples'] if (r['kind'] == 'music' and a.music == 'keep') else r['ios_samples']
        if report and n_frames != want:
            raise Fail('%s: output has %d samples, expected %d' % (k, n_frames, want))
    os.rmdir(tmp)

    f = lambda v: '-' if v is None else ('%.2f' % v if isinstance(v, float) else str(v))
    with open(os.path.join(a.out, 'ios-audio-report.tsv'), 'w', encoding='utf-8', newline='\n') as o:
        o.write('name\tstored\tkind\tout_format\trate\tch\tandroid_samples\tios_samples\tout_samples\tandroid_size\t'
                'out_size\tandroid_rms_db\tout_rms_db\tdelta_rms_db\tandroid_peak_db\tout_peak_db\tdelta_peak_db\t'
                'tail_class\ttail_rel_db\tprocessing\tout_sha256\n')
        for x in rep:
            o.write('\t'.join(f(v) for v in x) + '\n')
    tot_o = sum(x[9] for x in rep)
    tot_n = sum(x[10] for x in rep)
    faded = sum(1 for x in rep if 'ms' in x[19])
    dr = [abs(x[13]) for x in rep if x[13] is not None]
    dp = [x[16] for x in rep if x[16] is not None]
    with open(os.path.join(a.out, 'ios-audio-build.txt'), 'w', encoding='utf-8', newline='\n') as o:
        o.write('ios-audio replacement set\n')
        o.write('ipa: %s\nassets: %s\n' % (a.ipa, a.assets))
        o.write('options: sfx=%s sfx_quality=%g music=%s music_quality=%g fade_ms=%g fade_scope=%s lowpass=%s verify=%s\n'
                % (a.sfx, a.sfx_quality, a.music, a.music_quality, a.fade_ms, a.fade_scope,
                   ','.join('%s=%d' % kv for kv in sorted(lp.items())) or '-', not a.no_verify))
        o.write('ffmpeg: %s\n' % (ffver or '-'))
        o.write('ffmpeg-made files checked against the tested outputs: %d, differing: %s\n'
                % (ff_checked, ', '.join(ff_differ) or '-'))
        o.write('files: %d (sfx %d, music %d); faded: %d\n' % (len(rep), sum(1 for x in rep if x[2] == 'sfx'),
                                                             sum(1 for x in rep if x[2] == 'music'), faded))
        o.write('bytes: original %d, replacement %d (+%d)\n' % (tot_o, tot_n, tot_n - tot_o))
        if dr:
            o.write('loudness: max |delta RMS| %.2f dB, peak delta %.2f to %.2f dB\n' % (max(dr), min(dp), max(dp)))
        o.write('iOS files not used: %s\n' % (', '.join(extra) or '-'))
    print('wrote %d files to %s (%d -> %d bytes); report %s'
          % (len(rep), dest, tot_o, tot_n, os.path.join(a.out, 'ios-audio-report.tsv')))
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main(sys.argv[1:]))
    except Fail as e:
        print('ios_audio: ' + str(e), file=sys.stderr)
        sys.exit(1)
