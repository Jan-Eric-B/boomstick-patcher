"""The configuration of the patcher, parsed and validated: patches/mods.conf (load), presets.conf (load_presets),
the .swap and .gen spec lines, the source roles, local.conf (local_conf, yours) and the version number (version). The catalogue
switches.conf is parsed by tools/aodd_page.py. Used by tools/aodd_mods.py (the planner and the command line). Stdlib only.

Nothing here writes bytes into an APK: the planner turns these files into the plan's data (mods, patch files,
switch start states), and the content id hashes that data and the files themselves (tools/aodd_id.py), not this
code.
"""
import difflib, os, re, sys

from aodd_apply import Fail, p
from aodd_page import MODS_MENU, load_switches, extras

KINDS = (('swap', 'files', '.swap'), ('gen', 'gen', '.gen'), ('bin', 'bin', '.bpatch'), ('smali', 'smali', '.diff'),
         ('lua', 'lua', '.diff'))
PROFILES = {'v3': 'v3', 'v4': 'v4.2', 'v4.1': 'v4.2', 'v4.2': 'v4.2'}   # v4 and v4.1 are old names of v4.2
DEFAULT_PROFILE = 'v4.2'
NAME_RE = re.compile(r'^[a-z0-9][a-z0-9-]*$')
# the base diff of each profile (every build, before the mods); v4.2 adds the stubs tools/stubify.py writes
BASE_DIFFS = {'v3': 'patches/base/v3.diff', 'v4.2': 'patches/base/v4.2.diff'}
# role: (what it is, how to give it); the saved pages have no option of their own, only their key in local.conf
ROLES = {'ipa': ('your own iPhone IPA of the game', 'pass --ipa FILE'),
         'apk110': ('your own Android 1.1.0 APK of the game', 'pass --apk110 FILE'),
         'legal-page': ("your own saved copy of Backflip's legal page", 'set legal-page=FILE in local.conf'),
         'privacy-page': ("your own saved copy of Backflip's privacy policy", 'set privacy-page=FILE in local.conf')}


# ---- mods.conf

class Mod:
    def __init__(self, name, default, conflicts, desc, files):
        self.name, self.default, self.conflicts, self.desc, self.files = name, default, conflicts, desc, files

    @property
    def kinds(self):
        return [k for k, _ in self.files]


def kind_file(patches, kind, name):
    sub, ext = {k: (s, e) for k, s, e in KINDS}[kind]
    return os.path.join(patches, sub, name + ext)


def load(patches):
    """Parse and validate patches/mods.conf; return {name: Mod} in file order."""
    conf = os.path.join(patches, 'mods.conf')
    errors, mods = [], {}
    for n, line in enumerate(open(conf, encoding='utf-8'), 1):
        line = line.rstrip('\r\n')
        if not line.strip() or line.startswith('#'):
            continue
        f = line.split('|')
        if len(f) != 4:
            errors.append('mods.conf:%d: expected 4 fields name|default|conflicts|description' % n)
            continue
        name, default, conflicts, desc = f
        if not NAME_RE.match(name):
            errors.append('mods.conf:%d: bad mod name %r' % (n, name))
        if name in mods:
            errors.append('mods.conf:%d: mod %s listed twice' % (n, name))
        if default not in ('on', 'off'):
            errors.append('mods.conf:%d: default must be on or off, not %r' % (n, default))
        conflicts = [] if conflicts == '-' else conflicts.split(',')
        files = [(k, kind_file(patches, k, name)) for k, _, _ in KINDS]
        mods[name] = Mod(name, default == 'on', conflicts, desc, [(k, f) for k, f in files if os.path.isfile(f)])
    for m in mods.values():
        if not m.files:
            errors.append('mod %s has no patch file (patches/{files,gen,bin,smali,lua}/%s.*)' % (m.name, m.name))
        for c in m.conflicts:
            if c not in mods:
                errors.append('mod %s: conflict %r is not a mod' % (m.name, c))
            elif c == m.name:
                errors.append('mod %s conflicts with itself' % m.name)
            else:
                if m.name not in mods[c].conflicts:
                    errors.append('conflict not symmetric: %s lists %s, %s does not list %s' % (m.name, c, c, m.name))
                if m.default and mods[c].default and m.name < c:
                    errors.append('default mods %s and %s conflict' % (m.name, c))
    for kind, sub, ext in KINDS:
        d = os.path.join(patches, sub)
        for fn in sorted(os.listdir(d)) if os.path.isdir(d) else []:
            if fn.endswith(ext) and fn[:-len(ext)] not in mods:
                errors.append('orphan patch file %s/%s: no mod %s in mods.conf' % (sub, fn, fn[:-len(ext)]))
    if errors:
        raise Fail('patches/mods.conf is not valid:\n  ' + '\n  '.join(errors))
    return mods


