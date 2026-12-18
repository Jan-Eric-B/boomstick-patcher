# Save data

## Where it is

Armbat keeps the data of the game on the phone in

```text
/storage/emulated/0/armbat/android/data/com.backflipstudios.android.aodd/
```

The save is the file `files/userdata/defaultuser` in there. The game writes it every few seconds, also during a battle, so close Armbat before you copy or replace it.

## Format

Found by reading `libgame.so` of 1.1.1 and confirmed on real saves. The file is a protobuf message with three fields:

| Field | What |
|---|---|
| 1 | the time of writing, in Unix seconds |
| 2 | a checksum of 16 bytes: the MD5 of the payload, followed by 256 bytes of a fixed key in the engine that begin at `time % 64` |
| 3 | the payload: groups of keys and values, again protobuf |

**The key belongs to the game and is not in this repository.** `decode-save.py` reads it from your own `libgame.so` or 1.1.1 APK: from `--libgame FILE`, the variable `AODD_LIBGAME`, or `apk111` in `local.conf`. Never write it into a file, an issue or a test.

| Group | Holds |
|---|---|
| `gold` | the gold now, all gold ever, gold bought with real money |
| `wave` | the progress |
| `custom` | chosen troops and skills, endless mode, and all keys of this project |
| `system`, `locked` | other states of the game |

## Our keys

All are in the group `custom` and begin with `aodd_`.

| Key | What |
|---|---|
| `aodd_mod_<name>` | the switch of a mod, with `_` for `-`: 1 on, 0 off. No value: the player has not chosen, the start state of the build counts. `endless-2011` uses `aodd_endless_2011` |
| `aodd_ach_*` | progress of the achievements |
| `aodd_endless_2011_score` | the best score of that mode |
| `aodd_speed` | the chosen battle speed |
| `aodd_demo_unlocks` | set by Demo start: troops and skills unlock at half the wave number |
| `aodd_err_<name>` | the first error of a mod: content id of the build, then the message |

These names are a promise to players: they keep their name and their meaning. Keys of a mod that is not in the build stay in the save and count again later.

Options > Reset Game keeps the switches and the gold bought with real money, and clears the rest. DEBUG > RESET ALL DATA clears everything.

## Tools

Both need your own files, as described above. `save-backup.sh` also needs bash (on Windows Git Bash), adb and a phone with USB debugging.

**Where the backups lie:** in the folder `backups` beside your signing key, on Windows `%APPDATA%\boomstick-patcher\backups`. The script prints the folder each time. It is outside the folder of the patcher on purpose: you can unpack a new version into a new folder and delete the old one, and `list` still shows every backup. The key `backups` in `local.conf` names another folder, which must exist.

```bash
bash save-backup.sh backup --label before-test --stop    # --stop closes Armbat first
bash save-backup.sh list
bash save-backup.sh restore BACKUP_FOLDER
python -I decode-save.py FILE                            # the save as readable keys; also --oneline, --json, --raw
```

- **`backup`** copies the data folder into `<date-time>-<label>/` and compares the checksum of every file. A finished backup contains `backup.info`; a file `backup.incomplete` means that it did not finish.
- **`restore`** takes only a finished backup whose save has a correct checksum. It closes Armbat, makes a backup of the present state, copies, and compares again on the phone. It never deletes on the phone; files that are only there stay and are listed. It is done when it prints `VERIFIED: N files restored`.
- `restore --save-only` leaves out everything except the save and the settings of the app. `--force` also accepts a backup without `backup.info` or without a list of checksums, and a save that does not decode cleanly. It never skips closing Armbat, the safety backup or the comparison at the end.
- `-s SERIAL` and `--dry-run` stand before the command, for example `bash save-backup.sh --dry-run backup`.
- `decode-save.py` ends with 0 when the checksum is right, 1 when it is wrong, 2 when it cannot read the file or has no key.

Take a backup before every test on a phone, and restore it afterwards.
