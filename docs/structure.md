# Structure

The patcher unpacks the original APK, changes it and packs it again. Nothing is downloaded, and no game content is stored here.

```text
boomstick.py            the command line for players
build-armbat-apk.sh     the same build from bash, plus --push to a phone
save-backup.sh          back up and restore the save on a phone
decode-save.py          print a save as readable keys
VERSION, releases.tsv   the version, and the content ids of each release
patches/                what is changed: configuration, diffs, binary patches, tables
tools/                  how it is changed: the build pipeline, converters, generators
tests/                  check-all.sh and everything it runs; tests/mods/ has the harness of each mod
docs/                   these documents; mods.md lists every mod, images/ has its pictures
work/                   your unpacked game and scratch files (ignored by git)
local.conf              paths on your PC (optional, ignored by git)
```

Your signing key and your save backups are not in here. They lie in your user folder, see [building.md](building.md#signing) and [saves.md](saves.md#tools).

## The game, in four lines

- The game is an Android app around a native engine (`libgame.so`, 32-bit ARM) that runs about a hundred Lua 5.1 scripts. The scripts lie as plain source in `assets/scripts.archondb/`, with hashed file names.
- [Armbat](https://github.com/dima-xd/armbat) runs the app on 64-bit phones by translating the ARM code. The app is never installed, so Android answers questions about it as if it were Armbat.
- Because of that, the original dies in its Google Play services check. The base patch removes the check and starts the game's own activity directly.
- All online services are dead. Native code calls their Java wrappers and waits for an answer, so each stub takes the failure path that the native code already handles.

## The steps of a build

`tools/aodd_build.py` is the only pipeline. `boomstick.py` and `build-armbat-apk.sh` pass their arguments on, so the same recipe gives the same content id from both.

1. **Plan:** read the configuration, resolve preset, mods and conflicts, work out the content id. `--plan` stops here.
2. **Check** the tools and the sha256 of the original APK.
3. **Unpack** with apktool.
4. **Base patch**, then the **offline stubs**, written from the unpacked game.
5. **Mods**, in the order of `patches/mods.conf` (within a mod: swap, gen, bin, smali, lua).
6. **Registry** of the Mods page: which mod is in this build, and in which state.
7. **Lua check** for mistakes that compile but fail on the phone.
8. **Pack**, check the compression, **sign**.
9. Work out the content id again, write the **build record**, move both files into place. No APK lands without its record.

## Kinds of patches

The files named after a mod decide what it is. One mod can have several.

| File in `patches/` | What it does |
|---|---|
| `files/NAME.swap` | replaces one file with one from the user's other copy of the game, checked by sha256 |
| `gen/NAME.gen` | runs a converter from `tools/`. It turns the user's IPA or 1.1.0 APK into files for this version, or changes files of the unpacked game itself (source `-`) |
| `bin/NAME.bpatch` | writes fixed bytes at fixed places, after comparing the original bytes |
| `smali/NAME.diff` | a diff against the unpacked Java code, after the base patch |
| `lua/NAME.diff` | a diff against the game's scripts |

`patches/base/` has the base patch of each profile. `v4.2` is the normal one. `v3` is the smallest patch that ever ran, without mods; it is kept to prove that a change of the pipeline changes nothing else.

**Compact diffs:** a longer run of removed game lines is stored as one line, `=elided COUNT SHA256`. The build fills it in from the user's own unpacked game and checks it. So the repository does not contain the removed code, and a wrong source file stops the build.

## Configuration

Each file explains its fields in its header, and every run checks them against each other.

| File in `patches/` | What |
|---|---|
| `mods.conf` | all mods: default on or off, conflicts, description. The line order is the order in which they are applied |
| `presets.conf` | named sets of mods and the start states of their switches |
| `switches.conf` | the rows of the Mods page: tab, kind, save key, title, text, origin |

## Tools

| File in `tools/` | Job |
|---|---|
| `aodd_build.py` | the pipeline and the options of the command line |
| `aodd_mods.py` | the planner, and commands such as `conf-validate`, `find-id`, `record-id`. Its docstring is the manual |
| `aodd_conf.py`, `aodd_page.py` | read the configuration, `local.conf`, and the catalogue of the Mods page |
| `aodd_id.py` | content id and build record |
| `aodd_apply.py`, `unidiff.py`, `aodd_diff.py` | binary patches and file swaps; the diff applier, which behaves like GNU `patch --fuzz=0`; compact diffs |
| `aodd_lua.py` | readable script names to the hashed names in the archive |
| `stubify.py` | the stubs for the dead online services |
| `check_lua_runtime.py` | finds Lua that compiles but fails on the phone |
| `ios_audio.py`, `android110_audio.py`, `old_sounds.py`, `text_fixes.py`, `trailer_look.py`, `offline_pages.py` | the converters behind the `.gen` files |
| `mk_*.py`, `mkluadiffs.py`, `mkbacklogdiffs.py` | the generators: the maintained source of every diff in `patches/lua` and `patches/smali` |
| `aodd_gen.py`, `aodd_try.py`, `aodd_text_window.py` | building blocks of the generators: anchored edits, the safe call, the text window |
| `achievements/` | the two blocks of our code for `offline-achievements`: the tracker with its texts, and the list |
| `jpeg_baseline.py` | reads a simple JPEG picture, for the logos on the stored legal page |
| `regen.py` | runs all generators and compares (`--check`) or writes (`--write`) the diffs |
| `aodd_tree.py` | applies Lua diffs to a copy of the scripts, for the tests |
| `compare_apks.py` | compares two APKs entry by entry, without the signature |
| `dev_setup.py` | unpacks your APK for the tests and generators |
| `paths.py` | knows where the tests and generators find the unpacked game, the engine tables and the test environment |

`aodd` in names and save keys is short for the game's name.

## Why an APK can be edited this way

- `manifest.db` in the script archive maps a readable path to a hashed file name. It holds no size and no checksum, and the engine accepts every file. An edited script keeps its name.
- **Files cannot simply be added or renamed.** `assets/__asset_manifest.json` lists every file name and is signed. It holds names only. `old_sounds.py` adds three files and signs the list again, with the key read from the user's own `libgame.so`.
- A second name for a file that is already there needs only `manifest.db`. `trailer-look` uses that.
- Sounds are recognised by their content, so a WAV file may keep a name that ends in `.ogg`.
- apktool writes CRLF on Windows. The build turns the files it patches to LF first.