def spec_line(path, fields, names):
    """The one spec line of a .swap or .gen file, split into `fields` fields."""
    for line in open(path, encoding='utf-8'):
        line = line.strip()
        if line and not line.startswith('#'):
            f = line.split('|')
            if len(f) != fields:
                raise Fail('%s: expected %s' % (p(path), names))
            return f
    raise Fail('%s: no spec line' % p(path))


def swap_spec(path):
    """A .swap file: one line target|default source|tested sha256 or -|what the file is."""
    return spec_line(path, 4, 'target|source|sha256|what')


def gen_spec(path):
    """A .gen file: one line tool|target dir|default source|tested table|converter args or -|what.
    tool is a script in tools/, the tested table a file next to the .gen. The source - means: none, the converter
    changes files of the decode itself (text-fixes)."""
    return spec_line(path, 6, 'tool|target|source|tested|args|what')


def role_list(src, path):
    """A .gen source field: a comma list of roles (the first is the default source)."""
    roles = src.split(',')
    bad = [r for r in roles if r not in ROLES]
    if bad:
        raise Fail('%s: unknown source role %s (roles: %s)' % (p(path), ', '.join(bad), ', '.join(ROLES)))
    return roles


def swap_source(src, path):
    """A .swap source field ROLE:MEMBER -> (role, member)."""
    role, sep, member = src.partition(':')
    if not sep or role not in ROLES or not member:
        raise Fail('%s: the source must be ROLE:MEMBER (roles: %s), not %r' % (p(path), ', '.join(ROLES), src))
    return role, member


def need_src(name, roles):
    """The message for a mod whose source (any of `roles`, in order) was not given."""
    return "mod '%s' needs %s: %s (or --mod-src %s=FILE)" % (
        name, ' or '.join(ROLES[r][0] for r in roles), ' or '.join(ROLES[r][1] for r in roles), name)


# ---- local.conf, read here for every tool and script

KEYS = {
    'apk111': 'your original 1.1.1 APK',
    'ipa': 'your iPhone IPA', 'apk110': 'your Android 1.1.0 APK',
    'legal-page': "your saved copy of Backflip's legal page", 'privacy-page': "your saved copy of Backflip's privacy policy",
    'out': 'the folder of the built APKs (else the current one)',
    'presets': 'a file with presets of your own',
    'jdk': 'a JDK folder', 'apktool': 'apktool.jar', 'adb': 'adb, for --push and the save backups',
    'keystore': 'your signing key (else one made for you in the config folder of your user)',
    'backups': 'the folder of your save backups (else one beside that key)',
    'engine': 'the engine tables, for a few tests (else work/engine)',
}


def keys_text():
    return '\n'.join('  %-13s %s' % x for x in KEYS.items())


DRIVE_FORM = re.compile(r'^/([A-Za-z])(?:/|$)')


