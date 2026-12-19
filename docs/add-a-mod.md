# Add or change a mod

Read first: [structure.md](structure.md) for the kinds of patches, [mods-page.md](mods-page.md) for switches. You need the unpacked game in `work/`, see [CONTRIBUTING.md](../CONTRIBUTING.md#set-up).

The readable scripts of your unpacked game are the place to look things up. Never copy them into the repository.

## A Lua mod with a switch

This is the usual case. The example name is `my-mod`.

1. **Generator.** Add the mod as anchored edits to a generator of its family in `tools/` (for example `mk_restorations_2.py`), or write a new `tools/mk_my_mod.py` and add it to the list `GENERATORS` in `tools/regen.py`. The building blocks are in `tools/aodd_gen.py`:

   | Block | What |
   |---|---|
   | `Sub(old, new, count=1)` | replaces a text that must occur exactly `count` times |
   | `Region(start, end, edits)` | edits only between two anchors |
   | `Extend(...)` | adds levels to a data table without quoting it |
   | `Append(text)` | adds text at the end of a file |
   | `write_diff(...)` | writes the diff |

   An anchor that is not found exactly as often as expected stops the run. Keep anchors short: they are lines of the game.
2. **`patches/mods.conf`:** one line `name|default|conflicts|description`, above the line of `mods-menu`. The order in the file is the order in which mods are applied. Write a conflict on both sides.
3. **`patches/switches.conf`:** one line, as its header explains. Title at most 24 characters, description at most 110, only `A-Z a-z 0-9 space , . - : % +`. With kind `switch` and needs `full` the mod joins the presets `full` and `recommended` by itself, switched off.
4. **Write the diff:**

   ```bash
   python -I -B tools/regen.py --write --only my-mod
   ```
5. **Tests.** Add a harness in `tests/mods/my-mod/`, or a case to an existing one. `check_restorations2.py` is a good model. A new script needs a `check` line in `tests/check-all.sh`. The combination check tries every switch alone and all of them in reverse order without being told.
6. **Run everything:** `bash tests/check-all.sh`, until it says `0 failed`.
7. **Texts for people:** an entry in [mods.md](mods.md), with a small comparison picture in `docs/images/` when the mod is visible, and a line in `CHANGELOG.md`.
8. **Try it on a phone,** switched on and off, and say what you saw. If you have none, say so in the pull request.

Done means: with the switch off the game behaves as 1.1.1 at that place, with it on the mod works alone and together with all others.

## Other kinds

| Kind | What differs |
|---|---|
| Fix or build option without a switch | kind `fixed` in `switches.conf`. A default goes into the tab FIXES with needs `rebuild`; an add-on gets needs `add`. Two lines about the same thing can share a row with `row:NAME` in the field `group` |
| smali | `patches/smali/NAME.diff`, written by `mk_msaa.py` or `mkbacklogdiffs.py`. The generator needs the unpacked game |
| binary | `patches/bin/NAME.bpatch`, written by hand, with the original bytes |
| file swap | `patches/files/NAME.swap`: the role of the source (`ipa`, `apk110`) and the tested sha256, never a path |
| converter | `patches/gen/NAME.gen`, a converter in `tools/`, and a table of the files it was tested with. Source `-` means that it works on the unpacked game itself. A new role is a line in `ROLES` in `tools/aodd_conf.py`. A switch that needs a file gets the matching word in `needs` and stays out of `@extras` |

The content id finds the tools that a converter imports or starts by itself.

## Rules

- **Each mod works alone and in any combination.** Run-time code is copied into each mod on purpose. A bug fixed in one copy must be fixed in the others.
- **Never edit a `.diff`.** The next run of the generator would undo it, and the check `regen` fails.
- **Read a switch where it is used,** with `aodd_mod_on`: at the start of a battle, when a window is made. Not in every frame.
- **Call mod code from the game's callbacks only through `aodd_try`,** never through a bare `pcall`. The error then stays inside the mod, and the Mods page names it. See [mods-page.md](mods-page.md#errors).
- **Test stand-ins offer only what the engine has.** A stand-in that accepts everything hides exactly the mistakes that are silent on the phone.

## Traps of Lua in this game

Each of these has broken a mod that had passed its tests. Those marked * are found by `tools/check_lua_runtime.py` in every build.

- **An error in a function that the engine calls ends that function silently.** No log shows it, and `print` shows nothing either. What you notice is that something later in the same function is missing. So do Backflip's work first and your own last, inside `aodd_try`. *
- **An alias at the top of a file can stay nil.** `local load = chunks.load` runs when the file is loaded. If `chunks.lua` loads the other file later, the alias never gets a value. Write `chunks.load` where you use it. *
- **`Text.text` takes only an `lstring`,** not a plain string: `local t = lstring("stat"); t:arg(1, tostring(n)); label.text = t`. *
- **Only functions that the engine offers to Lua exist.** Reading any other member is an error. Code that Backflip left unused may call something that does not exist, for example `MainGame.createEffect`. *
- **Lua is 5.1.** The scripts use `module(...)`, `arg` and `math.mod`.
- **A syntax error in a script gives a black screen** at the start, without a message. The tests compile every script; a build alone does not.
- **A child is drawn in its own colour times that of its parent,** unless it sets `force_color = true`. A panel on a dark layer is black without it.
- **The menu camera stops drawing at world z 500,** but a layer there still takes every touch.
- **`hidden` hides one object, `hidden_recursive` also everything below it.** `hidden = false` shows nothing while a `hidden_recursive` further up is set.
- **A letter is drawn only when the font file has it.** The fonts are cut down, and they differ between languages. `aodd_text_style` picks a style that can draw a text. For Chinese, `engine.m_language` is `"zh"`.
- **`max_width` shrinks a text to half at most,** unless `localization_scaling_limit` is lower.
- **The end of a file name chooses the decoder of a picture:** `.jpg` or `.pvr`, everything else is read as PNG.
- **An upgrade that was not bought reports level 1.** Ask `getLocked` first.
- **One press of the Back key can arrive twice,** once when the key goes down and once when it comes up. `aodd_back_push` takes care of that in Options; other windows need a pause of their own.
