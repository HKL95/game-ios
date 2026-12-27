"""GM2IPA: turn a GameMaker game folder into an iOS app.

Without arguments it opens a window. With them it runs in the terminal:
  gm2ipa.py GAME_DIR OUT.ipa [--runner RUNNER.ipa] [--name N] [--id ID] [--icon PNG] [--controls auto|gamepad|keyboard]
"""
import argparse
import pathlib
import queue
import sys
import tempfile
import threading

import core

# PyInstaller unpacks the files packed into the exe here
HERE = pathlib.Path(getattr(sys, "_MEIPASS", pathlib.Path(__file__).resolve().parent))
RUNNER = HERE / "runner.ipa"
BUILTINS = HERE / "builtins.txt"
CONTROL_LABELS = {"auto": "Automatic", "gamepad": "Controller buttons", "keyboard": "Keyboard keys"}
KEY_HELP = "One per line, only what differs from the defaults. Jump on space, for example:  KEY_A=SPACE"


def version():
    try:
        return (HERE / "version.txt").read_text(encoding="utf-8").strip()
    except OSError:
        return "from source"


class App:
    def __init__(self, root, runner=RUNNER, remember=True):
        import tkinter as tk
        from tkinter import ttk

        self.tk, self.root, self.runner, self.remember = tk, root, pathlib.Path(runner), remember
        self.builtins = core.load_builtins(BUILTINS if BUILTINS.exists() else self.runner.with_name("builtins.txt"))
        self.settings = core.load_settings() if remember else {}
        self.info = None
        self.messages = queue.Queue()
        self.busy = False

        root.title(f"GM2IPA: GameMaker game to iPhone app ({version()})")
        frame = ttk.Frame(root, padding=14)
        frame.grid(sticky="nsew")
        root.columnconfigure(0, weight=1)
        root.rowconfigure(0, weight=1)
        frame.columnconfigure(1, weight=1)

        self.folder, self.name, self.app_id = tk.StringVar(), tk.StringVar(), tk.StringVar()
        self.icon, self.out = tk.StringVar(), tk.StringVar()
        self.controls = tk.StringVar(value=CONTROL_LABELS["auto"])

        def label(row, text):
            ttk.Label(frame, text=text).grid(row=row, column=0, sticky="nw", pady=4, padx=(0, 10))

        def path_row(row, text, variable, browse):
            label(row, text)
            entry = ttk.Entry(frame, textvariable=variable, width=62)
            entry.grid(row=row, column=1, sticky="ew", pady=4)
            ttk.Button(frame, text="Browse...", command=browse).grid(row=row, column=2, padx=(8, 0))
            return entry

        entry = path_row(0, "Game folder", self.folder, self.browse_folder)
        entry.bind("<Return>", lambda event: self.open_game())
        entry.bind("<FocusOut>", lambda event: self.open_game())

        self.report = tk.Text(frame, height=8, width=70, wrap="word", state="disabled", relief="solid", borderwidth=1,
                              font="TkDefaultFont", padx=6, pady=4)
        self.report.grid(row=1, column=0, columnspan=3, sticky="nsew", pady=(2, 10))
        self.report.tag_configure("bad", foreground="#b00020")
        frame.rowconfigure(1, weight=1)

        label(2, "App name")
        ttk.Entry(frame, textvariable=self.name).grid(row=2, column=1, sticky="ew", pady=4)
        label(3, "App ID")
        ttk.Entry(frame, textvariable=self.app_id).grid(row=3, column=1, sticky="ew", pady=4)
        ttk.Label(frame, foreground="#666", text="Keep the same ID when you rebuild a game, or the phone starts it "
                                                  "with no saves.").grid(row=4, column=1, columnspan=2, sticky="w")
        path_row(5, "Icon", self.icon, self.browse_icon)
        ttk.Label(frame, foreground="#666", text="Leave empty to use the icon of the game's .exe."
                  ).grid(row=6, column=1, sticky="w")
        label(7, "Buttons send")
        ttk.Combobox(frame, textvariable=self.controls, values=list(CONTROL_LABELS.values()), state="readonly"
                     ).grid(row=7, column=1, sticky="w", pady=4)
        label(8, "Control settings")
        self.extra = tk.Text(frame, height=3, width=50, wrap="none", undo=True, relief="solid", borderwidth=1, padx=4)
        self.extra.grid(row=8, column=1, sticky="ew", pady=4)
        ttk.Label(frame, foreground="#666", text=KEY_HELP).grid(row=9, column=1, columnspan=2, sticky="w")
        path_row(10, "Save app as", self.out, self.browse_out)

        self.progress = ttk.Progressbar(frame, maximum=1.0)
        self.progress.grid(row=11, column=0, columnspan=2, sticky="ew", pady=(12, 0))
        self.button = ttk.Button(frame, text="Make the IPA", command=self.start)
        self.button.grid(row=11, column=2, sticky="e", pady=(12, 0), padx=(8, 0))

        self.say("Choose the folder of a built GameMaker game (the one with data.win in it).")
        last = self.settings.get("last", "")
        if last and pathlib.Path(last).is_dir():
            self.folder.set(last)
            self.open_game()
        self.root.after(100, self.listen)

    def say(self, text, bad=False):
        self.report.configure(state="normal")
        self.report.delete("1.0", "end")
        self.report.insert("end", text, "bad" if bad else "")
        self.report.configure(state="disabled")

    def browse_folder(self):
        from tkinter import filedialog
        chosen = filedialog.askdirectory(title="The game's folder", initialdir=self.folder.get() or None)
        if chosen:
            self.folder.set(chosen)
            self.open_game()

    def browse_icon(self):
        from tkinter import filedialog
        chosen = filedialog.askopenfilename(title="A picture for the icon",
                                            filetypes=[("Pictures", "*.png *.jpg *.jpeg *.ico *.bmp"), ("All", "*.*")])
        if chosen:
            self.icon.set(chosen)

    def browse_out(self):
        from tkinter import filedialog
        current = pathlib.Path(self.out.get()) if self.out.get() else None
        chosen = filedialog.asksaveasfilename(title="Save the app as", defaultextension=".ipa",
                                              filetypes=[("iOS app", "*.ipa")],
                                              initialfile=current.name if current else None,
                                              initialdir=str(current.parent) if current else None)
        if chosen:
            self.out.set(chosen)

    def open_game(self):
        folder = self.folder.get().strip().strip('"')
        if not folder or self.busy or (self.info and folder == self.opened):
            return
        self.info = None
        try:
            info = core.read_game(folder)
        except core.ConvertError as error:
            self.say(str(error), bad=True)
            return
        except OSError as error:
            self.say(f"The folder could not be read: {error}", bad=True)
            return
        self.info, self.opened = info, folder
        saved = self.settings.get("games", {}).get(str(pathlib.Path(folder).resolve()), {})
        self.name.set(saved.get("name", info.name))
        self.app_id.set(saved.get("id", core.default_app_id(info.name)))
        self.icon.set(saved.get("icon", ""))
        self.controls.set(CONTROL_LABELS.get(saved.get("controls", "auto"), CONTROL_LABELS["auto"]))
        self.extra.delete("1.0", "end")
        self.extra.insert("end", saved.get("extra", ""))
        safe = "".join(c for c in info.name if c.isalnum() or c in " -_.").strip() or "game"
        self.out.set(saved.get("out", str(pathlib.Path(folder).resolve().parent / f"{safe}.ipa")))
        problems, notes = core.check_game(info, self.builtins)
        head = f"{info.name}\nController support: {'yes' if info.uses_gamepad else 'no'}. "
        head += "This game cannot be converted." if problems else "Ready to convert."
        self.say("\n\n".join([head] + problems + notes), bad=bool(problems))
        self.button.configure(state="disabled" if problems else "normal")

    def choices(self):
        labels = {v: k for k, v in CONTROL_LABELS.items()}
        return {"name": self.name.get().strip(), "id": self.app_id.get().strip(), "icon": self.icon.get().strip(),
                "controls": labels[self.controls.get()], "extra": self.extra.get("1.0", "end").strip(),
                "out": self.out.get().strip().strip('"')}

    def start(self):
        if self.busy:
            return
        if self.folder.get().strip().strip('"') != getattr(self, "opened", None):
            self.info = None
        self.open_game()
        if not self.info:
            return
        chosen = self.choices()
        if self.remember:
            self.settings["last"] = self.opened
            self.settings.setdefault("games", {})[str(pathlib.Path(self.opened).resolve())] = chosen
            core.save_settings(self.settings)
        self.busy = True
        self.button.configure(state="disabled")
        self.progress["value"] = 0
        self.say("Packing the game...")
        info = self.info

        def work():  # off the window's thread, so it stays responsive
            try:
                done = core.convert(info, self.runner, chosen["out"], chosen["name"], chosen["id"],
                                    icon=chosen["icon"] or None, input_mode=chosen["controls"], extra=chosen["extra"],
                                    progress=lambda part: self.messages.put(("progress", part)))
                self.messages.put(("done", done))
            except core.ConvertError as error:
                self.messages.put(("failed", str(error)))
            except Exception as error:  # anything else must still reach the person
                self.messages.put(("failed", f"Something went wrong: {type(error).__name__}: {error}"))

        threading.Thread(target=work, daemon=True).start()

    def listen(self):
        try:
            while True:
                kind, value = self.messages.get_nowait()
                if kind == "progress":
                    self.progress["value"] = value
                    continue
                self.busy = False
                self.button.configure(state="normal")
                if kind == "done":
                    self.progress["value"] = 1
                    self.say(f"Done: {value}\n\nSaved in {pathlib.Path(self.out.get()).parent}\n"
                             "Copy it to the phone and install it with LiveContainer.")
                else:
                    self.say(value, bad=True)
        except queue.Empty:
            pass
        self.root.after(100, self.listen)


