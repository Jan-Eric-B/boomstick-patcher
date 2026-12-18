#!/usr/bin/env python3
"""Compact unified diffs: removed lines of the original game are not stored, only their count and hash.

A diff of this patch set may replace runs of removed ("-") lines with one elision line:

    =elided N SHA256

meaning "the next N lines of the original file, removed here". SHA256 is the sha256 of those N lines, each
with an LF line end (CR stripped). The hunk header keeps its normal counts. Before a diff is applied, `expand`
reads the elided lines from the player's own, unpatched file at the hunk's old line numbers, checks the hash,
and writes the ordinary unified diff, which then goes to `patch -p1 --fuzz=0` (or unidiff.py) as before. A
diff without elision lines expands to itself, byte for byte. GNU patch refuses an unexpanded compact diff
("malformed patch"), so it can never be applied half-way.

So the published diff carries our added lines and a few lines of context, but no removed block of the
game's code (blocks that a mod replaces wholesale, such as the restyled debug window).

A diff is read hunk by hunk: a hunk's body is as long as its header's old and new line counts say, so a
removed Lua comment ("-- note", diff line "--- note") is a body line, and only the lines between hunks are
file headers. A diff of this patch set is LF only: both commands refuse one with CRLF line ends (a git
checkout with core.autocrlf; .gitattributes keeps every file byte-exact).

Commands (stdlib only):
  expand DIFF ROOT [OUT]          the expanded diff (stdout, or OUT). Each target path of the diff (the
                                  "+++ b/PATH" line) is read below ROOT, the unpatched tree.
  expand DIFF --lua ARCHONDB [OUT]
                                  the same for a Lua diff (script base names): each base name is mapped to
                                  its physical file in ARCHONDB (assets/scripts.archondb of the decode)
                                  through its manifest.db (tools/aodd_lua.py map)
  compact DIFF [--min N]          rewrite DIFF in place, every run of at least N (default 1) removed lines
                                  elided (a run that ends a file without a final newline is kept). Developer
                                  tool: the generators call compact_text() on what they write.
"""
import hashlib, os, re, sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

HUNK_RE = re.compile(rb'^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@')
ELIDED_RE = re.compile(rb'^=elided (\d+) ([0-9a-f]{64})$')
CRLF_MSG = ('the diff has CRLF line ends (a git checkout with core.autocrlf?); the patch set is LF only, '
            'see .gitattributes')


class DiffError(Exception):
    pass


def lines_hash(lines):
    return hashlib.sha256(b''.join(l + b'\n' for l in lines)).hexdigest()


def split_lines(data):
    """The diff's lines without their LF (a diff of this patch set is LF only)."""
    out = data.split(b'\n')
    if out and out[-1] == b'':
        out.pop()
    return out


def check_lf(data):
    if b'\r\n' in data:
        raise DiffError(CRLF_MSG)


def target(line):
    """'+++ b/PATH[\\tdate]' -> PATH (the -p1 path)."""
    path = line[4:].split(b'\t')[0].decode('utf-8')
    return path.split('/', 1)[1] if '/' in path else path


def hunk_body(lines):
    """For each line of a unified diff (bytes, without line ends): True if it is in a hunk's body, counted by
    the hunk header's old and new line counts (an elision line counts as its N old lines; a "\\ No newline"
    line right after a body line belongs to the hunk); False for a hunk header and the lines between hunks
    (file headers "--- "/"+++ ", "diff" and "Only in" lines)."""
    out, old, new = [], 0, 0
    for l in lines:
        if old or new:
            c = l[:1]
            if c == b' ' or l == b'':
                old -= 1
                new -= 1
            elif c == b'-':
                old -= 1
            elif c == b'+':
                new -= 1
            elif c == b'=':
                m = ELIDED_RE.match(l)
                if not m:
                    raise DiffError('bad elision line: %r' % l[:80])
                old -= int(m.group(1))
            elif c != b'\\':
                raise DiffError('line %r inside a hunk is not a diff line' % l[:60])
            if old < 0 or new < 0:
                raise DiffError('a hunk is longer than its header says, at %r' % l[:60])
            out.append(True)
        elif l.startswith(b'\\') and out and out[-1]:
            out.append(True)
        else:
            if l.startswith(b'@@'):
                m = HUNK_RE.match(l)
                if not m:
                    raise DiffError('bad hunk header: %r' % l[:60])
                old = 1 if m.group(2) is None else int(m.group(2))
                new = 1 if m.group(4) is None else int(m.group(4))
            out.append(False)
    if old or new:
        raise DiffError('the last hunk ends early (%d old and %d new lines missing)' % (old, new))
    return out


