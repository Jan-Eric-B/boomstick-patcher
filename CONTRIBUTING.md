# Contributing

Bug reports, fixes, new mods and tests on other phones or systems are welcome. How the code is organised: [docs/structure.md](docs/structure.md).

## Never put game content anywhere here

This is the one rule that cannot be repaired afterwards, because git and GitHub keep what was pushed.

- **No APK, patched or not, no IPA, no unpacked game** in a commit, an issue, a pull request or a release. Also no whole scripts of the game, no graphics, sounds or video. The one exception are small screenshots in `docs/images/` that show what a mod changes: cropped and reduced JPEG files under 100 KB, without metadata.
- **No keys:** neither your signing key nor a key of the game. The tools read the two keys of the game from the user's own file.
- **No tables read out of the engine or the archives of the game,** such as lists of its functions or assets.
- **An IPA contains the name and Apple ID of its buyer.** Never write either anywhere.
- A patch quotes only the context it needs. Added code is your own; a run of more than about five lines that stands like that in the game needs another way.
- `local.conf` and the folder `work/` are ignored by git. Keep your game files there or outside the repository, and look at `git status` before each commit. That also goes for `apktool.jar`: it is not ours.

## Set up

You need what players need (Python 3.11 or newer, a JDK from 17 on, apktool, your own original 1.1.1 APK), and:

- **Git Bash** on Windows, because the test commands are bash scripts, with **GNU diff and patch**: the generators run `diff`, and the tests compare our own patch code with `patch`
- **Python 3.11** for the Lua tests. They use the package **lupa**, and its pinned version could not be installed on Python 3.15. Both Pythons can be on one PC: `winget install -e --id Python.Python.3.11`
- **ffmpeg** only for the sound mods

```bash
git clone https://github.com/Jan-Eric-B/boomstick-patcher.git
cd boomstick-patcher
python -I -B tools/dev_setup.py YOUR.apk --apktool PATH/TO/apktool.jar
py -3.11 -m venv work/.venv
work/.venv/Scripts/python -m pip install -r tests/requirements.txt
```

On Linux the last three lines are these. Tried with Ubuntu 24.04 (in WSL) and Python 3.12, where the tests pass; macOS is not tested.

```bash
python3 -I -B tools/dev_setup.py YOUR.apk --apktool PATH/TO/apktool.jar
python3 -m venv work/.venv
work/.venv/bin/python -m pip install -r tests/requirements.txt
```

The bash scripts take `python`, else `python3`; the variable `PYTHON` names another one.

`dev_setup.py` unpacks your APK into `work/`: the whole game in `work/decode`, its scripts under readable names in `work/scripts`, its fonts in `work/engine`. When there is no `local.conf` yet, it writes one with the paths of your APK and of apktool. It never touches a folder that exists: to make one again, delete it first. The tests look for the Python environment in `work/.venv`.

All files have LF line ends, and `.gitattributes` keeps git from changing them. CRLF in a patch changes the content ids, and the diff reader refuses it.

## Test

```bash
bash tests/check-all.sh
```

This is the one test command. It needs no phone and takes one to two minutes. It is green when the line with the number of checks says `0 failed`. Run it before every pull request.

| You have | What runs |
|---|---|
| only the repository | the tests of the diff code, the content id, the command line, the configuration and the sound converters, on synthetic data |
| also your own APK, unpacked with `dev_setup.py` | nearly everything: the generators, the harnesses of the mods, real builds |
| also your own saved copies of Backflip's two web pages | the checks of `offline-legal` and `privacy-button` |
| also the engine tables | the checks that compare names with the functions the engine really has. These tables come out of the game's program file, so they are not published, and you will see these checks as `skip` |

A check that lacks something says `skip` and what it needs. The end shows how many were skipped, and how to get what is missing. A skipped check is not a passed one: please write into the pull request what was skipped.

**When a test fails, suspect the code first.** Change a test only when it contradicts what the program should do, and say so in the pull request.

A test on a phone is worth a lot, because errors in Lua callbacks are silent there. Name the phone, the Android version, the Armbat version and the content id of the build. Make a backup of the save before ([docs/saves.md](docs/saves.md)).

## Change

- **Edit the generator, never the diff.** Everything in `patches/lua` and `patches/smali` is written by a `tools/mk*.py`. Then `python -I -B tools/regen.py --write --only MOD`. Only `patches/base` and `patches/bin` are made by hand.
- **Mods stay independent.** Each must work alone and together with every other one. Code that runs in the game is copied into each mod on purpose, only build and test tools are shared. If you fix a bug in one copy, fix the others.
- **A switch that is off means the original game.**
- **No default mod may need a file besides the original APK.**
- **A comment counts too.** The content id covers every patch file and every tool that writes into the APK, so even a changed comment there gives every build a new id. That does no harm, but do not do it in passing.
- **Save keys are a promise.** They never change their name or their meaning.

A new mod: [docs/add-a-mod.md](docs/add-a-mod.md).

## Commit

- One logical change per commit, with its tests and documents.
- Conventional form: `feat(mods): ...`, `fix(build): ...`, `docs: ...`, `test: ...`, `chore: ...`
- Use an address that may become public, for example GitHub's noreply address.
- A visible change gets a line in `CHANGELOG.md`, in words a player understands.
- After a release the first change sets `VERSION` to the next number with `-dev`. Which part of the number goes up: [docs/building.md](docs/building.md#version-numbers).

By contributing you agree that your lines are published under the GPL, version 3, like the rest of the project.

## Report a bug

With the phone, its Android version, the Armbat version and the text of the `.build.txt` file beside your APK: it lists the mods and the content id and holds no folder names of your PC. If the Mods page shows an error in orange, copy it. Describe what you did, what happened and what you expected.
