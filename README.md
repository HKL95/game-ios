# game-ios

Builds an iOS runner for a GameMaker (VM bytecode) game on GitHub Actions.
Runner: [Butterscotch iOS fork](https://github.com/bclarke123/undertale-ios) (AGPL-3.0) plus the patches in `ios/`.

**This repository contains no game files.** The workflow produces an unsigned IPA with the runner only.
Game data is added on your own PC:

    python tools/make_ipa.py MMXVN-runner.ipa "path\to\game folder" MMXVN.ipa

Every file in the game folder goes in, except programs, installers and archives.

Then sign and install `MMXVN.ipa` with Sideloadly or AltStore. Do not share the finished IPA.
