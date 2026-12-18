"""Converter of the mod trailer-look: makes two pictures from your own copy of the game, so that no picture is in the
patcher. Run by tools/aodd_build.py. Stdlib only.

Usage: trailer_look.py --ipa - --assets DECODE/assets/assets.archondb --tested patches/gen/trailer-look.tsv --out OUT
  --ipa     not used (the driver passes it to every converter): the pictures come from the decode
  --tested  the files: picture, role (source or slot), file name, sha256 of the file in the original APK
  --out     gets assets/assets.archondb/NAME for every slot, under the slot's own name, and manifest.db

  banner  INCOMING UNDEAD HORDE, from INCOMING ENEMY HORDE (danger_popup). N, E and D are the letters of the source,
          moved along the two lines the word stands between; U and A are drawn here (outlines below).
  book    the golden flying book, from the red one (evil_book_01): each brightness gets a gold tone. The picture is a
          sheet of eight poses. The engine takes the cells from the file NAME.animation of the texture NAME
          (OpenGLTextureLoader, FUN_00433338), so manifest.db gets the slot's name with .animation for the red
          book's file of cells. No file is added, so the signed list of file names stays as it is.

A slot is a picture of 1.1.1 that no script names, so nothing changes unless the mod's Lua
asks for it, and the signed list of file names stays as it is. A source or a slot that is not the tested file stops
the build: then another mod has changed it.
"""
import argparse, hashlib, math, os, re, struct, sys, zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import old_sounds  # noqa: E402  (its writer of manifest.db)

TARGET = 'assets/assets.archondb'
HEAD = ['picture', 'role', 'file', 'sha256']


# ---------------------------------------------------------------- PNG, 8 bits a channel, RGBA

def read_png(data):
    """(width, height, bytearray of RGBA)"""
    if data[:8] != b'\x89PNG\r\n\x1a\n':
        raise ValueError('not a PNG file')
    i, idat, head = 8, b'', None
    while i < len(data):
        n, kind = struct.unpack_from('>I4s', data, i)
        if kind == b'IHDR':
            head = struct.unpack_from('>IIBBBBB', data, i + 8)
        elif kind == b'IDAT':
            idat += data[i + 8:i + 8 + n]
        i += 12 + n
    w, h = head[:2]
    if head[2:] != (8, 6, 0, 0, 0):
        raise ValueError('not a plain 8-bit RGBA picture')
    raw, stride = zlib.decompress(idat), 4 * w
    out, prev = bytearray(), bytearray(stride)
    for y in range(h):
        at = y * (stride + 1)
        mode, row = raw[at], bytearray(raw[at + 1:at + 1 + stride])
        for x in range(stride):
            a, b, c = (row[x - 4], prev[x], prev[x - 4]) if x > 3 else (0, prev[x], 0)
            if mode == 1:
                p = a
            elif mode == 2:
                p = b
            elif mode == 3:
                p = (a + b) // 2
            elif mode == 4:
                da, db, dc = abs(b - c), abs(a - c), abs(a + b - 2 * c)
                p = a if da <= db and da <= dc else b if db <= dc else c
            else:
                p = 0
            row[x] = (row[x] + p) & 255
        out += row
        prev = row
    return w, h, out


def write_png(w, h, px):
    def chunk(kind, body):
        return struct.pack('>I', len(body)) + kind + body + struct.pack('>I', zlib.crc32(kind + body))
    rows = b''.join(b'\0' + bytes(px[y * 4 * w:(y + 1) * 4 * w]) for y in range(h))
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 6, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress(rows, 9)) + chunk(b'IEND', b''))


def ramp(points, v):
    """The value at v of the line through points [(v, value), ...]; a value is a number or a tuple."""
    for (v0, a), (v1, b) in zip(points, points[1:]):
        if v <= v1:
            t = max(0.0, (v - v0) / (v1 - v0))
            return tuple(p + (q - p) * t for p, q in zip(a, b)) if isinstance(a, tuple) else a + (b - a) * t
    return points[-1][1]


# ---------------------------------------------------------------- book

# mean of red, green and blue in the red book -> gold. The tones are those of the trailer at the same place in the
# order from dark to bright (face of the book, 23.4 to 23.6 s), but the dark end blacker and the whole a little stronger
# in colour: the compressed video is washed out in both.
GOLD = [(0, (0, 0, 0)), (20, (58, 33, 4)), (57, (140, 92, 34)), (72, (174, 110, 36)), (84, (203, 147, 48)),
        (106, (222, 174, 70)), (142, (242, 206, 102)), (167, (251, 222, 130)), (255, (255, 250, 215))]


def book(source):
    w, h, px = source
    tones = [bytes(round(c) for c in ramp(GOLD, s / 3)) for s in range(766)]
    out = bytearray(px)
    for i in range(0, len(px), 4):
        out[i:i + 3] = tones[px[i] + px[i + 1] + px[i + 2]]
    return w, h, out


