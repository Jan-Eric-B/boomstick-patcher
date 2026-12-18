"""Add sounds that 1.1.1 names but does not ship (mod `old-sounds`).

build-armbat-apk.sh runs this for patches/gen/old-sounds.gen (target folder `assets`); it can also be
run alone as a dry run into a local folder.

The five spear and sword weapons of weapons.lua (standard_spear, heavy_spear, skeleton_spear,
sheila_spear, peasant_sword) play `sound/fx/hit_star_1..3` when they hit. The iOS builds ship these
three files (AAC); no Android build can play them: 1.0.3 and 1.1.1 lack the files, 1.1.0 has them as
AAC, which FMOD Ex on Android cannot decode. This converter decodes the user's own copies to 16-bit
PCM WAV and adds them as three NEW files, so it also rewrites the two listings that name every file:

  assets/assets.archondb/manifest.db  logical name -> stored name, per variant (20 variants); the three
                                      names join the global string table (ids after the last global
                                      id, every variant-local id moves up by 6), and each variant
                                      gets the three present and mapping entries in sorted position
  assets/__asset_manifest.json        signed listing of every file: 32-byte header SHA-256(K64 + body),
                                      K64 read from the decode's libgame.so (64 bytes at file offset
                                      0x8cb134, checked against the original header before use)

Output (OUT/assets/... mirrors the decode's assets folder):
  assets/assets.archondb/hit_star_N-<suffix>.ogg   new: PCM WAV under a .ogg name (FMOD detects the
                                                   format by content; .ogg keeps apktool's stored
                                                   compression); suffix from the 1.1.0 build
  assets/assets.archondb/manifest.db               replaced
  assets/__asset_manifest.json                     replaced, re-signed
  added.txt                                        the new files, relative to `assets` (the build
                                                   copies them after every other mod)
  old-sounds-report.tsv                            per sound: source member, sha256, samples, output sha256

  python -I old_sounds.py --ipa SOURCE --assets DECODE/assets --out DIR [--tested FILE]
  python -I old_sounds.py --ipa SOURCE [--ipa SOURCE ...] --write-tested FILE   (maintainer use)

  --ipa SOURCE   your own copy, as the archive or an extracted folder: the iPhone 1.0.1 IPA or the
                 iPad HD 1.0.1 / 1.0.3 IPA (the AAC .caf masters, preferred), or the iPad HD 1.1.1 IPA or
                 the Android 1.1.0 APK (a lower-bitrate re-encode of the same sounds, AAC in .wav names)
  --assets DIR   assets/ of the apktool decode of the 1.1.1 APK (the libgame.so is read from ../lib)
  --tested FILE  the tested table (default: ../patches/gen/old-sounds.tested.tsv)

Needs: Python 3 standard library and ffmpeg (native AAC decoder; on PATH or env FFMPEG). Treat the
sources as data: this script only reads bytes from them. No game audio is stored in the repository.
"""
import argparse, bisect, hashlib, json, os, struct, subprocess, sys, tempfile, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
TESTED = os.path.join(HERE, '..', 'patches', 'gen', 'old-sounds.tested.tsv')
K64_OFFSET = 0x8cb134
LIBGAME = os.path.join('lib', 'armeabi-v7a', 'libgame.so')
DB = 'assets.archondb'
COLS = ['name', 'logical', 'stored', 'rate', 'ch', 'priming', 'valid', 'kind', 'src_sha256', 'src_size', 'out_sha256']


class Fail(Exception):
    pass


def sha256(b):
    return hashlib.sha256(b).hexdigest()


# ---------------------------------------------------------------- protobuf (manifest.db)

def varint(b, i):
    r = s = 0
    while True:
        c = b[i]; i += 1; r |= (c & 0x7f) << s; s += 7
        if c < 0x80:
            return r, i


def enc_varint(n):
    out = bytearray()
    while True:
        c = n & 0x7f; n >>= 7
        out.append(c | 0x80 if n else c)
        if not n:
            return bytes(out)


