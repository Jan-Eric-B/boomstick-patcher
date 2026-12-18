#!/usr/bin/env python3
"""Helper for build-armbat-apk.sh and boomstick.py: the mod list, mod selection (the planner),
the content id, binary patches and APK checks.

patches/mods.conf lists the mods, one per line: name|default (on/off)|conflicts (comma list or -)|description.
A mod's kind is not written there: it follows from the patch files that exist for its name, applied
in this order (KINDS):
  swap   patches/files/NAME.swap   replace one file of the decode with a file the user supplies
  gen    patches/gen/NAME.gen      run a converter (tools/) on a source the user supplies (an IPA);
                                   its output replaces existing files of the decode, same names
  bin    patches/bin/NAME.bpatch   fixed bytes at fixed offsets, original bytes checked first
  smali  patches/smali/NAME.diff   unified diff against the decode (after the base patches)
  lua    patches/lua/NAME.diff     unified diff against the game's unpatched Lua scripts (script basenames)
A mod may have several kinds (ios-intro-video: swap + smali). A .diff may be compact (tools/aodd_diff.py: removed
lines of the game stored as a count and a hash); the build expands it from the user's own decode first.

The base patch (every build, before the mods): profile v3 is patches/base/v3.diff alone (the launcher entry, the
intro video played from the cache, the restricted-profile check). v4.2 starts from patches/base/v4.2.diff (v3.diff
without the intro video helper: Armbat 0.2.1 and newer play the android.resource:// URI themselves) plus
the offline service stubs that tools/stubify.py writes from the user's own decode (nothing of them is stored).

Sources (file swaps and generated sets) are named by role, never by a path: ipa (the user's iPhone IPA),
apk110 (the user's Android 1.1.0 APK), legal-page and privacy-page (saved pages of Backflip's). The plan takes them from --src ROLE FILE, else from local.conf next to
patches/ (a local file, never published: KEY=PATH lines, relative to its folder; keys apk111, the roles and the
tool paths the build script reads), and --mod-src NAME=FILE gives one mod's file directly.

patches/presets.conf (optional) names mod sets, one per line: name|mods|description. mods is a
space list applied like --mod (NAME) and --no-mod (-NAME) on top of the current defaults (empty: the
defaults themselves, as the preset "fixes"); NAME=on|off also selects NAME and sets the start state of its
Mods page switch, all=on|off sets it for every switchable mod of the build (like --switch); @extras is every
switch and action line of the catalogue outside a variant group that needs no file (mods.conf order).

patches/switches.conf (optional) is the catalogue of the in-game Mods page, one line per mod of mods.conf (all
but mods-menu): name|tab|group|kind|start|key|effect|title|description|needs|origin (kind switch, action or fixed; the
file's header explains the fields). Every v4.2 build gets the Lua mod mods-menu (added by the planner, last;
never by --mod) and the registry in util.lua (command mods-registry):
one row per mod or variant group, its state in this build (switch, action, fixed, absent) and the content id.
The start states (switches.conf, then the preset's NAME=on|off / all=on|off, then --switch) are part of the
content id. --add NAME (plan option) accepts only build add-ons (fixed or variant lines that are not defaults, and
switches that need a file) and
drops a preset mod that conflicts with NAME (the other variant).

Output name: "AoDD 1.1.1 Boomstick VERSION LABEL DATE ID.apk", for example "AoDD 1.1.1 Boomstick 1.0.0 full 2026-12-18 3fa94c.apk".
  VERSION the number of the patcher (the file VERSION). The profile (v3 or v4.2, the default; v4.1 and v4 are aliases
         of v4.2) is in the build record only
  LABEL  --label, else the preset name ("default" without one, "base" for v3) followed by " +mod" and
         " -mod" for each difference from the preset; "custom" when those exceed 40 characters
  DATE   the build date
  ID     the content id: 6 hex digits of a sha256 over the plan's id lines (tools/aodd_id.py: the profile, the
         mods, every data file and every build tool by content, the swap sources, the start states). Same
         recipe, same id; any changed input, a new id; nothing about this PC (paths, file names) is in it.

Modules: tools/aodd_conf.py (mods.conf, presets.conf, .swap/.gen specs, local.conf), tools/aodd_page.py (the
catalogue switches.conf and the registry), tools/aodd_id.py (content id, build tools, build records),
tools/aodd_apply.py (bpatch, extract-src, to-lf). This file: the planner, the plan file and the commands.

Commands (stdlib only; paths printed with forward slashes):
  conf-validate PATCHES          check mods.conf, presets.conf and switches.conf against the patch files and each
                                 other (variant groups, save keys, preset start states)
  conf HERE KEY                  print local.conf's KEY as an absolute path (empty when not set; keystore and backups: the place
                                 for this user)
  list PATCHES                   the --list-mods table (mods, then presets)
  plan PATCHES [--text] [--profile P] [--preset NAME] [--label TEXT] [--add M]... [--mod M]... [--no-mod M]...
       [--no-default-mods] [--src ROLE FILE]... [--mod-src NAME FILE]... [--switch NAME|all on|off]...
                                 resolve the mod selection, the content id and the default output name;
                                 prints the plan file (tab-separated lines: profile, version, preset, note, base, mod,
                                 patch, swap, gen, switch, switchconf, idline, id, outname; parse_plan reads it),
                                 or a readable summary with --text.
  extract-src SRC MEMBER DEST    copy a file-swap source to DEST (MEMBER: a file inside the zip or folder SRC;
                                 - for SRC itself)
  record-id RECORD...            the content id of each build record (APK.build.txt), from its lines
  find-id DIR ID                 the APKs in DIR with content id ID (by name or by build record)
  bpatch DECODE SPEC             apply a .bpatch to the decode
  to-lf FILE...                  rewrite files with LF line ends (smali targets before a smali diff)
  swap-check ORIG APK TARGET...  each TARGET is stored with the same compression method in both
  zip-compare A B                entries by name, CRC, size and compression method (META-INF signature
                                 files ignored); exit 1 on any difference
  mods-registry PATCHES PLAN UTIL_LUA
                                 write the Mods page registry (every catalogue row with its state in the
                                 plan, the switch start states, the content id) into the patched util.lua,
                                 in place of the mods-menu placeholder line
  record APK PLAN HERE ORIG APKTOOL_VERSION JDK_VERSION [-- ARG...]
                                 write APK.build.txt: profile, preset, mods, version, content id, tool versions (with a
                                 generated-set mod also the ffmpeg build), your source files by base name, the
                                 command-line arguments after --, the plan's id lines verbatim (record-id hashes
                                 them) and the APK's sha256. HERE is accepted for the old call form. Old records
                                 keep their own ids (record-id reads the recipe they list).
"""
import dataclasses, datetime, hashlib, os, re, sys, zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # python -I leaves the script's folder out
# the commands and names the pipeline uses stay importable from here
from aodd_apply import Fail, p, read_src, cmd_bpatch, cmd_extract_src, cmd_to_lf  # noqa: E402,F401
from aodd_conf import (KINDS, PROFILES, DEFAULT_PROFILE, BASE_DIFFS, ROLES, Mod, kind_file, load,  # noqa: E402,F401
                       gen_spec, swap_spec, role_list, swap_source, need_src, keys_text, local_conf, load_presets, renamed,
                       switch_token, version, YOURS, yours)
