"""Desktop harness for the offline-achievements mod: runs the patched achievements.lua (and the game's own
class.lua and popup.lua) in Lua 5.1 (lupa) against mocks.lua and fake events in tests.lua.

Usage (a Python with lupa, tools/paths.py):
  python -I -B run_harness.py [PATCHED_LUA_DIR]
PATCHED_LUA_DIR: the patched scripts of a build (check-combos.sh passes one); without it the scripts with this mod alone.
class.lua and popup.lua are the game's unpatched ones.
Exit code: number of failed checks (0 = all passed)."""
import atexit, csv, os, pathlib, shutil, sys, tempfile

sys.path.insert(0, next(str(d / 'tools') for d in pathlib.Path(__file__).resolve().parents if (d / 'tools' / 'paths.py').is_file()))
import paths  # noqa: E402
paths.need('lupa', 'scripts', 'fonts')
from lupa.lua51 import LuaRuntime  # noqa: E402

here = os.path.dirname(os.path.abspath(__file__))
orig = paths.SCRIPTS
if len(sys.argv) > 1:
    src = sys.argv[1]
else:
    import aodd_tree
    src = tempfile.mkdtemp(prefix='achievements-')
    atexit.register(shutil.rmtree, src, ignore_errors=True)
    aodd_tree.lua_tree(src, ['offline-achievements'])

lua = LuaRuntime(unpack_returned_tuples=True)
run = lua.eval('function(src, name, modname) local f, err = loadstring(src, "=" .. name); '
               'if not f then error(err) end; return f(modname) end')


def load(path, modname=None):
    return run(open(path, 'rb').read(), os.path.basename(path), modname)


load(os.path.join(here, 'mocks.lua'))

# Glyph sets per language and style (styles.tsv in paths.FONTS, exported from the APK's
# localization/styles): LANG_GLYPHS[lang][style] = the characters that any list of the same font file has, UTF-8. The file is
# the limit, not the list of the one style: the engine keeps the letters by font file
glyphs, in_file = {}, {}
with open(os.path.join(paths.FONTS, 'styles.tsv'), encoding='utf-8') as f:
    rows = list(csv.reader(f, delimiter='\t'))[1:]
for row in rows:
    in_file[row[3]] = ''.join(sorted(set(in_file.get(row[3], '') + row[6])))
for row in rows:
    glyphs.setdefault(row[0], {})[row[1]] = in_file[row[3]]
glyphs['zh'] = glyphs.pop('zh-Hans')     # as engine.m_language says it on Android; zh-Hant never reaches a script
glyphs.pop('zh-Hant')
lua.globals().LANG_GLYPHS = lua.table_from({k: lua.table_from(v) for k, v in glyphs.items()})
lua.execute('engine.instance.m_language = "en"')
load(os.path.join(orig, 'class.lua'), 'common.class')
lua.execute('engine.instance.chunks.class = package.loaded["common.class"] or common.class')
load(os.path.join(src, 'achievements.lua'), 'achievements')
lua.execute('engine.instance.chunks.achievements = achievements')
load(os.path.join(orig, 'popup.lua'), 'menu.popup')
lua.execute('engine.instance.chunks.popup = menu.popup')
# The mod's hooks in the main menu: mainmenu.lua whole (Back key), and the trophy button block of
# mainmenuwindow.lua (from "-- Achievements Button" to "-- Unify the text heights"), run as
# TROPHY_BLOCK(window) with the file's header aliases
load(os.path.join(src, 'mainmenu.lua'), 'menu.mainmenu')
lua.execute('MAINMENU = menu.mainmenu')
mmw = open(os.path.join(src, 'mainmenuwindow.lua'), 'r', encoding='ascii').read()
block = mmw[mmw.index('    -- Achievements Button'):mmw.index('    -- Unify the text heights')]
lua.globals().TROPHY_BLOCK = run(
    'local engine = engine.instance; local chunks = engine.chunks; local util = chunks.util; '
    'local assets = chunks.assets; local pool = chunks.pool; '
    'return function(window)\n' + block + '\nend', 'mainmenuwindow.lua (trophy block)', None)
fails = load(os.path.join(here, 'tests.lua'))
menu = open(os.path.join(src, 'upgradeunitmenu.lua'), encoding='ascii').read()   # the hook of test 18: the window is there
made, hook = menu.find('self.m_main_window = game_window:spawn('), menu.find('chunks.achievements.upgradeScreenOpened(self.m_main_window)')
if not 0 < made < hook:
    print('FAIL upgradeunitmenu.lua: no upgradeScreenOpened call after the window is made')
    fails = (fails or 0) + 1
sys.exit(int(fails or 0))
