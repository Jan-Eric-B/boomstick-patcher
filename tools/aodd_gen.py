"""Shared engine of the mod generators. tools/mkluadiffs.py and tools/mkbacklogdiffs.py are the
maintained source of patches/lua/*.diff and patches/smali/*.diff; tools/stubify.py writes the offline
service stubs at build time. Each mod is data: {path relative to the source root: [edit, ...]},
with the edits below. Every anchored edit checks how often its anchor occurs and stops the run on
any other count, so a changed source can never produce a silently incomplete mod.

Line endings: a source file is edited with LF line ends, and everything written is LF: the diffs
(write_diff: both sides LF, whatever the source had) and the stubs (stubify.py). apktool writes smali
with the host's line ends (CRLF on Windows), so build-armbat-apk.sh turns a smali diff's target files
to LF before it applies the diff; the Lua sources (game data) are LF already.
"""
import os, shutil, subprocess


class GenError(Exception):
    """An anchor or region was not found as often as the mod expects."""


class Sub:
    """Replace `old` with `new`; `old` must occur exactly `count` times."""

    def __init__(self, old, new, count=1):
        self.old, self.new, self.count = old, new, count

    def apply(self, s, where):
        n = s.count(self.old)
        if n != self.count:
            raise GenError('%s: anchor found %d times, expected %d: %r' % (where, n, self.count, self.old[:70]))
        return s.replace(self.old, self.new)


class Append:
    """Append `text` at the end of the file."""

    def __init__(self, text):
        self.text = text

    def apply(self, s, where):
        return s + self.text


class Region:
    """Apply `edits` only inside the region from `start` (must occur once) up to and including the
    first `end` after it, e.g. one camera table of the constants file."""

    def __init__(self, start, end, edits):
        self.start, self.end, self.edits = start, end, edits

    def apply(self, s, where):
        n = s.count(self.start)
        if n != 1:
            raise GenError('%s: region start found %d times, expected 1: %r' % (where, n, self.start[:70]))
        a = s.index(self.start)
        b = s.find(self.end, a + len(self.start))
        if b < 0:
            raise GenError('%s: region end %r not found after %r' % (where, self.end, self.start[:70]))
        b += len(self.end)
        return s[:a] + apply_edits(s[a:b], self.edits, '%s [%s]' % (where, self.start.strip())) + s[b:]


class Replace:
    """Inside a Region: replace the whole region with `text`, so that a removed block of the game is named by its first and
    last line and never quoted."""

    def __init__(self, text):
        self.text = text

    def apply(self, s, where):
        return self.text


class Extend:
    """Append entries to the level list of one data table (units.lua, weapons.lua, ammo.lua): the table
    `name =\\n{` (must occur once) up to its closing `}` line, whose `\\tlevel_stat =\\n\\t{` list must hold
    exactly `count` entries (`\\t\\t{` lines), so a changed source stops the run. `entries` go before the
    list's closing `\\t},` line and `header` (optional) before the `\\tlevel_stat =` line. The anchors are
    the table name and the list's own lines, so no entry of the game's data is copied into the mod."""

    LIST = '\n\tlevel_stat =\n\t{\n'
    END = '\n\t},\n'

    def __init__(self, name, count, entries, header=''):
        self.name, self.count, self.entries, self.header = name, count, entries, header

    def apply(self, s, where):
        start = '\n%s =\n{\n' % self.name
        if s.count(start) != 1:
            raise GenError('%s: table %s found %d times, expected 1' % (where, self.name, s.count(start)))
        a = s.index(start)
        b = s.find('\n}\n', a)
        table = s[a:b + 1]
        if table.count(self.LIST) != 1:
            raise GenError('%s: %s has %d level_stat lists, expected 1' % (where, self.name, table.count(self.LIST)))
        la = table.index(self.LIST)
        lb = table.find(self.END, la)
        if lb < 0:
            raise GenError('%s: %s: no closing \\t}, after level_stat' % (where, self.name))
        n = table[la:lb + 1].count('\n\t\t{\n')
        if n != self.count:
            raise GenError('%s: %s has %d levels, expected %d' % (where, self.name, n, self.count))
        table = (table[:la + 1] + self.header + table[la + 1:lb + 1] + self.entries + table[lb + 1:])
        return s[:a] + table + s[b + 1:]


