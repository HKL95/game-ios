# game-ios

Builds an iOS runner for a GameMaker (VM bytecode) game on GitHub Actions.
Runner: [Butterscotch](https://github.com/MrPowerGamerBR/Butterscotch) (AGPL-3.0), with the iOS support from
[undertale-ios](https://github.com/bclarke123/undertale-ios) and this repository's own changes (`ios/port.patch`,
applied by `ios/patch.py`).

**This repository contains no game files.** The workflow produces an unsigned IPA with the runner only.
Game data is added on your own PC:

    python tools/make_ipa.py MMXVN-runner.ipa "path\to\game folder" MMXVN.ipa

Every file in the game folder goes in, except programs, installers and archives.

Then sign and install `MMXVN.ipa` with Sideloadly or AltStore, or open it in LiveContainer. Do not share the finished IPA.

## Settings

The game opens on a settings screen: TV or monitor, on-screen buttons, controller sticks and button mapping. They are
saved in `env.txt` in the app's Documents folder, which can also be edited by hand (from the settings screen or the
Files app). `LAUNCHER=0` skips the screen.

With a display connected, the game fills it and the phone holds the buttons. `EXTERNAL_DISPLAY=0` leaves the display
mirroring the phone instead.

Earlier builds saved some settings files wrongly, which made buttons stick. The app renames such a file to
`<name>.broken` when it starts, and the game writes a fresh one.

## Reproducing a gameplay bug

    python tools/make_debug_zip.py "path\to\game folder" mmxvn-debug.zip

Packs the game's code, rooms and text with the art and sound blanked out. It is still your game: send it only to
whoever is debugging it, and never commit it.
