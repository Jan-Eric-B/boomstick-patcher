"""The build steps of tools/aodd_mods.py that write bytes into the decode: binary patches (bpatch), file-swap
sources (extract-src, read_src) and LF line ends for smali targets (to-lf). Also Fail, the refusal every aodd_*
tool raises, defined here because this is the lowest module: it imports nothing of tools/.

The content id hashes this file in every build (tools/aodd_id.py BUILD_TOOLS), so keep checks and command-line
glue elsewhere (tools/aodd_mods.py) and only the byte-writing code here. Stdlib only.
"""
import os, zipfile


class Fail(Exception):
    """A refusal with a message for the user (aodd_mods.Fail and aodd_page.Fail are this class)."""


def p(path):
    """A path as the tools print it: forward slashes."""
    return path.replace('\\', '/')


def read_src(src, member):
    """The bytes of a file-swap source: SRC itself (member '-' or ''), or MEMBER inside the zip or folder SRC."""
    if not member or member == '-':
        return open(src, 'rb').read()
    if os.path.isdir(src):
        return open(os.path.join(src, *member.split('/')), 'rb').read()
    with zipfile.ZipFile(src) as z:
        try:
            return z.read(member)
        except KeyError:
            raise Fail("'%s' is not in %s" % (member, p(os.path.basename(src))))


def cmd_bpatch(args):
    """bpatch DECODE SPEC: fixed bytes at fixed offsets, the original bytes checked first."""
    dec, spec = args
    for line in open(spec, encoding='utf-8'):
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        target, off, old, new, what = line.split('|', 4)
        off, old, new = int(off, 16), bytes.fromhex(old), bytes.fromhex(new)
        if len(old) != len(new):
            raise Fail('%s: original and new bytes differ in length' % target)
        with open(os.path.join(dec, target), 'r+b') as f:
            f.seek(off)
            got = f.read(len(old))
            if got != old:
                raise Fail('%s @ 0x%x: expected %s, found %s (not the 1.1.1 file?)' % (target, off, old.hex(), got.hex()))
            f.seek(off)
            f.write(new)
        print('  %s @ 0x%x: %s -> %s (%s)' % (target, off, old.hex(), new.hex(), what))


def cmd_extract_src(args):
    """extract-src SRC MEMBER DEST: a file-swap source written to DEST (atomic: .part, then replace)."""
    src, member, dest = args
    data = read_src(src, member)
    with open(dest + '.part', 'wb') as f:
        f.write(data)
    os.replace(dest + '.part', dest)


def cmd_to_lf(args):
    """to-lf FILE...: rewrite files with LF line ends (smali targets before a smali diff)."""
    for path in args:
        b = open(path, 'rb').read()
        if b'\r\n' in b:
            open(path, 'wb').write(b.replace(b'\r\n', b'\n'))