def selftest():
    """Run by the build to prove the packed program can convert a game and open its window."""
    import plistlib
    import struct
    import tkinter
    import zipfile

    with tempfile.TemporaryDirectory() as temporary:
        game = pathlib.Path(temporary) / "game"
        game.mkdir()
        header = struct.pack("<BBH", 0, 17, 0) + bytes(132)
        body = b"GEN8" + struct.pack("<I", len(header)) + header + b"CODE" + struct.pack("<II", 4, 0)
        (game / "data.win").write_bytes(b"FORM" + struct.pack("<I", len(body)) + body)
        from PIL import Image
        picture = game.parent / "icon.png"
        Image.new("RGBA", (64, 64), (200, 30, 30, 255)).save(picture)
        out = game.parent / "test.ipa"
        core.convert(core.read_game(game), RUNNER, out, "Self Test", "com.gmport.selftest", icon=picture)
        with zipfile.ZipFile(out) as packed:
            names = packed.namelist()
            plist_name = next(n for n in names if n.endswith(".app/Info.plist"))
            plist = plistlib.loads(packed.read(plist_name))
            app = plist_name[:-len("Info.plist")]
            assert plist["CFBundleIdentifier"] == "com.gmport.selftest"
            assert app + plist["CFBundleExecutable"] in names, "the runner program is missing"
            assert app + "data.win" in names and app + "AppIcon60x60@3x.png" in names
            assert packed.read(app + "gamedefaults.env") == b"INPUT=keyboard\n"
        assert len(core.load_builtins(BUILTINS)) > 500
        if getattr(sys, "frozen", False) and sys.platform == "win32":  # read an icon, from this program itself
            assert core.make_icons(None, sys.executable), "no icon could be read from the program"
        root = tkinter.Tk()
        App(root, remember=False)
        root.update()
        root.destroy()


