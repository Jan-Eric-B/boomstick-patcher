#!/usr/bin/env python3
"""Tests of the mod text-fixes: the converter (tools/text_fixes.py) and its table (patches/gen/text-fixes.tsv).

Usage: python -I -B text_fixes_test.py   (with the decode of paths.py also the real table; stdlib only)
Exit code 1 if any case fails.

Without a decode, on two small string files made here (byte for byte, not with the converter's own writer):
  edits      each edit changes its text only; ids, order and every other byte stay; files without an edit are not written
  refusals   a text that is missing, there twice, or already changed, an unknown id or language and a damaged file stop
             the converter with a message that names the string, and nothing is written
With the decode, the real table on the game's own files:
  every edit matches once, only the intended languages change, ids stay, the placeholders %1 and %2 stay, every new
  character is in the font files, and the proposals held back for a native speaker still match but are not in the table
"""
import glob, os, re, struct, subprocess, sys, tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools'))
import paths  # noqa: E402

sys.dont_write_bytecode = True
TOOL = os.path.join(paths.TOOLS, 'text_fixes.py')
TABLE = os.path.join(paths.PATCHES, 'gen', 'text-fixes.tsv')
HELD = os.path.join(paths.harness('text-fixes'), 'native-check.tsv')
TARGET = 'assets/assets.archondb'
HEAD = 'language\tkey\tfind\treplace\twhy\n'
QUIT = {'quit_dialog_%s_android' % k for k in ('title', 'message', 'quit', 'cancel')}
LATIN = ('en', 'fr', 'de', 'it', 'es', 'pt')
NATIVE = ('ko', 'ja', 'zh-Hans')
# Android's own dialogs and notifications: not drawn with the game's fonts
DIALOGS = re.compile(r'^(quit_dialog_|rating_|come_back_|iap_warning_|restore_purchases_|feature_not_available)')
# one edit repairs a placeholder: iap.lua fills only %1 there
PLACEHOLDER = ('fr', 'restore_purchases_result_no_products_restored')
results = []


def check(ok, what):
    results.append(ok)
    if not ok:
        print('FAIL ' + what)


# ---- a writer and a reader of their own (protobuf: 1 = language, 3 = {1: id, 2: one varint per character})

def varint(n):
    return bytes([n & 127 | 128]) + varint(n >> 7) if n > 127 else bytes([n])


def field(tag, data):
    return bytes([tag]) + varint(len(data)) + data


def string(key, text):
    return field(0x1a, field(0x0a, key.encode()) + b''.join(b'\x10' + varint(ord(c)) for c in text))


def strings_file(lang, pairs):
    return field(0x0a, lang.encode()) + b''.join(string(k, t) for k, t in pairs)


def read(data):
    def num(i):
        n = s = 0
        while True:
            n |= (data[i] & 127) << s; s += 7; i += 1
            if data[i - 1] < 128:
                return n, i
    size, i = num(1)
    lang, i, out = data[i:i + size].decode(), i + size, []
    while i < len(data):
        size, i = num(i + 1); end = i + size
        size, i = num(i + 1)
        key, i, text = data[i:i + size].decode(), i + size, ''
        while i < end:
            c, i = num(i + 1)
            text += chr(c)
        out.append((key, text))
    return lang, out


# ---- the converter as the build runs it

def convert(assets, table, out):
    r = subprocess.run([sys.executable, '-I', '-B', TOOL, '--ipa', '-', '--assets', assets, '--tested', table, '--out', out],
                       capture_output=True)
    files = {os.path.basename(f): open(f, 'rb').read() for f in glob.glob(os.path.join(out, TARGET, '*'))}
    return r.returncode, (r.stdout + r.stderr).decode('utf-8', 'replace'), files


FR = [('Art', 'Art'), ('legal', 'Legal'), ('twice', 'a b a'), ('two', 'Un été,\nun hiver %1'), ('zzz', '本当に終了しますか？')]
DE = [('Art', 'Art'), ('legal', 'Rechtliches')]


def synthetic(tmp):
    n = [0]

    def run(rows, fr=strings_file('fr', FR)):
        n[0] += 1
        d = os.path.join(tmp, str(n[0]))
        os.makedirs(d)
        for name, data in (('lstrings-f.lstrings', fr), ('lstrings-d.lstrings', strings_file('de', DE)), ('x.ttf', b'font')):
            open(os.path.join(d, name), 'wb').write(data)
        table = os.path.join(d, 'table.txt')
        with open(table, 'w', encoding='utf-8', newline='\n') as f:
            f.write('# a comment\n' + HEAD + ''.join('\t'.join(r + ('',)) + '\n' for r in rows))
        return convert(d, table, os.path.join(d, 'out'))

    code, text, files = run([('fr', 'legal', 'Legal', 'Légal'), ('fr', 'two', 'été', 'Été'), ('fr', 'two', 'hiver', 'Hiver'),
                             ('fr', 'zzz', '本当に', '')])
    want = strings_file('fr', [FR[0], ('legal', 'Légal'), FR[2], ('two', 'Un Été,\nun Hiver %1'), ('zzz', '終了しますか？')])
    check(code == 0 and files == {'lstrings-f.lstrings': want}, 'edits: only the fr file, only the four texts: %s' % text)

    for what, rows, says in (
            ('the text is not there', [('fr', 'legal', 'Legale', 'Legal')], ("fr legal", "'Legale' found 0 times")),
            ('the text is there twice', [('fr', 'twice', 'a', 'c')], ('fr twice', 'found 2 times')),
            ('already changed', [('fr', 'legal', 'Legal', 'Mentions'), ('fr', 'legal', 'Legal', 'x')], ('fr legal', 'found 0 times')),
            ('an unknown id', [('fr', 'nix', 'a', 'b')], ('fr nix', 'no such string')),
            ('an id is never a text', [('fr', 'Legal', 'Legal', 'b')], ('fr Legal', 'no such string')),
            ('an unknown language', [('it', 'legal', 'a', 'b')], ('it', 'no string file')),
            ('one good and one bad edit', [('de', 'legal', 'Rechtliches', 'x'), ('fr', 'nix', 'a', 'b')], ('fr nix',)),
            ('an empty find', [('fr', 'legal', '', 'b')], ('fr legal',))):
        code, text, files = run(rows)
        check(code != 0 and not files and all(s in text for s in says) and 'Traceback' not in text,
              'refusal: %s: exit %d, %d files, %s' % (what, code, len(files), text.strip()))
    code, text, files = run([('fr', 'legal', 'Legal', 'x')], fr=strings_file('fr', FR) + b'\x20\x01')
    check(code != 0 and not files and 'lstrings-f.lstrings' in text and 'Traceback' not in text, 'refusal: an unknown field: %s' % text)