class Method:
    """Replace a whole smali method: the line that equals `header` (must occur once) through the
    next `.end method` line, with `body` (which includes its own .method and .end method lines)."""

    def __init__(self, header, body):
        self.header, self.body = header, body

    def apply(self, s, where):
        lines = s.split('\n')
        idx = [i for i, l in enumerate(lines) if l == self.header]
        if len(idx) != 1:
            raise GenError('%s: header found %d times, expected 1: %s' % (where, len(idx), self.header))
        a = idx[0]
        try:
            b = lines.index('.end method', a)
        except ValueError:
            raise GenError('%s: no .end method after %s' % (where, self.header))
        lines[a:b + 1] = self.body.split('\n')
        return '\n'.join(lines)


def lua_ascii(text):
    """Lua source with every sign beyond ASCII as its UTF-8 bytes in escapes (\\195\\188), so the diffs stay plain ASCII. Such
    signs may stand only in quoted strings: in a comment they would read badly, in a long string they would be wrong."""
    return ''.join(c if ord(c) < 128 else ''.join('\\%03d' % b for b in c.encode('utf-8')) for c in text)


def apply_edits(s, edits, where):
    for e in edits:
        s = e.apply(s, where)
    return s


def read(path):
    return open(path, 'rb').read().decode('latin-1')


def write(path, text):
    os.makedirs(os.path.dirname(path) or '.', exist_ok=True)
    open(path, 'wb').write(text.encode('latin-1'))


def edited_text(raw, edits, where, keep_crlf=False):
    """`raw` with `edits` applied to its LF form; CRLF restored if `raw` had any and keep_crlf."""
    s = apply_edits(raw.replace('\r\n', '\n'), edits, where)
    if keep_crlf and '\r\n' in raw:
        s = s.replace('\n', '\r\n')
    return s


def write_diff(mod, files, src_root, out_dir, work_dir, compact=False):
    """Edit each file of `files` ({path relative to src_root: [edit, ...]}), then write
    out_dir/MOD.diff: `diff -ru a b` with diff's timestamps and "diff -ru" lines stripped, so the
    patch is stable (apply with patch -p1 from the folder that holds the files). Both sides are LF,
    so the diff is LF and does not depend on the line ends of the source files. Each run of two or more
    removed lines is stored as count and hash only (tools/aodd_diff.py; the build expands them from the user's
    files), with compact also a single one, for mods that replace a large block of the game's code. The diff must
    expand back (from the a/ tree) to the plain one, or nothing is written."""
    from aodd_diff import DiffError, compact_text, expand_text, hunk_body
    root = os.path.join(work_dir, mod)
    shutil.rmtree(root, ignore_errors=True)
    for name, edits in files.items():
        raw = read(os.path.join(src_root, name)).replace('\r\n', '\n')
        write(os.path.join(root, 'a', name), raw)
        write(os.path.join(root, 'b', name), edited_text(raw, edits, '%s/%s' % (mod, name)))
    r = subprocess.run(['diff', '-ru', 'a', 'b'], cwd=root, capture_output=True)
    if r.returncode != 1:
        raise GenError('diff failed for %s (exit %d): %s' % (mod, r.returncode, r.stderr))
    lines = r.stdout.decode('latin-1').split('\n')
    try:
        body = hunk_body([line.encode('latin-1') for line in lines])
    except DiffError as e:
        raise GenError('%s: diff output: %s' % (mod, e))
    out = []
    for line, in_body in zip(lines, body):
        if in_body:    # a removed Lua comment "-- x" is the body line "--- x": never a header
            out.append(line)
            continue
        if line.startswith('diff -ru '):
            continue
        if line.startswith('--- ') or line.startswith('+++ '):
            line = line.split('\t')[0]
        out.append(line)
    path = os.path.join(out_dir, mod + '.diff')
    text = '\n'.join(out)
    plain = text.encode('latin-1')
    packed = compact_text(plain, 1 if compact else 2)
    try:
        back = expand_text(packed, lambda p: open(os.path.join(root, 'a', p), 'rb').read())
    except (DiffError, OSError) as e:
        raise GenError('%s: the compact diff does not expand: %s' % (mod, e))
    if back != plain:
        raise GenError('%s: the compact diff does not expand back to the plain diff' % mod)
    write(path, packed.decode('latin-1'))
    return path