def conf_path(value, base):
    """A local.conf value as a path: ~ expanded; on Windows an MSYS drive path /c/... becomes C:/..., another
    Unix-style path (/x/y with no drive letter) is refused; a relative path is relative to `base`."""
    v = os.path.expanduser(value)
    if os.name == 'nt' and v[:1] in ('/', '\\') and v[:2] not in ('//', '\\\\'):
        m = DRIVE_FORM.match(v.replace('\\', '/'))
        if not m:
            raise Fail("local.conf: '%s' is a Unix-style path; write a drive path (C:/...) or one relative to "
                       "local.conf" % value)
        v = m.group(1).upper() + ':' + (v[2:] or '/')
    return v if os.path.isabs(v) else os.path.normpath(os.path.join(base, v))


def local_conf(here):
    """local.conf next to patches/ (optional, never published): {KEY: absolute path}. Lines KEY=PATH with a key of KEYS, # comments,
    a UTF-8 BOM dropped, the last line of a key wins, an empty value is no line; paths as conf_path makes them. A line that would
    do nothing is refused: a wrong name must not pass for a missing one."""
    path = os.path.join(here, 'local.conf')
    if not os.path.isfile(path):
        return {}
    out = {}
    try:
        with open(path, encoding='utf-8-sig') as f:
            lines = [line.strip() for line in f]
    except UnicodeDecodeError:
        raise Fail('local.conf is not UTF-8, save it as UTF-8')
    for line in lines:
        if line and not line.startswith('#'):
            key, eq, value = (x.strip() for x in line.partition('='))
            if not eq:
                raise Fail('local.conf: not a line KEY=PATH: %s' % line)
            if key not in KEYS:
                near = difflib.get_close_matches(key, KEYS, 1)
                raise Fail('local.conf: no key %s%s. The keys:\n%s' % (key, ', do you mean %s?' % near[0] if near else '', keys_text()))
            out[key] = value
    return {k: conf_path(v, here) for k, v in out.items() if v}


def config_dir():
    """The folder of this user for what must outlive the patcher. Never rename it: the signing keys of the players lie there."""
    if os.name == 'nt':
        base = os.environ.get('APPDATA') or os.path.expanduser('~')
    elif sys.platform == 'darwin':
        base = os.path.expanduser('~/Library/Application Support')
    else:
        base = os.environ.get('XDG_CONFIG_HOME') or os.path.expanduser('~/.config')
    return os.path.join(base, 'boomstick-patcher')


YOURS = {'keystore': 'aodd-local.jks', 'backups': 'backups'}


def yours(conf, key):
    """The signing key or the folder of the save backups: what must outlive a new copy of the patcher. The one that local.conf names
    has to be there: a new key would sign APKs that Android does not install over the old ones, a new folder would begin a second
    collection. Without a line the one in the config folder of this user, made on first use."""
    if key not in conf:
        return os.path.join(config_dir(), YOURS[key])
    if not os.path.exists(conf[key]):
        raise Fail('local.conf: %s: not there: %s' % (key, p(conf[key])))
    if key == 'keystore' and not os.path.isfile(conf[key]):
        raise Fail('local.conf: keystore: not a file: %s' % p(conf[key]))
    return conf[key]


# ---- VERSION

VERSION_RE = re.compile(r'^\d+\.\d+\.\d+(-dev)?$')


def version(here):
    """The version number of the patcher: the one line of the file VERSION next to patches/, MAJOR.MINOR.PATCH, with -dev
    between two releases."""
    path = os.path.join(here, 'VERSION')
    if not os.path.isfile(path):
        raise Fail('the file VERSION is missing: %s' % p(path))
    text = open(path, encoding='utf-8').read().strip()
    if not VERSION_RE.match(text):
        raise Fail('VERSION holds %r, expected a number like 1.0.0 or 1.1.0-dev' % text)
    return text


# ---- presets.conf

def switch_token(t):
    """'NAME=on' -> ('NAME', True); anything else -> None."""
    m = re.match(r'^([a-z0-9][a-z0-9-]*)=(on|off)$', t)
    return (m.group(1), m.group(2) == 'on') if m else None