from aodd_id import (sha256, walk_files, source_kinds, build_tools, tool_closure, id_lines, content_id, record_id,  # noqa: E402,F401
                     find_id, write_record)
from aodd_page import MODS_MENU, load_switches, addons, registry_rows, write_registry, page_counts  # noqa: E402,F401

# plan --text, profile v4.2: its base diff has no intro video helper, so an older Armbat cannot play
# the intro video
ARMBAT_NEED = 'Needs: Armbat 0.2.1 or newer (profile v4.2: Armbat plays the intro video itself)'
GAME_VERSION = '1.1.1'
PRODUCT = 'Boomstick'      # the name of this patcher, in the output name and the first line of the commands
LABEL_RE = re.compile(r'^[A-Za-z0-9][A-Za-z0-9 +._-]{0,39}$')
LABEL_MAX = 40
SIG_RE = re.compile(r'^META-INF/([^/]+\.(SF|RSA|DSA|EC)|MANIFEST\.MF)$', re.I)


# ---- selection

def select(mods, want, unwant, no_defaults):
    """The selected mod names in apply order (defaults in mods.conf order, then want) and the notes."""
    notes = []
    defaults = [m.name for m in mods.values() if m.default]
    active = [] if no_defaults else defaults
    for m in unwant:
        if no_defaults:
            raise Fail('--no-mod %s does nothing with --no-default-mods (no default mod is on)' % m)
        if m not in defaults:
            raise Fail("--no-mod %s does nothing: '%s' is not a default mod (defaults: %s)" % (m, m, ' '.join(defaults)))
    unwant = list(unwant)
    for m in want:
        for c in mods[m].conflicts:
            if c in want:
                raise Fail("mods '%s' and '%s' conflict, choose one" % (m, c))
            if c in active and c not in unwant:
                notes.append("default mod '%s' dropped, it conflicts with '%s'" % (c, m))
                unwant.append(c)
    sel = []
    for m in active + list(want):
        if m not in unwant and m not in sel:
            sel.append(m)
    return sel, notes


