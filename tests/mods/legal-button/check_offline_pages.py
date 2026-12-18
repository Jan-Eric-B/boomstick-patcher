"""The stored legal page and the stored privacy policy (mods offline-legal and privacy-button): the pages the build makes
and the buttons that open them (Lua 5.1 via lupa). Needs the two
saved pages (the keys legal-page and privacy-page of local.conf).

Usage: python -I -B check_offline_pages.py [--pages DIR]
  --pages  also write the pages as the phone gets them (legal.html, privacy.html and the two URLs as .url.txt)

The converter runs as the build runs it, on a copy of manifest.db and the one script that carries the pages:
  script    the script keeps its bytes and gets one line per mod, in either order; no Lua mod edits that script;
            a missing, changed or wrong source is refused with the name of what is missing
  url       plain ASCII, no raw # or stray %, decodes to the page; far below the limits of the route
  network   no script, link, form, frame, event handler or address in the page that could load something
  text      the visible text of the page without our note and the added addresses = the visible text of the source;
            every address of the source is readable; our note stands first, in its own frame
  window    the text for the window of the game = the text of the page after the stand-ins, in the letters of its font;
            its note tells of the stand-ins; the three logos as PNG files over pictures that no script names
The patched scripts run on the strict mocks of the Mods page harness, in every language:
  Legal     the window with the switch on, the web page with it off; Options looks the same either way
  Privacy   off = the build without the mod; on = button, word, places and drawing order of 1.1.1, and the window;
            with and without hide-dead-links, on every menu width of the aspect mods
            (the window itself, Back and the fallback: check_text_window.py)
  plans     no page file: full and fixes plan and name what the row needs; a build that asks for a page stops and
            names the file
Exit 0 when nothing fails.
"""
import argparse, base64, hashlib, html.parser, os, pathlib, re, shutil, struct, subprocess, sys, tempfile, urllib.parse, zlib

sys.dont_write_bytecode = True
sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, next(str(d / 'tools') for d in pathlib.Path(__file__).resolve().parents if (d / 'tools' / 'paths.py').is_file()))
import paths  # noqa: E402
paths.use('legal-button', 'mods-menu/harness')
import check_options_buttons as buttons  # noqa: E402
import run_harness as harness  # noqa: E402
import aodd_lua, aodd_mods, aodd_tree, jpeg_baseline  # noqa: E402,E401
from paths import TEST_BUILD  # noqa: E402

PATCHING = paths.PATCHER
LUA_SRC = aodd_tree.LUA_SRC
CARRIER = 'credits.lua'
LANGS = buttons.LANGS + ('ru',)          # and one the game has no files for
WEB_LEGAL = 'https://iris-prod.beast-dev.com/query?q=license&game=aodd'
WEB_PRIVACY = 'http://www.backflipstudios.com/help/privacy-policy-3/'
# mod: (role in local.conf, Lua variable, your saved page, its size, sha256 of its visible text, words that must be gone)
# No words of the pages stand in the tests or in their messages: that text is Backflip's, these files are shared.
PAGES = {
    'offline-legal': ('legal-page', 'aodd_legal_page', paths.CONF.get('legal-page'), 46193,
                      '1999435244f6097e4b32679486135545de11b5585195e8bd4594814df1ce8f53', ('Luabind',)),
    'privacy-button': ('privacy-page', 'aodd_privacy_page', paths.CONF.get('privacy-page'), 22761,
                       'aa82f4743fdaafd6ee0de02b7b1e06171eaec3c26a06466fd8f619cf51ab299d',
                       ('Navigation', 'Follow Us', 'Terms of Service', 'Copyright ©', 'outdated browser')),
}
# the notes as they were agreed on, typed once more on purpose
NOTES = {
    'offline-legal': [
        'Note from the patch, not from Backflip',
        "This is a saved copy of Backflip's legal page from 2016, so that it also works without internet.",
        'Their text below is unchanged.',
        'The page was shared by several of their games. We found no trace of these in this one: Havok, Jansson, TinyXML-2, '
        'poly2tri, MurmurHash3, SBJson, T-Rex.',
        'Missing on it: This software is based in part on the work of the Independent JPEG Group.',
        'Also in the game, but not named on it: Boost, Google Breakpad, OkHttp and Okio.'],
    'privacy-button': [
        'Note from the patch, not from Backflip',
        "This is a saved copy of Backflip's privacy policy from 2016. Their website is gone, so the links and contact "
        'addresses in it may no longer work.',
        "It describes the original game. In this patched version, Backflip's online services, ads and statistics are "
        'switched off.'],
}
# for the window: the signs its font lacks and what stands there, typed once more on purpose; what the window gets of each kind
STAND_INS = {'\u201c': "'", '\u201d': "'", '"': "'", '\u2018': "'", '\u2019': "'", ';': ',', '*': '-', '[': '(', ']': ')', '\u2013': '-',
             '\xb7': '-', '\xa9': '(C)', '\u2122': '(TM)', '@': ' at ', '\xa0': ' '}
KINDS = {'offline-legal': {'title': 1, 'head': 13, 'text': 46, 'item': 6, 'logo': 3},
         'privacy-button': {'title': 1, 'head': 8, 'subhead': 4, 'text': 25, 'item': 13}}
