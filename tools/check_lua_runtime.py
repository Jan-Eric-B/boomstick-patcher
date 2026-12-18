#!/usr/bin/env python3
"""Run-time traps in mod Lua that compile fine but fail on the device (stdlib only).

Usage: check_lua_runtime.py ORIG_DIR PATCHED_DIR
  ORIG_DIR     the pristine scripts under their short names (the decode's own copies)
  PATCHED_DIR  the same scripts after the Lua mods (only *.lua files present in both are compared)
  chunks.lua (the game's load order) must be in PATCHED_DIR or ORIG_DIR: the build drivers copy the decode's own
  into ORIG_DIR. Nothing outside the two folders is read, so the checker works in any copy of the patcher.
Exit 0 when no added line hits a trap, 1 otherwise (one FAIL line per finding), 2 when chunks.lua is in neither
folder.

Only the lines a mod ADDED are checked (difflib against the original): Backflip's own code is proven by the
game itself, including dead code that is never reached. A Lua error inside a callback from C++ ends that
callback silently on Android (Lua print and errors go nowhere), so these bugs show only as missing behaviour.
Comments (-- and --[[ ]]) and string contents are blanked before any rule looks at a line.

Traps (the first two found on a phone):
  alias   a module-header alias `local X = chunks.Y` used by an added line, where chunks.lua does not load Y
          before the file itself. The header runs when chunks.lua requires the file; if chunks.Y is assigned
          later, X stays nil for good. baseunit.lua (chunks.lua:25) has `local load = chunks.load` (chunks.lua:39),
          so it is nil ("attempt to index upvalue 'load' (a nil value)"): damage-numbers called load.getHeight
          there, which cut LuaBaseUnit:onTakeDamage short, so LuaAshUnit never reached updateHealthBars (Ash's
          HUD bar stayed full). The order is read from chunks.lua (PATCHED_DIR's, else ORIG_DIR's). A file chunks.lua does not load (engine,
          constants) or loads early (class.lua, required by engine.lua before chunks.lua) gets no safe alias.
          The load order is the rule, not whether the original file uses the alias (infowindow.lua's
          `globals`, used by Backflip only in a commented-out block, is safe: chunks.lua:18 before :53).
  binding an engine member that the Lua bindings of 1.1.1 do not expose. MainGame.createEffect: "attempted to
          access non-readable property 'MainGame.createEffect'" (util.createEffect is Backflip's dead code:
          createDustEffect returns before it). The removed mod fx called it for the Super Boomstick blast, which ended
          onWeaponFired before the BOOM! cloud. No route plays a .pyro file in 1.1.1: a weapon's on_fire_effect
          is inert too (game::PartWeapon::spawnOnFireEffect, Ghidra 0x00116400, is compiled empty); draw
          particles with ParticleSystem (Backflip's red circles, util.createBloodEffect).
  callback a call into mod code (a name starting with aodd, except the switch read aodd_mod_on) that a mod adds
          inside a hook (a Backflip function run from C++ or from a game action, HOOKS below) and that is not
          inside the parentheses of a pcall, an xpcall or aodd_try (tools/aodd_try.py). A decoration must not be able to end Backflip's
          function early (the two bugs above): call it as aodd_try(mod, fn, args). The list is explicit on
          purpose: "every aodd call in any original function" gives about 40 findings in the Mods core
          (menu windows), which runs once per screen and is not a game callback.
  text    an assignment `X.text = ...` whose right-hand side is, at its top level (not inside a call's
          parentheses), tostring(...), a string literal ("", '', [[ ]]), a number or a concatenation (..).
          Text.text takes an lstring only: libgame 1.1.1 binds it as Text::setText(engine::localization::lstring
          const&) (read in the engine; only the 2011 Label, which no mod uses, takes a
          std::string), so a Lua string or number raises a Lua error. battle-gold set `gold_label.text =
          tostring(gold)` in LuaMainGameWindow:created(); the error ended created() silently, so the enemy
          progress bar, the necro icon and the blood overlay were never made. Write `local t = lstring("stat");
          t:arg(1, value); X.text = t` ("stat" is "%1" in all ten languages), as Backflip's own counters do. Any
          function, not only hooks; `X.text = s or ""` fails too (Backflip's util.createButtonWithTextAndTexture
          has that fallback, but only added lines are checked).
"""
import difflib, os, re, sys