def with_preset(preset, want, unwant, no_defaults, defaults):
    """Command-line --mod/--no-mod on top of a preset: (want, unwant) for select()."""
    add, drop = preset[0], ([] if no_defaults else preset[1])
    w = [m for m in add if m not in unwant] + [m for m in want if m not in add]
    u = [m for m in drop if m not in want] + [m for m in unwant if not (m in add and m not in defaults)]
    return w, u


def make_label(base, sel, ref):
    delta = ''.join(' +' + m for m in sel if m not in ref) + ''.join(' -' + m for m in ref if m not in sel)
    return base + delta if len(base + delta) <= LABEL_MAX else 'custom'


@dataclasses.dataclass
class Plan:
    """A resolved build. bases: [path] (the profile's base diff); version: the number in VERSION; sel: [Mod] in apply order; swaps: {name: (target,
    src, member)}; gens: {name: (tool, target, src, tested, args)}; gendeps: {name: [other tools the converter runs]};
    genkinds: {name: source_kinds value}; switches: [(name, 'on'/'off'/'-')] (Mods page start states); switchconf:
    switches.conf when the build has the Mods page; tools: [path] the build tools (aodd_id.build_tools); idlines: the content id's input lines; cid: the content id; outname: the default name."""
    profile: str
    version: str = ''
    preset: str = None
    notes: list = dataclasses.field(default_factory=list)
    bases: list = dataclasses.field(default_factory=list)
    sel: list = dataclasses.field(default_factory=list)
    swaps: dict = dataclasses.field(default_factory=dict)
    gens: dict = dataclasses.field(default_factory=dict)
    gendeps: dict = dataclasses.field(default_factory=dict)
    genkinds: dict = dataclasses.field(default_factory=dict)
    switches: list = dataclasses.field(default_factory=list)
    switchconf: str = None
    tools: list = dataclasses.field(default_factory=list)
    idlines: list = dataclasses.field(default_factory=list)
    cid: str = ''
    outname: str = ''


