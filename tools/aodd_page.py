"""The Mods page catalogue and registry (build-tool side of the in-game Mods page; the Lua side is
tools/mk_mods_menu.py). One place for:
  - the catalogue patches/switches.conf: its fields, validation (load_switches) and page rows (page_rows);
  - the preset token @extras (extras) and the mods --add accepts (addons);
  - the registry of util.lua: the placeholder line the Lua core holds (REGISTRY_LINE), the rows of a build
    (registry_rows), their Lua text (registry_block), where a registry sits in util.lua (registry_span), writing it
    (write_registry) and its counts (page_counts).
Used by tools/aodd_mods.py (plan, list, conf-validate, mods-registry), tools/mk_mods_menu.py (REGISTRY_LINE), and
the harness of the Mods page (run_harness.py reads and writes registries with it). Stdlib only.
The content id hashes this file (and tools/aodd_apply.py, which it imports) in every build with the Mods page: the
registry text in util.lua comes from it (tools/aodd_id.py BUILD_TOOLS).
"""
import os, re

from aodd_apply import Fail  # noqa: F401  (the one refusal class of the aodd_* tools; aodd_page.Fail is it)


# ---- switches.conf (the in-game Mods page)

MODS_MENU = 'mods-menu'
SWITCH_EFFECTS = ('now', 'options', 'battle', 'endless', 'restart')
SWITCH_CHARS = set('ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789 ,.-:%+')   # Debug Font
TABS = ('BATTLE', 'MENUS', 'SOUND', 'FIXES')   # the page's tabs, in page order
# the right-column hint of a row whose mod is not in the build (switches.conf field needs)
NEEDS = {'full': 'Full patch', 'ipa': 'Needs iOS IPA', 'apk110': 'Needs 1.1.0 APK',
         'either': 'IPA or 1.1.0 APK', 'page': 'Needs page file', 'add': 'Needs a new APK', 'rebuild': 'Needs a new APK'}
# the small word beside a title: whose work a switch, an action or a build option is (switches.conf field origin); the
# page explains the words itself (mk_mods_menu.py). - = none: a fix
ORIGINS = {'hidden': 'HIDDEN', 'older': 'OLDER', 'ours': 'OURS', '-': ''}
NEEDS_MIXED = NEEDS['either']   # a variant group whose variants need different sources
TITLE_MAX, INFO_MAX = 24, 110


class Switch:
    """A line of the page catalogue (switches.conf): one mod. kind switch, action or fixed; key '' unless switch."""

    def __init__(self, name, tab, group, kind, start, key, effect, title, info, needs, origin='-', default=False, row=''):
        self.name, self.tab, self.group, self.kind, self.start = name, tab, group, kind, start
        self.key, self.effect, self.title, self.info, self.needs = key, effect, title, info, needs
        self.origin = origin     # a key of ORIGINS
        self.row = row           # the lines with one ROW (group field row:ROW) share one page row; group is '' then
        self.default = default   # a default mod of mods.conf (built into every build unless --no-mod)

    @property
    def page_title(self):
        return '%s: %s' % (self.group, self.title) if self.group else self.title


