"""Turn a GameMaker game folder into an iOS app: check the game, then pack it with the prebuilt runner.

Used by the window in gm2ipa.py. Needs only Pillow (for icons) beyond the standard library.
"""
import io
import json
import mmap
import os
import pathlib
import plistlib
import re
import struct
import zipfile

import exeicon

DATA_NAMES = ("data.win", "game.unx", "game.droid", "game.ios")
# Programs, installers and archives are no use on iOS. Everything else in the game folder goes in.
SKIP = {".exe", ".dll", ".ipa", ".apk", ".zip", ".7z", ".rar", ".msi", ".pdb", ".bat", ".cmd", ".ps1", ".py",
        ".lnk", ".url", ".log", ".dylib", ".so", ".part"}
ICON_FILES = {"AppIcon60x60@2x.png": 120, "AppIcon60x60@3x.png": 180,
              "AppIcon76x76@2x~ipad.png": 152, "AppIcon83.5x83.5@2x~ipad.png": 167}
INPUT_CHOICES = ("auto", "gamepad", "keyboard")


class ConvertError(Exception):
    """Something the person can act on; the message is shown as it is."""


# ---- reading the game ----

class GameInfo:
    def __init__(self):
        self.folder = None      # where the game's files are
        self.data = None        # the data file
        self.exe = None         # the Windows program, for its icon
        self.name = ""
        self.wad = 0
        self.compiled = False   # YYC: native code instead of bytecode
        self.uses_gamepad = False
        self.functions = []     # built-in functions the game calls


def find_data(folder):
    folder = pathlib.Path(folder)
    if not folder.is_dir():
        raise ConvertError(f"There is no folder at {folder}")
    for place in (folder, folder / "assets"):
        for name in DATA_NAMES:
            if (place / name).is_file():
                return place / name
    hint = ""
    if any(folder.glob("*.yyp")) or any(folder.glob("*.gmx")):
        hint = "\nThis looks like the game's source project. Choose the folder of the built (exported) game."
    elif any(folder.glob("*.exe")):
        hint = ("\nThere is a program here but no data.win. Some games pack it inside the .exe: "
                "open the .exe with 7-Zip and extract it into this folder.")
    elif any(folder.glob("*.zip")):
        hint = "\nExtract the .zip first, then choose the extracted folder."
    raise ConvertError(f"No data.win in {folder}{hint}")


def _chunks(data):
    if data[:4] != b"FORM":
        raise ConvertError("data.win is not a GameMaker data file")
    found, position = {}, 8
    while position + 8 <= len(data):
        name = data[position:position + 4].decode("latin-1")
        size = struct.unpack_from("<I", data, position + 4)[0]
        found[name] = (position + 8, size)
        position += 8 + size
    return found