def plan(patches, profile=DEFAULT_PROFILE, want=(), unwant=(), no_defaults=False, srcs=(), preset=None, label=None,
         switch=(), roles=(), add=()):
    """Resolve the build into a Plan. switch: [(NAME or 'all', True/False)] from --switch, applied after the
    preset's. roles: [(ROLE, FILE)] from --src (--ipa, --apk110), over local.conf's entries. srcs: [(NAME, FILE)]
    from --mod-src."""
    if profile not in PROFILES:
        raise Fail("--profile must be v3 or v4.2 (v4.1 and v4 are accepted for v4.2), not %r" % profile)
    if label is not None and not LABEL_RE.match(label) or label is not None and label != label.strip():
        raise Fail("--label %r: up to %d letters, digits, spaces and + . _ -, starting with a letter or digit"
                   % (label, LABEL_MAX))
    here = os.path.dirname(os.path.abspath(patches))
    r = Plan(profile=PROFILES[profile], version=version(here), preset=preset)
    mods = load(patches)
    presets = load_presets(patches, mods)
    r.bases = [os.path.join(here, *BASE_DIFFS[r.profile].split('/'))]
    conf = local_conf(here)
    role_src = {k: conf[k] for k in ROLES if k in conf}
    for k, f in roles:
        if k not in ROLES:
            raise Fail('unknown source role %r (roles: %s)' % (k, ', '.join(ROLES)))
        role_src[k] = f
    if r.profile == 'v3':
        if want or unwant or no_defaults or srcs or preset or switch:
            raise Fail('--preset, --mod, --no-mod, --no-default-mods, --mod-src and --switch only apply to --profile v4.2 '
                       '(the default); profile v3 is the fixed v3 build')
        label = label or 'base'
    else:
        label = select_mods(r, patches, mods, presets, want, unwant, no_defaults, srcs, add, switch, label)
    src_of = dict(srcs)
    for n in src_of:
        if not {'swap', 'gen'} & set(mods[n].kinds) or mods[n] not in r.sel:
            raise Fail("--mod-src %s=...: '%s' is not a selected file-swap or generated-set mod (add --mod %s?)"
                       % (n, n, n))
    swap_sha = []
    for m in r.sel:
        if 'gen' in m.kinds:
            plan_gen(r, patches, here, m, src_of, role_src)
        if 'swap' in m.kinds:
            swap_sha.append((m.name, plan_swap(r, patches, m, src_of, role_src)))
    # the data files in record order (base diff, patch files, switches.conf, each converter's tested table), then
    # the code that turns them into bytes (aodd_id.BUILD_TOOLS and the converters, with their imports)
    files = list(r.bases) + [f for m in r.sel for _, f in m.files] + ([r.switchconf] if r.switchconf else [])
    files += [g[3] for g in r.gens.values()]
    converters = [g[0] for g in r.gens.values()]
    r.tools = build_tools(here, r.profile, bool(r.switchconf), converters)
    for n, g in r.gens.items():   # for plan --text: the tools of tools/ the converter imports or runs
        r.gendeps[n] = [p(t) for t in tool_closure([g[0]]) if p(t) != g[0]]
    r.idlines = id_lines(here, r.profile, r.version if r.switchconf else '', [m.name for m in r.sel], files, r.tools, swap_sha,
                         [(n, g[4]) for n, g in r.gens.items()], list(r.genkinds.items()), r.switches)
    r.cid = content_id(r.idlines)
    r.outname = 'AoDD %s %s %s %s %s %s.apk' % (GAME_VERSION, PRODUCT, r.version, label, datetime.date.today().isoformat(), r.cid)
    return r


def select_mods(r, patches, mods, presets, want, unwant, no_defaults, srcs, add, switch, label):
    """Profile v4.2: the selection (r.sel, r.notes), the switch start states (r.switches), the Mods page
    (r.switchconf); returns the label."""
    for m in list(want) + list(unwant) + list(add) + [n for n, _ in srcs] + [n for n, _ in switch]:
        renamed(m)
    for m in list(want) + list(unwant) + list(add) + [n for n, _ in srcs]:
        if m not in mods:
            raise Fail("unknown mod '%s' (see --list-mods)" % m)
        if m == MODS_MENU:
            raise Fail("'%s' is added by the planner to every v4.2 build; do not name it" % m)
    preset = r.preset
    switches = load_switches(patches, mods)
    if preset is not None and preset not in presets:
        raise Fail("unknown preset '%s' (presets: %s)" % (preset, ' '.join(presets) or 'none, see patches/presets.conf'))
    ok_add = addons(mods, switches)
    for m in add:
        if m not in ok_add:
            why = ('a default mod, already in every build' if mods[m].default else
                   'an extra with a run-time switch: it is in --preset full' if m in switches
                   and switches[m].kind != 'fixed' else 'not a build add-on')
            raise Fail("--add %s: '%s' is %s (add-ons: %s)" % (m, m, why, ' '.join(ok_add)))
    both = sorted(set(want) & set(unwant)) or sorted(set(add) & set(unwant))
    if both:
        raise Fail('--mod or --add and --no-mod both name %s' % ', '.join(both))
    defaults = [m.name for m in mods.values() if m.default]
    if preset is not None:
        pre = presets[preset]
        # --add X: a preset mod that conflicts with X gives way (the other variant of a group)
        unwant = list(unwant) + [c for m in add for c in mods[m].conflicts if c in pre[0] and c not in unwant]
        want = list(want) + [m for m in add if m not in want]
        ref, _ = select(mods, *with_preset(pre, [], [], no_defaults, defaults), no_defaults)
        want, unwant = with_preset(pre, want, unwant, no_defaults, defaults)
    else:
        want = list(want) + [m for m in add if m not in want]
        ref = defaults
    sel, r.notes = select(mods, want, unwant, no_defaults)
    # the Mods page: start states (switches.conf, the preset's, then --switch) of the switchable mods built in
    # within the preset and within --switch, all=on|off first, then the named ones (a name beats all)
    given = list(presets[preset][3].items()) if preset is not None else []
    given = sorted(given, key=lambda g: g[0] != 'all') + sorted(switch, key=lambda g: g[0] != 'all')
    for n, _ in given:
        if n != 'all' and (n not in switches or switches[n].kind != 'switch'):
            raise Fail("--switch %s: '%s' has no run-time switch (switchable: %s)" % (n, n, ' '.join(
                w.name for w in switches.values() if w.kind == 'switch')))
        if n != 'all' and n not in sel:
            raise Fail("--switch %s: '%s' is not in this build (it is in --preset full)" % (n, n))
    start = {w.name: w.start for w in switches.values()}
    for n, v in given:
        for m in (list(start) if n == 'all' else [n]):
            start[m] = v
    r.switches = [(m, 'on' if start[m] else 'off') for m in sel if m in switches and switches[m].kind == 'switch']
    r.switches += [(m, '-') for m in sel if m in switches and switches[m].kind == 'action']
    if switches:   # every v4.2 build lists the patcher's mods on the page (read-only without switches)
        sel.append(MODS_MENU)
        r.switchconf = os.path.join(patches, 'switches.conf')
    r.sel = [mods[m] for m in sel]
    return label if label is not None else make_label(preset or 'default', [m for m in sel if m != MODS_MENU], ref)