ALIAS_RE = re.compile(r'^local\s+(\w+)\s*=\s*(?:engine\.instance\.)?chunks\.(\w+)\s*(?:--.*)?$')
REQUIRE_RE = re.compile(r'^\s*chunks\.(\w+)\s*=\s*require\s*\(\s*["\']([\w.]+)["\']\s*\)')
# files whose header runs before chunks.lua fills the table: engine.lua:3 requires common.class before it
# requires chunks (engine.lua:84); chunks.lua:20 only gets the cached module
LOADED_BEFORE_CHUNKS = {'class.lua'}

UNBOUND = [  # (regex on an added line, message)
    (re.compile(r'(?<![\w.])createEffect\s*\(|[.:]createEffect\s*\('),
     "calls createEffect: MainGame.createEffect is not bound in 1.1.1 (non-readable property on the device); "
     "and on_fire_effect is inert too; draw particles with ParticleSystem as util.createBloodEffect does"),
]

# Hooks: Backflip functions run from C++ or from a game action, in which mod code must go through pcall.
UNIT_CALLBACK_RE = re.compile(r'[:.](onTakeDamage|onDeath|onWeaponFired|onKnockedBack)$')  # any file: C++ unit callbacks
ALL_ORIGINAL = '*'  # every function the original file defines (achievements.lua: the entry points and their helpers)
HOOKS = {
    'maingame.lua': {'LuaMainGame:created', 'LuaMainGame:gameOver', 'LuaMainGame:onCastSpell',
                     'LuaMainGame:castCurrentSpell'},
    'maingamewindow.lua': {'LuaMainGameWindow:created', 'LuaMainGameWindow:gameOver',
                           'LuaMainGameWindow:delayedGameOver', 'LuaMainGameWindow:showHidePauseWindow',
                           'LuaMainGameWindow:castCurrentSpell'},
    'pit.lua': {'LuaPit:throwIntoPit'},
    'load.lua': {'playNextSpawnSound'},
    'achievements.lua': ALL_ORIGINAL,  # unitDied, waveEnded, goldChanged, ... and pushAchievementData
}
FUNC_RE = re.compile(r'^(?:local\s+)?function\s+([\w.:]+)')
MOD_CALL_RE = re.compile(r'(?<![\w])(aodd\w*)\s*\(')
PCALL_RE = re.compile(r'(?<![\w.:])(?:x?pcall|aodd_try)\s*\(')   # aodd_try: the safe call of the mods (aodd_try.py)
LONG_BRACKET_RE = re.compile(r'\[(=*)\[')
TEXT_SET_RE = re.compile(r'(?<=[\w\])])\.text\s*=(?!=)')  # X.text = (not ==), on the blanked code line
TOSTRING_RE = re.compile(r'(?<![\w.:])tostring\s*\(')
NUMBER_RE = re.compile(r'(?<![\w.])\.?\d')


def _blank(s):
    return re.sub(r'[^\n]', ' ', s)


def code_lines(lines):
    """The lines with comments (--, --[[ ]], --[==[ ]==]) and string contents (quoted and [[ ]]) blanked to
    spaces; line count and columns stay."""
    text, out, i = '\n'.join(lines), [], 0
    n = len(text)
    while i < n:
        c = text[i]
        if c == '-' and text.startswith('--', i):
            m = LONG_BRACKET_RE.match(text, i + 2)
            if m:
                j = text.find(']' + m.group(1) + ']', m.end())
                j = n if j < 0 else j + len(m.group(1)) + 2
            else:
                j = text.find('\n', i)
                j = n if j < 0 else j
            out.append(_blank(text[i:j]))
            i = j
        elif c in '"\'':
            j = i + 1
            while j < n and text[j] not in (c, '\n'):
                j += 2 if text[j] == '\\' else 1
            closed = j < n and text[j] == c
            out.append(c + _blank(text[i + 1:j]) + (c if closed else ''))
            i = j + 1 if closed else j
        elif c == '[' and LONG_BRACKET_RE.match(text, i):
            m = LONG_BRACKET_RE.match(text, i)
            j = text.find(']' + m.group(1) + ']', m.end())
            j = n if j < 0 else j + len(m.group(1)) + 2
            out.append(_blank(text[i:j]))
            i = j
        else:
            j = i
            while j < n and text[j] not in '-"\'[':
                j += 1
            if j == i:
                j = i + 1
            out.append(text[i:j])
            i = j
    result = ''.join(out).split('\n')
    assert len(result) == len(lines)
    return result


