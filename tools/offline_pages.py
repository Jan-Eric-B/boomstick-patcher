"""Converter of the generated-set mods offline-legal and privacy-button: turns your own saved copy of a page of Backflip's
into text for a window of the game, and into a web page as its fallback. Run by tools/aodd_build.py. Stdlib only.

Usage: offline_pages.py --ipa PAGE.html --assets DECODE/assets --tested patches/gen/offline-pages.txt
                        --out OUT --page offline-legal|privacy-button
  --ipa     the saved page (the driver passes the source of every converter under this name)
  --tested  our notes and the sha256 of each tested page; its header explains the format
  --out     gets assets/scripts.archondb/<credits.lua under its stored name> with one more line:
            _G.aodd_legal_text, _G.aodd_legal_page = {...}, "data:text/html;charset=utf-8,..." (or aodd_privacy_...)
            and, for the legal page, its three logos as PNG files over pictures that no script of 1.1.1 names (LOGOS)

The text for the window (tools/aodd_text_window.py draws it) is a list of entries in reading order, with our note apart:
    {note = {heading, text}, {kind, text}, ..., {"logo", texture, width, height}, ...}
    kind: title, head, subhead, text, item (of a list: we put "- " before it)
It holds only the letters of the game's font Roboto-Bold, the one with the Latin letters in every language. STAND_INS gives
a plain sign for each one the font lacks; a sign without one stops the build. Our note in the window says so.

The web page: Backflip's words and signs stay. What changes: scripts, style sheets and comments go, of the privacy page also the website around the
policy; a link becomes its words, with the address behind them when they do not show it; pictures stay only when the page
holds them itself; our note comes first, in a frame. The page is ASCII (character references) and every character with a
meaning in a URL or in a Lua string is percent-encoded, so nothing depends on a charset or ends at a "#".

The string travels from credits.lua (loaded at the start, edited by no Lua mod) through PlatformUIService:showWebView to
WebView.loadUrl.
"""
import argparse, base64, hashlib, html, html.parser, os, re, struct, sys, urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import aodd_lua, jpeg_baseline  # noqa: E402,E401
import trailer_look  # noqa: E402  (its writer of PNG files)

SCRIPT = 'credits.lua'
# page: (Lua variables aodd_<name>_text and aodd_<name>_page, title, font of Backflip's text, the element whose content is the text: tag, class)
PAGES = {
    'offline-legal': ('legal', 'Legal Information', 'monospace', ('body', None)),
    'privacy-button': ('privacy', 'Privacy Policy', 'sans-serif', ('div', 'cfct-mod-content')),
}
# the letters of Roboto-Bold (a subset, the tests check it against the file) without those outside ASCII
LETTERS = set(" !%&'()+,-./0123456789:?ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz")
STAND_INS = {'"': "'", '\u201c': "'", '\u201d': "'", '\u2018': "'", '\u2019': "'", ';': ',', '*': '-', '[': '(', ']': ')',
             '\u2013': '-', '\xb7': '-', '\xa9': '(C)', '\u2122': '(TM)', '@': ' at ', '\xa0': ' '}