# ---------------------------------------------------------------- banner

LEFT = 27    # UNDEAD is longer than ENEMY: the picture grows by this at the left. All places below are in pixels of the
#              source, so the new part has negative x
TOP, BOTTOM = (80.0, 0.0412), (131.0, -0.0385)             # the lines ENEMY stands between: y at x = 26, slope
TOP_H, BOTTOM_H = (80.0, -0.0417), (131.0, 0.037)          # HORDE: y at x = 540, slope
# letter: first column in the source, last one, its lines, first column in the new word
MOVED = [('N', 57, 94, 'left', 41), ('D', 472, 507, 'right', 78), ('E', 96, 127, 'left', 116), ('D', 472, 507, 'right', 190)]
# our own drawing of the two letters the source does not have, after the trailer: M, L and C as in SVG, closed shapes
U = ('M -1.5 78.9 L 9.5 79.3 L 9.5 81.2 C 6.8 81.3 5.6 82 5.6 84 L 5.6 117 C 5.6 123.4 8.5 126.4 13.6 126.4 '
     'C 18.9 126.4 21.7 122.8 21.7 117 L 21.7 84.6 C 21.7 82.4 20.2 81.7 15.2 81.5 L 15.2 79.5 L 36.9 80.4 L 36.9 82.3 '
     'C 33.6 82.4 32.3 83 32.3 85 L 32.3 118 C 32.3 126.6 26 131.8 15.6 131.8 C 6.5 131.8 1.1 127 1.1 118 '
     'L 1.1 84 C 1.1 82 0.3 80.9 -1.5 80.8')
A = ('M 168.7 81 L 169.6 81 L 184.2 121 C 185 122.6 186.6 122.9 191 122.7 L 191 124.65 L 168.6 125.5 L 168.6 123.6 '
     'C 173 123.4 176.4 123.2 175.9 120.4 L 174.4 114.9 L 161.3 114.9 L 159.3 120.6 C 158.7 122.9 160.6 123.6 164.8 123.7 '
     'L 164.8 125.65 L 148.4 126.3 L 148.4 124.4 C 152 124.1 153.5 123.3 154.4 121 '
     'M 167.2 95.4 L 173.7 112.9 L 161.9 112.9')
# distance from the letters -> alpha of the black behind them, measured at HORDE
HALO = [(8.6, 255), (9, 241), (9.5, 208), (10, 185), (11, 168), (12, 149), (13, 129), (14, 108), (15, 90), (16, 73),
        (17, 57), (18, 43), (19, 32), (20, 22), (21, 14), (22, 8), (23, 4), (24, 1), (25, 0)]
ROWS = (72, 140)  # the rows the word lies in


def line(form, at, x):
    return form[0] + form[1] * (x - at)


def outline(path):
    """The closed shapes of a path as lists of points, curves in 16 steps."""
    shapes = []
    for cmd, args in re.findall(r'([MLC])([^MLC]*)', path):
        v = [float(n) for n in args.split()]
        pts = list(zip(v[::2], v[1::2]))
        if cmd == 'M':
            shapes.append(pts)
        elif cmd == 'L':
            shapes[-1] += pts
        else:
            p = [shapes[-1][-1]] + pts
            for k in range(1, 17):
                t = k / 16
                f = ((1 - t) ** 3, 3 * t * (1 - t) ** 2, 3 * t * t * (1 - t), t ** 3)
                shapes[-1].append(tuple(sum(a * q[c] for a, q in zip(f, p)) for c in (0, 1)))
    return shapes


def paint(cover, path, steps=16):
    """Add the filled path to cover {(x, y): 0..1}; a shape inside a shape is a hole."""
    edges = [(a, b) for s in outline(path) for a, b in zip(s, s[1:] + s[:1]) if a[1] != b[1]]
    for y in range(*ROWS):
        for k in range(steps):
            v = y + (k + 0.5) / steps
            xs = sorted(a[0] + (b[0] - a[0]) * (v - a[1]) / (b[1] - a[1]) for a, b in edges
                        if min(a[1], b[1]) <= v < max(a[1], b[1]))
            for x0, x1 in zip(xs[::2], xs[1::2]):
                for x in range(math.floor(x0), math.ceil(x1)):
                    cover[x, y] = cover.get((x, y), 0) + (min(x + 1, x1) - max(x, x0)) / steps


