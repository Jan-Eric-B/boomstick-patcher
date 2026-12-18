"""conf-validate on the live configuration and on mutated copies.

  python -I test_conf_validate.py

Runs `tools/aodd_mods.py conf-validate` on the live patches/ (must pass), then on copies with one mutation each
(every one must fail with one clear message, no traceback):
  C2  the conflict between the two variants of a group removed on both sides (mods.conf stays symmetric): Sound
      set and Widescreen; a catalogue without any group (was a NameError)
  M2  a preset start state for a mod without a run-time switch; a start state in a preset without the Mods page;
      two different switches on one save key
  Save keys: the names under which the switches and our own values stand in the players' saves,
      written out here by hand. A changed key would set everyone's switch back to its start state and lose the
      achievements, the 2011 score and the chosen speed: a new switch needs a new line here, an old line stays.
  Origin words: an unknown word, a word on a fix, two words in one group; the words reach the registry
  One row for two mods: the Mods page has one row about the Privacy button, true in every build
Copies only patches/ and tools/ into a temp folder (never the signing key), removed in `finally`.
Env AODD_TEST_TOOLS=DIR: run the tools of DIR instead (e.g. a backup, to see the cases fail).
No phone, no game file.
"""
import os, re, shutil, subprocess, sys, tempfile

PT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS = os.path.abspath(os.environ.get('AODD_TEST_TOOLS') or os.path.join(PT, 'tools'))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools'))
import paths  # noqa: E402
from paths import TEST_BUILD, TEST_BUILD_ARGS  # noqa: E402
results = []
SAVE_KEYS = {   # switch: its key in the save
    'arsenal': 'aodd_mod_arsenal', 'battle-gold': 'aodd_mod_battle_gold', 'cut-sounds': 'aodd_mod_cut_sounds',
    'damage-numbers': 'aodd_mod_damage_numbers', 'debug-menu': 'aodd_mod_debug_menu', 'downgrade': 'aodd_mod_downgrade',
    'endless-2011': 'aodd_endless_2011', 'endless-roster': 'aodd_mod_endless_roster', 'enemy-catch-up': 'aodd_mod_enemy_catch_up',
    'fast-forward': 'aodd_mod_fast_forward', 'flying-books': 'aodd_mod_flying_books', 'leaderboards': 'aodd_mod_leaderboards',
    'offline-achievements': 'aodd_mod_offline_achievements', 'offline-legal': 'aodd_mod_offline_legal',
    'original-lettering': 'aodd_mod_original_lettering', 'polished-look': 'aodd_mod_polished_look',
    'privacy-button': 'aodd_mod_privacy_button', 'restart-button': 'aodd_mod_restart_button', 'tablet-hud': 'aodd_mod_tablet_hud',
    'trailer-look': 'aodd_mod_trailer_look'}
MODS = (    # names a player's build command or script may use: one that goes or changes is a new MAJOR version
    'android110-audio android110-audio-faded arsenal aspect aspect-16x9 aspect-hybrid audio-44k battle-gold boss-music '
    'cut-sounds damage-numbers debug-menu demo-start downgrade endless-2011 endless-roster enemy-catch-up fast-forward '
    'flying-books fmod-64ch font-kerning free-coins hide-buy-coins hide-dead-links hide-restore-purchases ios-audio '
    'ios-audio-faded ios-intro-video leaderboards legal-capitals loading-bars mods-menu msaa native-backgrounds '
    'no-free-coins-ad no-iap-warning no-rating-prompt offline-achievements offline-legal old-sounds original-lettering '
    'page-back polished-look privacy-button restart-button skip-logos tablet-hud text-fit text-fixes touch-first tower-top '
    'trailer-look video-black-bars'
)
PRESETS = 'fixes full recommended'
OTHER_KEYS = ('aodd_ach_', 'aodd_speed', 'aodd_endless_2011_score', 'aodd_max_won_wave', 'aodd_demo_unlocks')


def check(name, ok, detail=''):
    results.append(ok)
    print('%s  %s%s' % ('PASS' if ok else 'FAIL', name, ('  (' + detail + ')') if detail else ''))


def validate(pt):
    return subprocess.run([sys.executable, '-I', os.path.join(pt, 'tools', 'aodd_mods.py'), 'conf-validate',
                           os.path.join(pt, 'patches')], capture_output=True, text=True)


def edit(path, fn):
    text = open(path, encoding='utf-8').read()
    new = fn(text)
    assert new != text, 'mutation changed nothing in %s' % path
    open(path, 'w', encoding='utf-8', newline='\n').write(new)


