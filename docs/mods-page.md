# The Mods page: contract for switches

For everyone who writes or changes an extra. The page is the Lua mod `mods-menu` (generator `tools/mk_mods_menu.py`). The build adds it to every normal build, also to `fixes`, where it has no switches.

Its functions live in `util.lua`, which is loaded before every other script that needs them, and are global. So every script can call them.

## Functions and tables

### Switches

- **`aodd_mod_on(name)`** gives true when the mod `name` is in this build as a switch and is on. It gives false for everything else: not built in, without a switch, unknown. Each call reads the save, so call it at the point of use (start of a battle, a window, a hit) and keep the answer where you need it in every frame.
- **`aodd_mod_choices()`** gives a table from save key to value with the switches that the player has set. Reset Game uses it.
- **`aodd_mod_reset()`** empties the save key of every switch in the catalogue (the button DEFAULTS). It goes by the catalogue, not by the beginning of a name. So a value of your own, such as a record or a chosen speed, must not be the `key` of a line in `switches.conf`.
- **`AODD_MOD_CHANGED[name] = function() ... end`** is for a switch whose state Options itself shows. Register it when Options opens. The page calls it after each change of that switch. The window may be gone by then: ask `isDestroyed()` first.

The save key of a switch is `aodd_mod_<name>` with `_` for `-`, for example `aodd_mod_fast_forward`. `endless-2011` uses `aodd_endless_2011`. 1 is on, 0 is off, always. No value means that the player has not chosen, and the start state of the build counts. Only the Mods page writes these keys, and your code reads them only through `aodd_mod_on`. Reset Game keeps them, RESET ALL DATA clears them.

### Registry

**`AODD_MODS`** is written by the build and only read by mods. It holds `version` (of the patcher), `build` (the content id) and one entry for each row of the page, in order: `name`, `tab`, `state`, `key`, `start`, `effect`, `title`, `info`, `hint`, `origin`. `state` is `switch`, `action`, `fixed` (built in, no switch) or `absent`. The format is defined once, in `tools/aodd_page.py`.

### Actions

**`AODD_MOD_ACTIONS[name] = function(parent, done) ... end`** is a row with a START button instead of a switch. Only `demo-start` is one. Register it when the script loads.

- `parent` is a layer over the whole screen, made for this call: dimmed, above the page, it takes every touch. Put your panel into it as a child. Destroy `parent` when the panel closes.
- `done(text)` shows a short English result at the bottom of the page. Check that it is not nil, and call it through `aodd_try`. After the page is closed it does nothing.
- Set `force_color = true` on the panel, or the dark layer makes it black.
- Do not raise the panel much: `parent` stands at world z 400, and the menu camera stops drawing at 500.
- When the action fails at once, the page takes its Back entries away, destroys `parent` and stays usable. It cannot do that for an error in a later callback, such as a button of your panel.

### Back key and text

- **`aodd_back_push(fn)`** and **`aodd_back_pop(fn)`**: while Options is open, the Back key calls the newest function instead of leaving Options. Push the function that closes your panel when it opens, and pop it when it closes, also when a button closed it. After each use Back rests for 0.45 seconds, because one press can arrive twice. Your panel needs no guard of its own.
- **`aodd_back_unwind(fn)`** removes everything that was pushed after `fn`, without calling it.
- **`aodd_text_style(style, text)`** returns a style and a text that can be drawn in the language of the game. It knows `Helvetica-Bold`, `Georgia Bold` and `Gothic_Large`; everything else becomes `Debug Font`, and letters that it lacks are dropped.

## Errors

An error in a function that the engine calls is silent on the phone and skips the rest of that function. `aodd_try` makes it visible:

```lua
aodd_try("fast-forward", self.aoddApplySpeed, self, 1)
```

It works as `pcall(fn, ...)` and also keeps the first error of each mod, in `AODD_ERRORS[name]` and in the save under `aodd_err_<name>`: content id, a space, the message, at most 240 characters. The Mods page names the mod in orange, and `decode-save.py` prints the key from a copy of the save.

- **Every mod carries its own copy** of the function, from the template in `tools/aodd_try.py`. So it works alone and without the Mods page. Put it once at the top level of one script of the mod.
- **No bare `pcall` in a mod.** It would hide the error again. The check `safe-call` looks for that.
- **Not covered** is code that nothing calls through `aodd_try`: a button of the mod, a timer, or lines written straight into a function of the game. A file that does not load at all shows nothing either. Put new handlers under `aodd_try`.
- `aodd_mod_errors()` lists the errors of this build as `{name, title, text}`. `aodd_mod_errors_forget()` deletes them; DEFAULTS does that.

## A row for your mod

Every mod except `mods-menu` needs exactly one line in `patches/switches.conf`, or the build stops:

```text
name|tab|group|kind|start|key|effect|title|description|needs|origin
```

The header of the file explains each field. The most important ones:

| Field | Meaning |
|---|---|
| `kind` | `switch`, `action`, or `fixed` for everything without a switch |
| `effect` | when a change takes effect: `now`, `options` (when Options opens again), `battle`, `endless` (the next endless run), `restart` |
| `needs` | the hint when the mod is not in the build. `full`: it belongs to the presets with extras. `ipa`, `apk110`, `either`, `page`: it needs a file. `add`: an add-on. `rebuild`: a default |
| `origin` | `hidden`: in the files of 1.1.1, but switched off, cut or out of reach. `older`: from another version. `ours`: our idea. `-`: a fix |

- **Off must give the original.** Where the original is the ON state, as with `enemy-catch-up`, say so in the description and name `NAME=on` in the presets.
- Titles and descriptions use only the characters that every language of the game can draw. The check `conf-validate` names a text that is too long or has another character.
- A mod with a nicer version than Backflip's keeps both and asks `aodd_mod_on("polished-look")` at the point of use: on is our version, off is Backflip's. A change that makes a battle easier or harder gets a switch of its own.
- Nothing of your mod goes into Options. The page is the place for it.

## Places that other mods must leave alone

Keep each change at least 4 lines away from the changes of other mods in the same file: diffs are applied without tolerance. First look who changes your file, for example `optionsmenuwindow.lua`:

```bash
grep -l "^+++ b/optionsmenuwindow.lua" patches/lua/*.diff
```

The first number in each line that begins with `@@` is the line in the original script. These places are taken for good:

| Place | Belongs to |
|---|---|
| `util.lua`, after its last line | `mods-menu`, its core |
| `optionsmenuwindow.lua`, lines 22 to 27 (the spawner) | `mods-menu`, the page |
| `optionsmenuwindow.lua`, lines 150 to 173 (the Legal button and what follows it) | `legal-capitals` adds lines after 155, `offline-legal` changes 164, `mods-menu` adds the MODS button after 168, `hide-restore-purchases` changes 173 |
| `optionsmenuwindow.lua`, line 211 (Reset Game) | `mods-menu`, which keeps the switches |
| `optionsmenuwindow.lua`, the end of the file | `offline-legal`, its window |
| `mainmenuwindow.lua`, the end of the file | `privacy-button`, its window |
| `optionsmenu.lua` (the Back key) | `mods-menu` |

## Check

```bash
bash tests/mods/mods-menu/apply-check.sh my-mod                     # applies and compiles
bash tests/mods/mods-menu/apply-check.sh --plan --preset full       # the same in the order of a real build
bash tests/mods/mods-menu/check-combos.sh                           # presets, every switch alone, all reversed, the page
bash tests/check-all.sh                                             # everything
```
