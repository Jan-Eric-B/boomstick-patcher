#!/usr/bin/env python3
"""Test of the mod font-kerning (patches/bin/font-kerning.bpatch) on the fonts of your own decode.

Usage: python -I -B font_kerning_test.py   (needs the decode of paths.py; stdlib only)
Exit code 1 if any case fails. The fonts are copied to a temp folder; the decode is never written.

What is tested for each of the four fonts, with a table reader of its own (the OpenType header layout, not the patch's
offsets):
  1  the game's font has kerning only as the GPOS feature kern: no other GPOS feature, no legacy kern table
  2  the build step (aodd_apply bpatch) makes a font in which no table is called GPOS or kern
  3  every other table keeps its bytes (glyphs, advance widths, character map), except the file checksum in head
  4  the result is a valid font file: same size, directory sorted by tag, every table checksum and the file checksum
and that ARIALUNI, which has no kerning, is not touched.
"""
import os, shutil, struct, sys, tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools'))
import paths  # noqa: E402
import aodd_apply  # noqa: E402

PATCHED = ('Roboto-Bold', 'DroidSerif-Bold', 'DroidSans-Bold', 'Roboto-Regular')
SPEC = os.path.join(paths.PATCHES, 'bin', 'font-kerning.bpatch')
FONTS = 'assets/assets.archondb'
FILE_CHECKSUM = 0xB1B0AFBA   # OpenType, table head: the uint32 sum of a whole font file


def uint32_sum(b):
    b += bytes(-len(b) % 4)
    return sum(struct.unpack('>%dI' % (len(b) // 4), b)) & 0xffffffff


def tables(font):
    """[(tag, checksum, bytes)] in directory order."""
    out = []
    for i in range(struct.unpack('>H', font[4:6])[0]):
        tag, checksum, offset, length = struct.unpack('>4sIII', font[12 + 16 * i:28 + 16 * i])
        assert offset + length <= len(font), '%r reaches past the end of the file' % tag
        out.append((tag, checksum, font[offset:offset + length]))
    return out


def without_adjustment(tag, data):
    """head without checkSumAdjustment, the field that depends on the whole file; other tables as they are."""
    return data[:8] + bytes(4) + data[12:] if tag == b'head' else data


def gpos_features(gpos):
    flist = struct.unpack('>H', gpos[6:8])[0]
    n = struct.unpack('>H', gpos[flist:flist + 2])[0]
    return [gpos[flist + 2 + 6 * i:flist + 6 + 6 * i] for i in range(n)]


def main(dec):
    folder = os.path.join(dec, *FONTS.split('/'))
    names = [f for f in os.listdir(folder) if f.endswith('.ttf')]
    name = {p: f for p in PATCHED + ('ARIALUNI',) for f in names if f.startswith(p + '-')}
    assert len(names) == len(name) == 5, 'unexpected fonts in the decode: %s' % names
    results = []

    def case(what, ok, detail=''):
        results.append(ok)
        print('%s %s%s' % ('ok  ' if ok else 'FAIL', what, '' if ok else ': %s' % (detail,)))

    with tempfile.TemporaryDirectory(prefix='aodd-font-test-') as tmp:
        work = os.path.join(tmp, *FONTS.split('/'))
        os.makedirs(work)
        for f in names:
            shutil.copyfile(os.path.join(folder, f), os.path.join(work, f))
        aodd_apply.cmd_bpatch([tmp, SPEC])
        before = {f: open(os.path.join(folder, f), 'rb').read() for f in names}
        after = {f: open(os.path.join(work, f), 'rb').read() for f in names}

    for font in PATCHED:
        old, new = before[name[font]], after[name[font]]
        a, b = tables(old), tables(new)
        tags = [t for t, _, _ in b]
        gpos = [d for t, _, d in a if t == b'GPOS']
        case(font + ': the original has kerning only as GPOS feature kern',
             len(gpos) == 1 and gpos_features(gpos[0]) == [b'kern'] and b'kern' not in [t for t, _, _ in a])
        case(font + ': no table GPOS or kern is left', b'GPOS' not in tags and b'kern' not in tags, tags)
        keep = {t: without_adjustment(t, d) for t, _, d in a if t != b'GPOS'}
        left = {t: without_adjustment(t, d) for t, _, d in b}
        changed = [t for t in keep if left.get(t) != keep[t]]
        case(font + ': every other table is unchanged (%d tables)' % len(keep), not changed, changed)
        case(font + ': same size', len(new) == len(old), (len(old), len(new)))
        case(font + ': directory sorted by tag, no tag twice', tags == sorted(set(tags)), tags)
        bad = [t for t, c, d in b if uint32_sum(without_adjustment(t, d)) != c]
        case(font + ': table checksums', not bad, bad)
        case(font + ': file checksum', uint32_sum(new) == FILE_CHECKSUM, hex(uint32_sum(new)))
    case('ARIALUNI: unchanged', after[name['ARIALUNI']] == before[name['ARIALUNI']])
    print('%d cases, %d failed' % (len(results), results.count(False)))
    return 0 if all(results) else 1


if __name__ == '__main__':
    paths.need('decode')
    sys.exit(main(paths.DECODE))