LOGOS = [('texture/UI/game/tutorial_finger', 200, 58), ('texture/UI/game/tutorial_gauntlet', 147, 104),
         ('texture/UI/menu/options/legal_button_text', 200, 66)]
# the Intent that opens the page goes through Binder: 1 MB for a process, two bytes for a character of a Java string
# (developer.android.com, TransactionTooLargeException); a sixth of that leaves room for Armbat's copies of the Intent
URL_MAX = 80 * 1024
WORLDS = (480.0, 512.0, 568.889, 704.0, 764.444)     # menu widths of the aspect mods (tests/aspect_view_test.py)
fails, checks = [], 0


def check(ok, what):
    global checks
    checks += 1
    if not ok:
        fails.append(what)
        if len(fails) <= 60:
            print('FAIL ' + what)


# ---- pages: an own reader, so that the converter does not judge itself

VOID = {'br', 'img', 'hr', 'meta', 'link', 'input'}
BLOCK = {'p', 'div', 'h1', 'h2', 'h3', 'li', 'ul', 'br', 'hr', 'body', 'html'}


class Reader(html.parser.HTMLParser):
    """text: the visible words, a space at each block edge, white space as a browser shows it (a run of ordinary white
    space is one space, a hard space stays). skip(tag, attributes) leaves an element out, only(tag, attributes) takes
    nothing but that element. tags: every (tag, attributes)."""

    def __init__(self, source, skip=lambda tag, attrs: False, only=None):
        super().__init__(convert_charrefs=True)
        self.out, self.tags, self.stack, self.skip, self.only = [], [], [], skip, only
        self.feed(source)
        self.close()
        self.text = re.sub('[ \t\r\n]+', ' ', ''.join(self.out)).strip(' \t\r\n')

    def hidden(self):
        return any(h for _, h, _ in self.stack) or self.only and not any(o for _, _, o in self.stack)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        self.tags.append((tag, attrs))
        if tag in BLOCK:
            self.out.append(' ')
        if tag not in VOID:
            self.stack.append((tag, tag in ('script', 'style', 'head', 'title') or self.skip(tag, attrs),
                               bool(self.only and self.only(tag, attrs))))

    def handle_endtag(self, tag):
        if tag in BLOCK:
            self.out.append(' ')
        if tag in [t for t, _, _ in self.stack]:
            while self.stack.pop()[0] != tag:
                pass

    def handle_data(self, data):
        if not self.hidden():
            self.out.append(data)


def of_class(name):
    return lambda tag, attrs: name in (attrs.get('class') or '').split()


# ---- the converter

def archive(tmp, name):
    """The part of a decode's assets that the converter reads: the manifest and the one script that carries the pages, under
    its stored name, and the pictures whose place the logos take."""
    d = os.path.join(tmp, name)
    for sub in ('scripts.archondb', 'assets.archondb'):
        os.makedirs(os.path.join(d, sub))
    scripts = os.path.join(d, 'scripts.archondb')
    shutil.copy(os.path.join(LUA_SRC, 'manifest.db'), scripts)
    with open(os.path.join(scripts, 'manifest.db'), 'rb') as f:
        (stored,) = aodd_lua.Manifest(f.read()).physical_for(CARRIER)
    shutil.copy(os.path.join(LUA_SRC, CARRIER), os.path.join(scripts, stored))
    for texture, _, _ in LOGOS:
        for f in slot_files(texture):
            shutil.copy(os.path.join(harness.LSTRINGS_DIR, f), os.path.join(d, 'assets.archondb'))
    return d, os.path.join(scripts, stored)


def patcher_files():
    """The files of the patcher, without what is yours (work/) and without LICENSE: licences share sentences with those of the page."""
    return [f for f in aodd_mods.walk_files(PATCHING) if os.path.relpath(f, PATCHING).split(os.sep)[0] not in ('work', 'LICENSE')]


def slot_files(texture):
    """The stored names of a picture's PNG files: those its .texture files name, in both picture sizes."""
    with open(os.path.join(harness.LSTRINGS_DIR, 'manifest.db'), 'rb') as f:
        textures = aodd_lua.Manifest(f.read()).physical_for(texture.split('/')[-1] + '.texture')
    return sorted(re.search(r'"diffuse": "\?\*://([^"]+\.png)"', harness.read(os.path.join(harness.LSTRINGS_DIR, t))).group(1) for t in textures)


def convert(tmp, mod, folder, source):
    """Run the converter of the mod's .gen line as tools/aodd_build.py does (Build.gen) and copy its files back."""
    gen = os.path.join(PATCHING, 'patches', 'gen')
    tool, target, role, tested, args, _ = aodd_mods.gen_spec(os.path.join(gen, mod + '.gen'))
    out = tempfile.mkdtemp(dir=tmp)
    r = subprocess.run([sys.executable, '-I', '-B', os.path.join(PATCHING, 'tools', tool), '--ipa', source, '--assets', folder,
                        '--tested', os.path.join(gen, tested), '--out', out] + args.split(),
                       capture_output=True, text=True, encoding='utf-8')
    root = os.path.join(out, *target.split('/'))
    made = [os.path.relpath(f, root).replace(os.sep, '/') for f in aodd_mods.walk_files(root)] if os.path.isdir(root) else []
    for f in made:
        check(os.path.isfile(os.path.join(folder, f)), '%s: %s replaces an existing file' % (mod, f))
        shutil.copy(os.path.join(root, f), os.path.join(folder, f))
    return r, role, target, made