def drop_conflict(a, b):
    """mods.conf with the conflict a-b removed on both sides."""
    def fn(text):
        out = []
        for line in text.split('\n'):
            f = line.split('|')
            if len(f) == 4 and f[0] in (a, b):
                other = b if f[0] == a else a
                c = [x for x in f[2].split(',') if x != other]
                f[2] = ','.join(c) or '-'
                line = '|'.join(f)
            out.append(line)
        return '\n'.join(out)
    return fn


def group_variants(pt, group):
    names = []
    for line in open(os.path.join(pt, 'patches', 'switches.conf'), encoding='utf-8'):
        f = line.rstrip('\n').split('|')
        if len(f) == 11 and not line.startswith('#') and f[2] == group:
            names.append(f[0])
    return names


def mutate(tmp, tag, path, fn):
    d = os.path.join(tmp, tag)
    os.makedirs(d)
    shutil.copy(os.path.join(PT, 'VERSION'), d)
    shutil.copytree(os.path.join(PT, 'patches'), os.path.join(d, 'patches'))
    shutil.copytree(TOOLS, os.path.join(d, 'tools'), ignore=shutil.ignore_patterns('__pycache__'))
    edit(os.path.join(d, 'patches', path), fn)
    return d


def refused(name, r, *want):
    msgs = [l for l in r.stderr.splitlines() if any(w in l for w in want)]
    check(name, r.returncode != 0 and 'Traceback' not in r.stderr and len(msgs) == 1,
          'exit %d, %d matching lines%s' % (r.returncode, len(msgs), ', traceback' if 'Traceback' in r.stderr else ''))


def mod_names():
    """The names of the mods and of the public presets."""
    for what, want, f in (('mods', MODS, 'mods.conf'), ('presets', PRESETS, 'presets.conf')):
        got = {l.split('|')[0] for l in open(os.path.join(PT, 'patches', f), encoding='utf-8') if l.strip() and not l.startswith('#')}
        check('names: the %s are those of the list here' % what, got == set(want.split()), ' '.join(sorted(got ^ set(want.split()))))


def save_keys(tmp):
    """The keys of the test build (tools/paths.py): its page registry and its scripts."""
    plan, tree = os.path.join(tmp, 'keys.tsv'), os.path.join(tmp, 'keys')
    tool = [sys.executable, '-I', '-B', os.path.join(TOOLS, 'aodd_mods.py')]
    patches = os.path.join(PT, 'patches')
    with open(plan, 'w', encoding='utf-8', newline='\n') as f:
        f.write(subprocess.run(tool + ['plan', patches] + TEST_BUILD_ARGS, capture_output=True, text=True, check=True).stdout)
    subprocess.run([sys.executable, '-I', '-B', os.path.join(TOOLS, 'aodd_tree.py'), 'lua-tree', tree, '--plan'] + TEST_BUILD_ARGS,
                   capture_output=True, check=True)
    subprocess.run(tool + ['mods-registry', patches, plan, os.path.join(tree, 'util.lua')], capture_output=True, check=True)
    scripts = {n: open(os.path.join(tree, n), encoding='latin-1').read() for n in sorted(os.listdir(tree)) if n.endswith('.lua')}
    keys = dict(re.findall(r'^    \{name = "([^"]+)", .*?state = "switch", key = "([^"]+)"', scripts['util.lua'], re.M))
    check('save keys: every switch keeps its key', keys == SAVE_KEYS, ' '.join(sorted(a + '=' + b for a, b in set(keys.items()) ^ set(SAVE_KEYS.items()))))
    lost = [k for k in OTHER_KEYS if not any('"%s"' % k in t for t in scripts.values())]
    check('save keys: our other values keep their names', not lost, ' '.join(lost))


def privacy_row():
    """One row about the Privacy button of the main menu, which says what this build does with it."""
    sys.path.insert(0, TOOLS)
    import aodd_mods
    import aodd_page
    patches = os.path.join(PT, 'patches')
    switches = aodd_page.load_switches(patches, aodd_mods.load(patches))
    key = 'aodd_mod_privacy_button'   # in every build: DEFAULTS also forgets the choice for a switch this build lacks
    hidden, switch = ('No Privacy button', 'fixed', key), ('Privacy button', 'switch', key)
    for what, args, want in (
            ('hidden for good', dict(preset='fixes'), hidden), ('full', dict(preset='full'), hidden),
            ('both mods', TEST_BUILD, switch), ('the switch alone', dict(no_defaults=True, want=['privacy-button'], roles=TEST_BUILD['roles']), switch),
            ('neither', dict(unwant=['hide-dead-links']), ('No Privacy button', 'absent', key))):
        r = aodd_mods.plan(patches, **args)
        rows = aodd_page.registry_rows(switches, [m.name for m in r.sel], dict(r.switches))
        got = [(x['title'], x['state'], x['key']) for x in rows if x['name'] in ('privacy-button', 'hide-dead-links')]
        check('one Privacy row, %s' % what, got == [want] and len(rows) == len(aodd_page.page_rows(switches)), str(got))