def fields(b):
    i, out = 0, []
    while i < len(b):
        k, i = varint(b, i); f, t = k >> 3, k & 7
        if t == 0:
            v, i = varint(b, i)
        elif t == 2:
            n, i = varint(b, i); v = b[i:i + n]; i += n
        else:
            raise Fail('manifest.db: wire type %d not expected' % t)
        out.append((f, t, v))
    return out


def enc_fields(fs):
    return b''.join(enc_varint(f << 3 | t) + (enc_varint(v) if t == 0 else enc_varint(len(v)) + v) for f, t, v in fs)


def messages(d):
    i, out = 0, []
    while i < len(d):
        n, i = varint(d, i); out.append(d[i:i + n]); i += n
    if i != len(d):
        raise Fail('manifest.db: trailing bytes')
    return out


def enc_messages(ms):
    return b''.join(enc_varint(len(m)) + m for m in ms)


def kv(v):
    return {f: x for f, _, x in fields(v)}


def entry(pairs):
    """A sub-message of (field, value) pairs: ints as varints, bytes as length-delimited."""
    return enc_fields([(f, 0, v) if isinstance(v, int) else (f, 2, v) for f, v in pairs])


def manifest_add(data, adds):
    """manifest.db with `adds` [(logical, stored)] mapped in every variant. A logical name is new; a stored
    name is new as well or one that every variant has: then two logical names lead to one file. Message 0 holds the
    global strings (field 3, ids 0..G-1 in order) and the variant count (field 4); each variant is a
    header (quality, language) and a body: local strings (field 1, ids continuing after the globals,
    variant after variant), present stored names (field 2, sorted by name) and mappings
    (field 4, logical id -> stored id, sorted by stored name)."""
    ms = messages(data)
    if enc_messages(ms) != data:
        raise Fail('manifest.db: does not re-encode to the same bytes')
    g = fields(ms[0])
    gl = [kv(v) for f, t, v in g if f == 3]
    count = [v for f, t, v in g if f == 4]
    if [e[1] for e in gl] != list(range(len(gl))) or len(count) != 1 or len(ms) != 1 + 2 * count[0]:
        raise Fail('manifest.db: unexpected layout (global ids or variant count)')
    names = {e[1]: e[2].decode('utf-8') for e in gl}
    have = set(names.values())
    twice = have & {logical for logical, _ in adds}
    if twice:
        raise Fail('manifest.db already names %s (mod applied twice?)' % ', '.join(sorted(twice)))
    new = [s for pair in adds for s in pair if s not in have]
    G, N = len(gl), len(new)
    ids = {**{s: i for i, s in names.items()}, **{s: G + k for k, s in enumerate(new)}}
    last3 = max(k for k, (f, t, v) in enumerate(g) if f == 3)
    g[last3 + 1:last3 + 1] = [(3, 2, entry([(1, ids[s]), (2, s.encode('utf-8'))])) for s in new]
    ms[0] = enc_fields(g)
    nxt = G
    shift = lambda i: i + N if i >= G else i
    for k in range(count[0]):
        body = fields(ms[2 + 2 * k])
        groups = [f for n, (f, t, v) in enumerate(body) if n == 0 or body[n - 1][0] != f]
        if groups != [1, 2, 4]:
            raise Fail('manifest.db variant %d: field groups %s, expected [1, 2, 4]' % (k, groups))
        local = {}
        out = []
        for f, t, v in body:
            e = kv(v)
            if f == 1:
                if e[1] != nxt:
                    raise Fail('manifest.db variant %d: local ids not sequential' % k)
                nxt += 1
                local[e[1]] = e[2].decode('utf-8')
                out.append((1, 2, entry([(1, shift(e[1])), (2, e[2])])))
            elif f == 2:
                out.append((2, 2, entry([(1, shift(e[1]))])))
            else:
                out.append((4, 2, entry([(1, shift(e[1])), (2, shift(e[2]))])))
        def name(i):   # ids after the shift: globals, the new names, then the variant's own strings
            return names[i] if i < G else new[i - G] if i < G + N else local[i - N]

        for logical, stored in adds:
            for f, sub, add in ((2, 1, [(1, ids[stored])]), (4, 2, [(1, ids[logical]), (2, ids[stored])])):
                if f == 2 and stored in have:    # an old file: listed as present (manifest_check looks)
                    continue
                at = [n for n, (ff, t, v) in enumerate(out) if ff == f]
                keys = [name(kv(out[n][2])[sub]) for n in at]
                if keys != sorted(keys):
                    raise Fail('manifest.db variant %d: field %d not sorted by stored name' % (k, f))
                pos = bisect.bisect(keys, stored)
                out.insert(at[pos] if pos < len(at) else at[-1] + 1, (f, 2, entry(add)))
        ms[2 + 2 * k] = enc_fields(out)
    return enc_messages(ms), count[0]


