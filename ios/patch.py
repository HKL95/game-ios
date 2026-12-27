"""Turns a fresh Butterscotch checkout into this game's iOS runner.

port.patch holds the changes to the runner's own files; the iOS-only sources sit beside it and are copied in.
usage: patch.py RUNNER_DIR [SDL_DIR]
"""
import pathlib
import shutil
import subprocess
import sys

here = pathlib.Path(__file__).resolve().parent
root = pathlib.Path(sys.argv[1])

subprocess.run(["git", "-C", str(root), "apply", "--whitespace=nowarn", str(here / "port.patch")], check=True)

(root / "src/ios").mkdir(exist_ok=True)
for name in ("main.c", "stb_impl.c", "Info.plist.in", "LaunchScreen.storyboard", "controls.h", "save_repair.h", "launcher.h", "launcher.m",
             "touch_overlay.h", "touch_overlay.m", "external_display.h", "external_display.m"):
    shutil.copy(here / name, root / "src/ios" / name)
for name in ("ios_builtins.h", "ios_csv.h", "ios_find_file.h"):
    shutil.copy(here / name, root / "src" / name)

# SDL answers every new scene with its own delegate, which would start the game a second time on the TV
sdl_root = pathlib.Path(sys.argv[2]) if len(sys.argv) > 2 else here.parent / "deps/SDL"
delegate = sdl_root / "src/video/uikit/SDL_uikitappdelegate.m"
text = delegate.read_text(encoding="utf-8")
anchor = "    config.delegateClass = [SDLUIKitSceneDelegate class];\n"
if text.count(anchor) != 1:
    sys.exit("SDL app delegate: expected exactly one scene delegate assignment")
delegate.write_text(text.replace(anchor, anchor + """    if (@available(iOS 16.0, *)) {
        if ([connectingSceneSession.role isEqualToString:UIWindowSceneSessionRoleExternalDisplayNonInteractive]) {
            config.delegateClass = NSClassFromString(@"MMXExternalSceneDelegate");
        }
    }
"""), encoding="utf-8")

print("patched")
