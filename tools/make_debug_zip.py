"""Pack the game's logic, without its art and sound, so a gameplay bug can be reproduced on another computer.

Textures and audio inside data.win are overwritten with zeros, which zip down to almost nothing. Code, rooms,
objects, collision masks and text are kept. The original files are not touched.
"""
import pathlib
import struct
import sys
import zipfile

TEXT_FILES = {".csv", ".ini", ".json", ".txt", ".cfg"}
TEXTURE_STARTS = (b"\x89PNG\r\n\x1a\n", b"fioq", b"2zoq")


def u32(data, at):
    return struct.unpack_from("<I", data, at)[0]


def blank(data):
    """Zeroes texture and audio data in place, keeping every offset where it was."""
    if data[:4] != b"FORM":
        sys.exit("data.win does not look like a GameMaker data file")
    at = 8
    while at + 8 <= len(data):
        name, size = bytes(data[at:at + 4]), u32(data, at + 4)
        body, end = at + 8, at + 8 + size
        if name == b"TXTR":
            found = [i for i in (data.find(magic, body, end) for magic in TEXTURE_STARTS) if i >= 0]
            if found:
                first = min(found)
                data[first:end] = bytes(end - first)
        elif name == b"AUDO":
            for i in range(u32(data, body)):
                entry = u32(data, body + 4 + 4 * i)
                if entry:
                    length = u32(data, entry)
                    data[entry + 4:entry + 4 + length] = bytes(length)
        at = end


def main(game_dir, out_zip):
    game = pathlib.Path(game_dir)
    if not (game / "data.win").is_file():
        sys.exit(f"No data.win in {game}")
    data = bytearray((game / "data.win").read_bytes())
    blank(data)
    with zipfile.ZipFile(out_zip, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        z.writestr("data.win", bytes(data))
        for f in sorted(game.rglob("*")):
            if f.is_file() and f.suffix.lower() in TEXT_FILES and f.stat().st_size < 2_000_000:
                z.write(f, f.relative_to(game).as_posix())
        names = z.namelist()
    size = pathlib.Path(out_zip).stat().st_size / 1e6
    print(f"wrote {out_zip}: {size:.1f} MB, {len(names)} files")
    for name in names:
        print("  ", name)


if __name__ == "__main__":
    if len(sys.argv) not in (2, 3):
        sys.exit("usage: make_debug_zip.py GAME_DIR [OUT.zip]")
    main(sys.argv[1], sys.argv[2] if len(sys.argv) == 3 else "mmxvn-debug.zip")