def pcall_spans(code):
    """(start, end) offsets in the joined code text of everything inside the parentheses of a pcall/xpcall."""
    text, spans = '\n'.join(code), []
    for m in PCALL_RE.finditer(text):
        depth, j = 1, m.end()
        while j < len(text) and depth:
            depth += {'(': 1, ')': -1}.get(text[j], 0)
            j += 1
        spans.append((m.end(), j))
    return spans


def text_problem(code_rhs, raw_rhs):
    """What makes the right-hand side of `X.text = ...` not an lstring, looking only at its top level (outside any
    brackets, up to a `;`, a comment or the end of the line), or None. code_rhs is the blanked code, raw_rhs the
    source text at the same columns (a comment or a [[ ]] string is blanked whole, so it shows only in the raw
    text; a quoted string keeps its quotes)."""
    depth, quote = 0, None
    for i, ch in enumerate(code_rhs):
        if quote:
            quote = None if ch == quote else quote
            continue
        if ch in '"\'':
            if depth == 0:
                return 'a string literal'
            quote = ch
        elif ch == ' ' and raw_rhs.startswith('--', i):
            return None  # a comment: the rest of the line
        elif ch == ' ' and LONG_BRACKET_RE.match(raw_rhs, i):
            if depth == 0:
                return 'a string literal'
        elif ch in '([{':
            depth += 1
        elif ch in ')]}':
            depth -= 1
            if depth < 0:
                return None
        elif depth == 0:
            prev = code_rhs[i - 1] if i else ' '
            if ch == ';':
                return None
            if code_rhs.startswith('..', i) and not code_rhs.startswith('...', i) and prev != '.':
                return 'a concatenation (..)'
            if TOSTRING_RE.match(code_rhs, i) and not (prev.isalnum() or prev in '_.:'):
                return 'tostring(...)'
            if NUMBER_RE.match(code_rhs, i) and not (prev.isalnum() or prev in '_.'):
                return 'a number'
    return None


def uses(name, code_line):
    return re.search(r'(?<![\w.:])%s\s*[.:\[]' % re.escape(name), code_line) is not None


def load_order(path):
    """chunks.lua: ({Y: line of chunks.Y = require(...)}, {file base name: line of its require}); first one wins."""
    var_at, file_at = {}, {}
    for no, line in enumerate(read_lines(path), 1):
        m = REQUIRE_RE.match(line)
        if m:
            var_at.setdefault(m.group(1), no)
            file_at.setdefault(m.group(2).split('.')[-1] + '.lua', no)
    return var_at, file_at


def alias_problem(name, target, order):
    """Why `local A = chunks.<target>` at the top of file <name> is nil at run time, or None when it is safe."""
    var_at, file_at = order
    if name in LOADED_BEFORE_CHUNKS:
        return '%s is loaded before chunks.lua runs' % name
    if name not in file_at:
        return '%s is not loaded by chunks.lua (its header runs outside the load order)' % name
    if target not in var_at:
        return 'chunks.lua never sets chunks.%s' % target
    if var_at[target] >= file_at[name]:
        return 'chunks.lua:%d loads %s before chunks.lua:%d sets chunks.%s' % (
            file_at[name], name, var_at[target], target)
    return None


def added_lines(orig, new):
    sm = difflib.SequenceMatcher(None, orig, new, autojunk=False)
    for tag, _i1, _i2, j1, j2 in sm.get_opcodes():
        if tag in ('insert', 'replace'):
            for j in range(j1, j2):
                yield j + 1, new[j]


def function_map(code):
    """line number -> the top-level function it belongs to (None outside)."""
    in_func, func = {}, None
    for no, line in enumerate(code, 1):
        m = FUNC_RE.match(line)
        if m:
            func = m.group(1)
        in_func[no] = func
        if re.match(r'^end\b', line):
            func = None
    return in_func