def manifest_check(data, adds):
    """Every variant maps each added logical name to its stored name and lists the stored name as present."""
    ms = messages(data)
    g = fields(ms[0])
    names = {kv(v)[1]: kv(v)[2].decode('utf-8') for f, t, v in g if f == 3}
    count = [v for f, t, v in g if f == 4][0]
    for k in range(count):
        body = fields(ms[2 + 2 * k])
        local = {kv(v)[1]: kv(v)[2].decode('utf-8') for f, t, v in body if f == 1}
        nm = lambda i: names.get(i, local.get(i))
        maps = {nm(kv(v)[1]): nm(kv(v)[2]) for f, t, v in body if f == 4}
        pres = {nm(kv(v)[1]) for f, t, v in body if f == 2}
        if None in maps or None in pres or None in maps.values():
            raise Fail('manifest.db variant %d: dangling id after the edit' % k)
        for logical, stored in adds:
            if maps.get(logical) != stored or stored not in pres:
                raise Fail('manifest.db variant %d: %s not mapped to %s' % (k, logical, stored))
    return count


# ---------------------------------------------------------------- __asset_manifest.json

def listing_add(data, key, folder, stored):
    """The signed listing with `stored` names added to `folder` (case-insensitive sorted), re-signed."""
    hdr, body = data[:32], data[32:]
    if hashlib.sha256(key + body).digest() != hdr:
        raise Fail('__asset_manifest.json: the signature does not match the key from libgame.so')
    j = json.loads(body)
    if json.dumps(j, separators=(',', ':')).encode('utf-8') != body:
        raise Fail('__asset_manifest.json: does not re-encode to the same bytes')
    c = [c for c in j['contents'] if c['path'] == folder]
    if len(c) != 1:
        raise Fail('__asset_manifest.json: no single %s entry' % folder)
    files = c[0]['files']
    keys = [f['name'].lower() for f in files]
    if keys != sorted(keys):
        raise Fail('__asset_manifest.json: %s is not sorted case-insensitively' % folder)
    have = {f['name'] for f in files}
    for s in stored:
        if s in have:
            raise Fail('__asset_manifest.json already lists %s' % s)
        keys = [f['name'].lower() for f in files]
        files.insert(bisect.bisect(keys, s.lower()), {'name': s})
    body = json.dumps(j, separators=(',', ':')).encode('utf-8')
    return hashlib.sha256(key + body).digest() + body


# ---------------------------------------------------------------- sources