def plan_gen(r, patches, here, m, src_of, role_src):
    """A generated-set mod: its converter, target, source (--mod-src, else the first role that has a file),
    tested table, arguments, and the source kinds when its table accepts several sources (r.gens, r.genkinds)."""
    spec = kind_file(patches, 'gen', m.name)
    tool, target, src, tested, gargs, what = gen_spec(spec)
    order = [] if src == '-' else role_list(src, spec)   # -: the converter works on the decode alone
    if not order:
        if m.name in src_of:
            raise Fail("--mod-src %s=...: '%s' changes files of your 1.1.1 APK, it has no source file" % (m.name, m.name))
    elif m.name in src_of:
        src = src_of[m.name]
    else:
        have = [k for k in order if k in role_src]
        if not have:
            raise Fail(need_src(m.name, order))
        src = role_src[have[0]]
    tool = os.path.join(here, 'tools', tool)
    tested = os.path.join(os.path.dirname(os.path.abspath(spec)), tested)
    if order and not os.path.exists(src):
        raise Fail("mod '%s' needs %s, not found: '%s'" % (m.name, what, p(src)))
    for f in (tool, tested):
        if not os.path.isfile(f):
            raise Fail("mod '%s': missing %s" % (m.name, p(f)))
    r.gens[m.name] = (p(tool), target, p(src), p(tested), '' if gargs == '-' else gargs)
    kinds = source_kinds(tested, src) if order else ''
    if kinds:
        r.genkinds[m.name] = kinds


def plan_swap(r, patches, m, src_of, role_src):
    """A file-swap mod: its target and source (r.swaps); returns the sha256 of the bytes it puts in the APK."""
    spec = kind_file(patches, 'swap', m.name)
    target, src, tested, what = swap_spec(spec)
    role, member = swap_source(src, spec)
    if m.name in src_of:
        src, member = src_of[m.name], '-'
    elif role in role_src:
        src = role_src[role]
    else:
        raise Fail(need_src(m.name, [role]))
    if not os.path.exists(src):
        raise Fail("mod '%s' needs %s, not found: '%s'" % (m.name, what, p(src)))
    got = hashlib.sha256(read_src(src, member)).hexdigest()
    if tested != '-' and got != tested:
        raise Fail("mod '%s': '%s' is not the tested file (%s): sha256 %s, expected %s.\n  If this "
                   "different file is deliberate, put its sha256 (or -) in patches/files/%s.swap."
                   % (m.name, p(os.path.basename(src)) + ('' if member == '-' else ':' + member), what, got,
                      tested, m.name))
    r.swaps[m.name] = (target, p(src), member)
    return got


# ---- the plan file (written by plan, read by parse_plan: record, mods-registry)

