#!/usr/bin/env python3
"""Where the tests, the harnesses of the mods and the generators find what they work with. The one place that knows it.

Not in the patcher, because it belongs to the game or to this PC: it lies in work/ beside patches/, which git ignores.

  constant  what                                                                    where, and what makes it
  SCRIPTS   the Lua scripts of 1.1.1 under their short names, with manifest.db      work/scripts: tools/dev_setup.py, from your own APK
  DECODE    the apktool decode of the original 1.1.1 APK                            work/decode: the same
  ENGINE    function-map/lua-bindings.tsv (BINDINGS), asset-export/index.tsv (INDEX)
            and asset-export/fonts/ with styles.tsv and the five fonts (FONTS)      the key engine of local.conf, else work/engine:
                                                                                    dev_setup.py makes the fonts, nothing the tables
  -         a Python environment with lupa, for the Lua 5.1 checks (lua_python)     work/.venv, else this Python

  need('scripts', 'lupa')   at the start of a test: when one of them is missing, say so and exit with SKIP (77). check-all.sh
                            counts and shows it. The names: NEEDS
  have('decode')            True when it is there, for a test that can do a part without it; say what is left out with
  left_out(what, need)      one line "skip: ...", which check-all.sh shows and counts too
  use('mods-menu/harness')  puts folders of the mods' harnesses on sys.path; harness(name) is the path of one
  TEST_BUILD       planner arguments (aodd_mods.plan) of a build with every script mod that can be together: the preset
                   recommended, the two stored pages and msaa. The pages are a stand-in: the planner only asks whether
                   the file is there, so no file of yours is needed.
  test_build(...)  the same with more arguments, lists joined (add=, want=, unwant=, switch=)
  TEST_BUILD_ARGS  the same for the command line of aodd_mods.py plan

Importing it puts tools/ and tests/ on sys.path. For the shell scripts (always with python -I -B):
  paths.py sh           the folders and the Python with lupa as variables, for eval
  paths.py test-build   TEST_BUILD_ARGS, one a line
  paths.py need NAME... need()
  paths.py help         how to get what the skipped checks need
"""
import importlib.util, os, shlex, shutil, sys

sys.dont_write_bytecode = True
TOOLS = os.path.dirname(os.path.abspath(__file__))
PATCHER = os.path.dirname(TOOLS)
TESTS = os.path.join(PATCHER, 'tests')
PATCHES = os.path.join(PATCHER, 'patches')
sys.path[:0] = [TOOLS, TESTS]
from aodd_conf import Fail, local_conf  # noqa: E402

try:
    CONF = local_conf(PATCHER)
except Fail as e:
    sys.exit(str(e))
WORK = os.path.join(PATCHER, 'work')
SCRIPTS, DECODE, VENV = (os.path.join(WORK, d) for d in ('scripts', 'decode', '.venv'))
ENGINE = CONF.get('engine') or os.path.join(WORK, 'engine')
if 'engine' in CONF and not os.path.isdir(ENGINE):      # a wrong path must not look like a missing one
    sys.exit('local.conf: the folder of the key engine is not there')
BINDINGS = os.path.join(ENGINE, 'function-map', 'lua-bindings.tsv')
INDEX = os.path.join(ENGINE, 'asset-export', 'index.tsv')
FONTS = os.path.join(ENGINE, 'asset-export', 'fonts')
HARNESSES = os.path.join(TESTS, 'mods')


def there(*files):
    return lambda: all(f and os.path.exists(f) for f in files)


SETUP = 'python -I -B tools/dev_setup.py YOUR.apk'
NEEDS = {     # name: (what a skipped check says, is it there, how to get it)
    'lupa': ('a Python with lupa', lambda: importlib.util.find_spec('lupa') is not None,
             'an environment in work/.venv, with Python 3.11 (tests/requirements.txt has the two commands)'),
    'scripts': ('the scripts of the game', there(os.path.join(SCRIPTS, 'chunks.lua'), os.path.join(SCRIPTS, 'manifest.db')), SETUP),
    'decode': ('the decode of the original APK', there(os.path.join(DECODE, 'assets')), SETUP),
    'fonts': ('the fonts of the game', there(os.path.join(FONTS, 'styles.tsv')), SETUP),
    'apk': ('the original APK', there(CONF.get('apk111')), 'apk111=YOUR.apk in local.conf (%s writes it)' % SETUP),
    'bindings': ('the engine tables', there(BINDINGS), 'read out of the game by hand, not shared; the key engine names their folder'),
    'index': ('the list of the game\'s files', there(INDEX), 'as the engine tables'),
    'pages': ('your saved copies of the two Backflip pages', there(CONF.get('legal-page'), CONF.get('privacy-page')),
              'the keys legal-page and privacy-page in local.conf'),
    'patch': ('GNU patch', lambda: shutil.which('patch') is not None, 'a command patch on PATH (Git Bash has it)'),
    'bash': ('bash', lambda: shutil.which('bash') is not None, 'a command bash on PATH'),
}
SKIP = 77


def have(*names):
    return all(NEEDS[n][1]() for n in names)


def missing(*names):
    return ', '.join(NEEDS[n][0] for n in names if not have(n))


def need(*names):
    if not have(*names):
        print('skip: needs ' + missing(*names), flush=True)
        sys.exit(SKIP)


def left_out(what, why):
    """One part of a test that cannot run; why: a name of NEEDS, or words."""
    print('skip: %s (needs %s)' % (what, NEEDS[why][0] if why in NEEDS else why), flush=True)


def harness(name):
    """The folder of a mod's harness."""
    return os.path.join(HARNESSES, *name.split('/'))


def use(*names):
    sys.path[:0] = [harness(n) for n in names]


def lua_python():
    """The Python that runs the Lua checks."""
    for sub in (('Scripts', 'python.exe'), ('bin', 'python')):
        if os.path.isfile(os.path.join(VENV, *sub)):
            return os.path.join(VENV, *sub)
    return sys.executable


STAND_IN = os.path.abspath(__file__).replace('\\', '/')
TEST_BUILD = dict(preset='recommended', add=['offline-legal', 'privacy-button', 'msaa'],
                  roles=[('legal-page', STAND_IN), ('privacy-page', STAND_IN)])
TEST_BUILD_ARGS = (['--preset', TEST_BUILD['preset']] + [x for m in TEST_BUILD['add'] for x in ('--add', m)]
                   + [x for role, f in TEST_BUILD['roles'] for x in ('--src', role, f)])


def test_build(**more):
    return dict(TEST_BUILD, **{k: list(TEST_BUILD.get(k, [])) + list(v) for k, v in more.items()})


def main(argv):
    sys.stdout.reconfigure(newline='\n')
    if argv == ['test-build']:
        print('\n'.join(TEST_BUILD_ARGS))
    elif argv == ['sh']:
        names = dict(PATCHER=PATCHER, TOOLS=TOOLS, TESTS=TESTS, PATCHES=PATCHES, HARNESSES=HARNESSES, SCRIPTS=SCRIPTS, PY=lua_python())
        print('\n'.join('%s=%s' % (k, shlex.quote(v.replace('\\', '/'))) for k, v in names.items()))
    elif argv[:1] == ['need']:
        need(*argv[1:])
    elif argv == ['help']:
        for what, is_there, how in NEEDS.values():
            if not is_there():
                print('%s: %s' % (what, how))
    else:
        sys.exit(__doc__)


if __name__ == '__main__':
    main(sys.argv[1:])
