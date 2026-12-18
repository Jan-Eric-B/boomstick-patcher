#!/usr/bin/env python3
"""Tests of the pure steps of the audio converters (tools/ios_audio.py, tools/old_sounds.py), without any game audio.

Usage: python -I -B audio_converters_test.py   (stdlib only; no ffmpeg, no decode, no network)
Exit code 1 if any case fails. A real build checks its own output against the tested tables, but only with the
sources and ffmpeg at hand; these cases catch a changed rounding, header or sort order without them.

What is tested, on synthetic tones and on hand-written bytes:
  1  fade_end: length kept, the last sample is 0, nothing before the fade changes, no sample gets louder, known gains
  2  tail_class: one tone per class, at the levels its limits (-25, -40, -60 dB) name
  3  wav_parse and wav_write: round trip, extra chunks dropped, 8-bit refused
  4  the header readers itunsmpb, m4a_format, ogg_info and caf_pakt
  5  manifest_add: a small manifest.db, byte for byte, with the new names in sort order and the ids moved
  6  listing_add: the signed file list with the new name in order and signed again; wrong key and double add refused
"""
import array, hashlib, json, math, os, struct, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(HERE, '..', 'tools'))
import ios_audio as ia    # noqa: E402
import old_sounds as old  # noqa: E402

done, bad = 0, 0


def check(name, ok, seen=''):
    global done, bad
    done += 1
    bad += not ok
    print('%s %s%s' % ('ok  ' if ok else 'FAIL', name, '' if ok else ': %s' % (seen,)))


def refused(kind, f, *a):
    try:
        f(*a)
    except kind:
        return True
    return False


# 1. fade: raised cosine, 0.5 * (1 + cos(pi * (i + 1) / k)), over the last k frames
a = array.array('h', [10000, -10000] * 100)          # 100 stereo frames at 1000 Hz, so 4 ms = 4 frames
f = ia.fade_end(a, 1000, 2, 4)
check('fade: same length, input untouched', len(f) == 200 and a[-1] == -10000)
check('fade: everything before the last 4 frames unchanged', f[:192] == a[:192])
check('fade: gains 0.853553, 0.5, 0.146447, 0 on both channels',
      list(f[192:]) == [8536, -8536, 5000, -5000, 1464, -1464, 0, 0], list(f[192:]))
tone = array.array('h', (int(30000 * math.sin(2 * math.pi * 440 * n / 44100)) for n in range(4410)))
f = ia.fade_end(tone, 44100, 1, 30)
check('fade: a 440 Hz tone ends on 0 and no sample gets louder', f[-1] == 0 and all(abs(x) <= abs(y) for x, y in zip(f, tone)))
f = ia.fade_end(array.array('h', [1000] * 3), 1000, 1, 50)
check('fade: a sound shorter than the fade is faded as a whole', list(f) == [750, 250, 0], list(f))

# 2. classes: a square wave at full level, then 20 ms at a given level
def ends_at(db):
    v = 10 ** (db / 20)
    return [0.9 if n % 20 < 10 else -0.9 for n in range(44100)] + [0.9 * v * (1 if n % 20 < 10 else -1) for n in range(882)]


for db, want in ((0, 'hard-cut'), (-24, 'hard-cut'), (-26, 'soft-cut'), (-39, 'soft-cut'), (-41, 'decayed'), (-58, 'decayed'),
                 (-62, 'silent-end')):
    got, rel = ia.tail_class(ends_at(db), 44100)
    check('tail class: ending at %d dB is %s' % (db, want), got == want and abs(rel - db) < 0.01, (got, rel))
check('tail class: an empty sound is a silent end', ia.tail_class([], 44100)[0] == 'silent-end')

# 3. WAV: header written by hand
pcm = struct.pack('<4h', 1, -2, 3, -4)
plain = bytes.fromhex('52494646 2c000000 57415645 666d7420 10000000 0100 0200 44ac0000 10b10200 0400 1000 64617461 08000000') + pcm
check('wav_write: the 44-byte header', ia.wav_write(44100, 2, pcm) == plain, ia.wav_write(44100, 2, pcm).hex())
check('old_sounds.wav writes the same bytes', old.wav(pcm, 44100, 2) == plain)
extra = plain[:36] + b'LIST' + struct.pack('<I', 3) + b'abc\0' + plain[36:]      # odd chunk length, padded to even
check('wav_parse: drops other chunks and their pad byte', ia.wav_parse(extra) == (44100, 2, 16, pcm))
check('wav_parse: refuses 8-bit', refused(ia.Fail, ia.wav_parse, plain[:32] + struct.pack('<HH', 2, 8) + plain[36:]))

# 4. header readers
tag = b'iTunSMPB' + b'\0\0\0\x50data' + bytes(8) + b' 00000000 00000840 000001CA 00000000003F31F6 00000000'
check('itunsmpb: priming 2112, padding 458, valid 4141558', ia.itunsmpb(tag) == (2112, 458, 4141558), ia.itunsmpb(tag))
check('itunsmpb: a file without the tag is refused', refused(ia.Fail, ia.itunsmpb, b'nothing here'))
mp4a = b'stsd' + bytes(12) + b'mp4a' + bytes(16) + struct.pack('>HHHHI', 2, 16, 0, 0, 44100 << 16)
check('m4a_format: 44100 Hz stereo', ia.m4a_format(mp4a) == (44100, 2), ia.m4a_format(mp4a))


