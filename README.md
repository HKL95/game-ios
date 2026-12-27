# game-ios

**GM2IPA** turns a GameMaker game (VM bytecode) into an iOS app, on a Windows PC.
Runner: [Butterscotch](https://github.com/MrPowerGamerBR/Butterscotch) (AGPL-3.0), with the iOS support from
[undertale-ios](https://github.com/bclarke123/undertale-ios) and this repository's own changes (`ios/port.patch`,
applied by `ios/patch.py`).

**This repository contains no game files.** GitHub Actions builds the iOS runner once and packs it into the converter;
your game is added on your own PC and never leaves it.

## Making an app

1. Open the latest successful run of **Build converter** under Actions and download **GM2IPA-windows**.
2. Unzip it and run `GM2IPA.exe`. Windows may warn about an unsigned program: choose *More info*, then *Run anyway*.
3. Choose the folder of the built game (the one with `data.win`), check the name, and press **Make the IPA**.
4. Open the IPA in LiveContainer, or sign and install it with Sideloadly or AltStore. Do not share the finished IPA.

The converter needs no Python or other tools. It tells you before packing if a game cannot work (YYC builds hold
machine code, not scripts) and which functions the runner lacks. A clean report does not promise a game plays
perfectly; the runner is still incomplete.

| Field | Meaning |
|---|---|
| App ID | Identifies the app on the phone. Keep it the same when you rebuild a game, or it starts with no saves. |
| Icon | Any picture. Empty uses the icon of the game's `.exe`. |
| Buttons send | *Automatic* presses keyboard keys for games without controller support. |
| Control settings | Starting settings for this game, as `env.txt` lines, e.g. `KEY_A=SPACE`. |

The choices are remembered for each game folder. Every file in the folder goes into the app, except programs,
installers and archives.

From a terminal, with `runner.ipa` and `builtins.txt` from the **runner** artifact in one folder (needs Pillow):

    python tools/gm2ipa/gm2ipa.py "path\to\game folder" MyGame.ipa --runner path\to\runner.ipa

## In the app

The game opens on a settings screen: TV or monitor, on-screen buttons, controller sticks, button mapping, and whether
the game reads a gamepad or the keyboard. `LAUNCHER=0` in `env.txt` skips the screen.

In the app's Documents folder (reachable from the Files app):

* `env.txt`: the settings, also editable by hand
* `save/`: the game's saves. Saves made by earlier builds directly in Documents are moved here on first launch.
* `butterscotch.log`: the log of the last run

With a display connected, the game fills it and the phone holds the buttons. `EXTERNAL_DISPLAY=0` leaves the display
mirroring the phone instead.

## Reproducing a gameplay bug

    python tools/make_debug_zip.py "path\to\game folder" game-debug.zip

Packs the game's code, rooms and text with the art and sound blanked out. It is still your game: send it only to
whoever is debugging it, and never commit it.