def make_pages(tmp):
    """Both pages as the game gets them: {mod: (the string for the web page, the line of Lua that sets it and the text for
    the window)}; checks the converter."""
    original = open(os.path.join(LUA_SRC, CARRIER), 'rb').read()
    logos = sorted('assets.archondb/' + f for texture, _, _ in LOGOS for f in slot_files(texture))
    check(len(logos) == 6, 'two files for each of the three pictures: %s' % logos)
    sets = {}
    for order in (list(PAGES), list(PAGES)[::-1], ['offline-legal'], ['privacy-button']):
        folder, script = archive(tmp, '+'.join(order))
        for mod in order:
            r, role, target, made = convert(tmp, mod, folder, PAGES[mod][2])
            check(r.returncode == 0, '%s: the converter runs: %s' % (mod, r.stderr))
            files = logos * (mod == 'offline-legal') + ['scripts.archondb/' + os.path.basename(script)]
            check((role, target, sorted(made)) == (PAGES[mod][0], 'assets', files), '%s: source, target and files: %s' % (mod, (role, target, made)))
            if mod == 'offline-legal':
                check_logos(folder)
        new = open(script, 'rb').read()
        check(new.startswith(original) and len(new[len(original):].strip().split(b'\n')) == len(order),
              '%s: the script is the original plus one line for each page' % order)
        lua = harness.LuaRuntime(unpack_returned_tuples=True)
        lua.execute('''colorf = function() end
            engine = {instance = {chunks = {assets = {textures = {}}}}}
            function load_script(s) assert(loadstring(s, "=credits.lua"))("credits") end''')
        lua.globals().load_script(new.decode('latin-1'))
        got = {mod: lua.globals()[PAGES[mod][1]] for mod in PAGES}
        check({m for m in got if got[m]} == set(order), '%s: the script sets the pages of its mods' % order)
        for mod, line in zip(order, new[len(original):].decode('ascii').strip().split('\n')):
            check(sets.setdefault(mod, (got[mod], line)) == (got[mod], line), '%s: the same page in any order' % mod)
    # refused: a changed page, the other mod's page, no file
    folder, script = archive(tmp, 'refused')
    for mod in PAGES:
        bad = os.path.join(tmp, mod + '-bad.html')
        with open(bad, 'wb') as f:
            f.write(open(PAGES[mod][2], 'rb').read().replace(b'reserved', b'RESERVED').replace(b'policy', b'POLICY'))
        other = next(m for m in PAGES if m != mod)
        for what, source in (('a changed page', bad), ('the other page', PAGES[other][2]),
                             ('no file', os.path.join(tmp, 'nothing.html'))):
            r, _, _, made = convert(tmp, mod, folder, source)
            check(r.returncode != 0 and not made and 'Traceback' not in r.stderr and mod in r.stderr,
                  '%s: %s is refused in words: %s' % (mod, what, r.stderr[-200:]))
    with open(os.path.join(folder, logos[0]), 'ab') as f:       # another mod was there first
        f.write(b'changed')
    r, _, _, made = convert(tmp, 'offline-legal', folder, PAGES['offline-legal'][2])
    check(r.returncode != 0 and not made and 'Traceback' not in r.stderr and logos[0].split('/')[1] in r.stderr,
          'offline-legal: a picture that another mod has changed is refused in words: %s' % r.stderr[-200:])
    touched = [f for f in os.listdir(aodd_tree.LUA_DIFFS)
               if '+++ b/%s\n' % CARRIER in open(os.path.join(aodd_tree.LUA_DIFFS, f), encoding='latin-1').read()]
    check(not touched, 'no Lua mod edits %s (its edit and the page would overwrite each other): %s' % (CARRIER, touched))
    return sets


def png(data):
    """(width, height, RGBA) of a PNG file with 8-bit RGBA or RGB lines; every checksum is looked at."""
    check(data.startswith(b'\x89PNG\r\n\x1a\n'), 'a logo is a PNG file')
    at, idat, head = 8, b'', None
    while at < len(data):
        size, kind = struct.unpack_from('>I4s', data, at)
        body, (crc,) = data[at + 8:at + 8 + size], struct.unpack_from('>I', data, at + 8 + size)
        check(zlib.crc32(kind + body) == crc, 'the checksum of %s' % kind)
        head, idat, at = body if kind == b'IHDR' else head, idat + body * (kind == b'IDAT'), at + 12 + size
    w, h, depth, color = struct.unpack_from('>IIBB', head)
    return w, h, depth, color, len(zlib.decompress(idat))


def check_logos(folder):
    for texture, w, h in LOGOS:
        files = [open(os.path.join(folder, 'assets.archondb', f), 'rb').read() for f in slot_files(texture)]
        check(files[0] == files[1], '%s: the same logo in both picture sizes' % texture)
        check(png(files[0]) in [(w, h, 8, color, (w * n + 1) * h) for color, n in ((6, 4), (2, 3))], '%s: %s' % (texture, png(files[0])))


