"""Writes a short report about your game, to spot what the iOS runner is missing. It changes nothing.

The report lists the game folder's file names, the functions data.win calls and its shader source code.
"""
import mmap
import os
import struct
import sys


def main(game_dir, out_path):
    lines = ["== FILES"]
    for folder, subfolders, files in os.walk(game_dir):
        subfolders[:] = sorted(d for d in subfolders if d != ".git")
        for name in sorted(files):
            path = os.path.join(folder, name)
            lines.append(f"{os.path.relpath(path, game_dir)}\t{os.path.getsize(path)}")

    with open(os.path.join(game_dir, "data.win"), "rb") as f:
        data = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
        if data[:4] != b"FORM":
            sys.exit("data.win is not a GameMaker data file")

        def number(offset):
            return struct.unpack_from("<I", data, offset)[0]

        def text(offset):
            return data[offset:data.find(b"\0", offset)].decode("utf-8", "replace") if offset else ""

        chunks, pos = {}, 8
        while pos + 8 <= len(data):
            chunks[data[pos:pos + 4]] = pos + 8
            pos += 8 + number(pos + 4)

        func = chunks[b"FUNC"]
        lines.append("== FUNCTIONS")
        lines += sorted({text(number(func + 4 + i * 12)) for i in range(number(func))})

        shdr = chunks[b"SHDR"]
        for i in range(number(shdr)):
            entry = number(shdr + 4 + i * 4)
            if entry:
                lines.append(f"== SHADER {i} {text(number(entry))}")
                lines.append(text(number(entry + 12)))  # the GLSL ES fragment shader, the one iOS uses

    with open(out_path, "w", encoding="utf-8") as out:
        out.write("\n".join(lines) + "\n")
    print("wrote", out_path)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("usage: check_game.py GAME_DIR OUT.txt")
    main(*sys.argv[1:])
