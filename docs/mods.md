# All mods

Every mod of the patcher, grouped as on the Mods page in the game. How to install the patcher and choose a preset: [README](../README.md).

- [How to read this page](#how-to-read-this-page)
- [Battle](#battle)
- [Menus](#menus)
- [Sound](#sound)
- [Fixes](#fixes)
- [Mods that need a file of yours](#mods-that-need-a-file-of-yours)

## How to read this page

The line under each title says three things:

- **The name** to use on the command line, such as `fast-forward`.
- **How you get it.** *Switch* means that the presets `recommended` and `full` contain it and you turn it on and off in the game; the state after it is the one `recommended` starts with. *Fix* means that every preset contains it and it has no switch. *On request* means that no preset contains it: add it with `--add NAME`.
- **Whose work it is**, for the extras. *Hidden*: Backflip made it, and it is in your version, but switched off. *Older*: from another version of the game. *Ours*: new.

The pictures are small pieces of real screens from a phone. Some show a test version from before the first release, and the two halves of a picture can come from different battles, so look at the thing the text names. Mods without a picture are those you hear or feel but do not see, and those with no useful pair of pictures yet. Who owns what the pictures show: [NOTICE](../NOTICE).

## Battle

### Fast forward

`fast-forward` | switch, on | ours

A button beside PAUSE switches between normal and double speed. The game remembers your choice, also for the next battles. Music and the pitch of sounds stay normal.

![Upper left corner of a battle. Off: only the pause button. On: a button with a blue arrow and the text 1x beside it](images/fast-forward.jpg)

### Damage numbers

`damage-numbers` | switch, off | hidden

Numbers over units, Ash and the book gate show damage and healing.

![Skeletons at the gate. Off: no numbers. On: cream numbers over the skeletons and a red minus 186 over the gate](images/damage-numbers.jpg)

### Enemy catch-up

`enemy-catch-up` | switch, on | ours

A hidden rule of the original: the farther you push, the faster the next enemies come, up to 5 times. Off gives you a steady pace, which is easier than the original. The rule is Backflip's, the switch is ours.

### Endless 2011

`endless-2011` | switch, off | older

The endless mode of iPhone version 1.0.1: other enemies, and no upper limit. It keeps its own best score.

### Endless flute skeletons

`endless-roster` | switch, off | hidden

Flute skeletons join the endless waves and make others stronger. A mistake in the code had kept them out.

### Restart button

`restart-button` | switch, on | hidden

After a defeat: play the same wave again at once, without the shop. In endless mode it starts a new run.

![The defeat screen. Off: only the button continue. On: a second button with a round arrow beside it](images/restart-button.jpg)

### Explosive Arsenal

`arsenal` | switch, off | hidden

New top levels: archers 11 and 12 shoot explosive arrows, wall catapults 6 throw explosive rocks. Makes you stronger.

![The archer at his highest level in the shop. Off: 139 damage and 716 health. On: 168 damage and 1030 health](images/arsenal.jpg)

### iPad button layout

`tablet-hud` | switch, off | hidden

The battle buttons stand as on the iPad: skills at the bottom right, the smithy above the first troop button.

![Two battles. Off: skills at the top right, smithy beside the troops. On: skills at the bottom right, smithy above the troops](images/tablet-hud.jpg)

### Gold counter

`battle-gold` | switch, off | hidden

Shows your gold during the battle, under the health bar of Ash.

![Health bar of Ash. Off: nothing under it. On: a coin and the number 4994 under it](images/battle-gold.jpg)

### Flying books

`flying-books` | switch, off | hidden

The flying books glide in from the sky instead of walking in. Nobody can hit them before they land.

![Four moments with the switch on: a red book comes over the wall, glides down past Ash and arrives near the ground](images/flying-books.jpg)

### Trailer look

`trailer-look` | switch, off | older

Details from the trailer of 2011: golden book, UNDEAD banner, padlocks in empty troop places, plain wave bar, and a red number over units that another skeleton makes stronger.

![The flying book in battle. Off: red. On: golden](images/trailer-look.jpg)

![The banner of a big wave. Off: INCOMING ENEMY HORDE. On: INCOMING UNDEAD HORDE](images/trailer-look-banner.jpg)

## Menus

### Mods page

`mods-menu` | in every build | ours

The button MODS in Options opens a page that lists every mod and switches the extras.

![The tab MENUS of the Mods page with the rows Downgrade, Our polish and Achievement messages, each with an ON button](images/mods-menu.jpg)

### Downgrade

`downgrade` | switch, off | hidden

In the info window of the shop you can sell one level for 60 % of its price. Weapons cannot be sold. With Our polish on, the game asks first.

![The info window of Ash with a DOWNGRADE button for plus 510 gold, and the question whether to sell level 4](images/downgrade.jpg)

### Our polish

`polished-look` | switch, on | ours

On: our nicer look for the extras you use. Off: everything looks as Backflip left it.

![The debug menu. Off: plain blue texts on white. On: stone buttons in two columns](images/polished-look.jpg)

### Achievement messages

`offline-achievements` | switch, on | hidden

The 52 achievements work again, without internet. The switch is for the message and the sound; the list behind the trophy in the main menu is always there.

![The message Achievement unlocked, Hoarder, over the shop, and the list of achievements with the progress of each](images/offline-achievements.jpg)

### Demo start

`demo-start` | a button on the Mods page | hidden

Jumps to wave 20 with 10,000 gold, two weapons and level 4 troops. **Only Reset Game undoes it.**

![The question before Demo start, with the buttons Cancel and Start](images/demo-start.jpg)

### Painted English words

`original-lettering` | switch, off | hidden

PLAY, VICTORY and other words as Backflip painted them, in every language. In English it only adds the word ENDLESS in Options.

![Options in a German game. Off: typed German words such as OPTIONEN. On: painted English words such as OPTIONS](images/original-lettering.jpg)

### Leaderboards

`leaderboards` | switch, on | hidden

The second button of the iPhone version. It shows your own records, there is no online list.

![The list with three records: Most Gold Ever, Endless Mode Survivor and Endless 2011](images/leaderboards.jpg)

### Debug menu

`debug-menu` | switch, off | hidden

The cheats of the developers: gold, waves, unlocks. **RESET ALL DATA in there deletes your save at once, without asking.** The pictures of [Our polish](#our-polish) show both looks of this menu.

### Skip logos

`skip-logos` | on request | ours

The two logos play only at the first start. Later starts are 6 seconds shorter.

### Free coins

`free-coins` | on request | ours

The coin shop opens again and gives its gold for nothing.

### Intro video HD

`ios-intro-video` | on request, needs your iPhone IPA | older

The sharper intro video of the iPhone version, with stereo sound.

### Offline Legal page

`offline-legal` | on request, needs your saved copy of the web page

*Legal* in Options opens a stored copy of Backflip's legal page inside the game. Without this mod, or with its switch off, it opens the web page, which needs internet.

![Legal in Options without internet. Off: the error Web page not available. On: the stored page with a note from the patch](images/offline-legal.jpg)

### Privacy button

`privacy-button` | on request, needs your saved copy of the web page

Brings back the Privacy button of the main menu and lets it open a stored copy of Backflip's privacy policy.

![Lower right corner of the main menu. Off: ENDLESS and OPTIONS. On: a Privacy button under OPTIONS](images/privacy-button.jpg)

## Sound

None of these has a picture, because you can only hear them.

### Unused recordings

`cut-sounds` | switch, off | hidden

Plays 9 recordings that are in every version and were never heard: catapults, witch, pit, Ash.

### Sound set iOS

`ios-audio` | on request, needs your iPhone IPA and ffmpeg | older

The clearer sounds and music of the iPhone version.

`ios-audio-faded` is the same set; voices that stop abruptly end with a short fade.

### Sound set from Android 110

`android110-audio` | on request, needs your Android 1.1.0 APK and ffmpeg | older

The same clearer sounds from Android 1.1.0. The music stays as it is.

`android110-audio-faded` is the same set with the short fade.

### Missing hit sounds

`old-sounds` | on request, needs your iPhone IPA or Android 1.1.0 APK, and ffmpeg | older

Hits with spears and peasant swords make a sound. On Android they were silent.

## Fixes

The fixes are in every preset and have no switch. The exceptions are the two other picture formats and `msaa`, which you ask for.

Every build also cuts the game off from its old online services (adverts, purchases, statistics, push messages). Their servers are gone.

### Widescreen

`aspect-hybrid` | fix

The original stretches its picture on every wide screen. Now the battle fills the whole screen and the menus are at most 16:9, with black bars beside them.

Two other formats can take its place, on request:

- `aspect-16x9`: battle and menus at most 16:9, with black bars.
- `aspect`: battle and menus over the full width. On very wide screens the menu pictures lose a little at the top and bottom.

![The same battle three times. Original: everything is stretched sideways. aspect-hybrid: right proportions over the whole width. aspect-16x9: right proportions with black bars at the sides](images/aspect.jpg)

### Menu backgrounds

`native-backgrounds` | fix

The backgrounds of Options and of the upgrade shop keep their 3:2 shape, centered, instead of stretching.

![Options. Before: the picture and its title are stretched. After: right proportions with black strips at the sides](images/native-backgrounds.jpg)

### Intro video black bars

`video-black-bars` | fix

The bars beside the intro video are pure black instead of dark gray.

### Tower top

`tower-top` | fix

The top of the right gate tower is drawn at the far right of the battle, where the original shows a black block.

### Clean loading screen

`loading-bars` | fix

The loading screen covers the whole display, so there is no gray noise beside it at the start.

### Anti-aliasing

`msaa` | on request | ours

Slightly smoother edges. Hardly visible.

![The edge of a shield, enlarged 6 times. Before: hard steps. After: a softer edge](images/msaa.jpg)

### Faster touch

`touch-first` | fix

Touches count one frame sooner.

### Back closes pages

`page-back` | fix

Back closes the Legal page again, and the Privacy page where it exists. On Android 16 the game was stuck there.

### Audio 44 kHz

`audio-44k` | fix

The game mixes its sound at 44,100 Hz instead of 24,000 Hz, so it is clearer.

### 64 sound channels

`fmod-64ch` | fix

The game can play 64 sounds at once instead of 32.

### Boss music

`boss-music` | fix

Eleven waves have their second battle music back: 10, 15, 20, 25, 30, 35, 40, 45, 48, 49 and 50.

### Letter spacing

`font-kerning` | fix

Letters no longer run into each other.

![The Portuguese button VOLTAR and the title Wave 17. Before: letters overlap. After: every letter stands free](images/font-kerning.jpg)

### Text layout

`text-fit` | fix

Long translated texts have room, and the text buttons in Options react where their text is.

### Text corrections

`text-fixes` | fix

Spelling and grammar in English, French, German, Italian, Spanish and Portuguese. The question before you quit is translated in every language.

### Legal in capitals

`legal-capitals` | fix

Options writes LEGAL in capitals, like the buttons beside it. German keeps *Rechtliches*.

![The button in Options. Before: Legal. After: LEGAL](images/legal-capitals.jpg)

### No Restore Purchases

`hide-restore-purchases` | fix

The button "Restore Purchases" in Options is gone, because purchases no longer work.

![Lower right corner of Options. Before: RESTORE PURCHASES stands under RESET GAME. After: it is gone](images/hide-restore-purchases.jpg)

### No Buy coins

`hide-buy-coins` | fix

The buttons "Buy coins" in the upgrade shop and in its info window are gone, because purchases no longer work.

### No free-coins ad

`no-free-coins-ad` | fix

The button "Free coins", which played an advert, and its reminder are gone.

### No purchase warning

`no-iap-warning` | fix

The first start no longer warns that purchases cost real money.

### No rating prompt

`no-rating-prompt` | fix

The game no longer asks for a rating after waves 14, 29 and 44.

### No Privacy button

`hide-dead-links` | fix

The Privacy button in the main menu is hidden, because its web page is gone. [Privacy button](#privacy-button) brings it back with a stored page.

## Mods that need a file of yours

- An IPA is the file of an iPhone app. Like the game itself, it must be **your own copy**. Give it with `--ipa FILE`, the older APK with `--apk110 FILE`.
- Tested sources are the iPhone version 1.0.1 and the Android version 1.1.0. The patcher checks each sound and the video by itself and stops when one is not a file it knows. An IPA from Apple contains the name and Apple ID of its buyer: never pass it on.
- ffmpeg is a free sound converter: `winget install -e --id Gyan.FFmpeg`, then open a new window.
- Only one of the four sound sets can be in a build, and only one of the picture formats.
- `offline-legal` and `privacy-button` need an exact copy of the page that you saved yourself; the files `patches/gen/offline-legal.gen` and `patches/gen/privacy-button.gen` say which.
