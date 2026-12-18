"""Reader of baseline JPEG pictures (8 bits, Huffman coded, grey or YCbCr), for the converters that turn a picture of the
user's own files into a PNG. Stdlib only. Anything else (progressive, 12 bits, CMYK, RGB) is refused with a ValueError.

    width, height, rgba = read_jpeg(data)       # as read_png of trailer_look.py
"""
import math, struct

# place in the block (row * 8 + column) of each coefficient: the diagonals, up and down in turn
ZIGZAG = sorted(range(64), key=lambda i: (i // 8 + i % 8, i if (i // 8 + i % 8) % 2 else -i))
COS = [[math.cos((2 * x + 1) * u * math.pi / 16) / 2 * (math.sqrt(0.5) if u == 0 else 1) for u in range(8)] for x in range(8)]


class Bits:
    def __init__(self, data):
        self.data, self.at, self.value, self.left = data, 0, 0, 0

    def bit(self):
        if not self.left:
            if self.at >= len(self.data):
                raise ValueError('the picture ends in the middle')
            byte = self.data[self.at]
            self.at += 2 if byte == 0xff else 1     # 0xff is followed by a stuffed 0
            self.value, self.left = byte, 8
        self.left -= 1
        return self.value >> self.left & 1

    def number(self, n):
        """n bits as a signed number of JPEG (a first bit 0 means negative)."""
        v = 0
        for _ in range(n):
            v = v * 2 + self.bit()
        return v if not n or v >> (n - 1) else v - (1 << n) + 1

    def symbol(self, table):
        code, n = 0, 0
        while (n, code) not in table:
            code, n = code * 2 + self.bit(), n + 1
            if n > 16:
                raise ValueError('a code that is not in the table')
        return table[n, code]


def huffman(counts, symbols):
    table, code, at = {}, 0, 0
    for n, count in enumerate(counts, 1):
        for _ in range(count):
            table[n, code] = symbols[at]
            code, at = code + 1, at + 1
        code *= 2
    return table


def inverse_dct(block):
    rows = [[sum(block[v * 8 + u] * COS[x][u] for u in range(8)) for x in range(8)] for v in range(8)]
    return [[sum(rows[v][x] * COS[y][v] for v in range(8)) + 128 for x in range(8)] for y in range(8)]


def read_jpeg(data):
    """(width, height, bytearray of RGBA)"""
    if data[:2] != b'\xff\xd8':
        raise ValueError('not a JPEG file')
    quant, tables, frame, restart, at = {}, {}, None, 0, 2
    while True:
        if at + 4 > len(data):
            raise ValueError('the file ends in its head')
        marker, size = struct.unpack_from('>HH', data, at)
        body = data[at + 4:at + 2 + size]
        at += 2 + size
        if at > len(data):
            raise ValueError('the file ends in its head')
        if marker == 0xffdb:
            while body:
                if body[0] > 15:
                    raise ValueError('16-bit tables')
                quant[body[0]], body = body[1:65], body[65:]
        elif marker == 0xffc4:
            while body:
                n = sum(body[1:17])
                tables[body[0]], body = huffman(body[1:17], body[17:17 + n]), body[17 + n:]
        elif marker == 0xffc0:
            bits, h, w, n = struct.unpack_from('>BHHB', body)
            if bits != 8 or n not in (1, 3):
                raise ValueError('not 8 bits of grey or YCbCr')
            frame = [(c, s >> 4, s & 15, q) for c, s, q in struct.iter_unpack('BBB', body[6:6 + 3 * n])]
            if n == 1 and frame[0][1:3] != (1, 1):
                raise ValueError('grey in blocks of more than one')
        elif 0xffc1 <= marker <= 0xffcf:
            raise ValueError('not a baseline picture')
        elif marker == 0xffee and body[:5] == b'Adobe' and body[11:12] == b'\0':
            raise ValueError('colours stored as RGB')
        elif marker == 0xffdd:
            restart = struct.unpack('>H', body)[0]
        elif marker == 0xffda:
            break
    if not frame:
        raise ValueError('no frame')
    coders = {c: (tables[t >> 4], tables[16 + (t & 15)]) for c, t in struct.iter_unpack('BB', body[1:1 + 2 * body[0]])}
    hmax, vmax = max(f[1] for f in frame), max(f[2] for f in frame)
    across, down = -(-w // (8 * hmax)), -(-h // (8 * vmax))
    planes = [[[0] * (across * 8 * f[1]) for _ in range(down * 8 * f[2])] for f in frame]
    parts, end = [], at                             # the coded data, cut at the restart markers
    while True:
        end = data.index(b'\xff', end)
        if data[end + 1] == 0:
            end += 2
            continue
        parts.append(data[at:end])
        at = end = end + 2
        if not 0xd0 <= data[end - 1] <= 0xd7:
            break
    stream, dc = None, None
    for mcu in range(across * down):
        if mcu == 0 or restart and mcu % restart == 0:
            stream, dc = Bits(parts[mcu // restart if restart else 0]), [0] * len(frame)
        for i, (c, hs, vs, q) in enumerate(frame):
            for b in range(hs * vs):
                block = [0] * 64
                dc[i] += stream.number(stream.symbol(coders[c][0]))
                block[0], k = dc[i] * quant[q][0], 1
                while k < 64:
                    s = stream.symbol(coders[c][1])
                    if s == 0:
                        break
                    k += s >> 4
                    if s & 15:
                        block[ZIGZAG[k]] = stream.number(s & 15) * quant[q][k]
                    k += 1
                x0, y0 = (mcu % across * hs + b % hs) * 8, (mcu // across * vs + b // hs) * 8
                for y, row in enumerate(inverse_dct(block)):
                    planes[i][y0 + y][x0:x0 + 8] = row
    out = bytearray()
    for y in range(h):
        for x in range(w):
            p = [planes[i][y * vs // vmax][x * hs // hmax] for i, (_, hs, vs, _) in enumerate(frame)]
            l, cb, cr = p if len(p) == 3 else (p[0], 128, 128)
            rgb = (l + 1.402 * (cr - 128), l - 0.344136 * (cb - 128) - 0.714136 * (cr - 128), l + 1.772 * (cb - 128))
            out += bytes([max(0, min(255, round(v))) for v in rgb]) + b'\xff'
    return w, h, out
