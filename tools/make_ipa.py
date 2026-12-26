"""Add your own game files to the runner-only IPA built by GitHub Actions."""
import pathlib
import sys
import zipfile

PATTERNS = ["data.win", "audiogroup*.dat", "locale_*.csv", "*.ogg", "options.ini"]


def main(runner_ipa, game_dir, out_ipa):
    game = pathlib.Path(game_dir)
    if not (game / "data.win").is_file():
        sys.exit(f"No data.win in {game}")
    files = sorted({f for p in PATTERNS for f in game.glob(p)})
    with zipfile.ZipFile(runner_ipa) as src, zipfile.ZipFile(out_ipa, "w", zipfile.ZIP_DEFLATED, compresslevel=1) as dst:
        app = next(n for n in src.namelist() if n.endswith(".app/"))
        # Reusing each ZipInfo keeps the executable permission bits
        for info in src.infolist():
            dst.writestr(info, src.read(info))
        for f in files:
            print("adding", f.name)
            dst.write(f, app + f.name)
    print("wrote", out_ipa)


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit("usage: make_ipa.py RUNNER.ipa GAME_DIR OUT.ipa")
    main(*sys.argv[1:])