def load_presets(patches, mods):
    """Parse and validate patches/presets.conf (optional) and then your own file of the same form (the key presets in
    local.conf); return {name: (add, drop, description, starts)}. Every start state names a switch of the catalogue
    (or all); a name stands once in both files together."""
    public, own = os.path.join(patches, 'presets.conf'), local_conf(os.path.dirname(os.path.abspath(patches))).get('presets')
    if own and not os.path.isfile(own):
        raise Fail('the presets file of local.conf is not there: %s' % p(own))
    switches = load_switches(patches, mods)
    errors, presets = [], {}
    lines = []
    for f in (public, own):
        try:
            lines += [(f, n, line) for n, line in enumerate(open(f, encoding='utf-8-sig'), 1)] if f and os.path.isfile(f) else []
        except UnicodeDecodeError:
            raise Fail('the presets file is not UTF-8, save it as UTF-8: %s' % os.path.basename(f))
    for conf, n, line in lines:
        at = '%s:%d: ' % (os.path.basename(conf), n)
        line = line.rstrip('\r\n')
        if not line.strip() or line.startswith('#'):
            continue
        f = line.split('|')
        if len(f) != 3:
            errors.append(at + 'expected 3 fields name|mods|description')
            continue
        name, items, desc = f
        if not NAME_RE.match(name):
            errors.append(at + 'bad preset name %r' % name)
        if name in presets:
            errors.append(at + 'preset %s listed twice' % name)
        add, drop, starts = [], [], {}
        tokens = items.split()
        if '@extras' in tokens:   # every switch and action line that needs no file of yours, in mods.conf order
            i = tokens.index('@extras')
            ext = extras(switches)
            tokens[i:i + 1] = [m for m in mods if m in ext]
        for t in tokens:
            st = switch_token(t)
            if st:
                if st[0] in starts:
                    errors.append(at + 'preset %s sets the switch of %s twice' % (name, st[0]))
                elif st[0] != 'all' and (st[0] not in switches or switches[st[0]].kind != 'switch'):
                    errors.append(at + 'preset %s: %s=%s, but %s has no run-time switch (switchable: '
                                  '%s)' % (name, st[0], 'on' if st[1] else 'off', st[0], ' '.join(
                                      w.name for w in switches.values() if w.kind == 'switch')))
                starts[st[0]] = st[1]
                if st[0] == 'all' or st[0] in add:   # all=, or a start state of a mod already named (@extras)
                    continue
                t = st[0]
            m = t[1:] if t.startswith('-') else t
            if m == MODS_MENU:
                errors.append(at + 'preset %s: %s is added by the planner, do not name it' % (name, m))
            elif m not in mods:
                errors.append(at + 'preset %s: %r is not a mod' % (name, m))
            elif m in add or m in drop:
                errors.append(at + 'preset %s names %s twice' % (name, m))
            elif t.startswith('-'):
                if not mods[m].default:
                    errors.append(at + 'preset %s: -%s, but %s is not a default mod' % (name, m, m))
                drop.append(m)
            else:
                add.append(m)
        presets[name] = (add, drop, desc, starts)
    if errors:
        raise Fail('the presets (%s) are not valid:\n  ' % ', '.join(
            os.path.basename(f) for f in (public, own) if f) + '\n  '.join(errors))
    return presets


# old mod names: refused with a pointer to the new one (a silent alias would flip the meaning of --switch)
RENAMED = {'catch-up-off': ('enemy-catch-up', "its switch is ON for the original catch-up now, so the old "
                                              "--switch catch-up-off=on is --switch enemy-catch-up=off"),
           'debug-menu-styled': ('debug-menu', 'its look comes with the mod polished-look now (add --mod polished-look)'),
           'debug-menu-original': ('debug-menu', "Backflip's plain look, with every button on the screen and a working Back key")}


def renamed(name):
    if name in RENAMED:
        raise Fail("'%s' was renamed to '%s': %s" % ((name,) + RENAMED[name]))