# logo (its alt text) -> the picture it replaces, and the files of that picture: both picture sizes of the game, the same for
# every language. No script of 1.1.1 names these pictures, no atlas holds them, and the names stay,
# so the signed list of files stays as it is. Other mods must not use them.
LOGOS = {
    'FMOD Logo': ('texture/UI/game/tutorial_finger', {
        'diffuse.high.en-edzg7vcd5e7bckcxs4mna3nqi54xgua2.png': 'ee17ff596975bd486f82562108bae65cb4a262aeb7ae1e83fd070bf3d294ef9b',
        'diffuse.high.en-ocr2y6oanx6mkkwigydzgmtyfwuvkqz7.png': 'ca67d255a6efaaf5d0f2b9a9d48c1a2d40f769407e2a678cc00d21da6f2858d7'}),
    'Granny Logo': ('texture/UI/game/tutorial_gauntlet', {
        'diffuse.high.en-fickjovovy45pr4gueh7vj23luecwgqo.png': 'fc460f54985e880087f640633dba0c4f33c70edb746facc1e2a520e71bbcd536',
        'diffuse.high.en-4peioa5d6mgv3uc6ihm7z4wfuisrvwvc.png': '0b2f3a382c998dcf37035e0bc57ba4e19dac01d8ebe875d338b3774380a07139'}),
    'Havok Logo': ('texture/UI/menu/options/legal_button_text', {
        'diffuse.high.en-4vo7yvazfxay2fy6z5ka6kvrnfzxcmzv.png': '2eac035de2f98fbea48361dfd3c6c6df32635b2b72b491cdca84210abbaf4449',
        'diffuse.high.en-47jhld4zrmrn7hwkjw73zlixgogqf7ak.png': '6cae8af5cbde6964484bd0f6341a16436827645dbd9b9a441475059605047512'}),
}
VOID = {'br', 'img'}
KEPT = {'h1', 'h2', 'h3', 'p', 'br', 'div', 'ul', 'li', 'strong'}
PAGE = '''<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>%(title)s</title>
<style>
html { color-scheme: light; background: white; }
body { margin: 0; padding: 32px 48px; color: black; font: 16px/1.45 %(font)s; overflow-wrap: anywhere; }
h1 { font-size: 22px; margin: 8px 0; } h2 { font-size: 21px; } h3 { font-size: 18px; margin: 24px 0 8px; }
ul { margin: 4px 0; padding-left: 24px; }
img { max-width: 100%%; height: auto; }
.note { border: 2px solid darkorange; border-radius: 6px; background: cornsilk; padding: 4px 18px; margin-bottom: 28px;
  font-family: sans-serif; }
.address { color: dimgray; }
</style></head>
<body><div class="note">%(note)s</div>
%(text)s
</body></html>
'''


def ascii_html(text):
    return html.escape(text, quote=True).encode('ascii', 'xmlcharrefreplace').decode()


class Text(html.parser.HTMLParser):
    """Backflip's text as plain markup: out, the pieces; a tag it does not know stops the build."""

    def __init__(self, root):
        super().__init__(convert_charrefs=True)
        self.root, self.depth, self.out, self.ends, self.link = root, 0, [], [], None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if not self.depth:
            self.depth = (tag, attrs.get('class')) == self.root
            return
        end = ''
        if tag == 'a':
            self.link = (attrs['href'], len(self.out))
        elif tag == 'img':
            if not attrs['src'].startswith('data:image/'):
                raise ValueError('a picture that is not in the page')
            self.out.append('<img src="%s" alt="%s">' % (ascii_html(attrs['src']), ascii_html(attrs.get('alt', ''))))
        elif tag == 'span':
            if 'underline' in attrs.get('style', ''):
                self.out.append('<u>')
                end = '</u>'
        elif tag in KEPT:
            self.out.append('<%s>' % tag)
            end = '</%s>' % tag
        else:
            raise ValueError('unknown tag <%s>' % tag)
        if tag not in VOID:
            self.ends.append((tag, end))

    def handle_endtag(self, tag):
        if not self.depth or tag in VOID:
            return
        if not self.ends:       # the end of the root
            self.depth = False
            self.root = None
            return
        started, end = self.ends.pop()
        if started != tag:
            raise ValueError('</%s> ends <%s>' % (tag, started))
        if tag == 'a':
            href, at = self.link
            address, shown = href.removeprefix('mailto:'), html.unescape(''.join(self.out[at:]))
            if bare(address) != bare(shown):
                end = '<span class="address"> (%s)</span>' % ascii_html(address)
        self.out.append(end)

    def handle_data(self, data):
        if self.depth:
            self.out.append(ascii_html(re.sub('[ \t\r\n]+', ' ', data)))


def bare(address):
    return re.sub('^https?://', '', address.strip()).rstrip('/').lower()