def _read(data):
    chunks = _chunks(data)

    def number(offset):
        return struct.unpack_from("<I", data, offset)[0]

    strings, strings_size = chunks.get("STRG", (0, 0))

    def text(offset):
        if not strings <= offset < strings + strings_size:  # every name is in the string chunk
            return ""
        end = data.find(b"\0", offset, offset + 4096)
        return data[offset:end].decode("utf-8", "replace") if end > offset else ""

    def names(chunk):
        """The names of a chunk that is a list of pointers to entries starting with a name."""
        if chunk not in chunks or chunks[chunk][1] < 4:
            return set()
        start = chunks[chunk][0]
        count = min(number(start), chunks[chunk][1] // 4)
        return {text(number(number(start + 4 + 4 * i))) for i in range(count)}

    header, header_size = chunks.get("GEN8", (0, 0))
    if header_size < 40 or header + header_size > len(data):
        raise ConvertError("data.win is damaged or incomplete: copy the game again")
    wad = data[header + 1]
    title = ""
    # display name (GameMaker: Studio 1.1 and later), project name, file name
    for offset in ((100,) if wad >= 10 else ()) + (40, 4):
        if offset + 4 <= header_size:
            title = text(number(header + offset)).strip()
            if title.isprintable() and title:
                break
            title = ""

    functions = []
    if "FUNC" in chunks and chunks["FUNC"][1] >= 4:
        start, size = chunks["FUNC"]
        if wad <= 14:
            count, first = size // 12, start
        else:
            count, first = min(number(start), (size - 4) // 12), start + 4
        functions = sorted({text(number(first + 12 * i)) for i in range(count)} - {""})

    code = "CODE" in chunks and chunks["CODE"][1] > 0
    scripts = names("CODE") | names("SCPT") if code else set()
    return title, wad, not code, [f for f in functions if f not in scripts and not f.startswith("gml_")]


def read_game(folder):
    info = GameInfo()
    info.data = find_data(folder)
    info.folder = info.data.parent
    try:
        with open(info.data, "rb") as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as data:
            info.name, info.wad, info.compiled, info.functions = _read(data)
    except ConvertError:
        raise
    except (ValueError, IndexError, struct.error) as error:
        raise ConvertError(f"data.win could not be read ({error})") from error
    info.name = info.name or pathlib.Path(folder).name
    pad = ("gamepad_button_check", "gamepad_button_value", "gamepad_axis_value")
    info.uses_gamepad = any(f.startswith(pad) for f in info.functions)
    programs = [p for p in pathlib.Path(folder).glob("*.exe")
                if not re.search(r"unins|setup|install|crash|redist|unitycrash", p.name, re.I)]
    info.exe = max(programs, key=lambda p: p.stat().st_size, default=None)
    return info


def check_game(info, builtins):
    """(problems that stop the conversion, things worth knowing)"""
    problems, notes = [], []
    if info.compiled:
        problems.append("This game was built with the GameMaker YYC compiler, so it holds Windows machine code "
                        "instead of scripts the runner can read. It cannot be converted.")
    elif not 8 <= info.wad <= 17:
        problems.append(f"This game uses data format {info.wad}; the runner handles 8 to 17.")
    if not info.uses_gamepad:
        notes.append("The game has no controller support, so buttons will press keyboard keys. "
                     "Set which keys under Control settings if the defaults are wrong.")
    if builtins and not info.compiled:
        missing = [f for f in info.functions if f not in builtins]
        if missing:
            shown = ", ".join(missing[:12]) + (f" and {len(missing) - 12} more" if len(missing) > 12 else "")
            notes.append(f"The runner lacks {len(missing)} of the {len(info.functions)} functions this game calls. "
                         f"Many games still play fine, but the parts using these may misbehave: {shown}")
    return problems, notes


def load_builtins(path):
    try:
        return set(pathlib.Path(path).read_text(encoding="utf-8").split())
    except OSError:
        return set()


# ---- names and settings ----

def default_app_id(name):
    slug = re.sub(r"[^a-z0-9]", "", name.lower())[:40]
    return "com.gmport." + (slug or "game")


def check_names(name, app_id):
    if not name.strip():
        raise ConvertError("Give the app a name")
    if not re.fullmatch(r"[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+", app_id):
        raise ConvertError("The app ID may only hold letters, digits, hyphens and dots, like com.gmport.mygame")


def game_defaults(info, input_mode, extra):
    """The text of gamedefaults.env: what this game should start with."""
    if input_mode not in INPUT_CHOICES:
        raise ConvertError(f"Controls must be one of {', '.join(INPUT_CHOICES)}")
    lines = []
    for line in extra.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if not re.fullmatch(r"[A-Za-z0-9_]+\s*=\s*[A-Za-z0-9._]+", line):
            raise ConvertError(f"Control settings: \"{line}\" is not NAME=VALUE, like KEY_A=SPACE")
        lines.append(line)
    keyboard = input_mode == "keyboard" or (input_mode == "auto" and not info.uses_gamepad)
    if keyboard or input_mode == "gamepad":
        lines.append("INPUT=" + ("keyboard" if keyboard else "gamepad"))  # a line typed above comes first and wins
    return "".join(line + "\n" for line in lines)


# ---- icon ----

def make_icons(source, exe):
    """{file name: PNG bytes}, from the chosen picture or else the game's own program. Empty if there is neither."""
    from PIL import Image

    try:
        if source:
            picture = Image.open(source)
        else:
            raw = exeicon.ico_from_exe(exe) if exe else None
            if raw is None:
                return {}
            picture = Image.open(io.BytesIO(raw))
        if picture.format == "ICO":
            picture.size = max(picture.info["sizes"])
        picture = picture.convert("RGBA")
    except (OSError, ValueError, KeyError) as error:
        if source:
            raise ConvertError(f"The icon picture could not be read ({error})") from error
        return {}
    # iOS wants a square without see-through parts
    side = max(picture.size)
    square = Image.new("RGBA", (side, side), (18, 18, 24, 255))
    square.alpha_composite(picture, ((side - picture.width) // 2, (side - picture.height) // 2))
    # Small pixel-art icons stay crisp when enlarged without smoothing
    enlarge = Image.Resampling.NEAREST if side <= 64 else Image.Resampling.LANCZOS
    icons = {}
    for name, size in ICON_FILES.items():
        out = io.BytesIO()
        square.resize((size, size), enlarge if size > side else Image.Resampling.LANCZOS).convert("RGB").save(out, "PNG")
        icons[name] = out.getvalue()
    return icons


def _patched_plist(raw, name, app_id, icons):
    plist = plistlib.loads(raw)
    plist["CFBundleIdentifier"] = app_id
    plist["CFBundleName"] = name
    plist["CFBundleDisplayName"] = name
    if icons:
        def primary(*files):
            return {"CFBundlePrimaryIcon": {"CFBundleIconFiles": list(files)}}
        plist["CFBundleIcons"] = primary("AppIcon60x60")
        plist["CFBundleIcons~ipad"] = primary("AppIcon60x60", "AppIcon76x76", "AppIcon83.5x83.5")
    return plistlib.dumps(plist, fmt=plistlib.FMT_BINARY)


# ---- packing ----

def game_files(folder):
    for f in sorted(pathlib.Path(folder).rglob("*")):
        parts = f.relative_to(folder).parts
        if f.is_file() and f.suffix.lower() not in SKIP and not any(p.startswith(".") for p in parts):
            yield f, "/".join(parts)


def convert(info, runner, out, name, app_id, icon=None, input_mode="auto", extra="", progress=None):
    """Writes the IPA and returns a one-line summary. progress is called with a fraction from 0 to 1."""
    name, app_id = name.strip(), app_id.strip()
    check_names(name, app_id)
    defaults = game_defaults(info, input_mode, extra)
    out = pathlib.Path(out)
    if out.suffix.lower() != ".ipa":
        raise ConvertError("The output file must end in .ipa")
    if not out.parent.is_dir():
        raise ConvertError(f"There is no folder {out.parent}")
    icons = make_icons(icon, info.exe)

    files = [(f, "data.win" if f == info.data else n) for f, n in game_files(info.folder)]
    total = sum(f.stat().st_size for f, _ in files) or 1
    partial = out.with_name(out.name + ".part")
    try:
        with zipfile.ZipFile(runner) as source, \
                zipfile.ZipFile(partial, "w", zipfile.ZIP_DEFLATED, compresslevel=1) as target:
            app = next((n[:-len("Info.plist")] for n in source.namelist()
                        if re.fullmatch(r"Payload/[^/]+\.app/Info\.plist", n)), None)
            if app is None:
                raise ConvertError("The runner inside this converter is damaged: download the converter again")
            ours = {app + "gamedefaults.env"} | {app + n for n in icons}
            taken = {n.lower() for n in ours}
            # Reusing each ZipInfo keeps the executable permission bits
            for entry in source.infolist():
                if entry.filename in ours:
                    continue
                content = source.read(entry)
                if entry.filename == app + "Info.plist":
                    content = _patched_plist(content, name, app_id, icons)
                target.writestr(entry, content, compress_type=zipfile.ZIP_DEFLATED)
                taken.add(entry.filename.lower())
            for icon_name, content in icons.items():
                target.writestr(app + icon_name, content)
            target.writestr(app + "gamedefaults.env", defaults)

            done = count = 0
            for f, relative in files:
                if (app + relative).lower() not in taken:
                    target.write(f, app + relative)
                    taken.add((app + relative).lower())
                    count += 1
                done += f.stat().st_size
                if progress:
                    progress(done / total)
        os.replace(partial, out)
    except zipfile.BadZipFile as error:
        raise ConvertError(f"The runner inside this converter is damaged ({error})") from error
    except OSError as error:
        raise ConvertError(f"Could not write the app: {error}") from error
    finally:
        if partial.exists():
            partial.unlink()
    icon_note = "" if icons else ", no icon found"
    return f"{out.name}: {count} game files, {out.stat().st_size / 1e6:.0f} MB{icon_note}"


# ---- remembered choices ----

def settings_path():
    base = os.environ.get("APPDATA") or os.path.join(os.path.expanduser("~"), ".config")
    return pathlib.Path(base) / "GM2IPA" / "settings.json"


def load_settings():
    try:
        loaded = json.loads(settings_path().read_text(encoding="utf-8"))
        return loaded if isinstance(loaded, dict) else {}
    except (OSError, ValueError):
        return {}


def save_settings(settings):
    try:
        settings_path().parent.mkdir(parents=True, exist_ok=True)
        settings_path().write_text(json.dumps(settings, indent=2), encoding="utf-8")
    except OSError:
        pass  # forgetting the choices is not worth stopping for