def is_hook(name, func, orig_funcs):
    if not func:
        return False
    if UNIT_CALLBACK_RE.search(func):
        return True
    hooks = HOOKS.get(name)
    if hooks == ALL_ORIGINAL:
        return func in orig_funcs
    return bool(hooks) and func in hooks


def check_file(name, orig, new, order):
    """The findings for one script: a list of report lines."""
    findings = []
    code = code_lines(new)
    orig_code = code_lines(orig)
    orig_funcs = {m.group(1) for line in orig_code for m in [FUNC_RE.match(line)] if m}
    aliases = {}
    for line in new:
        m = ALIAS_RE.match(line.rstrip())  # top level only: an alias inside a function is read at call time
        if m:
            aliases[m.group(1)] = m.group(2)
    unsafe = {a: alias_problem(name, y, order) for a, y in aliases.items()}
    in_func = function_map(code)
    spans = pcall_spans(code)
    starts, pos = [], 0
    for line in code:
        starts.append(pos)
        pos += len(line) + 1
    for no, line in added_lines(orig, new):
        stripped, c = line.strip(), code[no - 1]
        f = in_func.get(no)
        if is_hook(name, f, orig_funcs):
            for m in MOD_CALL_RE.finditer(c):
                call = m.group(1)
                at = starts[no - 1] + m.start()
                if call in ('aodd_mod_on', 'aodd_try') or re.search(r'function\s+[\w.:]*$', c[:m.start()]) \
                        or any(a <= at < b for a, b in spans):
                    continue
                findings.append('%s:%d: %s calls %s directly in the hook %s; an error there ends Backflip\'s '
                                'function: use aodd_try(MOD, %s, ...): %s' % (name, no, name, call, f, call, stripped))
        if ALIAS_RE.match(line.rstrip()):
            continue
        for a, mod in aliases.items():
            if unsafe[a] and uses(a, c):
                findings.append('%s:%d: alias %s (= chunks.%s) is nil at run time (%s); write chunks.%s at the '
                                'point of use: %s' % (name, no, a, mod, unsafe[a], mod, stripped))
        if not stripped.startswith('function'):
            for rx, msg in UNBOUND:
                if rx.search(c):
                    findings.append('%s:%d: %s: %s' % (name, no, msg, stripped))
        for m in TEXT_SET_RE.finditer(c):
            why = text_problem(c[m.end():], line[m.end():])
            if why:
                findings.append('%s:%d: .text set to %s: Text.text takes an lstring only (Text::setText(lstring '
                                'const&)), a Lua string or number raises an error that silently ends the function; '
                                'write local t = lstring("stat"); t:arg(1, value); X.text = t: %s'
                                % (name, no, why, stripped))
    return findings


def read_lines(path):
    with open(path, encoding='utf-8', errors='replace', newline='') as f:
        return f.read().replace('\r\n', '\n').split('\n')


def find_chunks(orig_dir, new_dir):
    for p in (os.path.join(new_dir, 'chunks.lua'), os.path.join(orig_dir, 'chunks.lua')):
        if os.path.isfile(p):
            return p
    return None


def main(argv):
    if len(argv) != 3:
        sys.exit(__doc__)
    orig_dir, new_dir = argv[1:3]
    chunks = find_chunks(orig_dir, new_dir)
    if not chunks:
        print('check_lua_runtime: chunks.lua not found in %s or %s: no load order for the alias rule (copy the '
              'game\'s chunks.lua into ORIG_DIR)' % (new_dir, orig_dir))
        return 2
    order = load_order(chunks)
    findings, checked = [], 0
    for name in sorted(os.listdir(new_dir)):
        o, n = os.path.join(orig_dir, name), os.path.join(new_dir, name)
        if not name.endswith('.lua') or not os.path.isfile(o):
            continue
        orig, new = read_lines(o), read_lines(n)
        if orig == new:
            continue
        checked += 1
        findings += check_file(name, orig, new, order)
    for f in findings:
        print('FAIL', f)
    print('check_lua_runtime: %d changed scripts, %d findings' % (checked, len(findings)))
    return 1 if findings else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
