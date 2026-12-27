"""Add your own game files to the runner-only IPA built by GitHub Actions."""
import pathlib
import sys
import zipfile

# Programs, installers and archives are no use on iOS. Everything else in the game folder goes in.
SKIP = {".exe", ".dll", ".ipa", ".apk", ".zip", ".7z", ".rar", ".msi", ".pdb", ".bat", ".cmd", ".ps1", ".py",
        ".lnk", ".url", ".log", ".dylib", ".so"}


def game_files(game):
    for f in sorted(game.rglob("*")):
        parts = f.relative_to(game).parts
        if f.is_file() and f.suffix.lower() not in SKIP and not any(p.startswith(".") for p in parts):
            yield f, "/".join(parts)


def main(runner_ipa, game_dir, out_ipa):
    game = pathlib.Path(game_dir)
    if not (game / "data.win").is_file():
        sys.exit(f"No data.win in {game}")
    total = count = 0
    with zipfile.ZipFile(runner_ipa) as src, zipfile.ZipFile(out_ipa, "w", zipfile.ZIP_DEFLATED, compresslevel=1) as dst:
        app = next(n for n in src.namelist() if n.endswith(".app/"))
        # Reusing each ZipInfo keeps the executable permission bits
        for info in src.infolist():
            dst.writestr(info, src.read(info))
        taken = {n.lower() for n in src.namelist()}
        for f, name in game_files(game):
            if (app + name).lower() in taken:
                print("skipping (the runner has a file of this name)", name)
                continue
            if f.suffix.lower() != ".ogg":
                print("adding", name)
            dst.write(f, app + name)
            total += f.stat().st_size
            count += 1
    print(f"wrote {out_ipa}: {count} game files, {total / 1e6:.0f} MB before compression")


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit("usage: make_ipa.py RUNNER.ipa GAME_DIR OUT.ipa")
    main(*sys.argv[1:])