def read_note(path, page):
    """(sha256 of the tested page, {'page': lines, 'window': lines}) of a [page] section: the first line is the heading."""
    sections, name = {}, None
    for line in open(path, encoding='utf-8'):
        line = line.strip()
        head = re.fullmatch(r'\[([a-z-]+)\] ([0-9a-f]{64})', line)
        if head:
            name = head.group(1)
            sections[name] = (head.group(2), {'page': [], 'window': []})
        elif line and not line.startswith('#'):
            only = re.match('(page|window): ', line)
            for where, lines in sections[name][1].items():
                if not only or only.group(1) == where:
                    lines.append(line[only.end():] if only else line)
    return sections[page]


def note_markup(lines):
    out, in_list = ['<p><strong>%s</strong></p>' % ascii_html(lines[0])], False
    for line in lines[1:]:
        item = line.startswith('- ')
        if item != in_list:
            out.append('<ul>' if item else '</ul>')
        in_list = item
        out.append(('<li>%s</li>' if item else '<p>%s</p>') % ascii_html(line[2:] if item else line))
    return ''.join(out + ['</ul>'] * in_list)


def read_text(source, page):
    """Backflip's text of a saved page as plain markup."""
    parser = Text(PAGES[page][3])
    parser.feed(source)
    parser.close()
    if parser.root is not None or parser.depth:
        raise ValueError('the text has no beginning or no end')
    return ''.join(parser.out).strip()


def make_page(text, page, note):
    _, title, font, _ = PAGES[page]
    return PAGE % {'title': title, 'font': font, 'note': note_markup(note), 'text': text}


# ---- the same text for the window of the game

def plain(text):
    text = re.sub(' +', ' ', ''.join(STAND_INS.get(c, c) for c in text)).strip()
    lacking = sorted(set(text) - LETTERS)
    if lacking:
        raise ValueError('no stand-in for the signs %s' % ascii(''.join(lacking)))
    return text


class Entries(html.parser.HTMLParser):
    """entries: the plain markup of read_text as (kind, text) and ('logo', name, its data address)."""
    KINDS = {'h1': 'title', 'h2': 'title', 'h3': 'head', 'li': 'item'}

    def __init__(self, text):
        super().__init__(convert_charrefs=True)
        self.entries, self.kind, self.pieces, self.open = [], 'text', [], []
        self.feed(text)
        self.close()
        self.flush()

    def handle_starttag(self, tag, attrs):
        if tag == 'br':
            self.pieces.append(('\n', None))
        elif tag == 'img':
            self.flush()
            self.entries.append(('logo', dict(attrs)['alt'], dict(attrs)['src']))
        elif tag in ('strong', 'u', 'span'):
            self.open.append(tag)
        else:
            self.flush(self.KINDS.get(tag, 'text'))

    def handle_endtag(self, tag):
        if tag in ('strong', 'u', 'span'):
            self.open.remove(tag)
        else:
            self.flush()

    def handle_data(self, data):
        self.pieces.append((data, self.open[-1] if self.open else ''))

    def flush(self, kind='text'):
        """End the paragraph. A short line of it keeps its line break, a long one and a point of a list stand alone."""
        marks = {mark for piece, mark in self.pieces if piece.strip()}
        if self.kind == 'text' and marks in ({'strong'}, {'u'}):     # a paragraph that is bold or underlined as a whole
            self.kind = 'head' if marks == {'strong'} else 'subhead'
        before = ''
        for line in ''.join(piece for piece, _ in self.pieces).split('\n'):
            line = plain(line)
            if line:
                if before and max(len(before), len(line)) <= 90 and not re.match(r'- |\d\. ', line):
                    self.entries[-1] = (self.kind, self.entries[-1][1] + '\n' + line)
                else:
                    self.entries.append((self.kind, '- ' * (self.kind == 'item') + line))
            before = line
        self.kind, self.pieces = kind, []


def lua_string(text):
    if not text.isascii() or '\\' in text or '"' in text:
        raise ValueError('a text of %d characters has a sign that a Lua string cannot hold as it is' % len(text))
    return '"%s"' % text.replace('\n', '\\n')