def load_switches(patches, mods):
    """Parse and validate patches/switches.conf, the Mods page catalogue (optional); return {name: Switch} in file
    (page) order. Every mod of mods.conf except mods-menu must have exactly one line."""
    conf = os.path.join(patches, 'switches.conf')
    if not os.path.isfile(conf):
        return {}
    errors, out = [], {}
    for n, line in enumerate(open(conf, encoding='utf-8'), 1):
        line = line.rstrip('\r\n')
        if not line.strip() or line.startswith('#'):
            continue
        f = line.split('|')
        if len(f) != 11:
            errors.append('switches.conf:%d: expected 11 fields name|tab|group|kind|start|key|effect|title|description|'
                          'needs|origin' % n)
            continue
        name, tab, group, kind, start, key, effect, title, info, needs, origin = f
        where = 'switches.conf:%d: %s' % (n, name)
        if name not in mods or name == MODS_MENU:
            errors.append('%s is not a mod' % where)
        if name in out:
            errors.append('%s listed twice' % where)
        if tab not in TABS:
            errors.append('%s: tab must be one of %s' % (where, ', '.join(TABS)))
        if kind not in ('switch', 'action', 'fixed'):
            errors.append('%s: kind must be switch, action or fixed' % where)
        if kind != 'fixed' and mods.get(name) is not None and mods[name].default:
            errors.append('%s: a default mod is a fix: kind fixed (no run-time switch)' % where)
        if kind == 'switch' and start not in ('on', 'off') or kind != 'switch' and start != '-':
            errors.append('%s: start must be on or off for a switch, - otherwise' % where)
        if kind == 'switch':
            if key == '-':
                key = 'aodd_mod_' + name.replace('-', '_')
            if not re.match(r'^aodd_[a-z0-9_]+$', key):
                errors.append('%s: bad save key %r' % (where, key))
        elif key != '-':
            errors.append('%s: key must be - for kind %s' % (where, kind))
        if kind == 'fixed' and effect != '-' or kind != 'fixed' and effect not in SWITCH_EFFECTS:
            errors.append('%s: effect must be one of %s (- for fixed)' % (where, ', '.join(SWITCH_EFFECTS)))
        if needs not in NEEDS:
            errors.append('%s: needs must be one of %s' % (where, ', '.join(NEEDS)))
        if origin not in ORIGINS:
            errors.append('%s: origin must be one of %s' % (where, ', '.join(ORIGINS)))
        if origin != '-' and mods.get(name) is not None and mods[name].default:
            errors.append('%s: a default mod is a fix: origin -' % where)
        row = group[4:] if group.startswith('row:') else ''
        group = '' if group == '-' or group.startswith('row:') else group
        w = Switch(name, tab, group, kind, start == 'on', key if kind == 'switch' else '',
                   effect if kind != 'fixed' else '', title, info, needs, origin,
                   mods[name].default if mods.get(name) is not None else False, row)
        for what, text, most in (('title', w.page_title, TITLE_MAX), ('group', group, TITLE_MAX),
                                 ('description', info, INFO_MAX)):
            if what != 'group' and not text.strip() or len(text) > most:
                errors.append('%s: %s empty or longer than %d characters' % (where, what, most))
            bad = sorted(set(text) - SWITCH_CHARS)
            if bad:
                errors.append('%s: %s has characters the Debug Font cannot draw: %s' % (where, what, ' '.join(bad)))
        out[name] = w
    if out:
        for m in mods:
            if m != MODS_MENU and m not in out:
                errors.append('switches.conf: mod %s of mods.conf has no line (the page lists every mod)' % m)
        groups = {}
        for w in out.values():
            if w.group:
                groups.setdefault(w.group, []).append(w)
        for g, ws in groups.items():
            if len(ws) < 2:
                errors.append('switches.conf: group %s has one line only' % g)
            if len({(w.tab, w.kind) for w in ws}) != 1:
                errors.append('switches.conf: the lines of group %s differ in tab or kind' % g)
            if len({w.key for w in ws}) != 1:
                errors.append('switches.conf: the lines of group %s need one save key' % g)
            if len({w.origin for w in ws}) != 1:
                errors.append('switches.conf: the lines of group %s need one origin' % g)
            for a in ws:   # every pair of variants (a build holds one of them)
                for b in ws:
                    if a.name < b.name and a.name in mods and b.name in mods and (
                            b.name not in mods[a.name].conflicts or a.name not in mods[b.name].conflicts):
                        errors.append('switches.conf: group %s: %s and %s must conflict in mods.conf (a build holds '
                                      'one variant)' % (g, a.name, b.name))
        shared = {}
        for w in out.values():
            if w.row:
                shared.setdefault(w.row, []).append(w)
        for row, ws in shared.items():
            if len(ws) < 2 or len({w.tab for w in ws}) != 1:
                errors.append('switches.conf: row:%s needs two lines or more, all in one tab' % row)
        owners = {}   # save key -> the groups or mods that use it: one owner per key across the file
        for w in out.values():
            if w.key:
                owners.setdefault(w.key, []).append(w.group or w.name)
        for key, who in owners.items():
            if len(set(who)) > 1:
                errors.append('switches.conf: save key %s is used by %s (one group or mod per key)'
                              % (key, ', '.join(sorted(set(who)))))
        # needs: full for switch and action lines (the full patch has them), page for a switch that shows a saved page
        # of Backflip's (not in the full patch, which needs no file but the APK); rebuild for the defaults and the
        # variants of a group with a default (every build holds one of them); ipa, apk110, either or add for the
        # other build options (a source file or --add)
        with_default = {w.group for w in out.values() if w.group and w.default}
        for w in out.values():
            want = ('full', 'page')[:2 if w.kind == 'switch' else 1] if w.kind != 'fixed' else ('rebuild',) if w.default or w.group in with_default \
                else ('ipa', 'apk110', 'either', 'add')
            if w.needs not in want:
                errors.append('switches.conf: %s: needs must be %s for a %s' % (
                    w.name, ' or '.join(want), w.kind if w.kind != 'fixed' else
                    'default' if w.default or w.group in with_default else 'build option'))
        if MODS_MENU not in mods or mods[MODS_MENU].default or mods[MODS_MENU].conflicts:
            errors.append('mods.conf needs the mod %s (off, no conflicts) for switches.conf' % MODS_MENU)
    if errors:
        raise Fail('patches/switches.conf is not valid:\n  ' + '\n  '.join(errors))
    return out


def page_rows(switches):
    """The page rows: [(group or name, [Switch, ...])] in page order (tabs, then catalogue order); a variant group
    is one row of all its lines, and so are the lines of one row:ROW."""
    rows, seen = [], {}
    for tab in TABS:
        for w in switches.values():
            if w.tab != tab:
                continue
            k = w.row and 'row:' + w.row or w.group or w.name
            if k in seen:
                seen[k].append(w)
            else:
                seen[k] = [w]
                rows.append((k, seen[k]))
    return rows