# 24 x 16 pixels: 8 columns red, 8 blue, 8 from light to lighter grey; the colours at half size (4:2:0), as a JPEG file
JPEG = ('/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAAUDBAQEAwUEBAQFBQUGBwwIBwcHBw8LCwkMEQ8SEhEPERETFhwXExQaFRERGCEYGh0dHx8fExciJCIeJBweHx7/'
        '2wBDAQUFBQcGBw4ICA4eFBEUHh4eHh4eHh4eHh4eHh4eHh4eHh4eHh4eHh4eHh4eHh4eHh4eHh4eHh4eHh4eHh4eHh7/wAARCAAQABgDASIAAhEBAxEB/8QA'
        'FgABAQEAAAAAAAAAAAAAAAAABwAI/8QAFhABAQEAAAAAAAAAAAAAAAAAAAZC/8QAFAEBAAAAAAAAAAAAAAAAAAAAB//EABgRAAIDAAAAAAAAAAAAAAAAAAAHR'
        'IPD/9oADAMBAAIRAxEAPwAsGhLGhDQk+rQVXXCszNlx2Eo7CHgVH//Z')


def check_jpeg():
    w, h, pixels = jpeg_baseline.read_jpeg(base64.b64decode(JPEG))
    check((w, h, len(pixels)) == (24, 16, 24 * 16 * 4), 'the size of a JPEG file')
    for (x, y), want in {(2, 2): (254, 0, 2), (4, 12): (251, 1, 2), (12, 4): (0, 1, 251), (20, 8): (160,) * 3, (23, 15): (184,) * 3}.items():
        got = tuple(pixels[4 * (y * w + x):][:4])
        check(all(abs(a - b) <= 8 for a, b in zip(got, want)) and got[3] == 255, 'the pixel %d, %d of a JPEG file: %s, expected %s' % (x, y, got, want))
    data = base64.b64decode(JPEG)
    frame, scan = data.index(b'\xff\xc0'), data.index(b'\xff\xda')
    size = int.from_bytes(data[frame + 2:frame + 4], 'big')
    grey = data[:frame] + b'\xff\xc0\x00\x0b' + data[frame + 4:frame + 9] + b'\x01\x01\x22\x00' + data[frame + 2 + size:]
    start = scan + 2 + int.from_bytes(data[scan + 2:scan + 4], 'big')
    for what, broken in (('colours stored as RGB', data[:2] + b'\xff\xee\x00\x0eAdobe\x00d\x00\x00\x00\x00\x00' + data[2:]),
                         ('grey in blocks of 2 x 2', grey), ('the data end in the middle', data[:start + 20] + b'\xff\xd9'),
                         ('the head ends in the middle', data[:frame + 6])):
        try:
            jpeg_baseline.read_jpeg(broken)
            refused = False
        except ValueError:
            refused = True
        check(refused, 'a JPEG file is refused: ' + what)


def check_window_text(mod, line, page):
    """The text for the window against the page that check_page has compared with the source."""
    lua = harness.LuaRuntime(unpack_returned_tuples=True)
    lua.execute(line)
    table = to_py(lua.eval('{note = aodd_%s_text.note, entries = {unpack(aodd_%s_text)}}' % ((PAGES[mod][1].split('_')[1],) * 2)))
    entries = table['entries']
    shown = {}
    for e in entries:
        shown[e[0]] = shown.get(e[0], 0) + 1
    check(shown == KINDS[mod], '%s: the window gets %s' % (mod, shown))

    def plain(text):
        return re.sub('\\s+', ' ', ''.join(STAND_INS.get(c, c) for c in text)).strip()
    words = [e[1][2:] if e[0] == 'item' else e[1] for e in entries if e[0] != 'logo']
    check(all(e[1].startswith('- ') for e in entries if e[0] == 'item'), mod + ': a point of a list begins with a hyphen')
    want, got = plain(Reader(page, skip=of_class('note')).text), plain(' '.join(words))
    at = next((i for i, (a, b) in enumerate(zip(want, got)) if a != b), min(len(want), len(got)))
    check(want == got, '%s: the words of the window are those of the page: they part at character %d of %d' % (mod, at, len(want)))
    check([tuple(e[1:]) for e in entries if e[0] == 'logo'] == (LOGOS if mod == 'offline-legal' else []), mod + ': the logos in the order of the page')
    note = table['note']
    check(note[0] == NOTES[mod][0] and all(n in note[1] for n in NOTES[mod][1:] if 'unchanged' not in n), mod + ': our note has its words')
    check('Signs that the letters of the game lack are replaced' in note[1] and note[0] not in ' '.join(words), mod + ': the note tells of the stand-ins and stands apart')
    for lang in buttons.LANGS:
        known = set(buttons.widths[buttons.files[lang, 'Debug Font']]) | {' ', '\n'}
        lacking = sorted(set(''.join(note + words)) - known)
        check(not lacking, '%s, %s: the font of the window lacks %s' % (mod, lang, lacking))