def origins(tmp):
    """The field origin: what is refused, and the words in the registry, also of a mod that is not in the build."""
    for tag, name, word, want in (('unknown', 'arsenal', 'new', 'origin must be one of'), ('fix', 'boss-music', 'ours', 'is a fix: origin -'),
                                  ('group', 'ios-audio', 'ours', 'group Sound set need one origin')):
        d = mutate(tmp, 'w9-' + tag, 'switches.conf',
                   lambda t: re.sub(r'^(%s\|.*\|)[^|\n]*$' % name, r'\g<1>' + word, t, flags=re.M))
        refused('%s: origin %s on %s is refused' % (tag, word, name), validate(d), want)
    sys.path.insert(0, TOOLS)
    import aodd_mods
    import aodd_page
    patches = os.path.join(PT, 'patches')
    switches = aodd_page.load_switches(patches, aodd_mods.load(patches))
    want = {'restart-button': 'HIDDEN', 'endless-2011': 'OLDER', 'fast-forward': 'OURS', 'boss-music': '', 'privacy-button': '',
            'ios-audio': 'OLDER', 'msaa': 'OURS'}
    for preset in ('fixes', 'full'):
        r = aodd_mods.plan(patches, preset=preset)
        rows = {x['name']: x['origin'] for x in aodd_page.registry_rows(switches, [m.name for m in r.sel], dict(r.switches))}
        check('%s: the words in the registry' % preset, all(rows.get(n, '') == w for n, w in want.items()), str({n: rows.get(n) for n in want}))


def registry_keys():
    """Every build's registry names the save key of every switch, also of one it does not have (the button DEFAULTS)."""
    sys.path.insert(0, TOOLS)
    import aodd_mods
    import aodd_page
    patches = os.path.join(PT, 'patches')
    switches = aodd_page.load_switches(patches, aodd_mods.load(patches))
    for what, args in (('fixes', dict(preset='fixes')), ('recommended', dict(preset='recommended')), ('test build', TEST_BUILD)):
        r = aodd_mods.plan(patches, **args)
        rows = aodd_page.registry_rows(switches, [m.name for m in r.sel], dict(r.switches))
        keys = {x['key'] for x in rows} - {''}
        check('%s: the registry holds the keys of all switches and no other' % what, keys == set(SAVE_KEYS.values()),
              ' '.join(sorted(keys ^ set(SAVE_KEYS.values()))))


def own_presets(tmp):
    """The key presets of local.conf: your own file of presets, with the rules of presets.conf."""
    def case(tag, text, name='mine.conf', encoding='utf-8'):
        d = mutate(tmp, 'own-' + tag, 'presets.conf', lambda t: '# ' + tag + '\n' + t)
        with open(os.path.join(d, 'local.conf'), 'w', encoding='utf-8') as f:
            f.write('presets=%s\n' % name)
        with open(os.path.join(d, 'mine.conf'), 'w', encoding=encoding) as f:
            f.write(text)
        return d

    def plan_id(d, preset):
        r = subprocess.run([sys.executable, '-I', '-B', os.path.join(d, 'tools', 'aodd_mods.py'), 'plan', os.path.join(d, 'patches'),
                            '--preset', preset], capture_output=True, text=True)
        return next((l for l in r.stdout.splitlines() if l.startswith('id\t')), r.stderr)
    with open(os.path.join(PT, 'patches', 'presets.conf'), encoding='utf-8') as f:
        full = next(l.split('|')[1] for l in f if l.startswith('full|'))
    d = case('good', '# mine\nmine|%s|As full\n' % full)
    check('own presets: planned like a public one, the name is not in the id',
          validate(d).returncode == 0 and plan_id(d, 'mine') == plan_id(d, 'full') != '', validate(d).stderr + plan_id(d, 'mine'))
    d = case('bom', 'mine|%s|As full, für mich\n' % full, encoding='utf-8-sig')      # as the editor of Windows can save it
    check('own presets: a byte order mark at the start is fine', validate(d).returncode == 0 and plan_id(d, 'mine') == plan_id(d, 'full'),
          validate(d).stderr)
    refused('own presets: another encoding is named', validate(case('ansi', 'mine|%s|As full, für mich\n' % full, encoding='cp1252')),
            'the presets file is not UTF-8, save it as UTF-8: mine.conf')
    refused('own presets: a name of presets.conf is refused', validate(case('twice', 'full||x\n')), 'mine.conf:1: preset full listed twice')
    refused('own presets: the same rules', validate(case('bad', '\nmine|no-such-mod|x\n')), "mine.conf:2: preset mine: 'no-such-mod' is not a mod")
    refused('own presets: a file that is not there', validate(case('gone', '', 'gone.conf')), 'the presets file of local.conf is not there')