class Source:
    """Members of an archive (zip: IPA, APK) or an extracted folder whose path contains hit_star_."""

    def __init__(self, path):
        if os.path.isdir(path):
            names = []
            for d, _, fs in os.walk(path):
                names += [os.path.relpath(os.path.join(d, f), path).replace('\\', '/') for f in fs]
            self.read = lambda n: open(os.path.join(path, n), 'rb').read()
            size = lambda n: os.path.getsize(os.path.join(path, n))
        elif zipfile.is_zipfile(path):
            z = zipfile.ZipFile(path)
            infos = {i.filename: i for i in z.infolist() if not i.is_dir()}
            names, self.read, size = list(infos), z.read, lambda n: infos[n].file_size
        else:
            raise Fail('--ipa %s: neither an archive (zip) nor a folder' % path)
        self.members = [(n, size(n)) for n in names if 'hit_star_' in n.lower() and '__macosx' not in n.lower()]


def caf_pakt(b):
    """(priming, valid frames) from a CAF packet table chunk."""
    if b[:4] != b'caff':
        raise Fail('not a CAF file')
    i = 8
    while i + 12 <= len(b):
        t, n = b[i:i + 4], struct.unpack_from('>q', b, i + 4)[0]
        if t == b'pakt':
            _, valid, priming, _ = struct.unpack_from('>qqii', b, i + 12)
            return priming, valid
        if n < 0:
            break
        i += 12 + n
    raise Fail('CAF without a packet table')


def ffmpeg():
    return os.environ.get('FFMPEG', 'ffmpeg')


def decode(data, tmp):
    """Mono 16-bit samples at the source rate (ffmpeg's native AAC decoder)."""
    src = os.path.join(tmp, 'src.bin')
    open(src, 'wb').write(data)
    try:
        r = subprocess.run([ffmpeg(), '-v', 'error', '-nostdin', '-i', src, '-map', '0:a:0', '-f', 's16le',
                            '-acodec', 'pcm_s16le', '-'], capture_output=True)
    except OSError as e:
        raise Fail('ffmpeg not found (%s); install it or set FFMPEG' % e)
    if r.returncode:
        raise Fail('ffmpeg failed: %s' % r.stderr.decode('utf-8', 'replace')[-400:])
    return r.stdout


def wav(pcm, rate, ch):
    return (b'RIFF' + struct.pack('<I', 36 + len(pcm)) + b'WAVE' + b'fmt ' +
            struct.pack('<IHHIIHH', 16, 1, ch, rate, rate * ch * 2, ch * 2, 16) + b'data' + struct.pack('<I', len(pcm)) + pcm)


def convert(row, data, tmp):
    """The sound as PCM WAV: decoded, encoder priming dropped, cut to the valid frames."""
    priming, valid, ch = int(row['priming']), int(row['valid']), int(row['ch'])
    if row['kind'] == 'caf' and caf_pakt(data) != (priming, valid):
        raise Fail('%s: CAF packet table %s, expected %s' % (row['name'], caf_pakt(data), (priming, valid)))
    pcm = decode(data, tmp)
    n = len(pcm) // (2 * ch)
    # ffmpeg drops the priming for MP4 (edit list) but not for CAF: tell by length (a frame is 1024)
    if valid <= n < valid + 1024:
        skip = 0
    elif priming + valid <= n < priming + valid + 1024:
        skip = priming
    else:
        raise Fail('%s: decoded %d samples, expected %d or %d (+ less than one frame)' % (row['name'], n, valid, priming + valid))
    return wav(pcm[skip * 2 * ch:(skip + valid) * 2 * ch], int(row['rate']), ch), skip, n


# ---------------------------------------------------------------- tested table

def load_tested(path):
    rows = []
    for line in open(path, encoding='utf-8'):
        if line.startswith('#') or not line.strip():
            continue
        f = line.rstrip('\r\n').split('\t')
        if f[0] == 'name':
            if f != COLS:
                raise Fail('%s: columns %s, expected %s' % (path, f, COLS))
            continue
        rows.append(dict(zip(COLS, f)))
    if not rows:
        raise Fail('%s: no rows' % path)
    return rows


