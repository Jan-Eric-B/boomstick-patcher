"""The content id of a build and the build records (APK.build.txt). Used by tools/aodd_mods.py. Stdlib only.

Content id (recipe 2, since 2026-12-12): the first 6 hex digits of a sha256 over the id lines, one per input,
in this order (id_lines):
  aodd content id 2
  profile PROFILE
  version VERSION          a build with the Mods page, which shows the number (the file VERSION)
  mod NAME                 the mods in apply order
  file SHA256 PATH         the data files: the profile's base diff, every patch file of the mods (apply order),
                           patches/switches.conf (a build with the Mods page), each generated-set mod's tested
                           table; PATH relative to the patcher folder
  tool SHA256 PATH         the code that turns those files into APK bytes: BUILD_TOOLS for the steps the build
                           runs, each generated-set converter, and every tool of tools/ they import or name
                           (tool_closure, followed automatically), and the pipeline itself (PIPELINE); sorted by PATH
  swap MOD SHA256          each file-swap source: the bytes that go into the APK
  gen MOD [ARGS]           each generated-set mod's converter arguments
  genkind MOD KINDS        a tested table with several source files per output file (old-sounds: the caf
                           masters or the mp4 re-encode give other bytes): the kinds the source matched
  switch MOD on|off|-      the Mods page start states
Not in the id: where a file lies on this PC, how a source file is named or passed (--src, --mod-src, local.conf),
the generated-set source itself (the converter checks every file it reads against its tested table, and genkind
covers the one table that accepts different sources), the planner and the config parsers (their decisions are
the mod, file and switch lines), the checks that only refuse (check_lua_runtime.py, swap-check, zip-compare),
and the external tools (apktool, JDK, ffmpeg, GNU patch: the record names their versions).

Build record: the plan's id lines are copied verbatim into its "content id inputs" section, so record-id hashes
exactly what the planner hashed. Records written before recipe 2 have no such section: record_recipe_v1 and
content_id_v1 (frozen) give their ids from the lines they list.
"""
import ast, datetime, hashlib, os, re, subprocess, zipfile

from aodd_apply import Fail, p

ID_VERSION = 'aodd content id 2'
RECORD_ID_SECTION = 'content id inputs (record-id hashes these lines):'

# The code each build step runs that writes or decides bytes of the APK (one place). Paths relative to the
# patcher folder; tool_closure adds every tool of tools/ these import or name, so a helper they start to use is
# hashed without an edit here. Generated-set converters come from their .gen line.
BUILD_TOOLS = (
    # every build: the base diff and every mod diff expanded (aodd_diff expand), smali targets to LF, binary
    # patches and file-swap sources (aodd_apply)
    ('all', ['tools/aodd_diff.py', 'tools/aodd_apply.py']),
    # profile v4.2: the offline service stubs written from the decode, the Lua script names (aodd_lua map, check)
    ('v4.2', ['tools/stubify.py', 'tools/aodd_lua.py']),
    # a build with the Mods page: the registry rows and their Lua text in util.lua
    ('page', ['tools/aodd_page.py']),
)

# The pipeline (tools/aodd_build.py) and its diff applier write bytes of every APK. Hashed as files only, not through
# tool_closure: the pipeline imports the planner, whose decisions are id lines already. Not the two wrappers
# (build-armbat-apk.sh, boomstick.py): they only forward arguments, so both entry points give one id for one recipe.
PIPELINE = ('tools/aodd_build.py', 'tools/unidiff.py')


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


def walk_files(d):
    out = []
    for dp, dns, fns in os.walk(d):
        dns.sort()
        out += [os.path.join(dp, fn) for fn in sorted(fns)]
    return out


def rel_to(here, path):
    """PATH relative to the patcher folder HERE (forward slashes); refused outside it, so no folder of this PC
    can enter the id."""
    r = os.path.relpath(os.path.abspath(path), here)
    if r.startswith('..') or os.path.isabs(r):
        raise Fail('%s is outside the patcher folder %s' % (p(path), p(here)))
    return p(r)


# ---- the tools a build runs

