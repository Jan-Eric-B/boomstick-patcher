#!/usr/bin/env python3
"""Helper for build-armbat-apk.sh: Lua script names in assets/scripts.archondb/.

Finding (static, libgame 1.1.1): scripts.archondb/manifest.db is a list of protobuf messages that
only maps logical paths ("menu/upgrade_unit/coinstore.lua") to physical file names
("coinstore-cdzrszrqzhyuifgcbh3xptld2a5xkfzm.lua") per quality/language variant. It has no size or
content-hash field, and the archondb security provider in libgame (AlwaysValidArchonDbSecurityProvider,
vtable slot 2 at Ghidra 0x3f4430 = "mov r0,#1; bx lr") accepts every file. The 32-character suffix is
a build-time name, not checked at run time. So an edited script can keep its physical name.

Renaming is not an option: assets/__asset_manifest.json (signed, read by libgame at 0x2bcc70) lists
every file name in scripts.archondb, so a new name would need a re-signed listing. Edit in place.

Commands (stdlib only):
  map MANIFEST NAME.lua          print the physical file name for a script, by logical base name.
                                 lua-1.1.1 names the four platform constants files
                                 constants_<suffix>.lua; those resolve to constants-<suffix>.lua
                                 (Android: platform/android/constants.lua = constants-yvkcw7...lua)
  check ARCHONDB_DIR             every file listed as present in manifest.db exists on disk
"""
import os, re, sys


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
        if n:
            out.append(c | 0x80)
        else:
            out.append(c)
            return bytes(out)


def fields(b):
    i = 0; out = []
    while i < len(b):
        k, i = varint(b, i); f, t = k >> 3, k & 7
        if t == 0:
            v, i = varint(b, i)
        elif t == 2:
            n, i = varint(b, i); v = b[i:i + n]; i += n
        elif t == 5:
            v = b[i:i + 4]; i += 4
        elif t == 1:
            v = b[i:i + 8]; i += 8
        else:
            raise ValueError('wire type %d at %d' % (t, i))
        out.append((f, t, v))
    return out


def kv(v):
    return {a: c for a, _, c in fields(v)}


def messages(d):
    i = 0; out = []
    while i < len(d):
        n, i = varint(d, i); out.append(d[i:i + n]); i += n
    if i != len(d):
        raise ValueError('trailing bytes in manifest')
    return out


def enc_messages(ms):
    return b''.join(enc_varint(len(m)) + m for m in ms)


class Manifest:
    """message 0: 3:{1:id 2:name}* (global strings) 4:variant_count; then per variant a header
    (1:quality 2:language) and a body 1:{1:id 2:name}* 2:{1:id}* (present) 4:{1:logical 2:physical}*."""

    def __init__(self, data):
        self.raw = data
        self.msgs = messages(data)
        if enc_messages(self.msgs) != data:
            raise ValueError('manifest does not round-trip')
        self.count = {f: v for f, t, v in fields(self.msgs[0]) if t == 0}.get(4)
        if self.count is None or len(self.msgs) != 1 + 2 * self.count:
            raise ValueError('unexpected manifest layout')

    def strings(self, msg):
        out = {}
        for f, t, v in fields(msg):
            if (msg is self.msgs[0] and f == 3) or (msg is not self.msgs[0] and f == 1):
                e = kv(v)
                out[e[1]] = e[2].decode('utf-8')
        return out

    def variants(self):
        g = self.strings(self.msgs[0])
        for k in range(self.count):
            body = self.msgs[2 + 2 * k]
            local = self.strings(body)
            name = lambda i: local.get(i, g.get(i))
            present, mapping = [], []
            for f, t, v in fields(body):
                e = kv(v)
                if f == 2:
                    present.append(name(e[1]))
                elif f == 4:
                    mapping.append((name(e[1]), name(e[2])))
            yield k, present, mapping

    def physical_for(self, base):
        hits = set()
        for _, _, mapping in self.variants():
            for logical, phys in mapping:
                if logical.split('/')[-1] == base:
                    hits.add(phys)
        return hits

    def resolve(self, base):
        """The physical file names for a script base name ("coinstore.lua"); one name when the name is known.
        lua-1.1.1 names the four platform constants files constants_<suffix>.lua: without a logical hit those
        resolve to the physical constants-<suffix>.lua (`map` and tools/aodd_diff.py expand --lua)."""
        hits = self.physical_for(base)
        pm = re.match(r'^(.+)_([a-z0-9]{32})\.lua$', base)
        if not hits and pm:
            phys = '%s-%s.lua' % pm.groups()
            hits = {p for _, _, mapping in self.variants() for _, p in mapping if p == phys}
        return hits


def die(msg):
    sys.stderr.write('aodd_lua: ERROR: %s\n' % msg)
    sys.exit(2)


def cmd_map(manifest, base):
    hits = Manifest(open(manifest, 'rb').read()).resolve(base)
    if len(hits) != 1:
        die('%s maps to %d physical files: %s' % (base, len(hits), sorted(hits)))
    print(hits.pop())


def cmd_check(d):
    m = Manifest(open(os.path.join(d, 'manifest.db'), 'rb').read())
    bad = 0
    for k, present, mapping in m.variants():
        for p in present:
            if p is None or not os.path.isfile(os.path.join(d, p)):
                sys.stderr.write('variant %d: missing %r\n' % (k, p)); bad += 1
        pres = set(present)
        for logical, phys in mapping:
            if phys not in pres:
                sys.stderr.write('variant %d: %s -> %s not present\n' % (k, logical, phys)); bad += 1
    if bad:
        die('%d manifest problem(s) in %s' % (bad, d))
    print('manifest OK: %d variants' % m.count)


def main(a):
    if len(a) == 3 and a[0] == 'map':
        cmd_map(a[1], a[2])
    elif len(a) == 2 and a[0] == 'check':
        cmd_check(a[1])
    else:
        die(__doc__)


if __name__ == '__main__':
    main(sys.argv[1:])