def ogg_page(granule, body):
    return b'OggS\0\2' + struct.pack('<qIIIB', granule, 1, 0, 0, 1) + bytes([len(body)]) + body


ogg = ogg_page(0, b'\x01vorbis' + struct.pack('<IBI', 0, 1, 22050)) + ogg_page(12345, b'x')
check('ogg_info: 22050 Hz mono, 12345 samples', ia.ogg_info(ogg) == (22050, 1, 12345), ia.ogg_info(ogg))
caf = b'caff\0\1\0\0' + b'desc' + struct.pack('>q', 32) + bytes(32) + b'pakt' + struct.pack('>qqqii', 24, 9, 8000, 2112, 100)
check('caf_pakt: priming 2112, 8000 valid frames', old.caf_pakt(caf) == (2112, 8000), old.caf_pakt(caf))
check('caf_pakt: a file without the table is refused', refused(old.Fail, old.caf_pakt, caf[:52]))
check('varint: 300 is ac 02, both ways', old.enc_varint(300) == b'\xac\x02' and old.varint(b'\xac\x02', 0) == (300, 2))


# 5. manifest.db, written with a small encoder of its own (every number here is below 128, so one byte each)
def sub(field, *pairs):
    body = b''.join(bytes([n << 3, v]) if isinstance(v, int) else bytes([n << 3 | 2, len(v)]) + v for n, v in pairs)
    return bytes([field << 3 | 2, len(body)]) + body


def manifest(strings, variants):
    """strings: global names; variants: (local names with ids, present ids, (logical id, stored id) pairs)."""
    msgs = [b''.join(sub(3, (1, n), (2, s)) for n, s in enumerate(strings)) + bytes([4 << 3, len(variants)])]
    for local, present, maps in variants:
        msgs.append(sub(1, (1, 7)))
        msgs.append(b''.join(sub(1, (1, n), (2, s)) for n, s in local) + b''.join(sub(2, (1, n)) for n in present)
                    + b''.join(sub(4, (1, x), (2, y)) for x, y in maps))
    return b''.join(bytes([len(m)]) + m for m in msgs)


# two variants; each has a stored file of its own (b-1, b-2) for the global logical name b
before = manifest([b'a', b'a-0', b'b', b'z', b'z-0'],
                  [([(5, b'b-1')], [1, 5, 4], [(0, 1), (2, 5), (3, 4)]), ([(6, b'b-2')], [1, 6, 4], [(0, 1), (2, 6), (3, 4)])])
# the new pairs (c, c-0) and (zz, zz-0) take the ids 5 to 8 after the globals; the local ids move up by 4;
# c-0 sorts between b-1 and z-0, zz-0 goes last
after = manifest([b'a', b'a-0', b'b', b'z', b'z-0', b'c', b'c-0', b'zz', b'zz-0'],
                 [([(9, b'b-1')], [1, 9, 6, 4, 8], [(0, 1), (2, 9), (5, 6), (3, 4), (7, 8)]),
                  ([(10, b'b-2')], [1, 10, 6, 4, 8], [(0, 1), (2, 10), (5, 6), (3, 4), (7, 8)])])
adds = [('c', 'c-0'), ('zz', 'zz-0')]
got, count = old.manifest_add(before, adds)
check('manifest_add: two sounds in two variants, byte for byte', got == after and count == 2, got.hex())
check('manifest_check: accepts the result, refuses the file before', old.manifest_check(after, adds) == 2
      and refused(old.Fail, old.manifest_check, before, adds))
check('manifest_add: a second run is refused', refused(old.Fail, old.manifest_add, after, adds))
# a second logical name c for the file a-0 that is there: one new string (id 5), nothing new among the present files
alias = manifest([b'a', b'a-0', b'b', b'z', b'z-0', b'c'],
                 [([(6, b'b-1')], [1, 6, 4], [(0, 1), (5, 1), (2, 6), (3, 4)]),
                  ([(7, b'b-2')], [1, 7, 4], [(0, 1), (5, 1), (2, 7), (3, 4)])])
check('manifest_add: a second name for a file that is there, byte for byte',
      old.manifest_add(before, [('c', 'a-0')]) == (alias, 2) and old.manifest_check(alias, [('c', 'a-0')]) == 2)

# 6. the signed list: 32 bytes SHA-256 over key + body, then the body
key = b'not the real key'


def signed(names):
    body = json.dumps({'contents': [{'path': 'x', 'files': [{'name': 'q'}]}, {'path': 'db', 'files': [{'name': n} for n in names]}]},
                      separators=(',', ':')).encode()
    return hashlib.sha256(key + body).digest() + body


check('listing_add: names in order without regard to case, signed again',
      old.listing_add(signed(['a', 'Cat', 'd']), key, 'db', ['e', 'cow', 'B']) == signed(['a', 'B', 'Cat', 'cow', 'd', 'e']))
check('listing_add: a wrong key is refused', refused(old.Fail, old.listing_add, signed(['a']), b'other', 'db', ['b']))
check('listing_add: a name already listed is refused', refused(old.Fail, old.listing_add, signed(['a']), key, 'db', ['a']))

print('%d cases, %d failed' % (done, bad))
sys.exit(bad > 0)