def tool_refs(path):
    """The tools of the same folder that a tool imports (import NAME, from NAME import) or names as a file
    ('NAME.py', a string constant: a subprocess), as file names; itself excluded."""
    d = os.path.dirname(os.path.abspath(path))
    tools = {fn for fn in os.listdir(d) if fn.endswith('.py')}
    refs = set()
    for node in ast.walk(ast.parse(open(path, 'rb').read(), path)):
        if isinstance(node, ast.Import):
            names = [a.name.split('.')[0] + '.py' for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            names = [node.module.split('.')[0] + '.py']
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            names = [node.value]
        else:
            continue
        refs.update(n for n in names if n in tools)
    refs.discard(os.path.basename(path))
    return refs


def tool_closure(tools):
    """`tools` (absolute paths) and every tool of their folder they import or name, transitively; sorted."""
    seen, todo = set(), [os.path.abspath(t) for t in tools]
    while todo:
        t = todo.pop()
        if t in seen:
            continue
        if not os.path.isfile(t):
            raise Fail('a build tool is missing: %s' % p(t))
        seen.add(t)
        todo += [os.path.join(os.path.dirname(t), r) for r in tool_refs(t)]
    return sorted(seen)


def build_tools(here, profile, page, converters):
    """The tools a build runs (absolute paths, sorted): BUILD_TOOLS of its steps, the converters, their closure,
    and the PIPELINE."""
    steps = {'all', profile} | ({'page'} if page else set())
    entry = [os.path.join(here, *t.split('/')) for s, ts in BUILD_TOOLS if s in steps for t in ts]
    pipeline = [os.path.join(here, *t.split('/')) for t in PIPELINE]
    for t in pipeline:
        if not os.path.isfile(t):
            raise Fail('a build tool is missing: %s' % p(t))
    return sorted(set(tool_closure(entry + list(converters))) | {os.path.abspath(t) for t in pipeline})


# ---- source kinds (a tested table that accepts several sources with different outputs)

SOURCE_KIND_COLS = ('name', 'kind', 'src_sha256', 'src_size')
SOURCE_KINDS_LINE = 'source kinds of '   # build record line: "source kinds of MOD: NAME=KIND ..."


def source_kinds(tested, src):
    """For a tested table that accepts several source files for one output file (columns name, kind, src_sha256,
    src_size and a name on more than one row; old-sounds: the caf masters and the mp4 re-encode, which give other
    output bytes): 'NAME=KIND ...' with the kinds of the rows that the files of src (an archive or a folder) match
    by sha256 and size, '+'-joined when several match, '-' for none. '' for every other table.
    The converter decides which match it uses; equal values mean equal choices."""
    rows, cols = [], None
    for line in open(tested, encoding='utf-8'):
        if line.startswith('#') or not line.strip():
            continue
        f = line.rstrip('\r\n').split('\t')
        if cols is None:
            cols = f
            if not set(SOURCE_KIND_COLS) <= set(cols):
                return ''
            continue
        rows.append(dict(zip(cols, f)))
    names = [r['name'] for r in rows]
    if len(set(names)) == len(names):
        return ''
    by = {}
    for r in rows:
        by.setdefault((r['src_sha256'], int(r['src_size'])), []).append(r)
    sizes = {z for _, z in by}
    found = {}

    def match(size, read):
        if size in sizes:
            for r in by.get((hashlib.sha256(read()).hexdigest(), size), []):
                found.setdefault(r['name'], set()).add(r['kind'])

    if os.path.isdir(src):
        for f in walk_files(src):
            match(os.path.getsize(f), lambda f=f: open(f, 'rb').read())
    else:
        try:
            with zipfile.ZipFile(src) as z:
                for i in z.infolist():
                    if not i.is_dir():
                        match(i.file_size, lambda i=i: z.read(i))
        except zipfile.BadZipFile:
            pass   # not an archive: no tested file found; the converter reports it
    return ' '.join('%s=%s' % (n, '+'.join(sorted(found.get(n, ()))) or '-') for n in sorted(set(names)))


# ---- the id

def id_lines(here, profile, version, mods, files, tools, swaps, gens, genkinds, switches):
    """The id lines (see the module docstring). version: '' when the APK does not hold the number;
    files, tools: absolute paths (files in record order);
    swaps: [(mod, sha256)]; gens: [(mod, args)]; genkinds: [(mod, kinds)]; switches: [(mod, state)]."""
    lines = [ID_VERSION, 'profile ' + profile] + (['version ' + version] if version else []) + ['mod ' + m for m in mods]
    lines += ['file %s %s' % (sha256(f), rel_to(here, f)) for f in files]
    lines += ['tool %s %s' % (sha256(f), rel_to(here, f)) for f in tools]
    lines += ['swap %s %s' % s for s in swaps]
    lines += ['gen %s' % ' '.join(x for x in g if x) for g in gens]
    lines += ['genkind %s %s' % g for g in genkinds]
    lines += ['switch %s %s' % w for w in switches]
    return lines


def content_id(lines):
    return hashlib.sha256(('\n'.join(lines) + '\n').encode('utf-8')).hexdigest()[:6]


# ---- recipe 1 (records written before 2026-12-12 recipe 2; frozen, do not change)

RECORD_FILE_RE = re.compile(r'^  ([0-9a-f]{64}|folder)  (.*?)(?: \((file-swap source|generated-set source|'
                            r'generated-set chosen source|generated-set report) of ([a-z0-9-]+)(?:, args (.*))?\))?$')


def content_id_v1(profile, mods, files, swaps, gens, gensrcs=(), switches=(), genkinds=()):
    lines = ['aodd content id 1', 'profile ' + profile] + ['mod ' + m for m in mods]
    lines += ['file %s %s' % f for f in files]
    lines += ['swap %s %s' % s for s in swaps]
    lines += ['gen %s %s' % g for g in gens]
    lines += ['gensrc %s %s' % g for g in gensrcs]
    lines += ['genkind %s %s' % g for g in genkinds]
    lines += ['switch %s %s' % w for w in switches]
    return hashlib.sha256(('\n'.join(lines) + '\n').encode('utf-8')).hexdigest()[:6]


def record_recipe_v1(path):
    """The content_id_v1 arguments read back from a recipe-1 build record (it lists what it hashed)."""
    profile, mods, files, swaps, gens, gensrcs, switches, genkinds, in_files = '', [], [], [], [], [], [], [], False
    for line in open(path, encoding='utf-8'):
        line = line.rstrip('\r\n')
        if line.startswith('profile: '):
            profile = line[len('profile: '):]
        elif line.startswith('mods: '):
            mods = [] if line == 'mods: (none)' else line[len('mods: '):].split()
        elif line.startswith('switches: '):
            switches = [tuple(w.split('=', 1)) for w in line[len('switches: '):].split()]
        elif line.startswith(SOURCE_KINDS_LINE):
            mod, _, kinds = line[len(SOURCE_KINDS_LINE):].partition(': ')
            genkinds.append((mod, kinds))
        elif line.startswith('files used'):
            in_files = True
        elif in_files and line.startswith('  '):
            m = RECORD_FILE_RE.match(line)
            if not m:
                raise Fail('%s: unexpected line %r' % (p(path), line))
            sha, fpath, kind, mod, args = m.groups()
            if kind is None:
                files.append((sha, fpath))
            elif kind == 'file-swap source':
                swaps.append((mod, sha))
            elif kind == 'generated-set source':
                gens.append((mod, args or ''))
            elif kind == 'generated-set chosen source':
                gens.append((mod, args or ''))
                gensrcs.append((mod, sha))
        else:
            in_files = False
    if not profile:
        raise Fail('%s: no profile line' % p(path))
    return profile, mods, files, swaps, gens, gensrcs, switches, genkinds


# ---- build records

def record_id(path):
    """The content id of a build record: its "content id inputs" lines (recipe 2), else recipe 1."""
    lines, inside = [], False
    for line in open(path, encoding='utf-8'):
        line = line.rstrip('\r\n')
        if line == RECORD_ID_SECTION:
            inside = True
        elif inside and line.startswith('  '):
            lines.append(line[2:])
        elif inside:
            break
    if inside:
        if not lines or lines[0] != ID_VERSION:
            raise Fail('%s: the content id inputs do not start with %r' % (p(path), ID_VERSION))
        return content_id(lines)
    return content_id_v1(*record_recipe_v1(path))


def find_id(d, cid):
    """APKs in DIR with content id ID: by name ("... ID.apk") or by their build record."""
    out = []
    for fn in sorted(os.listdir(d)):
        if not fn.endswith('.apk'):
            continue
        rec = os.path.join(d, fn + '.build.txt')
        try:
            same = fn.endswith(' %s.apk' % cid) or os.path.isfile(rec) and record_id(rec) == cid
        except (Fail, OSError, ValueError):
            same = False   # an old or damaged record: not a match
        if same:
            out.append(fn)
    return out


def neutral(path):
    """A user-supplied path as a build record shows it: its base name (no folder of this PC)."""
    return os.path.basename(path.replace('\\', '/').rstrip('/'))


def neutral_args(args):
    """Command-line arguments for a build record: path values reduced to their base names."""
    out = []
    for a in args:
        k, sep, v = a.partition('=')
        if sep and ('/' in v or '\\' in v) and not ('/' in k or '\\' in k):
            out.append(k + '=' + neutral(v))
        elif '/' in a or '\\' in a:
            out.append(neutral(a))
        else:
            out.append(a)
    return out


def ffmpeg_version():
    """The first line of `ffmpeg -version` without the copyright (the ffmpeg the converters run: env FFMPEG, else
    ffmpeg on PATH), e.g. 'ffmpeg version 2025-07-23-git-829680f96a-essentials_build-www.gyan.dev'; 'not found'."""
    try:
        r = subprocess.run([os.environ.get('FFMPEG', 'ffmpeg'), '-version'], capture_output=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return 'not found'
    first = r.stdout.decode('utf-8', 'replace').strip().splitlines()[:1]
    return re.sub(r' Copyright .*$', '', first[0]) if r.returncode == 0 and first else 'not found'


def write_record(apk, plan, orig, apktool_v, jdk_v, args):
    """Write APK.build.txt for a parsed plan (aodd_mods.parse_plan): the plan's id lines verbatim, the sources by
    base name, tool versions, the APK's sha256. Refuses a plan whose id lines do not give its id."""
    cid = content_id(plan['idlines'])
    if not plan['idlines'] or cid != plan['id']:
        raise Fail('the plan file does not hold the id lines of content id %s (made by an older planner?)'
                   % (plan['id'] or '-'))
    genkinds = [l.split(' ', 2)[1:] for l in plan['idlines'] if l.startswith('genkind ')]
    swap_sha = dict(l.split(' ')[1:3] for l in plan['idlines'] if l.startswith('swap '))
    gens = {n: g for n, g in plan['gens'].items() if g[2] != '-'}   # -: no source file (and no sound), text-fixes
    lines = ['# Build record of %s' % os.path.basename(apk),
             'built: %s' % datetime.datetime.now().isoformat(timespec='seconds'),
             'arguments: %s' % ' '.join(neutral_args(args)),
             'profile: %s' % plan['profile'],
             'preset: %s' % (plan['preset'] or '(none)'),
             'mods: %s' % (' '.join(plan['mods']) or '(none)'),
             ] + (['switches: %s' % ' '.join('%s=%s' % w for w in plan['switches'])] if plan['switches'] else []) + [
             '%s%s: %s' % (SOURCE_KINDS_LINE, n, k) for n, k in genkinds
             ] + ['note: %s' % n for n in plan['notes']] + [
             'version: %s' % plan['version'],
             'content id: %s' % cid,
             'apktool: %s' % apktool_v,
             'jdk: %s' % jdk_v,
             ] + (['ffmpeg: %s' % ffmpeg_version()] if gens else []) + [
             'original apk: %s  %s' % (sha256(orig), os.path.basename(orig))]
    src = ['  %s  %s (file-swap source of %s)' % (swap_sha[n], neutral(s) + ('' if mb == '-' else ':' + mb), n)
           for n, (t, s, mb) in plan['swaps'].items()]
    src += ['  %s  %s (generated-set source of %s%s)' % (sha256(g[2]) if os.path.isfile(g[2]) else 'folder',
                                                        neutral(g[2]), n, (', args ' + g[4]) if g[4] else '')
            for n, g in gens.items()]
    src += ['  %s  %s (generated-set report of %s)' % (sha256(r), os.path.basename(r), n) for n, r in plan['genouts']]
    if src:
        lines += ['sources (your own files by name only; not in the content id but swap sources):'] + src
    lines += [RECORD_ID_SECTION] + ['  ' + l for l in plan['idlines']]
    lines.append('apk sha256: %s' % sha256(apk))
    out = apk + '.build.txt'
    with open(out + '.part', 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(lines) + '\n')
    os.replace(out + '.part', out)
