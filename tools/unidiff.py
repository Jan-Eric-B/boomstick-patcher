"""Apply unified diffs in pure Python, like GNU `patch -p1 --fuzz=0 --binary` (no patch binary needed).

Scope: the diffs the AoDD patcher ships (patches/lua/*.diff, patches/smali/*.diff): text files changed in
place, no file creation or deletion, no renames. Behaviour copied from GNU patch:
  - bytes in, bytes out: line ends are compared and written exactly as they are (--binary);
  - every context and removed line must match exactly (--fuzz=0);
  - a hunk that is not at its stated line is searched for: first at the stated line plus the offset of the
    previous hunk, then 1, 2, 3 ... lines after and before (after first), never before the end of the
    previous hunk (GNU patch locate_hunk);
  - a hunk with less trailing than leading context matches only at the end of the file, one with less
    leading than trailing context at line 1 only at the start (GNU patch locate_hunk with fuzz 0; added
    2026-12-11: a hunk appended at the end of a file must not land on an earlier copy of its context);
  - "\\ No newline at end of file" removes the line end of the line before it;
  - any hunk that does not apply fails the whole file and nothing is written (patch would write a .rej;
    the build stops in both cases).
"""
import os
import re

HUNK_RE = re.compile(rb'^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@')


class PatchError(Exception):
    pass


def split_lines(data):
    """Lines with their b'\\n' kept (the last one may have none); CR stays part of the line."""
    lines = data.split(b'\n')
    out = [l + b'\n' for l in lines[:-1]]
    if lines[-1]:
        out.append(lines[-1])
    return out


def parse(diff_bytes):
    """[(target path from '+++', [hunk])]; hunk = (old_start, old_lines, new_lines, prefix, suffix), prefix and
    suffix being the hunk's leading and trailing context line counts."""
    lines = split_lines(diff_bytes)
    files, i = [], 0
    while i < len(lines):
        if lines[i].startswith(b'--- ') and i + 1 < len(lines) and lines[i + 1].startswith(b'+++ '):
            target = lines[i + 1][4:].rstrip(b'\r\n').split(b'\t')[0].decode('utf-8')
            hunks, i = [], i + 2
            while i < len(lines):
                m = HUNK_RE.match(lines[i])
                if not m:
                    break
                o_start = int(m.group(1))
                o_cnt = int(m.group(2)) if m.group(2) is not None else 1
                n_cnt = int(m.group(4)) if m.group(4) is not None else 1
                old, new, i, tags = [], [], i + 1, []
                while len(old) < o_cnt or len(new) < n_cnt:
                    if i >= len(lines):
                        raise PatchError('%s: hunk at line %d is truncated' % (target, o_start))
                    l = lines[i]
                    tag, body = l[:1], l[1:]
                    if l in (b'\n', b'\r\n'):          # an empty context line written without its space
                        tag, body = b' ', l
                    if tag != b'\\':
                        tags.append(tag)
                    if tag == b' ':
                        old.append(body); new.append(body)
                    elif tag == b'-':
                        old.append(body)
                    elif tag == b'+':
                        new.append(body)
                    elif tag == b'\\':
                        pass
                    else:
                        raise PatchError('%s: bad line in hunk at line %d: %r' % (target, o_start, l[:40]))
                    i += 1
                    if i < len(lines) and lines[i].startswith(b'\\'):   # no newline at end of file
                        if tag in (b' ', b'-') and old:
                            old[-1] = old[-1].rstrip(b'\n')
                        if tag in (b' ', b'+') and new:
                            new[-1] = new[-1].rstrip(b'\n')
                        i += 1
                if len(old) != o_cnt or len(new) != n_cnt:
                    raise PatchError('%s: hunk at line %d has the wrong line counts' % (target, o_start))
                prefix = len(tags) - len(b''.join(tags).lstrip(b' '))
                suffix = len(tags) - len(b''.join(tags).rstrip(b' '))
                hunks.append((o_start, old, new, prefix, suffix))
            files.append((target, hunks))
        else:
            i += 1
    if not files:
        raise PatchError('no file sections in the diff')
    return files


def apply_hunks(data, hunks, name='file'):
    """The patched bytes; PatchError if a hunk does not match exactly anywhere it may go."""
    src = split_lines(data)
    out, frozen, last_offset = [], 0, 0     # frozen: original lines already consumed
    for o_start, old, new, prefix, suffix in hunks:
        guess = (o_start - 1 if old else o_start) + last_offset
        n = len(old)

        def match(at):
            return 0 <= at and at + n <= len(src) and src[at:at + n] == old

        max_after = len(src) - n - guess
        max_before = guess - frozen
        if suffix < prefix or prefix < suffix and o_start <= 1:   # only at the end / only at the start
            at = len(src) - n if suffix < prefix else 0
            if not (at >= frozen and match(at)):
                raise PatchError('%s: hunk at line %d does not apply (it must match at the %s of the file)'
                                 % (name, o_start, 'end' if suffix < prefix else 'start'))
        elif match(guess) and guess >= frozen:
            at = guess
        else:
            at, off = None, 1
            while off <= max_after or off <= max_before:
                if off <= max_after and match(guess + off):
                    at = guess + off
                    break
                if off <= max_before and match(guess - off):
                    at = guess - off
                    break
                off += 1
            if at is None:
                raise PatchError('%s: hunk at line %d does not apply' % (name, o_start))
        last_offset = at - (o_start - 1 if old else o_start)
        out += src[frozen:at] + new
        frozen = at + n
    out += src[frozen:]
    return b''.join(out)


def apply_diff(diff_path, root, strip=1):
    """Apply every file section of diff_path to files below root (path components stripped as -pN).
    All sections are checked before anything is written. Returns the changed paths."""
    with open(diff_path, 'rb') as f:
        sections = parse(f.read())
    results = {}
    for target, hunks in sections:
        rel = '/'.join(target.split('/')[strip:])
        path = os.path.join(root, *rel.split('/'))
        if not os.path.isfile(path):
            raise PatchError('%s: %s is not in %s' % (os.path.basename(diff_path), rel, root))
        data = results[path] if path in results else open(path, 'rb').read()
        results[path] = apply_hunks(data, hunks, rel)
    for path, data in results.items():
        with open(path, 'wb') as f:
            f.write(data)
    return list(results)


def targets(diff_path, strip=1):
    """The target paths ('+++' lines, -pN stripped) of a diff, in order."""
    with open(diff_path, 'rb') as f:
        return ['/'.join(t.split('/')[strip:]) for t, _ in parse(f.read())]