def check_free_pictures():
    """No script of a build with every mod names a picture that a logo replaces, and no other converter writes it."""
    names = [t.split('/')[-1] for t, _, _ in LOGOS]
    for folder in (LUA_SRC, aodd_tree.LUA_DIFFS):
        for f in sorted(os.listdir(folder)):
            if f.endswith(('.lua', '.diff')):
                for line in open(os.path.join(folder, f), encoding='latin-1'):
                    code = line.split('--')[0]
                    check(not any(re.search(r'\b%s\b' % n, code) for n in names), '%s uses the picture of a logo: %s' % (f, line.strip()[:100]))
    stored = [f for t, _, _ in LOGOS for f in slot_files(t)]
    for f in patcher_files():
        if f.endswith(('.py', '.tsv', '.txt', '.gen')) and os.path.basename(f) != 'offline_pages.py':
            text = open(f, encoding='utf-8', errors='replace').read()
            check(not any(n in text for n in stored), '%s names the picture of a logo' % os.path.relpath(f, PATCHING))


def check_page(mod, url):
    """The string of a page: the URL, what the page could load, and its words against the source."""
    head = 'data:text/html;charset=utf-8,'
    check(url.startswith(head), mod + ': a data URL that reaches loadUrl')
    check(re.fullmatch(r"(?:[A-Za-z0-9\-._~/:;,=+]|%[0-9A-F]{2})+", url) is not None, mod + ': only safe characters and whole escapes')
    check(len(url) < URL_MAX, '%s: %d characters' % (mod, len(url)))
    page = urllib.parse.unquote(url[len(head):], encoding='ascii', errors='strict')
    check(page.startswith('<!DOCTYPE html>') and page.rstrip().endswith('</html>'), mod + ': the whole page is there')
    role, _, path, size, sha, gone = PAGES[mod]
    raw = open(path, 'rb').read()
    check(len(raw) == size, '%s: the saved page has %d bytes' % (mod, len(raw)))

    # network
    made = Reader(page)
    for tag, attrs in made.tags:
        check(tag in {'html', 'head', 'meta', 'title', 'style', 'body', 'div', 'h1', 'h2', 'h3', 'p', 'br', 'ul', 'li',
                      'strong', 'u', 'span', 'img'}, '%s: the tag %s' % (mod, tag))
        for k, v in attrs.items():
            ok = {'class': True, 'alt': tag == 'img', 'charset': tag == 'meta', 'name': tag == 'meta', 'lang': tag == 'html',
                  'content': tag == 'meta', 'http-equiv': v == 'Content-Security-Policy',
                  'src': re.fullmatch(r'data:image/(?:jpeg|png);base64,[A-Za-z0-9+/]+(?:=|%3D){0,2}', v or '') is not None}
            check(ok.get(k, False), '%s: %s %s=%s' % (mod, tag, k, (v or '')[:60]))
    css = ''.join(re.findall(r'(?s)<style>(.*?)</style>', page))
    check(css and 'url(' not in css and '@' not in css and 'http' not in css, mod + ': the style sheet loads nothing')
    policies = [a['content'] for t, a in made.tags if a.get('http-equiv')]
    check(policies == ["default-src 'none'; img-src data:; style-src 'unsafe-inline'"], '%s: the page forbids loading: %s' % (mod, policies))

    # words
    source = raw.decode('utf-8')
    old = Reader(source, only=of_class('cfct-mod-content') if mod == 'privacy-button' else None)
    new = Reader(page, skip=lambda t, a: of_class('note')(t, a) or of_class('address')(t, a))
    check(old.text == new.text and len(new.text) > 9000, '%s: the words of the page (%d) are those of the source (%d)' % (
        mod, len(new.text), len(old.text)))
    check(hashlib.sha256(new.text.encode('utf-8')).hexdigest() == sha, mod + ': the text is the one that was read, from its first to its last word')
    for word in gone:
        check(word not in new.text, '%s: %s is not in the text' % (mod, word))
    if mod == 'offline-legal':
        images = [a['src'] for t, a in old.tags if t == 'img']
        check(len(images) == 3 and [a['src'] for t, a in made.tags if t == 'img'] == images, mod + ': the three stored logos stay')
        linked = source
    else:
        check(not [t for t, _ in made.tags if t == 'img'], mod + ': no picture')
        linked = source[source.index('<div class="cfct-mod-content">'):source.index('<!-- #primary -->')]
    links = [a['href'] for t, a in Reader(re.sub('(?s)<!--.*?-->', '', linked)).tags if t == 'a']
    check(len(links) == {'offline-legal': 19, 'privacy-button': 2}[mod], '%s: %d links in the source' % (mod, len(links)))
    for href in links:
        address = re.sub('^(?:https?://|mailto:)', '', href).rstrip('/')
        check(address in made.text, '%s: the address %s can be read' % (mod, address))

    # our note
    note = Reader(page, only=of_class('note'))
    check(note.text == ' '.join(NOTES[mod]), '%s: the words of our note: %s' % (mod, note.text))
    body = [(t, a) for t, a in made.tags if t not in ('html', 'head', 'meta', 'title', 'style', 'body')]
    check(of_class('note')(*body[0]) and sum(of_class('note')(*x) for x in body) == 1, mod + ': one note, first on the page')
    check(re.search(r'\.note\s*\{[^}]*border:\s*[1-9]', css) is not None, mod + ': the note has a frame')
    return page