def main():
    tmp = tempfile.mkdtemp(prefix='aodd-conf-')
    try:
        base = os.path.join(tmp, 'live')
        os.makedirs(base)
        shutil.copy(os.path.join(PT, 'VERSION'), base)
        shutil.copytree(os.path.join(PT, 'patches'), os.path.join(base, 'patches'))
        shutil.copytree(TOOLS, os.path.join(base, 'tools'), ignore=shutil.ignore_patterns('__pycache__'))
        r = validate(base)
        check('the live configuration passes conf-validate', r.returncode == 0, r.stderr.strip()[-200:])
        mod_names()
        if paths.have('scripts'):
            save_keys(tmp)
        else:
            paths.left_out('save keys of the test build', 'scripts')
        privacy_row()
        registry_keys()
        origins(tmp)
        own_presets(tmp)
        d = mutate(tmp, 'w11-tab', 'switches.conf', lambda t: re.sub(r'^hide-dead-links\|MENUS', 'hide-dead-links|FIXES', t, flags=re.M))
        refused('the two lines of one row in different tabs are refused', validate(d), 'row:privacy')
        # C2: every variant group, checked on its own
        for group in ('Sound set', 'Widescreen'):
            names = group_variants(base, group)
            if len(names) < 2:
                check('C2 group %s has two variants in switches.conf' % group, False, ' '.join(names))
                continue
            a, b = names[0], names[1]
            d = mutate(tmp, 'c2-' + group.replace(' ', '-'), 'mods.conf', drop_conflict(a, b))
            refused('C2 %s: %s and %s no longer conflict, refused once' % (group, a, b), validate(d),
                    '%s and %s must conflict' % (a, b), '%s and %s must conflict' % (b, a))
        d = mutate(tmp, 'c2-nogroup', 'switches.conf', lambda t: '\n'.join(
            '|'.join(f[:2] + ['-'] + f[3:]) if len(f) == 11 and not l.startswith('#') else l
            for l in t.split('\n') for f in [l.split('|')]))
        r = validate(d)
        check('C2 a catalogue without groups gives messages, no traceback',
              r.returncode != 0 and 'Traceback' not in r.stderr and 'not valid' in r.stderr,
              r.stderr.strip().splitlines()[-1] if r.stderr.strip() else 'exit 0')
        # M2: preset start states
        d = mutate(tmp, 'm2-start', 'presets.conf', lambda t: re.sub(r'^(full\|[^|]*)', r'\1 msaa=on', t, flags=re.M))
        refused('M2 a start state for msaa (no run-time switch) in preset full is refused', validate(d),
                'msaa=on, but msaa has no run-time switch')
        d = mutate(tmp, 'm2-nopage', 'presets.conf', lambda t: re.sub(r'^(full\|[^|]*)', r'\1 -mods-menu', t, flags=re.M))
        refused('M2 a preset cannot drop the Mods page', validate(d), 'mods-menu is added by the planner')
        d = mutate(tmp, 'm2-alias', 'presets.conf', lambda t: t.rstrip('\n') + '\nother|=fixes|An alias\n')
        refused('M2 a preset cannot be an alias', validate(d), "'=fixes' is not a mod")
        # M2: one save key per group or mod across the file
        d = mutate(tmp, 'm2-key', 'switches.conf', lambda t: re.sub(r'^(offline-legal\|(?:[^|]*\|){4})[^|]*', r'\1aodd_mod_arsenal',
                                                                     t, flags=re.M))
        refused('M2 offline-legal on the save key of arsenal is refused', validate(d), 'save key aodd_mod_arsenal is used by')
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    check('temp folder removed', not os.path.exists(tmp))
    print('\n%d of %d passed' % (sum(results), len(results)))
    return 0 if all(results) else 1


if __name__ == '__main__':
    sys.exit(main())