def extras(switches):
    """The mods of the preset token @extras: every switch and action line outside a variant group that needs no file
    besides the original APK."""
    return [w.name for w in switches.values() if w.kind in ('switch', 'action') and not w.group and w.needs == 'full']


def addons(mods, switches):
    """The mods --add accepts: build add-ons without a run-time switch of their own (file mods, skip-logos, msaa,
    free-coins, the Widescreen and Sound set variants), the variants of a group (debug menu) and the switches that need a
    file (the saved pages); not the defaults."""
    return [w.name for w in switches.values()
            if not mods[w.name].default and (w.kind == 'fixed' or w.group or w.needs != 'full')]


REGISTRY_LINE = 'local AODD_MODS = {} -- aodd mods-registry: filled by the build (tools/aodd_mods.py mods-registry)'


def lua_str(s):
    return '"%s"' % s.replace('\\', '\\\\').replace('"', '\\"')


def registry_rows(switches, sel, starts):
    """The page rows of a build as dicts (name, tab, state, key, start, effect, title, info, hint, origin), page order.
    sel: the mod names of the build; starts: {name: 'on'/'off'/'-'} the plan's switch start states. Hint of a
    fixed row: Always on for a default outside a variant group, else Set in the APK; of an absent row: what it needs.
    The lines of one row:ROW: the first one built in speaks, the last one when none is."""
    out = []
    for _, ws in page_rows(switches):
        key = next((w.key for w in ws if w.key), '')   # also without the switch: DEFAULTS forgets its choice too
        built = [w for w in ws if w.name in sel]
        if built:
            w = built[0]
            state = w.kind
            hint = ''
            if state == 'fixed':
                hint = 'Always on' if w.default and not w.group else 'Set in the APK'
            out.append(dict(name=w.name, tab=w.tab, state=state, key=key,
                            start=starts.get(w.name) == 'on', effect=w.effect, title=w.page_title, info=w.info,
                            hint=hint, origin=ORIGINS[w.origin]))
        else:
            w = ws[-1] if ws[0].row else ws[0]
            needs = {w.needs} if w.row else {x.needs for x in ws}
            out.append(dict(name=w.name, tab=w.tab, state='absent', key=key, start=False, effect='',
                            title=w.group or w.title, info=w.info,
                            hint=NEEDS[w.needs] if len(needs) == 1 else NEEDS_MIXED,
                            origin=ORIGINS[w.origin]))
    return out


REGISTRY_START = 'local AODD_MODS = { -- aodd mods-registry: written by the build (tools/aodd_mods.py mods-registry)'
REGISTRY_RE = re.compile(r'^' + re.escape(REGISTRY_START) + r'\n.*?^\}\n', re.M | re.S)
ROW_FIELDS = ('name', 'tab', 'state', 'key', 'start', 'effect', 'title', 'info', 'hint', 'origin')


def registry_block(rows, cid, version):
    """The registry as the build writes it over REGISTRY_LINE: the content id, the version and one Lua table per row, ending in a
    newline."""
    def val(v):
        return ('true' if v else 'false') if isinstance(v, bool) else lua_str(v)
    entries = ['    {%s},' % ', '.join('%s = %s' % (k, val(x[k])) for k in ROW_FIELDS) for x in rows]
    return '%s\n    build = %s,\n    version = %s,\n' % (REGISTRY_START, lua_str(cid), lua_str(version)) + '\n'.join(entries) + '\n}\n'


def registry_span(text):
    """(start, end) of the registry in a util.lua text: the placeholder line or a block the build wrote (newline
    included); None when there is none."""
    i = text.find(REGISTRY_LINE + '\n')
    if i >= 0:
        return i, i + len(REGISTRY_LINE) + 1
    m = REGISTRY_RE.search(text)
    return (m.start(), m.end()) if m else None


def write_registry(util_lua, rows, cid, version):
    """Write the registry over the placeholder line of a patched util.lua (atomic: .part, then replace)."""
    with open(util_lua, 'rb') as f:
        text = f.read().decode('latin-1')
    if text.count(REGISTRY_LINE + '\n') != 1:
        raise Fail('%s: the mods-menu registry line is not there exactly once' % util_lua.replace('\\', '/'))
    text = text.replace(REGISTRY_LINE + '\n', registry_block(rows, cid, version))
    with open(util_lua + '.part', 'wb') as f:
        f.write(text.encode('latin-1'))
    os.replace(util_lua + '.part', util_lua)


def page_counts(rows):
    """{rows, switch, action, fixed, absent, first}: the counts of a build's page and the tab it opens on (the first
    tab with a switch or an action, else FIXES)."""
    out = {'rows': len(rows)}
    for s in ('switch', 'action', 'fixed', 'absent'):
        out[s] = sum(1 for x in rows if x['state'] == s)
    out['first'] = next((t for t in TABS for x in rows if x['tab'] == t and x['state'] in ('switch', 'action')), TABS[-1])
    return out
