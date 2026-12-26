"""Adapts the pinned Butterscotch iOS fork to this game. Fails loudly if an anchor is missing."""
import pathlib
import shutil
import sys

root = pathlib.Path(sys.argv[1])
here = pathlib.Path(__file__).parent


def patch(path, old, new):
    f = root / path
    text = f.read_text(encoding="utf-8")
    if text.count(old) != 1:
        sys.exit(f"{path}: expected exactly one of {old!r}, found {text.count(old)}")
    f.write_text(text.replace(old, new), encoding="utf-8")


# Touch buttons drive a virtual controller instead of Undertale's keyboard keys
for name in ("touch_overlay.h", "touch_overlay.m"):
    shutil.copy(here / name, root / "src/ios" / name)

SDL3 = "src/backends/sdl3.c"
patch(SDL3, "static void platformOverlayKeyDown(int32_t gmlKey) {",
      """#ifdef PLATFORM_IOS
static bool virtualHeld[GP_BUTTON_COUNT];
static bool virtualTapped[GP_BUTTON_COUNT]; // keeps taps shorter than one frame

static void platformOverlayButton(int button, bool down) {
    virtualHeld[button] = down;
    if (down) virtualTapped[button] = true;
}
#endif

static void platformOverlayKeyDown(int32_t gmlKey) {""")
patch(SDL3, "        platformOverlayKeyDown,\n        platformOverlayKeyUp\n", "        platformOverlayButton\n")
patch(SDL3, """    TouchOverlay_setVisible(g_runner->gamepads->connectedCount == 0);
    handleQuickSaveCombo();
""", """    bool physical = g_runner->gamepads->connectedCount > 0;
    TouchOverlay_setVisible(!physical);
    if (!physical) {
        GamepadSlot* pad = g_runner->gamepads->slots;
        pad->connected = true;
        pad->jid = 0;
        snprintf(pad->description, sizeof(pad->description), "Xbox 360 Controller");
        for (int btn = 0; btn < GP_BUTTON_COUNT; btn++) {
            bool down = virtualHeld[btn] || virtualTapped[btn];
            virtualTapped[btn] = false;
            // buttonDownPrev was copied from last frame's virtual state by the loop above
            pad->buttonDown[btn] = down;
            pad->buttonValue[btn] = down ? 1.0f : 0.0f;
            pad->buttonPressed[btn] = down && !pad->buttonDownPrev[btn];
            pad->buttonReleased[btn] = !down && pad->buttonDownPrev[btn];
        }
        g_runner->gamepads->connectedCount = 1;
    }
""")

# The game reads controllers through a Windows-only DLL (sdl_gamepad.dll); route it to the built-ins
VM = "src/vm_builtins.c"
aliases = [
    "axis_count", "axis_value", "button_check", "button_check_pressed", "button_check_released",
    "button_count", "button_value", "get_axis_deadzone", "set_axis_deadzone", "get_button_threshold",
    "set_button_threshold", "get_description", "get_device_count", "hat_count", "hat_value",
    "is_connected", "is_supported",
]
lines = [f'    VM_registerBuiltin(ctx, "gamepad_{n}_sdl", builtin_gamepad_{n});' for n in aliases]
lines += [f'    VM_registerBuiltin(ctx, "gamepad_{n}_sdl", builtin_gamepad_sdl_ok);'
          for n in ("init", "update", "quit", "set_colour", "set_vibration")]
lines += [f'    VM_registerBuiltin(ctx, "gamepad_{n}_sdl", builtin_gamepad_sdl_zero);'
          for n in ("get_power_level", "get_connection_type")]
ANCHOR = '    VM_registerBuiltin(ctx, "gamepad_get_device_count", builtin_gamepad_get_device_count);\n'
patch(VM, ANCHOR, ANCHOR + "\n".join(lines) + "\n")
patch(VM, "// ===[ Gamepad Functions ]===\n",
      "// ===[ Gamepad Functions ]===\nSTUB_RETURN_TRUE(gamepad_sdl_ok)\nSTUB_RETURN_ZERO(gamepad_sdl_zero)\n")
print("patched")