def main(argv):
    if not argv:
        import tkinter
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)  # sharp text on scaled Windows screens
        except (AttributeError, OSError):
            pass
        root = tkinter.Tk()
        root.minsize(640, 560)
        App(root)
        root.mainloop()
        return 0
    if argv[0] == "--selftest":
        import traceback
        try:
            selftest()
            message, code = "selftest ok\n", 0
        except Exception:
            message, code = traceback.format_exc(), 1
        if len(argv) > 1:  # a windowed program has nowhere to print
            pathlib.Path(argv[1]).write_text(message, encoding="utf-8")
        print(message, end="")
        return code
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("game")
    parser.add_argument("out")
    parser.add_argument("--runner", default=RUNNER)
    parser.add_argument("--name")
    parser.add_argument("--id")
    parser.add_argument("--icon")
    parser.add_argument("--controls", choices=core.INPUT_CHOICES, default="auto")
    parser.add_argument("--set", action="append", default=[], metavar="NAME=VALUE")
    args = parser.parse_args(argv)
    try:
        info = core.read_game(args.game)
        builtins = core.load_builtins(BUILTINS if BUILTINS.exists() else pathlib.Path(args.runner).with_name("builtins.txt"))
        problems, notes = core.check_game(info, builtins)
        for note in notes:
            print("note:", note)
        if problems:
            raise core.ConvertError("\n".join(problems))
        name = args.name or info.name
        print(core.convert(info, args.runner, args.out, name, args.id or core.default_app_id(info.name),
                           icon=args.icon, input_mode=args.controls, extra="\n".join(args.set)))
    except core.ConvertError as error:
        print("error:", error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
