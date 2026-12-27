"""Write the names of the GameMaker functions the runner implements, one per line, for the compatibility check.

usage: list_builtins.py RUNNER_SOURCE_DIR OUT.txt
"""
import pathlib
import re
import sys


def builtins(source):
    names = set()
    for f in pathlib.Path(source).rglob("*.c"):
        names.update(re.findall(r'VM_registerBuiltin\(\s*\w+\s*,\s*"([^"]+)"', f.read_text(encoding="utf-8", errors="replace")))
    return sorted(names)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    found = builtins(sys.argv[1])
    if len(found) < 500:
        sys.exit(f"only {len(found)} functions found in {sys.argv[1]}: the runner's sources have changed shape")
    pathlib.Path(sys.argv[2]).write_text("".join(n + "\n" for n in found), encoding="utf-8")
    print(f"{len(found)} functions")