# ---- the real table on the game's files

def characters(font):
    """The characters of a font file (OpenType cmap, format 4)."""
    tables = {font[i:i + 4]: struct.unpack('>II', font[i + 8:i + 16]) for i in range(12, 12 + 16 * struct.unpack('>H', font[4:6])[0], 16)}
    base = tables[b'cmap'][0]
    for i in range(struct.unpack('>H', font[base + 2:base + 4])[0]):
        at = base + struct.unpack('>I', font[base + 8 + 8 * i:base + 12 + 8 * i])[0]
        if struct.unpack('>H', font[at:at + 2])[0] == 4:
            n = struct.unpack('>H', font[at + 6:at + 8])[0] // 2
            col = lambda k: struct.unpack('>%dH' % n, font[at + 14 + 2 * n * k + (2 if k else 0):][:2 * n])
            return {chr(c) for a, b in zip(col(1), col(0)) for c in range(a, b + 1) if b != 0xffff}
    raise ValueError('no cmap of format 4')


def rows_of(path):
    lines = [l for l in open(path, encoding='utf-8', newline='').read().split('\n') if l and not l.startswith('#')]
    assert lines[0] + '\n' == HEAD, path
    return [tuple(l.split('\t')) for l in lines[1:]]


def real(dec, tmp):
    assets = os.path.join(dec, *TARGET.split('/'))
    old = {}
    for f in glob.glob(os.path.join(assets, '*.lstrings')):
        lang, pairs = read(open(f, 'rb').read())
        old[lang] = (os.path.basename(f), pairs)
    rows, held = rows_of(TABLE), rows_of(HELD)
    code, text, files = convert(assets, TABLE, os.path.join(tmp, 'real'))
    check(code == 0, 'the table applies: %s' % text)
    check(sorted(files) == sorted(old[g][0] for g in LATIN + NATIVE), 'nine files change, zh-Hant (never shown) does not')
    check({r[:2] for r in rows if r[0] in NATIVE} == {(g, k) for g in NATIVE for k in QUIT},
          'ko, ja and zh-Hans: the quit dialog only, the corrections wait for a native speaker')
    check(all({k for g, k, *_ in rows if g == l} >= QUIT for l in LATIN + NATIVE if l != 'en'), 'the quit dialog is in every language')
    fonts = {os.path.basename(f).rsplit('-', 1)[0]: characters(open(f, 'rb').read()) for f in glob.glob(os.path.join(assets, '*.ttf'))}
    for lang in LATIN + NATIVE:
        name, pairs = old[lang]
        if name not in files:
            continue
        got, new = read(files[name])
        check(got == lang and [k for k, _ in new] == [k for k, _ in pairs], '%s: language, ids and their order stay' % lang)
        want = {r[1] for r in rows if r[0] == lang}
        check({k for (k, a), (_, b) in zip(pairs, new) if a != b} == want, '%s: exactly the strings of the table change' % lang)
        for (k, a), (_, b) in zip(pairs, new):
            if a != b:
                if (lang, k) != PLACEHOLDER:
                    check(all(a.count(p) == b.count(p) for p in ('%1', '%2')), '%s %s: placeholders' % (lang, k))
                used = ['Roboto-Regular'] if k in ('run_left', 'to_move_ash') else ['Roboto-Bold', 'DroidSans-Bold', 'DroidSerif-Bold']
                if not DIALOGS.match(k) and lang in LATIN:   # what is new in this text must be in every font it could use
                    lost = {c for f in used for c in set(b) - set(a) - fonts[f]}
                    check(not lost, '%s %s: not in the font: %s' % (lang, k, sorted(lost)))
    now = {g: dict(read(files[old[g][0]])[1]) if old[g][0] in files else dict(old[g][1]) for g in old}
    for lang, key, find, repl, _ in held:
        check(lang in NATIVE and now[lang].get(key, '').count(find) == 1 and find != repl, 'held back: %s %s matches once' % (lang, key))


def main():
    with tempfile.TemporaryDirectory(prefix='aodd-text-fixes-test-') as tmp:
        synthetic(tmp)
        if paths.have('decode'):
            real(paths.DECODE, tmp)
        else:
            paths.left_out('the real table', 'decode')
    print('%d cases, %d failed' % (len(results), results.count(False)))
    return 1 if False in results else 0


if __name__ == '__main__':
    sys.exit(main())
