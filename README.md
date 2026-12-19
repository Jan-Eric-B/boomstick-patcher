# Boomstick Patcher

Play Army of Darkness Defense, the 2011 tower defense game by Backflip Studios, on a modern Android phone.

The last Android version, 1.1.1 from 2016, no longer installs on phones that only run 64-bit apps. [Armbat](https://github.com/dima-xd/armbat) is a free app that runs such old 32-bit games. This game still stops at its start there. Boomstick Patcher is an unofficial tool for your PC that repairs your own copy of the game so that it runs in Armbat. It also fixes old bugs, fits the picture to wide screens and, if you like, brings back things the game had hidden, such as achievements and a restart button.

You need your own copy of the game, a phone with Android 12 or newer, and a Windows PC. **There is no game in this repository, and it cannot tell you where to get one.** The patcher is not for iPhones, and it does not bring back anything online. What was tested and what was not: [Honest limits](#honest-limits).

**Never share the APK this tool makes.** It contains the whole game. Share this page instead.

Boomstick Patcher is free software under the GNU General Public License, version 3.

![A battle in the castle yard: Ash stands on the stairs, skeletons with axes attack, and the troop buttons are at the bottom](docs/images/battle.jpg)

A battle with the patched game. The numbers over the units and the gold counter are extras that are switched off at the start.

- [Features](#features)
- [Install](#install)
- [Usage](#usage)
- [Saves and updates](#saves-and-updates)
- [Honest limits](#honest-limits)
- [Help](#help)
- [Contributing](#contributing)
- [Legal notes](#legal-notes)
- [License](#license)

## Features

- Runs the 32-bit game in Armbat on phones that only run 64-bit apps.
- Fits the picture to wide screens instead of stretching it.
- Brings back the 52 achievements, without internet.
- Adds a button that switches a battle between normal and double speed.
- Adds a button that plays a lost wave again at once.
- Corrects spelling and grammar in six languages.
- Gives eleven waves their second battle music back.
- Cuts the game off from its old online services (adverts, purchases, statistics, push messages).
- Lists all mods on a page in the game, where you switch the extras on and off.

Every mod on its own, most of the visible ones with a comparison picture: [All mods](docs/mods.md).

## Install

You need:

- **Your own copy of the game:** the original Android APK, version 1.1.1.
- **A phone** with Android 12 or newer and a 64-bit ARM processor (that is nearly every phone sold today). You install Armbat 0.2.1 or newer in step 4.
- **A Windows PC.** You install two free programs and copy a few commands from this page. You do not need to know how to program.

An *APK* is the file an Android app comes in. You give the patcher your original APK, and it makes a new, patched one. Your original is only read, never changed.

### Step 1 Install Python and Java on your PC

Both are free, and the patcher needs both. Open the Start menu, type `powershell`, press Enter, and paste these two lines, one after the other. Windows may ask for permission.

```powershell
winget install -e --id Python.Python.3.15
winget install -e --id EclipseAdoptium.Temurin.25.JDK
```

**Close the window and open a new one**, otherwise Windows does not know the new programs yet. Then check both:

```powershell
py --version
java -version
```

Each must answer with a version number: Python 3.11 or newer, Java 17 or newer.

If `winget` is unknown on your PC, use the installers from [python.org](https://www.python.org/downloads/windows/) and [adoptium.net](https://adoptium.net/). For Java take the **JDK**, not the JRE: the smaller JRE lacks two programs that the patcher needs.

### Step 2 Put three things into one folder

1. **The patcher.** Download [boomstick-patcher 0.1.0](https://github.com/Jan-Eric-B/boomstick-patcher/archive/refs/tags/v0.1.0.zip). Right-click the ZIP file > *Extract All*. Open the new folder until you see the file `boomstick.py`.
2. **apktool**, the program that opens and closes APK files. Download `apktool_3.0.3.jar` from [its release page](https://github.com/iBotPeaches/Apktool/releases/tag/v3.0.3), put it beside `boomstick.py` and rename it to `apktool.jar`.
3. **Your original game.** Copy your APK beside `boomstick.py` and rename it to `game.apk`. Is the game still on an old phone? [How to copy it from there](#copy-the-game-from-an-old-phone).

### Step 3 Make the patched APK

In File Explorer, click into the address bar of the folder that holds `boomstick.py`, type `powershell` and press Enter. A window opens that works in this folder. Type `dir` and check that these three are in the list: `boomstick.py`, `apktool.jar`, `game.apk`. If you see `game.apk.apk` or `apktool.jar.jar`, Windows had hidden the ending: rename the file to `game` or `apktool`.

Then type:

```powershell
py boomstick.py game.apk --preset recommended
```

The patcher first checks that your APK is the right one. Then it prints a lot of lines. That took about half a minute on the test PC; a slower one needs longer. A warning that "the signer's certificate is self-signed" is normal. It worked when one of the last lines begins with `Built:`. If you see `ERROR` instead, look [below](#errors-on-the-pc). Your new game lies in the same folder:

```text
AoDD 1.1.1 Boomstick 0.1.0 recommended <date> <six characters>.apk
```

The text file beside it (`.build.txt`) is a record of what is inside. Keep it, it helps when you report a problem.

### Step 4 Put it on your phone

1. On the phone, download Armbat from [its release page](https://github.com/dima-xd/armbat/releases/latest) and install it. It must be **0.2.1 or newer**.
2. Open Armbat once and allow **"All files access"** when it asks. It then makes a folder named `armbat` in the phone's storage.
3. Connect the phone to the PC with a USB cable and choose *File transfer* on the phone.
4. Copy the patched APK into the folder `armbat` (in File Explorer: your phone > *Internal storage* > `armbat`) and rename it there to exactly:

   ```text
   com.backflipstudios.android.aodd-1.1.1.apk
   ```

   Does Windows show the name of the file without `.apk`? Then leave the `.apk` out here as well.
5. Close Armbat completely (swipe it away in the list of open apps) and open it again. The game is in the list, under the name **AoD**. Tap it.

The first start shows two logos, then you are in the main menu. The intro video plays when you press PLAY for the first time.

### Step 5 Two settings in Armbat

They make the game sharp and fill the screen:

- Armbat's own settings (the gear): **Widescreen: On**.
- Press long on the game > *Settings* > **Screen size: Native**.

They take effect at the next start of the game.

## Usage

### Choose a preset

A preset is a ready-made set of mods. You choose it with `--preset NAME`.

| Preset | For whom | What you get |
|---|---|---|
| `recommended` | most players | All fixes and 19 extras. These are on from the start: Our polish, Achievement messages, Leaderboards, Fast forward and Restart button, and Enemy catch-up, which is part of the original game. All others wait, switched off, on the Mods page |
| `full` | you want to start with the original and choose for yourself | The same mods as `recommended`, but everything starts as in the original game |
| `fixes` | you want Backflip's game, only repaired | The fixes, no extras. **You get this one when you leave `--preset` out** |

All three need nothing but your original APK. You can switch extras on and off in the game at any time, so there is no wrong choice between the first two.

### The Mods page

Every build has a button **MODS** in the game's Options. It opens a page with all mods in four tabs, also those that are not in your build.

- **ON / OFF**: a switch. The line at the bottom says when it takes effect: at once, with the next battle or endless run, or when Options opens again.
- **BUILT IN**: part of this build, cannot be switched.
- **NOT IN THIS BUILD**: you would have to make another APK. The row says what is missing.
- A small word says whose work an extra is. **HIDDEN**: Backflip made it, and it is in your version, but switched off. **OLDER**: from another version of the game. **OURS**: new.
- **DEFAULTS** puts all switches back.

At the top of the page you see the version of the patcher and, small below it, the six characters of your build.

### Add a mod to your build

Some mods are in no preset, for example the sounds of the iPhone version. [All mods](docs/mods.md) marks them with *on request* and says which of them need a file of yours. Add one or more to your command:

```powershell
py boomstick.py game.apk --preset recommended --add skip-logos --add msaa
```

`--switch NAME=on` or `=off` sets how a switch starts, for example `--switch fast-forward=off`. `--list-mods` prints all names, `--plan` shows what would be built without building it, `--help` explains the usual options, `--help-all` every one.

## Saves and updates

- **A new patched APK keeps your save.** Close Armbat, copy the new APK over the old one under the same name, start again. Your switches stay too: a start state only counts for a switch you have never touched.
- **To update the patcher,** unpack the new version into a new folder and copy `apktool.jar` and `game.apk` there. Then repeat steps 3 and 4. This is safe: your save is on the phone, and the key that signs your APKs lies in your Windows user folder, not in the folder of the patcher. Only the APKs you made are in the old folder. Keep the ones you want before you delete it.
- **Never uninstall Armbat and never clear its data** without a backup. Your progress may go with it.
- **Make a backup** now and then: close Armbat and copy this folder from the phone to your PC, to a place outside the folder of the patcher. To put it back, copy it to the same place on the phone.

  ```text
  armbat/android/data/com.backflipstudios.android.aodd
  ```

- If you know the command line: `save-backup.sh` makes a checked backup and puts it back. Its backups also lie outside the folder of the patcher. See [docs/saves.md](docs/saves.md).
- **Reset Game** in Options deletes gold, waves, upgrades, achievements and records after a question. It keeps your choices on the Mods page. **RESET ALL DATA** in the debug menu deletes those too, and does not ask.

## Honest limits

**Tested**

- The patcher runs on Windows, with Python 3.11 and 3.15 and Java 17 and 25.
- On Linux it was tried with Ubuntu 24.04 (in WSL), Python 3.12 and Java 21: it built `fixes`, `full` and `recommended` and passed its tests. Nobody has put an APK that was built there on a phone yet. macOS is not tested.
- The patched game was played on two phones of one maker, with Android 16 and Android 17 and Armbat 0.2.1. Other phones should work when Armbat works on them, but that is a guess.

**Not tested, or only a little**

- The two sound sets from Android 1.1.0 have never run on a phone.
- `aspect` and `free-coins` ran on a phone in an earlier form, not in the present one.
- Endless 2011 was played without errors, but nobody has compared its waves with the old iPhone version by eye.
- More than 32 sounds at once: nobody has measured or heard the difference yet.
- Nobody has tried how Explosive Arsenal changes the balance of the late waves.
- The stored pages of `offline-legal` and `privacy-button` were tried on one phone only.

**Does not work, and will not**

- Purchases, adverts, online leaderboards and Game Center. The servers are gone.
- *Legal* in Options still opens a web page, unless you add the mod `offline-legal`. The web page needs internet, and it can disappear any day.
- Traditional Chinese: the game never had these texts, it shows Simplified Chinese.
- Most new words of the extras, and the whole Mods page, are English in every language. In a German game these are German: the achievements (all but their names), the records, and what the questions at DOWNGRADE and Reset Game explain.
- The patched APK is made for Armbat. Installing it directly on a phone was never tried.

## Help

### Errors on the PC

| You see | Do this |
|---|---|
| `py` or `java` is not recognized | Open a new PowerShell window. Still there: repeat step 1 |
| `Java not found` or `jarsigner not found` | Install the **JDK** from step 1, not a JRE |
| `apktool not found` | `apktool.jar` is missing or has another name. Type `dir` and compare |
| `original APK not found` | The same for `game.apk` |
| `original APK hash mismatch` | Your APK is not the untouched version 1.1.1: another version, or somebody changed it. Only the original file works, see below |
| `output exists` or `the same content ... is already built` | You have already made exactly this APK. It is in the folder. To make it again, add `--force` |
| `mod '...' needs your own iPhone IPA` | This mod takes its sounds or pictures from another copy of the game, see [Mods that need a file of yours](docs/mods.md#mods-that-need-a-file-of-yours) |

The right APK has this SHA-256, a kind of fingerprint. `Get-FileHash game.apk` shows yours; capital or small letters do not matter.

```text
4800eac5d52807a7c0d0b4f3e41489a1ce68de7baa0d50b8aa79c4207ebf6bf4
```

### Errors on the phone

| You see | Do this |
|---|---|
| The game is not in Armbat's list | Is the file in the folder `armbat` itself, with exactly the name from step 4? Does Armbat have "All files access"? Then close Armbat completely and open it again |
| An error screen or a crash at the start | Most likely the original APK is on the phone, not the patched one. The patched one is the long name that begins with `AoDD 1.1.1 Boomstick` |
| "Can't play this video" | Armbat is older than 0.2.1 |
| Wide black bars, also in the battle, or a blurred picture | The two settings from step 5 |
| Two orange lines at the bottom of the Mods page | A mod had an error. Switch that mod off, and please report it |

### Report a problem

Open an [issue](https://github.com/Jan-Eric-B/boomstick-patcher/issues) with your phone, its Android version, the Armbat version, and the content of the `.build.txt` file. **Never attach an APK, an IPA or any other file of the game.** Armbat's own log lies in `armbat/logs` on the phone. If other games fail in Armbat too, ask there: [Armbat issues](https://github.com/dima-xd/armbat/issues).

### Copy the game from an old phone

This needs the old phone with the game still installed, version 1.1.1 (Settings > Apps shows the version).

1. Install Google's tools on the PC and open a new PowerShell window: `winget install -e --id Google.PlatformTools`
2. On the old phone: Settings > About phone, tap *Build number* seven times. Then switch on *USB debugging* under Developer options, connect the cable and accept the question on the phone.
3. In the folder of `boomstick.py`:

   ```powershell
   adb shell pm path com.backflipstudios.android.aodd
   ```

   It answers with a line such as `package:/data/app/.../base.apk`. Copy the part after `package:` into this command:

   ```powershell
   adb pull /data/app/.../base.apk game.apk
   ```

Do not take the game from download sites: those files are not yours, and many of them are changed. The patcher refuses a changed file.

## Contributing

Want to change something or add a mod? Start with [CONTRIBUTING.md](CONTRIBUTING.md). What is new in each version: [CHANGELOG.md](CHANGELOG.md).

## Legal notes

Boomstick Patcher is an unofficial fan project. It is not affiliated with, authorised or endorsed by Backflip Studios, Metro-Goldwyn-Mayer (MGM) or the Armbat project. "Army of Darkness" and "Army of Darkness Defense" and related names belong to their owners. They are used here only to say what this tool is for.

**This repository contains no game**: no APK, no IPA, no graphics, sounds, music or video files of it. The small screenshots in `docs/images/` show what the mods change. What they show belongs to the owners of the game. The patches contain the short pieces of text around a change that are needed to find the right place. Larger blocks that a change removes are stored only as a line count and a checksum. The names of the 52 achievements, and most of their English descriptions, are not ours either. Who made what is in [NOTICE](NOTICE).

You need your own, legally obtained copy of the game. The patcher changes only the copy you give it, on your own computer. **Do not share the APKs it makes.** Whether you may change a game you own depends on the law where you live. Please check that yourself; nothing here is legal advice.

The software comes without any warranty. Use it at your own risk, also for your saves.

## License

GPL-3.0-only, see [LICENSE](LICENSE). Copyright (C) 2026 Jan-Eric-B. It covers the code written for this project and nothing that belongs to the game.