# ---- the buttons

SETUP = r'''
CALLS = {}
UIOrientation = {Any = "any", Landscape = "landscape"}
PlatformUIService = {get = function() return {
    showWebView = function(_, url, javascript, orientation, callback)
        assert(type(url) == "string" and type(javascript) == "string" and type(callback) == "function")
        table.insert(CALLS, {url = url, javascript = javascript, orientation = orientation}); callback(); return {} end,
    showDialog = function() return {} end, promptForApplicationUpdate = function() return {} end} end}
function tap(b) CALLS = {}; b.on_enter(b); b.on_release(b); b.on_exit(b); return CALLS end
function page_title(w)          -- the heading of the open window with a stored page
    local view = live(w, "ScrollView")[1]
    local frame = view and parent_of(parent_of(view))
    for _, c in ipairs(frame and children_of(frame) or {}) do if kind_of(c) == "Text" then return text_of(c) end end
end
function picture(a) return (tostring(raw(a).texture or ""):gsub("^.-://", "")) end
function actor(a)
    local d, at = raw(a), world_location(a)
    local out = {kind = kind_of(a), texture = picture(a), w = a.size.x, h = a.size.y, x = at.x, y = at.y, z = at.z,
                 text = kind_of(a) == "Text" and text_of(a) or "", style = tostring(d.style or ""), actions = #actions_of(a),
                 alpha = a.color.a, hidden = not_drawn(a), children = {}}
    for _, c in ipairs(children_of(a)) do if not is_destroyed(c) then table.insert(out.children, actor(c)) end end
    return out
end
function find(a, texture, not_words)
    for _, b in ipairs(live(a, "Button")) do
        local label = children_of(b)[1]
        if picture(b) == texture and not (label and kind_of(label) == "Text" and (not_words or ""):find(text_of(label), 1, true)) then
            return b
        end
    end
end
print = function() end
'''
OPTIONS_SETUP = r'''
function open_options(lang, save)
    engine.instance.m_language, engine.instance.m_default_language_used, SAVE = lang, lang == "en", save
    local w = Window()
    options_created(w)
    return w
end
'''
MENU_SETUP = r'''
Audio = {get = function() return {restoreState = function() end} end}
GameEngineLuaTable = {BuildInfo = {isUnlockedDemo = false, isDemo = false}}
GameCenterService = {get = function() end}      -- Android
SpriteActor = Window                            -- only Backflip's own lines use it: a picture with a place
LoopAction = function() return {addAction = function() end} end
ScaleOffsetAction = function() end
function open_menu(lang, save, endless, width)
    local e = engine.instance
    e.m_language, e.m_default_language_used, SAVE = lang, lang == "en", save
    e.platform.constants.main_menu_camera.window.world_size = v2f(width, 320)
    e.chunks.util.isEndlessModeUnlocked = function() return endless end
    e.chunks.util.loadObjectRenderDataFromStats = function() end       -- the horse
    e.chunks.achievements = {forgetScreen = function() end, showScreen = function() end}
    local w, W = Window(), e.chunks.mainmenuwindow.LuaMainMenuWindow
    W.created(setmetatable({}, {__index = W}), w)
    return w
end
'''
LEGAL_PLATE = 'texture/UI/menu/options/legal_button'
PRIVACY_PLATE, PRIVACY_WORD = 'texture/UI/menu/privacy_button', 'texture/UI/menu/options/privacy_button_text'


def to_py(v):
    if not hasattr(v, 'items'):
        return v
    keys = list(v.keys())
    return [to_py(v[k]) for k in keys] if keys == list(range(1, len(keys) + 1)) else {k: to_py(v[k]) for k in keys}


def check_legal(tmp, pages):
    builds = {'test build': (TEST_BUILD, False), 'alone': (dict(want=['offline-legal']), True),
              'full with it': (dict(preset='full', add=['offline-legal']), False)}
    for name, (args, start) in builds.items():
        check(('offline-legal', 'on' if start else 'off') in aodd_mods.plan(aodd_tree.PATCHES, **args).switches,
              '%s has offline-legal, starting %s' % (name, 'on' if start else 'off'))
        lua, _, mods = buttons.build(tmp, 'legal ' + name, args)
        plain, _, _ = buttons.build(tmp, 'legal without ' + name, args, drop=('offline-legal',))
        for l in (lua, plain):
            l.execute(SETUP + OPTIONS_SETUP)
        lua.execute(pages['offline-legal'][1])
        for lang in LANGS:
            for value in (None, '0', '1'):
                save = {'aodd_mod_offline_legal': value} if value else {}
                what = 'Legal, %s, %s, %s: ' % (name, lang, save)
                windows = [l.globals().open_options(lang, l.table_from(save)) for l in (lua, plain)]
                trees = [to_py(l.globals().actor(w)) for l, w in zip((lua, plain), windows)]
                check(trees[0] == trees[1], what + 'Options looks as without the mod')
                others = 'MODS DEBUG options_music options_sound'
                button = lua.globals().find(windows[0], LEGAL_PLATE, others)
                check(button is not None, what + 'the Legal button')
                if button is not None:
                    on = start if value is None else value == '1'
                    calls = to_py(lua.globals().tap(button))
                    title = lua.globals().page_title(windows[0])
                    check((calls, title) == (([], lua.globals().text_of(lua.globals().children_of(button)[1])) if on else ([{'url': WEB_LEGAL, 'javascript': '', 'orientation': 'any'}], None)),
                          what + 'a tap opens %s and the window %s' % (str(calls)[:120], title))
                    lua.execute('aodd_back_clear()')


