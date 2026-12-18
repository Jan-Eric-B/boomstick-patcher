#!/usr/bin/env python3
"""Unpack your own copy of the original 1.1.1 APK for the tests and the generators (tools/paths.py says what reads it).

Usage: python -I -B tools/dev_setup.py YOUR.apk [--apktool JAR]

Writes into work/ beside patches/, which git ignores. It is the game: never share it.
  work/decode                          the apktool decode of the APK
  work/scripts                         its Lua scripts under their short names (the archive stores hashed ones), and manifest.db
  work/engine/asset-export/fonts       its five fonts and styles.tsv: which letters each text style has in each language
  local.conf                           only when there is none yet: the path of your APK (and of apktool), for the test builds
Java and apktool are found as for a build (build-armbat-apk.sh --help). The engine tables that a few tests ask for cannot be made
this way. An existing folder in work/ is not touched: delete it to make it again. Not part of any build.
"""
import argparse, os, re, shutil, struct, sys, tempfile

sys.dont_write_bytecode = True
TOOLS = os.path.dirname(os.path.abspath(__file__))
PATCHER = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
import aodd_build as B  # noqa: E402
from aodd_lua import Manifest, fields, varint  # noqa: E402

WORK = os.path.join(PATCHER, 'work')
HASHED = re.compile(r'^(.+)-([a-z0-9]{32})(\.\w+)$')       # a name in an archive: NAME-HASH.ext
LANGS = ('en', 'fr', 'de', 'it', 'es', 'pt', 'ko', 'ja', 'zh-Hans', 'zh-Hant')


def read(path):
    with open(path, 'rb') as f:
        return f.read()


def write_scripts(decode, out):
    """out/NAME.lua for every script, and manifest.db. Four scripts share the name constants.lua, one for each platform: the
    first keeps it, the others get constants_HASH.lua (aodd_lua.Manifest.resolve knows that form)."""
    folder = os.path.join(decode, 'assets', 'scripts.archondb')
    os.makedirs(out)
    stored = sorted(f for f in os.listdir(folder) if f.endswith('.lua'))
    for f in stored:
        base, sha, ext = HASHED.match(f).groups()
        path = os.path.join(out, base + ext)
        shutil.copyfile(os.path.join(folder, f), path if not os.path.exists(path) else os.path.join(out, '%s_%s%s' % (base, sha, ext)))
    shutil.copyfile(os.path.join(folder, 'manifest.db'), os.path.join(out, 'manifest.db'))
    return len(stored)


def styles(data):
    """A styles file of the game: (language, [(style, font, pixels, glyphs)])."""
    lang, out = None, []
    for f, _, v in fields(data):
        if f == 1:
            lang = v.decode()
        elif f == 3:
            name = font = size = None
            glyphs = []
            for f2, t2, v2 in fields(v):
                if f2 == 1:
                    name = v2.decode()
                elif f2 == 2:
                    font = v2.decode().split('://', 1)[1]
                elif f2 == 3:
                    size = struct.unpack('<f', v2)[0]
                elif f2 == 5 and t2 == 0:
                    glyphs.append(v2)
                elif f2 == 5:       # packed
                    i = 0
                    while i < len(v2):
                        c, i = varint(v2, i)
                        glyphs.append(c)
            out.append((name, font, size, glyphs))
    return lang, out


def write_fonts(decode, out):
    """The fonts under their own names, and styles.tsv: one line for each style of each language, the languages in LANGS' order."""
    folder = os.path.join(decode, 'assets', 'assets.archondb')
    os.makedirs(out)
    by_lang = {}
    for _, _, mapping in Manifest(read(os.path.join(folder, 'manifest.db'))).variants():
        names = dict(mapping)
        if 'localization/styles.styles' not in names:
            continue
        lang, rows = styles(read(os.path.join(folder, names['localization/styles.styles'])))
        by_lang.setdefault(lang, (names, rows))     # the styles are the same for both picture sizes
    if set(by_lang) != set(LANGS):
        raise B.BuildError('styles files of other languages: %s' % ' '.join(sorted(by_lang)))
    lines = ['language\tstyle\tlogical font\tactual font file\tsize_px\tglyph_count\tglyphs']
    for lang in LANGS:
        names, rows = by_lang[lang]
        for style, font, size, glyphs in rows:
            stored = names[font]
            base = HASHED.match(stored).expand(r'\1\3')
            shutil.copyfile(os.path.join(folder, stored), os.path.join(out, base))
            text = ''.join(chr(c) for c in glyphs if c >= 32).replace('\t', ' ')
            lines.append('\t'.join([lang, style, font, base, '%g' % size, str(len(glyphs)), text]))
    with open(os.path.join(out, 'styles.tsv'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(lines) + '\n')
    return len(lines) - 1


def write_conf(here, apk, apktool):
    """local.conf with the path of the APK (and of apktool), when there is none yet."""
    lines = ['%s=%s' % (key, B.p(os.path.abspath(f))) for key, f in (('apk111', apk), ('apktool', apktool)) if f]
    path = os.path.join(here, 'local.conf')
    if not os.path.exists(path):
        with open(path, 'w', encoding='utf-8', newline='\n') as f:
            f.write('# Paths of this PC, never shared: KEY=PATH\n%s\n' % '\n'.join(lines))
        print('local.conf: written, with the path of your APK')
    elif 'apk111' not in B.MODS.local_conf(here):
        print('local.conf: add this line for the test builds: %s' % lines[0])


def main(argv):
    ap = argparse.ArgumentParser(prog='dev_setup', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('apk')
    ap.add_argument('--apktool', metavar='JAR')
    a = ap.parse_args(argv)
    if not os.path.isfile(a.apk):
        raise B.BuildError('not found: %s' % a.apk)
    if B.MODS.sha256(a.apk) != B.EXPECTED:
        raise B.BuildError('%s is not the original 1.1.1 APK (another sha256)' % a.apk)
    places = {n: os.path.join(WORK, *n.split('/')) for n in ('decode', 'scripts', 'engine/asset-export/fonts')}
    there = [n for n, d in places.items() if os.path.exists(d)]
    if there:
        raise B.BuildError('already there: %s. Delete it first to make it again' % ', '.join('work/' + n for n in there))
    conf = B.MODS.local_conf(PATCHER)
    java = os.path.join(B.find_java_bin(conf), 'java' + B.EXE)
    apktool = B.find_apktool(a.apktool, java, conf)
    os.makedirs(WORK, exist_ok=True)
    tmp = tempfile.mkdtemp(prefix='setup-', dir=WORK)       # whole or not at all: each folder is moved into place when it is ready
    try:
        new = {n: os.path.join(tmp, n.split('/')[0]) for n in places}
        B.run(apktool + ['d', '-f', '-o', new['decode'], os.path.abspath(a.apk)], 'apktool d')
        print('%d scripts' % write_scripts(new['decode'], new['scripts']))
        print('%d text styles' % write_fonts(new['decode'], new['engine/asset-export/fonts']))
        for n, d in places.items():
            os.makedirs(os.path.dirname(d), exist_ok=True)
            os.replace(new[n], d)
    finally:
        B.rmtree(tmp)
    for n, d in places.items():
        print('work/%s: %d files' % (n, len(B.MODS.walk_files(d))))
    write_conf(PATCHER, a.apk, a.apktool)


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8', line_buffering=True)
    try:
        main(sys.argv[1:])
    except B.BuildError as e:
        sys.exit('dev_setup: ERROR: %s' % e)