def move(cover, red, first, last, side, to):
    """Copy a letter: every column keeps its shape, stretched from the lines of its old place to those of the new one."""
    for x in range(first, last + 1):
        if side == 'left':
            t0, b0 = line(TOP, 26, x), line(BOTTOM, 26, x)
        else:
            t0, b0 = line(TOP_H, 540, x), line(BOTTOM_H, 540, x)
        nx = x - first + to
        t1, b1 = line(TOP, 26, nx), line(BOTTOM, 26, nx)
        for y in range(*ROWS):
            v = t0 + (y + 0.5 - t1) * (b0 - t0) / (b1 - t1) - 0.5
            i, f = math.floor(v), v - math.floor(v)
            p = [red(x, i + k) for k in (-1, 0, 1, 2)]    # Catmull-Rom, sharper than a straight line between two
            c = p[1] + f * (p[2] - p[0] + f * (2 * p[0] - 5 * p[1] + 4 * p[2] - p[3] + f * (3 * (p[1] - p[2]) + p[3] - p[0]))) / 2
            cover[nx, y] = max(cover.get((nx, y), 0), min(1.0, max(0.0, c)))


def halo(cover, xs, ys):
    """{(x, y): alpha} of the black round the letters, by the distance to the nearest letter pixel."""
    far, near = 99, {}
    for x in range(min(xs) - 26, max(xs) + 27):
        own = [y for y in range(*ROWS) if cover.get((x, y), 0) > 0.5]
        near[x] = {y: min((abs(y - o) for o in own), default=far) for y in ys}
    return {(x, y): ramp(HALO, math.sqrt(min(d * d + near[x + d][y] ** 2 for d in range(-26, 27)))) for x in xs for y in ys}


def banner(source):
    w, h, px = source
    red = lambda x, y: px[(y * w + x) * 4] / 255
    cover = {}
    for path in (U, A):
        paint(cover, path)
    for _, first, last, side, to in MOVED:
        move(cover, red, first, last, side, to)
    black = halo(cover, range(-LEFT, w // 2), range(h))
    out = bytearray(4 * (w + LEFT) * h)
    for y in range(h):
        for x in range(-LEFT, w):
            o, i = (y * (w + LEFT) + x + LEFT) * 4, (y * w + x) * 4
            color, alpha = (px[i:i + 3], px[i + 3]) if x >= 0 and px[i + 3] else (bytes(3), 0)    # nothing there: black
            if x < 235 and ROWS[0] <= y < ROWS[1]:    # ENEMY was here, UNDEAD is now
                color = [round(255 * min(1.0, cover.get((x, y), 0))), 0, 0]
            # the black of ENEMY stays: both words stand between the same lines
            out[o:o + 4] = bytes([*color, max(alpha, round(black.get((x, y), 0)))])
    return w + LEFT, h, out


# ---------------------------------------------------------------- main

PICTURES = {'banner': banner, 'book': book}


def read_files(table, folder):
    """{picture: {role: (file name, bytes)}} of the tested files; stops on any other file."""
    rows = [l.split('\t') for l in open(table, encoding='utf-8').read().split('\n') if l and not l.startswith('#')]
    if rows[:1] != [HEAD]:
        sys.exit('trailer-look: %s: expected the columns %s' % (os.path.basename(table), ', '.join(HEAD)))
    files = {}
    for picture, role, name, sha in rows[1:]:
        try:
            with open(os.path.join(folder, name), 'rb') as f:
                data = f.read()
        except OSError as e:
            sys.exit('trailer-look: cannot read the %s of the %s: %s' % (role, picture, e))
        if hashlib.sha256(data).hexdigest() != sha:
            sys.exit('trailer-look: %s (%s of the %s) is not the file of the original 1.1.1; another mod has changed it'
                     % (name, role, picture))
        files.setdefault(picture, {})[role] = (name, data)
    return files


# new name in manifest.db -> the file it leads to, in all languages and both picture sizes
CELLS = ('texture/UI/menu/upgrade/done_button.animation', 'evil_book_01-gyhmyhuk65hsyoqfcnfhiyd5bkd5gd3q.animation')


def main(argv):
    ap = argparse.ArgumentParser(description='makes the pictures of the trailer look')
    for o in ('--assets', '--tested', '--out'):
        ap.add_argument(o, required=True)
    ap.add_argument('--ipa')
    a = ap.parse_args(argv)
    files = read_files(a.tested, a.assets)
    try:
        with open(os.path.join(a.assets, 'manifest.db'), 'rb') as f:
            manifest, variants = old_sounds.manifest_add(f.read(), [CELLS])
        old_sounds.manifest_check(manifest, [CELLS])
    except (OSError, old_sounds.Fail) as e:
        sys.exit('trailer-look: %s' % e)
    out = os.path.join(a.out, *TARGET.split('/'))
    os.makedirs(out, exist_ok=True)
    for picture, make in PICTURES.items():
        w, h, px = make(read_png(files[picture]['source'][1]))
        with open(os.path.join(out, files[picture]['slot'][0]), 'wb') as f:
            f.write(write_png(w, h, px))
        print('  %s: %d x %d' % (picture, w, h))
    with open(os.path.join(out, 'manifest.db'), 'wb') as f:
        f.write(manifest)
    print('  manifest.db: the cells of the book in %d variants' % variants)


if __name__ == '__main__':
    main(sys.argv[1:])
