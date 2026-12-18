# Building

For a first build follow the [README](../README.md). This page is the reference. Commands start in the root of the repository.

```bash
python boomstick.py ORIGINAL.apk --preset recommended --plan    # what would be built; builds nothing
python boomstick.py ORIGINAL.apk --preset recommended           # build
python boomstick.py --list-mods                                 # mods, presets, rows of the Mods page
python boomstick.py --help                                      # the usual options; --help-all shows every one
```

`--plan` does not look at the original APK. Its checksum is compared when a build starts.

## Options

| Option | What |
|---|---|
| `ORIGINAL.apk` or `--apk FILE` | the untouched 1.1.1 APK. Default: `apk111` in `local.conf` |
| `--preset NAME` | `fixes`, `full` or `recommended`, on top of the default mods |
| `--add NAME` | adds a build add-on: a mod without a switch, or one that needs another file. A variant replaces the one of the preset. Repeatable |
| `--switch NAME=on`, `NAME=off`, `all=on`, `all=off` | the start state of a switch on a save that has no choice yet. Repeatable |
| `--ipa FILE`, `--apk110 FILE` | your iPhone IPA and your Android 1.1.0 APK, for the mods that take files from them |
| `--out FILE` | the output file |
| `--force` | build although this file or this content id already exists |
| `--plan`, `--list-mods`, `--version`, `--help`, `--help-all` | print and stop. `--help-all` adds the options for developers and the keys of `local.conf` |
| `--mod NAME`, `--no-mod NAME`, `--no-default-mods` | for developers: choose any mod, without the checks of `--add` |
| `--mod-src NAME=FILE` | the source file for one mod |
| `--label TEXT`, `--profile v3` or `v4.2`, `--keystore FILE`, `--apktool JAR`, `--ffmpeg EXE` | for developers |

`build-armbat-apk.sh` has the same options and two more: `--push` copies the result to the phone with adb and compares its checksum there, `--push-only APK` does that with an existing APK. Both stop Armbat first. With several phones connected set `ANDROID_SERIAL`.

## Presets

| Preset | Mods | Start states |
|---|---|---|
| `fixes` (default) | the default mods and a Mods page without switches | - |
| `full` | `fixes` and every extra that needs no other file | all off, except `enemy-catch-up`, which is the original behaviour |
| `recommended` | the same mods as `full` | on: `polished-look`, `offline-achievements`, `leaderboards`, `fast-forward`, `restart-button`, `enemy-catch-up`; the rest off |

`@extras` in `patches/presets.conf` stands for every switch and action that needs no file, so a new extra joins `full` and `recommended` by itself.

You can keep **presets of your own** outside the repository: put them into a file with the same format and name it in `local.conf` as `presets=FILE`. A name that exists already is an error.

## `local.conf`

Optional, beside `patches/`, never published. Lines `KEY=PATH`; a relative path counts from this file, `#` starts a comment. A key that is not in this table stops with a message, so a typing error is not overlooked. A key with nothing behind the `=` counts as not set.