def compact_text(data, min_run=1):
    """`data` (an LF unified diff, bytes) with every run of >= min_run removed lines elided."""
    check_lf(data)
    lines = split_lines(data)
    body, out, i = hunk_body(lines), [], 0
    while i < len(lines):
        l = lines[i]
        if body[i] and l.startswith(b'-'):
            j = i
            while j < len(lines) and body[j] and lines[j].startswith(b'-'):
                j += 1
            run = [x[1:] for x in lines[i:j]]
            no_eol = j < len(lines) and lines[j].startswith(b'\\')
            if len(run) >= min_run and not no_eol:
                out.append(b'=elided %d %s' % (len(run), lines_hash(run).encode('ascii')))
            else:
                out += lines[i:j]
            i = j
            continue
        out.append(l)
        i += 1
    return b''.join(x + b'\n' for x in out) if data.endswith(b'\n') else b'\n'.join(out)


def expand_text(data, read_file):
    """The ordinary diff for `data`. read_file(PATH) returns the unpatched file's bytes."""
    check_lf(data)
    if b'\n=elided ' not in b'\n' + data:
        return data
    lines = split_lines(data)
    out, src, old = [], None, 0
    for l, in_body in zip(lines, hunk_body(lines)):
        if not in_body:
            if l.startswith(b'+++ '):
                src = (target(l), None)
            elif l.startswith(b'@@'):
                old = int(HUNK_RE.match(l).group(1))
            elif l.startswith(b'=elided'):
                raise DiffError('bad elision line (outside a hunk): %r' % l[:80])
        elif l.startswith(b'=elided'):
            m = ELIDED_RE.match(l)
            if src is None:
                raise DiffError('bad elision line (no "+++ " file header before it): %r' % l[:80])
            path, text = src
            if text is None:
                text = split_lines(read_file(path).replace(b'\r\n', b'\n'))
                src = (path, text)
            n = int(m.group(1))
            run = text[old - 1:old - 1 + n]
            if len(run) != n or lines_hash(run) != m.group(2).decode('ascii'):
                raise DiffError('%s: lines %d-%d are not the original ones this diff removes (not the unpatched '
                                '1.1.1 file?)' % (path, old, old + n - 1))
            out += [b'-' + x for x in run]
            old += n
            continue
        elif l[:1] in (b' ', b'-', b''):
            old += 1
        out.append(l)
    return b''.join(x + b'\n' for x in out) if data.endswith(b'\n') else b'\n'.join(out)


def expand_file(diff, root=None, archondb=None):
    if archondb is not None:
        import aodd_lua
        man = aodd_lua.Manifest(open(os.path.join(archondb, 'manifest.db'), 'rb').read())

        def read_file(base):
            hits = man.resolve(base)
            if len(hits) != 1:
                raise DiffError('%s maps to %d physical files' % (base, len(hits)))
            return open(os.path.join(archondb, hits.pop()), 'rb').read()
    else:
        def read_file(path):
            return open(os.path.join(root, path), 'rb').read()
    return expand_text(open(diff, 'rb').read(), read_file)


def main(a):
    try:
        if len(a) in (3, 4) and a[0] == 'expand' and a[2] != '--lua':
            data, out = expand_file(a[1], root=a[2]), (a[3] if len(a) == 4 else None)
        elif len(a) in (4, 5) and a[0] == 'expand' and a[2] == '--lua':
            data, out = expand_file(a[1], archondb=a[3]), (a[4] if len(a) == 5 else None)
        elif len(a) in (2, 4) and a[0] == 'compact' and (len(a) == 2 or a[2] == '--min'):
            data = compact_text(open(a[1], 'rb').read(), int(a[3]) if len(a) == 4 else 1)
            out = a[1]
        else:
            sys.exit(__doc__)
    except (DiffError, OSError, ValueError) as e:
        sys.exit('aodd_diff %s: %s' % (a[0], e))
    if out is None:
        sys.stdout.buffer.write(data)
    else:
        with open(out + '.part', 'wb') as f:
            f.write(data)
        os.replace(out + '.part', out)


if __name__ == '__main__':
    main(sys.argv[1:])
