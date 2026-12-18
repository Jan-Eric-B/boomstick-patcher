# Boomstick Patcher

**Play Army of Darkness Defense, the 2011 tower defense game by Backflip Studios, on a modern Android phone.**

The last Android version, 1.1.1 from 2016, no longer installs on phones that only run 64-bit apps. [Armbat](https://github.com/dima-xd/armbat) is a free app that runs such old 32-bit games. This game still stops at its start there. Boomstick Patcher is an unofficial tool for your PC that repairs your own copy of the game so that it runs in Armbat. It also fixes old bugs, fits the picture to wide screens and, if you like, brings back things the game had hidden, such as achievements and a restart button.

**Is it for you?**

| You need | |
|---|---|
| Your own copy of the game | The original Android APK, version 1.1.1. **There is no game in this repository, and it cannot tell you where to get one.** |
| A phone | Android 12 or newer with a 64-bit ARM processor (that is nearly every phone sold today), and Armbat 0.2.1 or newer |
| A Windows PC | You install two free programs and copy a few commands from this page. You do not need to know how to program |

It is not for iPhones, and it does not bring back anything online. What was tested and what was not: [Honest limits](#honest-limits).

**Never share the APK this tool makes.** It contains the whole game. Share this page instead.

Jump to: [Install it, step by step](#install-it-step-by-step) | [Which preset?](#which-preset) | [All mods](#all-mods) | [Saves and updates](#saves-and-updates) | [When something goes wrong](#when-something-goes-wrong) | [Legal](#legal)

## Install it, step by step

An *APK* is the file an Android app comes in. You give the patcher your original APK, and it makes a new, patched one. Your original is only read, never changed.

### 1. Install Python and Java on your PC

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

### 2. Put three things into one folder

1. **The patcher.** <!-- TODO(move): link to the zip of the release v1.0.0 --> Download it from [github.com/Jan-Eric-B/boomstick-patcher](https://github.com/Jan-Eric-B/boomstick-patcher) with the green button *Code* > *Download ZIP*. Right-click the ZIP file > *Extract All*. Open the new folder until you see the file `boomstick.py`.
2. **apktool**, the program that opens and closes APK files. Download `apktool_3.0.3.jar` from [its release page](https://github.com/iBotPeaches/Apktool/releases/tag/v3.0.3), put it beside `boomstick.py` and rename it to `apktool.jar`.
3. **Your original game.** Copy your APK beside `boomstick.py` and rename it to `game.apk`. Is the game still on an old phone? [How to copy it from there](#copy-the-game-from-an-old-phone).

### 3. Make the patched APK

In File Explorer, click into the address bar of the folder that holds `boomstick.py`, type `powershell` and press Enter. A window opens that works in this folder. Type `dir` and check that these three are in the list: `boomstick.py`, `apktool.jar`, `game.apk`. If you see `game.apk.apk` or `apktool.jar.jar`, Windows had hidden the ending: rename the file to `game` or `apktool`.

Then type:

```powershell
py boomstick.py game.apk --preset recommended
```

The patcher first checks that your APK is the right one. Then it prints a lot of lines. That took about half a minute on the test PC; a slower one needs longer. A warning that "the signer's certificate is self-signed" is normal. It worked when one of the last lines begins with `Built:`. If you see `ERROR` instead, look [below](#when-something-goes-wrong). Your new game lies in the same folder:

```text
AoDD 1.1.1 Boomstick 1.0.0 recommended <date> <six characters>.apk
```

The text file beside it (`.build.txt`) is a record of what is inside. Keep it, it helps when you report a problem.

### 4. Put it on your phone

1. On the phone, download Armbat from [its release page](https://github.com/dima-xd/armbat/releases/latest) and install it. It must be **0.2.1 or newer**.
2. Open Armbat once and allow **"All files access"** when it asks. It then makes a folder named `armbat` in the phone's storage.
3. Connect the phone to the PC with a USB cable and choose *File transfer* on the phone.
4. Copy the patched APK into the folder `armbat` (in File Explorer: your phone > *Internal storage* > `armbat`) and rename it there to exactly:

   ```text
   com.backflipstudios.android.aodd-1.1.1.apk
   ```

   Does Windows show the name of the file without `.apk`? Then leave the `.apk` out here as well.
5. Close Armbat completely (swipe it away in the list of open apps) and open it again. The game is in the list. Tap it.

The first start shows two logos and the intro video. After that you are in the main menu.

### 5. Two settings in Armbat

They make the game sharp and fill the screen:

- Armbat's own settings (the gear): **Widescreen: On**.
- Press long on the game > *Settings* > **Screen size: Native**.

They take effect at the next start of the game.

## Which preset?

A preset is a ready-made set of mods. You choose it with `--preset NAME`.

| Preset | For whom | What you get |
|---|---|---|
| `recommended` | most players | All fixes and 19 extras. These are on from the start: Our polish, Achievement messages, Leaderboards, Fast forward and Restart button, and Enemy catch-up, which is part of the original game. All others wait, switched off, on the Mods page |
| `full` | you want to start with the original and choose for yourself | The same mods as `recommended`, but everything starts as in the original game |
| `fixes` | you want Backflip's game, only repaired | The fixes, no extras. **You get this one when you leave `--preset` out** |

All three need nothing but your original APK. You can switch extras on and off in the game at any time, so there is no wrong choice between the first two.

## The Mods page

Every build has a button **MODS** in the game's Options. It opens a page with all mods in four tabs, also those that are not in your build.

- **ON / OFF**: a switch. The line at the bottom says when it takes effect: at once, with the next battle, or when Options opens again.
- **BUILT IN**: part of this build, cannot be switched.
- **NOT IN THIS BUILD**: you would have to make another APK. The row says what is missing.
- A small word says whose work an extra is. **HIDDEN**: Backflip made it, and it is in your version, but switched off. **OLDER**: from another version of the game. **OURS**: new.
- **DEFAULTS** puts all switches back.

At the top of the page you see the version of the patcher and, small below it, the six characters of your build.

## All mods

Grouped as on the Mods page. "Start" is the state in `recommended`.

### Battle

| Mod | Start | What it does |
|---|---|---|
| Fast forward | on | A button beside PAUSE switches between normal and double speed. The game remembers your choice |
| Damage numbers | off | Numbers over units, Ash and the book gate show damage and healing |
| Enemy catch-up | on | A hidden rule of the original: the farther you push, the faster the next enemies come, up to 5 times. Off gives you a steady pace, which is easier than the original |
| Endless 2011 | off | The endless mode of iPhone version 1.0.1: other enemies, and no upper limit. It keeps its own best score |
| Endless: flute skeletons | off | Flute skeletons join the endless waves and make others stronger. A mistake in the code had kept them out |
| Restart button | on | After a defeat: play the same wave again at once, without the shop |
| Explosive Arsenal | off | New top levels: archers 11 and 12 shoot explosive arrows, wall catapults 6 throw explosive rocks. Makes you stronger |
| iPad button layout | off | The battle buttons stand as on the iPad |
| Gold counter | off | Shows your gold during the battle |
| Flying books | off | The flying books glide in from the sky instead of walking in |
| Trailer look | off | Details from the trailer of 2011: golden book, UNDEAD banner, padlocks, plain wave bar |

### Menus

| Mod | Start | What it does |
|---|---|---|
| Downgrade | off | In the shop you can sell one level for 60 % of its price. Weapons cannot be sold |
| Our polish | on | On: our nicer look for the extras you use. Off: everything looks as Backflip left it |
| Achievement messages | on | The 52 achievements work again, without internet. The switch is for the message and the sound; the list behind the trophy in the main menu is always there |
| Demo start | a button | Jumps to wave 20 with 10,000 gold, two weapons and level 4 troops. **Only Reset Game undoes it** |
| Painted English words | off | PLAY, VICTORY and other words as Backflip painted them, in every language |
| Leaderboards | on | The second button of the iPhone version. It shows your own records, there is no online list |
| Debug menu | off | The cheats of the developers: gold, waves, unlocks. **RESET ALL DATA in there deletes your save at once, without asking** |

### Sound

| Mod | Start | What it does |
|---|---|---|
| Unused recordings | off | Plays 9 recordings that are in every version and were never heard: catapults, witch, pit, Ash |

### Fixes, always on

These are in every preset and have no switch.

- **Picture:** the original stretches its picture on every wide screen. Now the battle fills the whole screen and the menus are at most 16:9, with black bars beside them. The black block at the top of the gate tower, the noise beside the loading screen and the grey bars beside the intro video are gone.
- **Sound:** the game mixes its sound at 44,100 Hz instead of 24,000 Hz, so it is clearer. It can play 64 sounds at once instead of 32. Eleven waves have their second battle music back.
- **Texts:** spelling and grammar in English, French, German, Italian, Spanish and Portuguese. Letters no longer run into each other, and long translated texts have room. The question before you quit is translated.
- **Control:** touches count one frame sooner. Back closes the Legal page again; on Android 16 the game was stuck there.
- **Dead things removed:** the buttons and questions for adverts, purchases, "Restore Purchases", app ratings, and the Privacy button whose web page is gone.

Every build also cuts the game off from its old online services (adverts, purchases, statistics, push messages). Their servers are gone.

### Only on request: `--add NAME`

These are in no preset. Add one or more to your command, for example:

```powershell
py boomstick.py game.apk --preset recommended --add skip-logos --add msaa
```

| Name | What it does | Also needs |
|---|---|---|
| `skip-logos` | The two logos play only at the first start. Later starts are 6 seconds shorter | - |
| `msaa` | Slightly smoother edges. Hardly visible | - |
| `free-coins` | The coin shop opens again and gives its gold for nothing | - |
| `aspect-16x9` | Battle and menus at most 16:9, with black bars | - |
| `aspect` | Battle and menus over the full width. On very wide screens the menu pictures lose a little at the top and bottom | - |
| `ios-intro-video` | The sharper intro video of the iPhone version | iPhone IPA |
| `ios-audio` | The clearer sounds and music of the iPhone version | iPhone IPA, ffmpeg |
| `ios-audio-faded` | The same; voices that stop abruptly end with a short fade | iPhone IPA, ffmpeg |
| `android110-audio`, `android110-audio-faded` | The same clearer sounds from Android 1.1.0. The music stays as it is | Android 1.1.0 APK, ffmpeg |
| `old-sounds` | Hits with spears and peasant swords make a sound. On Android they were silent | iPhone IPA or Android 1.1.0 APK, ffmpeg |

- An IPA is the file of an iPhone app. Like the game itself, it must be **your own copy**. Give it with `--ipa FILE`, the older APK with `--apk110 FILE`.
- Tested sources are the iPhone version 1.0.1 and the Android version 1.1.0. The patcher checks each sound and the video by itself and stops when one is not a file it knows. An IPA from Apple contains the name and Apple ID of its buyer: never pass it on.
- ffmpeg is a free sound converter: `winget install -e --id Gyan.FFmpeg`, then open a new window.
- Only one of the four sound sets can be in a build, and only one of the picture formats.
- Two more, `offline-legal` and `privacy-button`, show stored copies of Backflip's legal page and privacy policy inside the game. They need an exact copy of the page that you saved yourself; the files `patches/gen/offline-legal.gen` and `patches/gen/privacy-button.gen` say which.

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

## When something goes wrong

**On the PC**

| You see | Do this |
|---|---|
| `py` or `java` is not recognized | Open a new PowerShell window. Still there: repeat step 1 |
| `Java not found` or `jarsigner not found` | Install the **JDK** from step 1, not a JRE |
| `apktool not found` | `apktool.jar` is missing or has another name. Type `dir` and compare |
| `original APK not found` | The same for `game.apk` |
| `original APK hash mismatch` | Your APK is not the untouched version 1.1.1: another version, or somebody changed it. Only the original file works, see below |
| `output exists` or `the same content ... is already built` | You have already made exactly this APK. It is in the folder. To make it again, add `--force` |
| `mod '...' needs your own iPhone IPA` | This mod takes its sounds or pictures from another copy of the game, see [Only on request](#only-on-request---add-name) |

The right APK has this SHA-256, a kind of fingerprint. `Get-FileHash game.apk` shows yours; capital or small letters do not matter.

```text
4800eac5d52807a7c0d0b4f3e41489a1ce68de7baa0d50b8aa79c4207ebf6bf4
```

**On the phone**

| You see | Do this |
|---|---|
| The game is not in Armbat's list | Is the file in the folder `armbat` itself, with exactly the name from step 4? Does Armbat have "All files access"? Then close Armbat completely and open it again |
| An error screen or a crash at the start | Most likely the original APK is on the phone, not the patched one. The patched one is the long name that begins with `AoDD 1.1.1 Boomstick` |
| "Can't play this video" | Armbat is older than 0.2.1 |
| Wide black bars, also in the battle, or a blurred picture | The two settings from step 5 |
| Two orange lines at the bottom of the Mods page | A mod had an error. Switch that mod off, and please report it |

**Reporting a problem:** open an [issue](https://github.com/Jan-Eric-B/boomstick-patcher/issues) with your phone, its Android version, the Armbat version, and the content of the `.build.txt` file. **Never attach an APK, an IPA or any other file of the game.** Armbat's own log lies in `armbat/logs` on the phone. If other games fail in Armbat too, ask there: [Armbat issues](https://github.com/dima-xd/armbat/issues).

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

## Honest limits

**Tested**

- The patcher runs on Windows, with Python 3.11 and 3.15 and Java 17 and 25.
- On Linux it was tried with Ubuntu 24.04 (in WSL), Python 3.12 and Java 21: it built `fixes`, `full` and `recommended` and passed its tests. Nobody has put an APK that was built there on a phone yet. macOS is not tested.
- The patched game was played on two phones of one maker, with Android 16 and Android 17 and Armbat 0.2.1. Other phones should work when Armbat works on them, but that is a guess.
<!-- TODO(move): the recommended build of 1.0.0 itself must have run on a phone before this text goes out; its mods have, in other builds -->

**Not tested, or only a little**

- The two sound sets from Android 1.1.0 have never run on a phone.
- `aspect` and `free-coins` ran on a phone in an earlier form, not in the present one.
- Endless 2011 was played without errors, but nobody has compared its waves with the old iPhone version by eye.
- More than 32 sounds at once: nobody has measured or heard the difference yet.
- Nobody has tried how Explosive Arsenal changes the balance of the late waves.
- The stored pages of `offline-legal` and `privacy-button` were tried on one phone only.

**Does not work, and will not**

- Purchases, adverts, online leaderboards and Game Center. The servers are gone.
- *Legal* in Options still opens a web page. It needs internet, and it can disappear any day.
- Traditional Chinese: the game never had these texts, it shows Simplified Chinese.
- Most new words of the extras, and the whole Mods page, are English in every language. In a German game these are German: the achievements (all but their names), the records, and what the questions at DOWNGRADE and Reset Game explain.
- The patched APK is made for Armbat. Installing it directly on a phone was never tried.

## Legal

Boomstick Patcher is an unofficial fan project. It is not affiliated with, authorised or endorsed by Backflip Studios, Metro-Goldwyn-Mayer (MGM) or the Armbat project. "Army of Darkness" and "Army of Darkness Defense" and related names belong to their owners. They are used here only to say what this tool is for.

**This repository contains no game**: no APK, no IPA, no graphics, sounds, music or video. The patches contain the short pieces of text around a change that are needed to find the right place. Larger blocks that a change removes are stored only as a line count and a checksum. The names of the 52 achievements, and most of their English descriptions, are not ours either. Who made what is in [NOTICE](NOTICE).

You need your own, legally obtained copy of the game. The patcher changes only the copy you give it, on your own computer. **Do not share the APKs it makes.** Whether you may change a game you own depends on the law where you live. Please check that yourself; nothing here is legal advice.

The software comes without any warranty. Use it at your own risk, also for your saves.

**Licence:** the code written for this project is under the [GNU General Public License, version 3](LICENSE), copyright (C) 2026 Jan-Eric-B. The licence does not cover anything that belongs to the game.

Want to change something or add a mod? Start with [CONTRIBUTING.md](CONTRIBUTING.md). What is new in each version: [CHANGELOG.md](CHANGELOG.md).
