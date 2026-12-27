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
# Keep the runner's messages and any crash in Documents, where the Files app can reach them
MAIN = "src/ios/main.c"
patch(MAIN, '#include "log.h"\n', r"""#include "log.h"

#include <execinfo.h>
#include <fcntl.h>
#include <os/proc.h>
#include <signal.h>
#include <unistd.h>

extern char iosLastDraw[256]; // filled in by gl_renderer.c

static void crashHandler(int sig) {
    static const char* const header = "\n=== CRASH, signal ";
    char digits[3] = { (char)('0' + sig / 10), (char)('0' + sig % 10), '\n' };
    write(STDERR_FILENO, header, strlen(header));
    write(STDERR_FILENO, digits, sizeof(digits));
    write(STDERR_FILENO, iosLastDraw, strlen(iosLastDraw));
    write(STDERR_FILENO, "\n", 1);
    void* frames[64];
    backtrace_symbols_fd(frames, backtrace(frames, 64), STDERR_FILENO);
    signal(sig, SIG_DFL);
    raise(sig);
}

static void startLog(const char* folder) {
    char path[1100], previous[1100];
    snprintf(path, sizeof(path), "%s/butterscotch.log", folder);
    snprintf(previous, sizeof(previous), "%s/butterscotch.previous.log", folder);
    rename(path, previous); // so relaunching doesn't erase the last crash
    int fd = open(path, O_WRONLY | O_CREAT | O_TRUNC, 0644);
    if (fd < 0) return;
    dup2(fd, STDOUT_FILENO);
    dup2(fd, STDERR_FILENO);
    close(fd);
    const int signals[] = { SIGABRT, SIGSEGV, SIGBUS, SIGILL, SIGFPE, SIGTRAP };
    for (int i = 0; i < 6; i++) signal(signals[i], crashHandler);
    fprintf(stderr, "Memory available at launch: %zu MB\n", os_proc_available_memory() / (1024 * 1024));
}
""")
patch(MAIN, "    mkdir(saveFolder, 0755);\n", "    mkdir(saveFolder, 0755);\n    startLog(saveFolder);\n")

# Logs showed the GPU hanging on draws with shader 12, the game's palette swapper. The runner compiles fragment
# shaders at mediump, a half float on Apple GPUs: on an 8192px texture page, adding one texel to a coordinate above
# 0.5 changes nothing, so a palette search loop would never end (and sprites would sample the wrong texels).
GL = "src/gl/gl_renderer.c"
patch(GL, "    glShaderSource(shader, 1, &actualSource, nullptr);\n", r"""#ifdef PLATFORM_IOS
    char* highpSource = safeStrdup(actualSource ? actualSource : "");
    for (char* found = highpSource; (found = strstr(found, "mediump")) != NULL;) memcpy(found, "highp  ", 7);
    actualSource = highpSource;
#endif
    glShaderSource(shader, 1, &actualSource, nullptr);
#ifdef PLATFORM_IOS
    free(highpSource);
#endif
""")

# Log each texture page, and wait for its upload so the pages aren't all submitted to the GPU together
patch(GL, """    glBindTexture(GL_TEXTURE_2D, gl->glTextures[pageId]);
    glTexImage2D(GL_TEXTURE_2D, 0, gl->textureFormat, w, h, 0, GL_RGBA, GL_UNSIGNED_BYTE, pixels);
""", r"""#ifdef PLATFORM_IOS
    logInfo("Texture page %u: %dx%d\n", (unsigned) pageId, w, h);
#endif
    glBindTexture(GL_TEXTURE_2D, gl->glTextures[pageId]);
    glTexImage2D(GL_TEXTURE_2D, 0, gl->textureFormat, w, h, 0, GL_RGBA, GL_UNSIGNED_BYTE, pixels);
#ifdef PLATFORM_IOS
    glFinish();
#endif
""")

# For crash reports: remember the last draw, and wait on the first few game-shader draws so a hang names its cause
patch(GL, "// ===[ Batch Flush ]===\n", r"""// ===[ Batch Flush ]===

#ifdef PLATFORM_IOS
char iosLastDraw[256];
#endif
""")
patch(GL, "    if (modernGl->batchType == BATCHTYPE_QUAD) {\n        glDrawElements(", r"""#ifdef PLATFORM_IOS
    snprintf(iosLastDraw, sizeof(iosLastDraw), "Last draw: shader %d texture %u quads %d",
        (int) gl->base.currentShader, modernGl->currentTextureId, (int) modernGl->batchCount);
#endif

    if (modernGl->batchType == BATCHTYPE_QUAD) {
        glDrawElements(""")
patch(GL, """        glDisableVertexAttribArray(2);
    }

    modernGl->batchCount = 0;""", r"""        glDisableVertexAttribArray(2);
    }
#ifdef PLATFORM_IOS
    static int shaderDraws = 0;
    if (gl->base.currentShader != -1 && shaderDraws < 40) {
        logInfo("Shader draw %d: %s\n", ++shaderDraws, iosLastDraw);
        glFinish();
    }
#endif

    modernGl->batchCount = 0;""")

# External display: a full-screen picture on a TV or monitor instead of a mirror of the phone
for name in ("external_display.h", "external_display.m"):
    shutil.copy(here / name, root / "src/ios" / name)
patch("CMakeLists.txt", "target_sources(butterscotch PRIVATE src/ios/touch_overlay.m)",
      "target_sources(butterscotch PRIVATE src/ios/touch_overlay.m src/ios/external_display.m)")
patch(SDL3, "#ifdef PLATFORM_IOS\nstatic bool virtualHeld[GP_BUTTON_COUNT];",
      '#ifdef PLATFORM_IOS\n#include "external_display.h"\nstatic bool virtualHeld[GP_BUTTON_COUNT];')
patch(SDL3, """        platformOverlayButton
    );
""", """        platformOverlayButton
    );
    ExternalDisplay_install(SDL_GetPointerProperty(SDL_GetWindowProperties(window), SDL_PROP_WINDOW_UIKIT_WINDOW_POINTER, NULL));
""")
patch(SDL3, "    SDL_GetWindowSizeInPixels(window, &fbWidth, &fbHeight);\n#endif\n    *outW = fbWidth;",
      "    if (!ExternalDisplay_drawableSize(&fbWidth, &fbHeight))\n        SDL_GetWindowSizeInPixels(window, &fbWidth, &fbHeight);\n#endif\n    *outW = fbWidth;")
# With the game on the TV, the phone's window has the focus: don't let the game think it was switched away from
patch(SDL3, "static bool platformGetWindowFocus(void) {\n", "static bool platformGetWindowFocus(void) {\n#ifdef PLATFORM_IOS\n    return true; // backgrounding is handled separately, by blocking\n#endif\n")
patch("src/ios/Info.plist.in", "	<key>UIFileSharingEnabled</key>", """	<key>UIApplicationSceneManifest</key>
	<dict>
		<key>UIApplicationSupportsMultipleScenes</key>
		<false/>
		<key>UISceneConfigurations</key>
		<dict>
			<key>UIWindowSceneSessionRoleExternalDisplayNonInteractive</key>
			<array>
				<dict>
					<key>UISceneConfigurationName</key>
					<string>TV</string>
					<key>UISceneDelegateClassName</key>
					<string>MMXExternalSceneDelegate</string>
				</dict>
			</array>
		</dict>
	</dict>
	<key>UIFileSharingEnabled</key>""")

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