def pick(src, rows):
    """{name: (row, member, bytes)}: for each sound, the member whose sha256 is a tested source.
    A .caf master wins over the lower-bitrate .wav re-encode when an archive has both."""
    by_sha = {(r['src_sha256'], int(r['src_size'])): r for r in rows}
    got = {}
    for n, size in sorted(src.members):
        cand = [r for (s, z), r in by_sha.items() if z == size]
        if not cand:
            continue
        b = src.read(n)
        r = by_sha.get((sha256(b), size))
        if r is None:
            continue
        old = got.get(r['name'])
        if old is None or (old[0]['kind'] != 'caf' and r['kind'] == 'caf'):
            got[r['name']] = (r, n, b)
    want = sorted({r['name'] for r in rows})
    missing = [w for w in want if w not in got]
    if missing:
        seen = ', '.join('%s (%d B)' % m for m in src.members[:6]) or 'none'
        raise Fail('no tested source for %s; hit_star members found: %s. Use the iPhone 1.0.1, iPad HD 1.0.x or '
                   '1.1.1 IPA or the Android 1.1.0 APK' % (', '.join(missing), seen))
    return [got[w] for w in want]


# ---------------------------------------------------------------- main

def main(argv):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--ipa', action='append', required=True)
    ap.add_argument('--assets')
    ap.add_argument('--out')
    ap.add_argument('--tested', default=TESTED)
    ap.add_argument('--write-tested')
    a = ap.parse_args(argv)
    tmp = tempfile.mkdtemp(prefix='old-sounds-')
    try:
        if a.write_tested:
            return write_tested(a, tmp)
        return build(a, tmp)
    finally:
        for f in os.listdir(tmp):
            os.remove(os.path.join(tmp, f))
        os.rmdir(tmp)