def plan_tsv(r):
    """The plan file lines (tab-separated)."""
    out = ['profile\t%s' % r.profile, 'version\t%s' % r.version, 'preset\t%s' % (r.preset or '')]
    out += ['note\t%s' % n for n in r.notes]
    out += ['base\t%s' % p(f) for f in r.bases]
    for m in r.sel:
        out.append('mod\t%s' % m.name)
        out += ['patch\t%s\t%s\t%s' % (m.name, k, p(f)) for k, f in m.files]
    out += ['swap\t%s\t%s\t%s\t%s' % (n, t, s, mb) for n, (t, s, mb) in r.swaps.items()]
    out += ['gen\t%s\t%s' % (n, '\t'.join(g)) for n, g in r.gens.items()]
    out += ['switch\t%s\t%s' % w for w in r.switches]
    out += ['switchconf\t%s' % p(r.switchconf)] if r.switchconf else []
    out += ['idline\t%s' % l for l in r.idlines]
    return out + ['id\t%s' % r.cid, 'outname\t%s' % r.outname]


def parse_plan(path):
    """A plan file as a dict: profile, version, preset, notes, bases, mods, patches [(mod, kind, file)], swaps {mod: (target,
    src, member)}, gens {mod: (tool, target, src, tested, args)}, switches [(mod, state)], switchconf, idlines, id,
    outname, genouts [(mod, report)] (lines the driver appends after a converter ran)."""
    r = {'profile': '', 'version': '', 'preset': '', 'notes': [], 'bases': [], 'mods': [], 'patches': [], 'swaps': {}, 'gens': {},
         'switches': [], 'switchconf': '', 'idlines': [], 'id': '', 'outname': '', 'genouts': []}
    for line in open(path, encoding='utf-8'):
        k, _, rest = line.rstrip('\r\n').partition('\t')
        f = rest.split('\t')
        if k in ('profile', 'version', 'preset', 'switchconf', 'id', 'outname'):
            r[k] = rest
        elif k in ('note', 'base', 'mod', 'idline'):
            r[{'note': 'notes', 'base': 'bases', 'mod': 'mods', 'idline': 'idlines'}[k]].append(rest)
        elif k == 'patch':
            r['patches'].append(tuple(f[:3]))
        elif k == 'swap':
            r['swaps'][f[0]] = (f[1], f[2], f[3] if len(f) > 3 else '-')
        elif k == 'gen':
            r['gens'][f[0]] = tuple(f[1:6])
        elif k == 'switch':
            r['switches'].append((f[0], f[1]))
        elif k == 'genout':
            r['genouts'].append((f[0], f[1]))
    return r


# ---- commands

def title(patches):
    """The first line of --version, --plan, --list-mods and --help."""
    return '%s %s, a patcher for Army of Darkness: Defense %s' % (PRODUCT, version(os.path.dirname(os.path.abspath(patches))), GAME_VERSION)


def cmd_plan(args):
    patches = args[0]
    text, kw, want, unwant, srcs, roles = False, {}, [], [], [], []
    a = args[1:]
    while a:
        o = a.pop(0)
        if o == '--text':
            text = True
        elif o == '--no-default-mods':
            kw['no_defaults'] = True
        elif o in ('--profile', '--preset', '--label') and a:
            kw[o[2:]] = a.pop(0)
        elif o in ('--mod', '--no-mod') and a:
            (want if o == '--mod' else unwant).append(a.pop(0))
        elif o == '--add' and a:
            kw.setdefault('add', []).append(a.pop(0))
        elif o == '--mod-src' and len(a) >= 2:
            srcs.append((a.pop(0), a.pop(0)))
        elif o == '--src' and len(a) >= 2:
            roles.append((a.pop(0), a.pop(0)))
        elif o == '--switch' and len(a) >= 2 and a[1] in ('on', 'off'):
            kw.setdefault('switch', []).append((a.pop(0), a.pop(0) == 'on'))
        else:
            raise Fail('plan: bad argument %r' % o)
    r = plan(patches, want=want, unwant=unwant, srcs=srcs, roles=roles, **kw)
    if not text:
        print('\n'.join(plan_tsv(r)))
        return
    print(title(patches))
    print('Profile: %s' % r.profile + (', preset: %s' % r.preset if r.preset else ''))
    if r.profile == 'v4.2':
        print(ARMBAT_NEED)
    for n in r.notes:
        print('Note: %s' % n)
    print('Mods: %s' % (' '.join(m.name for m in r.sel) or '(none)'))
    for m in r.sel:
        print('  %-24s %s' % (m.name, ' + '.join(m.kinds)))
    if r.switches:
        print('Mods page (switch start states): %s' % ' '.join('%s=%s' % w for w in r.switches))
    if r.switchconf:
        c = page_counts(registry_rows(load_switches(patches, load(patches)), [m.name for m in r.sel],
                                      dict(r.switches)))
        print('Mods page: %d of %d rows built in, %d switches%s' % (
            c['rows'] - c['absent'], c['rows'], c['switch'], ', 1 action' if c['action'] else ''))
    elif r.profile != 'v3':
        print('Mods page: none (no %s in this build)' % MODS_MENU)
    for n, (t, s, mb) in r.swaps.items():
        print('  %s: %s <- %s%s' % (n, t, s, '' if mb == '-' else ' : ' + mb))
    for n, (tool, t, s, tested, ga) in r.gens.items():
        print('  %s: %s <- %s %s%s' % (n, t, os.path.basename(tool), s, (' ' + ga) if ga else ''))
        if r.gendeps[n]:
            print('    also runs: %s' % ' '.join(os.path.basename(d) for d in r.gendeps[n]))
        if n in r.genkinds:
            print('    source kinds: %s' % r.genkinds[n])
    print('Build tools in the id: %s' % ' '.join(os.path.basename(t) for t in r.tools))
    print('Content id: %s' % r.cid)
    print('Default output name: %s' % r.outname)