| Key | What |
|---|---|
| `apk111`, `ipa`, `apk110` | your copies of the game |
| `legal-page`, `privacy-page` | your saved pages for `offline-legal` and `privacy-button` |
| `out` | output folder. Default: the current folder |
| `jdk`, `apktool`, `adb` | the folder of a JDK, `apktool.jar`, the program adb |
| `presets` | a file with your own presets |
| `keystore` | your signing key, see [Signing](#signing) |
| `backups` | folder for save backups. Default: a folder beside the signing key, see [saves.md](saves.md#tools) |
| `engine` | tables read out of the engine and the fonts, for some tests. Default: `work/engine`, where `dev_setup.py` puts the fonts |

If `keystore`, `backups`, `presets` or `engine` names something that is not there, the tool that needs it stops.

The bash scripts take the Python of the variable `PYTHON`, else `python`, else `python3` on `PATH`.

Order of search: for Java `JAVA_HOME`, then `jdk`, then `PATH`. For apktool `--apktool`, the variables `APKTOOL` and `AODD_APKTOOL`, `apktool.jar` beside `boomstick.py`, the key `apktool`, then an `apktool` command on `PATH`. For ffmpeg `--ffmpeg`, the variable `FFMPEG`, then `PATH`.

## Content id

Six hex digits that name the content of a build. They are the start of a sha256 over the version, the profile, the mods in order, every patch file, every tool that writes into the APK, the files taken from other copies, and the start states.

- Same recipe, same id, on every PC. Paths, file names and the signing key are not part of it.
- Every change of one of these files moves the id, also a change of a comment. `--plan` lists the tools that count.
- Moving a file inside `patches/` or `tools/` moves the id too, because paths relative to the root are hashed.
- Tests, documents, `presets.conf` and the names of presets do not count for this id.
- A save does not depend on the id. Only the error notes of the Mods page are tied to it.
- **One exception to "same id, same bytes":** with `trailer-look`, `tools/trailer_look.py` writes two pictures (`diffuse.high.en-*.png`) that Python's own zlib packs. Another Python can pack them differently, for example 3.11 and 3.15 on Windows, or Windows and Linux. The pixels are the same, but `compare_apks.py` names 2 differences between such builds.

An id that already exists in the output folder is not built twice without `--force` or `--out`.

## Names and records

```text
AoDD 1.1.1 Boomstick 0.1.0 recommended <date> <id>.apk
```

Without `--preset` the name says `default`. After the preset stand the mods that you added or left out, such as `+msaa`. Changed start states are not in the name, only in the record and the content id. When that gets longer than 40 characters, it says `custom`. `--label` replaces this part.

Beside each APK lies `<name>.apk.build.txt`: version, preset, mods, start states, content id, the versions of the tools, the sha256 of every input and of the APK. Your own files appear by name only, without folders. **The record is the proof of what is in an APK, not the name.** `python -I -B tools/aodd_mods.py find-id FOLDER ID` finds a build.

## Signing

Android wants every APK signed. The first build makes a key (`aodd-local.jks`) and a random password (`aodd-local.storepass`), only for you. They lie outside the folder of the patcher, so a new version of the patcher uses the same key. Use Python from python.org or winget, not from the Microsoft Store: Windows may keep the files of a Store program in a private folder and delete them together with the program.

```text
%APPDATA%\boomstick-patcher
```

That is the folder on Windows. On Linux it is `~/.config/boomstick-patcher`. macOS is not tested; `config_dir` in `tools/aodd_conf.py` says which folder is taken there.

`--keystore FILE`, or the key `keystore` in `local.conf`, uses another key. Its password comes from the variable `AODD_STOREPASS` or from the first line of the file `<key name>.storepass` beside it. Never publish a key or its password.

## Version numbers

`MAJOR.MINOR.PATCH` is the version of the patcher, stored once in the file `VERSION`. The game stays 1.1.1.

| Part | Goes up when | Example |
|---|---|---|
| MAJOR | something breaks that a player or a script relies on | a save key changes its meaning; a mod, preset or option is removed or renamed; a newer Armbat is needed |
| MINOR | something new, or a visible change of a default | a new mod; another start state in `recommended` |
| PATCH | the same things, better | a bug, a text, a translation |

The numbers begin at 0.1.0. As long as MAJOR is 0, a change that breaks something raises MINOR; 1.0.0 comes when the patcher has proven itself on more phones.

A change of documents or tests alone gets no new version. Between releases the number ends in `-dev`, for example `0.2.0-dev`.

The player sees the version on the Mods page, in the name of the APK and in the record. `--version` prints it.

`releases.tsv` has four rows for each release: the content ids of `fixes`, `full` and `recommended`, and the row `all`. `all` is one hash over every file in `patches/` and every tool that writes into an APK, so it also covers the mods that are in no preset. The check `version` in `tests/check-all.sh` compares:

- `VERSION` without `-dev`: the four values of today must be those of the release, and the number must be higher than that of every other release. If not, something was changed after the release, and the next number with `-dev` is due.
- `VERSION` with `-dev`: it must be higher than the last release.
- `VERSION` without `-dev`: `CHANGELOG.md` must have a section for it.

### Making a release

1. Take `-dev` off `VERSION` and finish the section in `CHANGELOG.md`.
2. Run `python -I -B tests/version_test.py --rows` and add the four lines it prints to the end of `releases.tsv`. This works only after step 1, because the number is part of each id.
3. Run `bash tests/check-all.sh`.
4. Build `recommended` and start it on a phone.
5. Commit, then tag it with a `v` and the number, for example `v0.1.0`.

**A release contains the source only, never an APK.**

## Proving that a change does nothing

After a change of the pipeline that should not change the game, build the same preset before and after, with the same Python, and compare:

```bash
python -I tools/compare_apks.py OLD.apk NEW.apk     # "differences: 0"
```