def build(a, tmp):
    if len(a.ipa) != 1 or not a.assets or not a.out:
        raise Fail('give one --ipa, --assets and --out')
    if os.path.exists(a.out) and os.listdir(a.out):
        raise Fail('--out %s exists and is not empty' % a.out)
    rows = load_tested(a.tested)
    chosen = pick(Source(a.ipa[0]), rows)
    lib = os.path.join(os.path.dirname(os.path.abspath(a.assets)), LIBGAME)
    if not os.path.isfile(lib):
        raise Fail('no %s next to --assets' % LIBGAME)
    with open(lib, 'rb') as f:
        f.seek(K64_OFFSET)
        key = f.read(64)
    dbdir = os.path.join(a.assets, DB)
    for r, _, _ in chosen:
        if os.path.exists(os.path.join(dbdir, r['stored'])):
            raise Fail('%s is already in %s (mod applied twice?)' % (r['stored'], dbdir))
    out_db = os.path.join(a.out, 'assets', DB)
    os.makedirs(out_db)
    report = ['\t'.join(['name', 'stored', 'kind', 'source_member', 'src_sha256', 'decoded', 'skipped', 'samples',
                         'out_sha256', 'out_check', 'peak', 'last'])]
    for r, member, b in chosen:
        w, skip, n = convert(r, b, tmp)
        open(os.path.join(out_db, r['stored']), 'wb').write(w)
        pcm = struct.unpack('<%dh' % ((len(w) - 44) // 2), w[44:])
        check = 'ok' if sha256(w) == r['out_sha256'] else 'differs (other ffmpeg build?)'
        if check != 'ok':
            print('old-sounds: warning: %s output differs from the tested one: %s' % (r['name'], check), file=sys.stderr)
        report.append('\t'.join(map(str, [r['name'], r['stored'], r['kind'], member, r['src_sha256'], n, skip, len(pcm),
                                          sha256(w), check, max(abs(x) for x in pcm), abs(pcm[-1])])))
    adds = [(r['logical'], r['stored']) for r, _, _ in chosen]
    db, variants = manifest_add(open(os.path.join(dbdir, 'manifest.db'), 'rb').read(), adds)
    if manifest_check(db, adds) != variants:
        raise Fail('manifest.db: variant count changed')
    open(os.path.join(out_db, 'manifest.db'), 'wb').write(db)
    listing = listing_add(open(os.path.join(a.assets, '__asset_manifest.json'), 'rb').read(), key, DB, [s for _, s in adds])
    open(os.path.join(a.out, 'assets', '__asset_manifest.json'), 'wb').write(listing)
    with open(os.path.join(a.out, 'added.txt'), 'w', encoding='utf-8', newline='\n') as f:
        f.write(''.join('%s/%s\n' % (DB, s) for _, s in adds))
    with open(os.path.join(a.out, 'old-sounds-report.tsv'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(report) + '\n')
    print('old-sounds: %d sounds added (%s), manifest.db: %d variants, __asset_manifest.json re-signed'
          % (len(adds), ', '.join(r['name'] + ' ' + r['kind'] for r, _, _ in chosen), variants))
    return 0


def write_tested(a, tmp):
    """Maintainer use: rows for every hit_star source found in the given archives. The logical and stored
    names and the sound parameters are fixed here; the sources must agree on them."""
    fixed = {
        'hit_star_1': ('sound/fx/hit_star_1.ogg', 'hit_star_1-2cs46suspyuf57gcpgmltk7o6l6z5q6k.ogg', 12201),
        'hit_star_2': ('sound/fx/hit_star_2.ogg', 'hit_star_2-rzwuq55dwd2bw5prqbx5zs75fgoxc7ew.ogg', 16758),
        'hit_star_3': ('sound/fx/hit_star_3.ogg', 'hit_star_3-o7sfdkmihie2xpaqro625adsd665mwki.ogg', 13524),
    }
    rows = {}
    for path in a.ipa:
        src = Source(path)
        for n, size in src.members:
            base = n.lower()
            name = next((k for k in fixed if k + '.' in base or k + '-' in base), None)
            if name is None:
                continue
            b = src.read(n)
            kind = 'caf' if b[:4] == b'caff' else 'mp4' if b[4:8] == b'ftyp' else None
            if kind is None:
                continue
            logical, stored, valid = fixed[name]
            row = dict(name=name, logical=logical, stored=stored, rate='22050', ch='1', priming='2112', valid=str(valid),
                       kind=kind, src_sha256=sha256(b), src_size=str(size), out_sha256='')
            w, _, _ = convert(row, b, tmp)
            row['out_sha256'] = sha256(w)
            rows[(name, row['src_sha256'])] = row
    with open(a.write_tested, 'w', encoding='utf-8', newline='\n') as f:
        f.write(HEADER)
        f.write('\t'.join(COLS) + '\n')
        for k in sorted(rows):
            f.write('\t'.join(rows[k][c] for c in COLS) + '\n')
    print('wrote %d rows to %s' % (len(rows), a.write_tested))
    return 0


HEADER = """\
# old-sounds: tested inputs (tools/old_sounds.py). One row per accepted source file of each added sound.
# kind caf: the AAC .caf masters of iPhone 1.0.1 and iPad HD 1.0.1/1.0.3 (byte-identical); kind mp4: the
# lower-bitrate AAC re-encode that iPad HD 1.1.1 and Android 1.1.0 carry under .wav names (byte-identical).
# priming and valid: encoder delay and sound length in samples (from the CAF packet table). out_sha256: the
# PCM WAV written from that source with ffmpeg 2025-07 (gyan.dev); another build may differ: a warning, not an error.
# stored: the new file in assets.archondb, named with the 1.1.0 suffix (the suffix is not checked at run time).
# Contains names, sizes and hashes only, no game audio. Rebuild: python -I tools/old_sounds.py --ipa IPA
#   --ipa APK --write-tested patches/gen/old-sounds.tested.tsv
"""


if __name__ == '__main__':
    try:
        sys.exit(main(sys.argv[1:]))
    except Fail as e:
        print('old-sounds: ERROR: %s' % e, file=sys.stderr)
        sys.exit(1)
