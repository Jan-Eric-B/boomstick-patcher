"""Converter of the generated-set mod text-fixes: corrects texts in the string files of your own copy of the game.
Run by tools/aodd_build.py. Stdlib only.

Usage: text_fixes.py --ipa - --assets DECODE/assets/assets.archondb --tested patches/gen/text-fixes.tsv --out OUT
  --ipa     not used (the driver passes it to every converter): the texts come from the decode, no other copy is needed
  --tested  the edits: language, key, find, replace, why (tab-separated; lines starting with # are comments)
  --out     gets assets/assets.archondb/NAME for every string file that changes, under its own name

An edit replaces `find` by `replace` in the text with the id `key`. `find` must be there exactly once (after the edits
above it), else nothing is written and the build stops: the text is not the tested one of 1.1.1. Ids are never changed:
the game's Lua looks texts up by id, and some ids are English words.

String file (*.lstrings, protobuf): field 1 = language; one field 3 per string = {1: id in UTF-8, 2: one varint for each
character}. The ids are sorted. There is no length, count or checksum; the signed list of the assets holds names only.
"""
import argparse, glob, os, sys

TARGET = 'assets/assets.archondb'
HEAD = ['language', 'key', 'find', 'replace', 'why']


def read_varint(b, i):
    n = shift = 0
    while True:
        n |= (b[i] & 127) << shift
        shift += 7
        i += 1
        if b[i - 1] < 128:
            return n, i


def varint(n):
    out = bytearray()
    while n > 127:
        out.append(n & 127 | 128)
        n >>= 7
    out.append(n)
    return bytes(out)


def fields(b):
    """(tag byte, value) of each field: bytes for a length-delimited one, a number for a varint."""
    i = 0
    while i < len(b):
        tag = b[i]
        n, i = read_varint(b, i + 1)
        if tag & 7 == 2:
            n, i = b[i:i + n], i + n
        elif tag & 7:
            raise ValueError('unknown field 0x%02x' % tag)
        yield tag, n


def load(data):
    """A string file -> (language, {id: text} in file order)."""
    lang, texts = None, {}
    for tag, value in fields(data):
        if tag == 0x0a and lang is None:
            lang = value.decode()
        elif tag == 0x1a:
            (id_tag, key), *chars = fields(value)
            if id_tag != 0x0a or any(t != 0x10 for t, _ in chars):
                raise ValueError('unknown field in a string')
            texts[key.decode()] = ''.join(chr(c) for _, c in chars)
        else:
            raise ValueError('unknown field 0x%02x' % tag)
    return lang, texts


def dump(lang, texts):
    def part(tag, b):
        return bytes([tag]) + varint(len(b)) + b
    return part(0x0a, lang.encode()) + b''.join(
        part(0x1a, part(0x0a, k.encode()) + b''.join(b'\x10' + varint(ord(c)) for c in t)) for k, t in texts.items())


def load_folder(folder):
    """{language: (file name, texts)}; a file that this reader and writer do not give back byte for byte is refused."""
    out = {}
    for path in sorted(glob.glob(os.path.join(glob.escape(folder), '*.lstrings'))):
        name, data = os.path.basename(path), open(path, 'rb').read()
        try:
            lang, texts = load(data)
            if dump(lang, texts) != data:
                raise ValueError('not the known form')
        except (ValueError, IndexError, AttributeError) as e:
            sys.exit('text-fixes: cannot read %s: %s' % (name, e))
        out[lang] = (name, texts)
    return out


def edits(path):
    rows = [l.split('\t') for l in open(path, encoding='utf-8').read().split('\n') if l and not l.startswith('#')]
    if not rows or rows[0] != HEAD or any(len(r) != len(HEAD) for r in rows):
        sys.exit('text-fixes: %s: expected the columns %s' % (os.path.basename(path), ', '.join(HEAD)))
    return rows[1:]


def apply(files, rows):
    """Change the texts in place; returns (languages changed, problems)."""
    changed, bad = set(), []
    for lang, key, find, repl, _ in rows:
        if lang not in files:
            bad.append('%s: no string file of this language' % lang)
            continue
        texts = files[lang][1]
        n = texts[key].count(find) if key in texts and find else 0
        if n == 1:
            texts[key] = texts[key].replace(find, repl)
            changed.add(lang)
        else:
            bad.append('%s %s: %s' % (lang, key, 'no such string' if key not in texts else
                                      'the edit has no text to find' if not find else
                                      '%r found %d times, expected once' % (find, n)))
    return changed, bad


def main(argv):
    ap = argparse.ArgumentParser(description='corrects the texts of the game')
    for o in ('--assets', '--tested', '--out'):
        ap.add_argument(o, required=True)
    ap.add_argument('--ipa')
    a = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')
    files, rows = load_folder(a.assets), edits(a.tested)
    changed, bad = apply(files, rows)
    if bad:
        sys.exit('text-fixes: these are not the tested texts of 1.1.1, nothing changed (build with --no-mod text-fixes, '
                 'or correct %s):\n  %s' % (os.path.basename(a.tested), '\n  '.join(bad)))
    out = os.path.join(a.out, *TARGET.split('/'))
    os.makedirs(out, exist_ok=True)
    for lang in sorted(changed):
        name, texts = files[lang]
        with open(os.path.join(out, name), 'wb') as f:
            f.write(dump(lang, texts))
    print('  %d texts corrected in %d languages' % (len({tuple(r[:2]) for r in rows}), len(changed)))


if __name__ == '__main__':
    main(sys.argv[1:])