def cmd_list(args):
    mods = load(args[0])
    print(title(args[0]))
    print('Profiles: %s (default; v4.1 and v4 are aliases) and v3 (the three patches only, no mods)\n' % DEFAULT_PROFILE)
    fmt = '%-24s %-8s %-12s %-28s %s'
    print(fmt % ('MOD', 'DEFAULT', 'KIND', 'CONFLICTS', 'DESCRIPTION'))
    for m in mods.values():
        print(fmt % (m.name, 'on' if m.default else 'off', '+'.join(m.kinds), ','.join(m.conflicts) or '-', m.desc))
    presets = load_presets(args[0], mods)
    if presets:
        print('\nPRESET (--preset NAME: on top of the defaults; -NAME drops a default)')
        for n, (add, drop, desc, starts) in presets.items():
            sw = ['%s=%s' % (k, 'on' if v else 'off') for k, v in starts.items()]
            print('  %-10s %s\n  %-10s %s' % (n, desc, '', ' '.join(add + ['-' + d for d in drop] + sw) or '(the defaults)'))
    switches = load_switches(args[0], mods)
    if switches:
        print('\nMODS PAGE (Options > MODS in every v4.2 build; switch: start state on a fresh save, --switch NAME=on|off,'
              ' all=on|off; fixed: --add NAME for the add-ons)')
        for w in switches.values():
            st = ('on' if w.start else 'off') if w.kind == 'switch' else '-'
            print('  %-24s %-7s %-7s %-4s %-8s %s' % (w.name, w.tab, w.kind, st, w.effect or '-', w.page_title))
        print('\nBuild add-ons (--add NAME): %s' % ' '.join(addons(mods, switches)))


def cmd_record_id(args):
    for path in args:
        print('%s\t%s' % (record_id(path), os.path.basename(path)))


def cmd_find_id(args):
    """APKs in DIR with content id ID: by name ("... ID.apk") or by their build record."""
    d, cid = args
    for fn in find_id(d, cid):
        print(fn)


def cmd_conf(args):
    here, key = args
    conf = local_conf(here)
    print(p(yours(conf, key) if key in YOURS else conf.get(key, '')))


def cmd_swap_check(args):
    orig, apk, targets = args[0], args[1], args[2:]
    zo, za = zipfile.ZipFile(orig), zipfile.ZipFile(apk)
    bad = []
    for target in targets:
        a, b = zo.getinfo(target).compress_type, za.getinfo(target).compress_type
        if len(targets) == 1:
            print('file mod: %s stored with method %d, original %d' % (target, b, a))
        if a != b:
            bad.append('%s: compression method %d differs from the original (%d)' % (target, b, a))
    if len(targets) > 1:
        print('replaced files: %d checked, compression as in the original: %d' % (len(targets), len(targets) - len(bad)))
    if bad:
        raise Fail('\n  '.join(bad))


def zip_entries(path):
    return {i.filename: i for i in zipfile.ZipFile(path).infolist() if not SIG_RE.match(i.filename)}


