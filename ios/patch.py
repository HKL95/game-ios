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

# The first crash report was an abort() inside Apple's GL driver during glDrawElements
GL = "src/gl/gl_renderer.c"
patch(GL, "// ===[ Batch Flush ]===\n", r"""// ===[ Batch Flush ]===

#ifdef PLATFORM_IOS
char iosLastDraw[256];
#endif
""")
patch(GL, "    if (modernGl->batchType == BATCHTYPE_QUAD) {\n        glDrawElements(", r"""#ifdef PLATFORM_IOS
    {
        GLint fbo = 0, program = 0, viewport[4] = { 0 };
        glGetIntegerv(GL_FRAMEBUFFER_BINDING, &fbo);
        glGetIntegerv(GL_CURRENT_PROGRAM, &program);
        glGetIntegerv(GL_VIEWPORT, viewport);
        GLenum status = glCheckFramebufferStatus(GL_FRAMEBUFFER);
        GLenum error = glGetError();
        snprintf(iosLastDraw, sizeof(iosLastDraw), "Last draw: fbo %d status 0x%X error 0x%X program %d shader %d texture %u viewport %dx%d quads %d",
            fbo, status, error, program, (int) gl->base.currentShader, modernGl->currentTextureId,
            viewport[2], viewport[3], (int) modernGl->batchCount);
        static int reported = 0;
        if ((status != GL_FRAMEBUFFER_COMPLETE || error != GL_NO_ERROR) && reported++ < 20) logWarn("%s\\n", iosLastDraw);
    }
#endif

    if (modernGl->batchType == BATCHTYPE_QUAD) {
        glDrawElements(""")
patch(GL, "    glBindTexture(GL_TEXTURE_2D, gl->glTextures[pageId]);\n    glTexImage2D(",
      """#ifdef PLATFORM_IOS
    logInfo("Texture page %u: %dx%d, GL name %u\\n", (unsigned) pageId, w, h, gl->glTextures[pageId]);
#endif
    glBindTexture(GL_TEXTURE_2D, gl->glTextures[pageId]);
    glTexImage2D(""")

# The second log showed a GPU hang right after all 8 texture pages (mostly 8192x8192) were uploaded at launch:
# load each page only when first drawn, and wait for each upload so they aren't submitted to the GPU together
patch(MAIN, "    args.dataWinPath = dataWinPath;\n", "    args.dataWinPath = dataWinPath;\n    args.lazyTextures = true;\n")
patch(GL, "    glTexImage2D(GL_TEXTURE_2D, 0, gl->textureFormat, w, h, 0, GL_RGBA, GL_UNSIGNED_BYTE, pixels);\n\n    free(pixels);\n\n    bool isPOT",
      """    glTexImage2D(GL_TEXTURE_2D, 0, gl->textureFormat, w, h, 0, GL_RGBA, GL_UNSIGNED_BYTE, pixels);
#ifdef PLATFORM_IOS
    iosGpuStep("texture upload done");
#endif

    free(pixels);

    bool isPOT""")

# Diagnostic: still hanging with on-demand textures, so wait on the GPU after each early step.
# The driver's error then appears in the log straight after the step that caused it.
patch(GL, "char iosLastDraw[256];\n", r"""char iosLastDraw[256];

void iosGpuStep(const char* what) {
    static int steps = 0;
    if (steps >= 1500) return;
    logInfo("Step %d: %s\n", ++steps, what);
    glFinish();
}
""")
patch(GL, """        glDisableVertexAttribArray(2);
    }

    modernGl->batchCount = 0;""", """        glDisableVertexAttribArray(2);
    }
#ifdef PLATFORM_IOS
    iosGpuStep(iosLastDraw);
#endif

    modernGl->batchCount = 0;""")
for args in ("0,\n        gl->currentPrimitive.vertexCount", "offset,\n        number"):
    call = "    glDrawArrays(\n        mode,\n        " + args + "\n    );\n"
    patch(GL, call, call + '#ifdef PLATFORM_IOS\n    iosGpuStep("primitive or vertex buffer draw");\n#endif\n')
COMMON = "src/gl_common/gl_common.c"
BLIT = "    glBlitFramebuffer(0, 0, fboWidth, fboHeight, sx, ey, ex, sy, GL_COLOR_BUFFER_BIT, GL_NEAREST);\n"
patch(COMMON, BLIT, BLIT + '#ifdef PLATFORM_IOS\n    extern void iosGpuStep(const char* what);\n    iosGpuStep("blit to screen");\n#endif\n')
SWAP = "        SDL_GL_SwapWindow(window);\n#endif\n}"
patch(SDL3, SWAP, """        SDL_GL_SwapWindow(window);
#ifdef PLATFORM_IOS
    extern void iosGpuStep(const char* what);
    iosGpuStep("frame shown");
#endif
#endif
}""")

print("patched")