def menu(tmp, name, args, drop=()):
    """The main menu script of a build; args None: the script of 1.1.1 itself."""
    plan = aodd_mods.plan(aodd_tree.PATCHES, **(args or {}))
    lua, _, names = buttons.build(tmp, 'menu ' + name, args or {}, drop=drop)
    tree = LUA_SRC if args is None else os.path.join(tmp, ('menu ' + name).replace(' ', '-').replace(',', ''))
    lua.execute(SETUP + MENU_SETUP)
    words = harness.lstrings({'options', 'endless', 'play'})
    lua.globals().LSTRINGS = lua.table_from({l: lua.table_from(t) for l, t in words.items()})
    lua.globals().load_module('events', harness.read(os.path.join(tree, 'events.lua')))
    lua.globals().load_module('mainmenuwindow', harness.read(os.path.join(tree, 'mainmenuwindow.lua')))
    return lua, names, dict(plan.switches)


def right_column(tree):
    """The buttons in drawing order without those of offline-achievements and leaderboards: Privacy, Options, Play or Endless."""
    return [n for n in tree['children'] if n['kind'] == 'Button' and n['texture']     # not the touch areas of Our polish
            and not any(w in n['texture'] for w in ('achievements', 'leaderboards', 'buy_coins_button_locale'))]


def check_menu(tmp, pages):
    original, _, _ = menu(tmp, '1.1.1', None)
    builds = {'test build': TEST_BUILD, 'alone with the defaults': dict(want=['privacy-button']),
              'alone, no defaults': dict(no_defaults=True, want=['privacy-button']),
              'with hide-dead-links only': dict(no_defaults=True, want=['hide-dead-links', 'privacy-button']),
              'full with it': dict(preset='full', add=['privacy-button'])}
    for name, args in builds.items():
        lua, mods, starts = menu(tmp, name, args)
        plain, _, _ = menu(tmp, name + ' without', args, drop=('privacy-button',))
        check(starts.get('privacy-button') == 'off', '%s has privacy-button, starting off' % name)
        hidden = 'hide-dead-links' in mods
        lua.execute(pages['privacy-button'][1])
        for lang in LANGS:
            for endless in (True, False):
                for width in WORLDS:
                    what = 'main menu, %s, %s, endless %s, %.0f wide: ' % (name, lang, endless, width)

                    def show(l, save):
                        w = l.globals().open_menu(lang, l.table_from(save), endless, width)
                        return w, to_py(l.globals().actor(w))
                    first, without, start = (show(l, {})[1] for l in (original, plain, lua))
                    w_off, off = show(lua, {'aodd_mod_privacy_button': '0'})
                    w_on, on = show(lua, {'aodd_mod_privacy_button': '1', 'aodd_mod_polished_look': '0'})    # the place of Our polish: mods/polished-look
                    check(off == without == start, what + 'off is the build without the mod')
                    check(len(right_column(off)) == (2 if hidden else 3), what + 'off: %d plates' % len(right_column(off)))
                    button = lua.globals().find(w_off, PRIVACY_PLATE)
                    check((button is None) == hidden, what + 'off: the Privacy button only without hide-dead-links')
                    if button is not None:
                        check(to_py(lua.globals().tap(button)) == [{'url': WEB_PRIVACY, 'javascript': '', 'orientation': 'landscape'}],
                              what + 'off: the web address of 1.1.1')
                    column = right_column(on)
                    check(len(column) == 3 and column == right_column(first), what + 'on: plates, places and drawing order of 1.1.1: %s' % [
                        (n['texture'], round(n['x'], 1), round(n['y'], 1)) for n in column])
                    button = lua.globals().find(w_on, PRIVACY_PLATE)
                    if button is None:
                        continue
                    plate = next(n for n in column if n['texture'] == PRIVACY_PLATE)
                    check([c['texture'] for c in plate['children']] == [PRIVACY_WORD], what + 'on: the painted word, once')
                    check(to_py(lua.globals().tap(button)) == [] and lua.globals().page_title(w_on) == 'PRIVACY',
                          what + 'on: a tap opens the window, no web page')
                    for n in column:      # Backflip's Options and Play stand 1 unit over the right edge, their soft border
                        check(n['x'] + n['w'] / 2 <= width / 2 + 1.01 and n['x'] - n['w'] / 2 > 0 and abs(n['y']) + n['h'] / 2 <= 160,
                              what + '%s is on the screen' % n['texture'])
                    left = min(n['x'] - n['w'] / 2 for n in column)
                    # the trophy and the leaderboards button; beside OPTIONS (polished-look) the trophy lies 5 units over the
                    # empty border of its picture, what is painted is measured in tests/mods/polished-look/check_polished_look.py
                    for n in on['children']:
                        check(n['kind'] != 'Button' or n in column or n['x'] + n['w'] / 2 < left + 5.01,
                              what + '%s reaches the right column' % n['texture'])