def cmd_zip_compare(args):
    a, b = (zip_entries(x) for x in args)
    print('entries: %d vs %d (META-INF signature files ignored)' % (len(a), len(b)))
    diffs = ['only in A: %s' % n for n in sorted(set(a) - set(b))] + ['only in B: %s' % n for n in sorted(set(b) - set(a))]
    for n in sorted(set(a) & set(b)):
        x, y = a[n], b[n]
        what = [k for k, u, v in (('crc', x.CRC, y.CRC), ('size', x.file_size, y.file_size),
                                   ('method', x.compress_type, y.compress_type)) if u != v]
        if what:
            diffs.append('differs (%s): %s' % (','.join(what), n))
    order = [i.filename for i in zipfile.ZipFile(args[0]).infolist() if not SIG_RE.match(i.filename)]
    if not diffs and order != [i.filename for i in zipfile.ZipFile(args[1]).infolist() if not SIG_RE.match(i.filename)]:
        diffs.append('same entries in a different order')
    print('differences: %d' % len(diffs))
    for d in diffs:
        print('  ' + d)
    if diffs:
        sys.exit(1)


def cmd_record(args):
    rest = []
    if '--' in args:
        i = args.index('--')
        args, rest = args[:i], args[i + 1:]
    if len(args) != 6:
        raise Fail('record: expected APK PLAN HERE ORIG APKTOOL_VERSION JDK_VERSION [-- ARG...]')
    apk, plan_file, _here, orig, apktool_v, jdk_v = args
    write_record(apk, parse_plan(plan_file), orig, apktool_v, jdk_v, rest)


def cmd_mods_registry(args):
    """Fill the Mods page registry of the patched util.lua: one entry per page row (every mod of the catalogue,
    switches.conf), its state in this build (switch, action, fixed, absent), the switch start states of the plan
    the version and the content id."""
    patches, plan_file, util_lua = args[:3]
    switches = load_switches(patches, load(patches))
    pl = parse_plan(plan_file)
    sel, starts, cid = pl['mods'], dict(pl['switches']), pl['id']
    if MODS_MENU not in sel:
        raise Fail('the plan has no %s (no Mods page in this build)' % MODS_MENU)
    rows = registry_rows(switches, sel, starts)
    write_registry(util_lua, rows, cid, pl['version'])
    c = page_counts(rows)
    print('Mods page registry: version %s, build %s, %d rows (%s), opens on %s, switches %s' % (
        pl['version'] or '-', cid or '-', c['rows'], ', '.join('%d %s' % (c[s], s) for s in ('switch', 'action', 'fixed', 'absent')),
        c['first'], ' '.join('%s=%s' % (n, s) for n, s in starts.items()) or '-'))


def cmd_conf_validate(args):
    patches = args[0]
    mods = load(patches)
    load_switches(patches, mods)
    load_presets(patches, mods)
    here = os.path.dirname(os.path.abspath(patches))
    version(here)
    for m in mods.values():   # every converter exists (the id hashes it and the tools it imports)
        if 'gen' in m.kinds:
            tool = gen_spec(kind_file(patches, 'gen', m.name))[0]
            if not os.path.isfile(os.path.join(here, 'tools', tool)):
                raise Fail('patches/gen/%s.gen: no tools/%s' % (m.name, tool))
    for profile in sorted(set(PROFILES.values())):   # and so does every build tool
        build_tools(here, profile, True, [])


COMMANDS = {
    'mods-registry': cmd_mods_registry,
    'conf-validate': cmd_conf_validate,
    'list': cmd_list,
    'plan': cmd_plan,
    'bpatch': cmd_bpatch,
    'conf': cmd_conf,
    'extract-src': cmd_extract_src,
    'to-lf': cmd_to_lf,
    'swap-check': cmd_swap_check,
    'zip-compare': cmd_zip_compare,
    'record': cmd_record,
    'record-id': cmd_record_id,
    'find-id': cmd_find_id,
}


def main(argv):
    sys.stdout.reconfigure(newline='\n')   # bash reads the plan lines; no CR on Windows
    if len(argv) < 2 or argv[1] not in COMMANDS:
        sys.exit(__doc__)
    try:
        COMMANDS[argv[1]](argv[2:])
    except Fail as e:
        sys.exit('aodd_mods %s: %s' % (argv[1], e))
    except (OSError, ValueError, KeyError) as e:
        sys.exit('aodd_mods %s: %s' % (argv[1], e))


if __name__ == '__main__':
    main(sys.argv)