def logo_png(address):
    """(width, height, PNG file) of a picture that stands in the page itself."""
    stored = re.fullmatch('data:image/(jpeg|png);base64,(.*)', address)
    if not stored:
        raise ValueError('a picture that is neither JPEG nor PNG')
    kind, data = stored.group(1), base64.b64decode(urllib.parse.unquote(stored.group(2)))
    if kind == 'png':
        return (*struct.unpack_from('>II', data, 16), data)
    w, h, pixels = jpeg_baseline.read_jpeg(data)
    return w, h, trailer_look.write_png(w, h, pixels)


def make_window(text, note):
    """(the Lua table for the window, {logo: PNG file})"""
    heading, *lines = map(plain, note)
    body = ''.join(('\n' if line.startswith('- ') and before.startswith('- ') else '\n\n') * bool(before) + line
                   for before, line in zip([''] + lines, lines))
    out, logos = ['note = {%s, %s}' % (lua_string(heading), lua_string(body))], {}
    for kind, words, *address in Entries(text).entries:
        if kind == 'logo':
            if words not in LOGOS:
                raise ValueError('a picture that LOGOS does not know: %s' % ascii(words))
            w, h, logos[words] = logo_png(*address)
            out.append('{"logo", %s, %d, %d}' % (lua_string(LOGOS[words][0]), w, h))
        else:
            out.append('{"%s", %s}' % (kind, lua_string(words)))
    return '{%s}' % ', '.join(out), logos


def main(argv):
    ap = argparse.ArgumentParser(description="puts a saved page of Backflip's into the game")
    for o in ('--ipa', '--assets', '--tested', '--out'):
        ap.add_argument(o, required=True)
    ap.add_argument('--page', required=True, choices=PAGES)
    a = ap.parse_args(argv)
    sha, note = read_note(a.tested, a.page)
    try:
        with open(a.ipa, 'rb') as f:
            data = f.read()
    except OSError as e:
        sys.exit('%s: cannot read the saved page: %s' % (a.page, e))
    if hashlib.sha256(data).hexdigest() != sha:
        sys.exit('%s: %s is not the tested copy of the page (sha256 %s, expected %s); patches/gen/%s.gen says where it '
                 'comes from' % (a.page, os.path.basename(a.ipa), hashlib.sha256(data).hexdigest(), sha, a.page))
    try:
        text = read_text(data.decode('utf-8'), a.page)
        url = 'data:text/html;charset=utf-8,' + urllib.parse.quote(make_page(text, a.page, note['page']), safe='/:;,=+')
        window, logos = make_window(text, note['window'])
    except (ValueError, struct.error) as e:
        sys.exit('%s: the saved page cannot be turned into text: %s' % (a.page, e))
    files = {}
    for logo, png in logos.items():
        for name, original in LOGOS[logo][1].items():
            with open(os.path.join(a.assets, 'assets.archondb', name), 'rb') as f:
                if hashlib.sha256(f.read()).hexdigest() != original:
                    sys.exit('%s: %s is not the file of the original 1.1.1; another mod has changed it' % (a.page, name))
            files['assets.archondb', name] = png
    scripts = os.path.join(a.assets, 'scripts.archondb')
    with open(os.path.join(scripts, 'manifest.db'), 'rb') as f:
        (stored,) = aodd_lua.Manifest(f.read()).physical_for(SCRIPT)
    with open(os.path.join(scripts, stored), 'rb') as f:
        script = f.read()
    name = PAGES[a.page][0]
    files['scripts.archondb', stored] = script + b'\n' * (not script.endswith(b'\n')) + (
        '_G.aodd_%s_text, _G.aodd_%s_page = %s, "%s" -- aodd v4 mod %s\n' % (name, name, window, url, a.page)).encode('ascii')
    for (folder, name), content in files.items():
        out = os.path.join(a.out, 'assets', folder)
        os.makedirs(out, exist_ok=True)
        with open(os.path.join(out, name), 'wb') as f:
            f.write(content)
    print('  a text of %d characters with %d logos, %d characters as a web address' % (len(window), len(logos), len(url)))


if __name__ == '__main__':
    main(sys.argv[1:])