def check_plans(tmp):
    """A patcher folder without the pages: what plans and what is named."""
    here = os.path.join(tmp, 'patcher')
    os.makedirs(here)
    shutil.copy(os.path.join(PATCHING, 'VERSION'), here)
    for d in ('patches', 'tools'):
        shutil.copytree(os.path.join(PATCHING, d), os.path.join(here, d), ignore=shutil.ignore_patterns('__pycache__'))

    def plan(*args):
        return subprocess.run([sys.executable, '-I', '-B', os.path.join(here, 'tools', 'aodd_mods.py'), 'plan',
                               os.path.join(here, 'patches')] + list(args), capture_output=True, text=True, encoding='utf-8')
    for preset in ('fixes', 'full'):
        r = plan('--preset', preset)
        check(r.returncode == 0 and not {'mod\t' + m for m in PAGES} & set(r.stdout.split('\n')),
              'no files: %s plans without the two mods %s' % (preset, r.stderr))
    rows = {w['name']: w for w in aodd_mods.registry_rows(
        aodd_mods.load_switches(aodd_tree.PATCHES, aodd_mods.load(aodd_tree.PATCHES)),
        [m.name for m in aodd_mods.plan(aodd_tree.PATCHES, preset='full').sel], {})}
    for mod, (role, *_rest) in PAGES.items():
        if mod == 'privacy-button':   # one row with hide-dead-links, which full has
            check(mod not in rows and rows['hide-dead-links']['state'] == 'fixed', 'full: the Privacy row is the one of hide-dead-links')
        else:
            check((rows[mod]['state'], rows[mod]['hint']) == ('absent', 'Needs page file'), 'full: the row of %s: %s' % (mod, rows[mod]))
        for args in (['--mod', mod], ['--preset', 'full', '--add', mod]):
            r = plan(*args)
            check(r.returncode != 0 and mod in r.stderr and role + '=' in r.stderr and 'Traceback' not in r.stderr,
                  'no file: %s stops and names the file: %s' % (args, r.stderr.strip()))
            check(plan(*args, '--mod-src', mod, PAGES[mod][2]).returncode == 0, '%s plans with --mod-src' % args)
    with open(os.path.join(here, 'local.conf'), 'w', encoding='utf-8') as f:
        f.write(''.join('%s=%s\n' % (v[0], v[2]) for v in PAGES.values()))
    for mod in PAGES:
        r = plan('--mod', mod)
        check(r.returncode == 0 and os.path.basename(PAGES[mod][2]) not in ''.join(l for l in r.stdout.split('\n') if l.startswith('idline')),
              '%s plans with local.conf, its path is not in the id' % mod)


def runs(text):
    """Every run of 8 words of a text, without signs and capitals."""
    words = re.findall('[a-z0-9]+', text.lower())
    return {tuple(words[i:i + 8]) for i in range(len(words) - 7)}


def check_nothing_shared():
    """No 8 words in a row of the pages are in what may be shared: the patcher with its tests and documents."""
    sources = [open(PAGES[mod][2], encoding='utf-8').read() for mod in PAGES]
    secret = runs(Reader(sources[0]).text) | runs(Reader(sources[1], only=of_class('cfct-mod-content')).text)
    check(len(secret) > 3000, 'the two pages have %d runs of words' % len(secret))
    for free in (WEB_PRIVACY, 'The software is provided "as is", without warranty of any kind'):     # an address, a licence of many
        secret -= runs(free)
    looked = 0
    for f in patcher_files():
        if os.path.splitext(f)[1] in ('.py', '.lua', '.sh', '.gen', '.txt', '.tsv', '.conf', '.diff', '.md', '') and os.path.basename(f) != 'local.conf':
            found = len(secret & runs(open(f, encoding='utf-8', errors='replace').read()))
            check(not found, "%s holds text of Backflip's pages: %d runs of 8 words" % (os.path.relpath(f, PATCHING), found))
            looked += 1
    print('%d files hold nothing of the pages' % looked)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--pages')
    args = ap.parse_args()
    paths.need('decode', 'pages')
    with tempfile.TemporaryDirectory(prefix='offline-pages-') as tmp:
        check_jpeg()
        check_free_pictures()
        pages = make_pages(tmp)
        for mod, (url, line) in pages.items():
            page = check_page(mod, url)
            check_window_text(mod, line, page)
            print('%s: %d characters of URL, %d of page' % (mod, len(url), len(page)))
            if args.pages:
                name = os.path.join(args.pages, PAGES[mod][0].split('-')[0])
                for end, text in (('.html', page), ('.url.txt', url)):
                    with open(name + end, 'w', encoding='ascii', newline='') as f:
                        f.write(text)
        check_plans(tmp)
        check_nothing_shared()
        check_legal(tmp, pages)
        check_menu(tmp, pages)
    print('%d checks, %d failed' % (checks, len(fails)))
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
