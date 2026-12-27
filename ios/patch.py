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

# Built-ins and file handling the game needs
for name in ("ios_csv.h", "ios_builtins.h"):
    shutil.copy(here / name, root / "src" / name)
shutil.copy(here / "ios_find_file.h", root / "src/ios_find_file.h")
FILE_EXISTS = "static RValue builtin_file_exists(VMContext* ctx, RValue* args, int32_t argCount) {"
patch(VM, FILE_EXISTS, '#include "ios_builtins.h"\n\n' + FILE_EXISTS)
patch(VM, ANCHOR, ANCHOR + '    VM_registerBuiltin(ctx, "load_csv", builtin_load_csv);\n')

FS = "src/overlay_file_system.c"
patch(FS, "// Returns a heap-allocated full path for reads.", """#include "ios_find_file.h"
#include "log.h"

// Each missing file goes to the log once
static void noteMissingFile(const char* path) {
    static struct { char* key; bool value; }* seen = nullptr;
    if (seen == nullptr) sh_new_strdup(seen);
    if (0 > shgeti(seen, (char*) path)) {
        shput(seen, (char*) path, true);
        logInfo("File not found: %s\\n", path);
    }
}

// Returns a heap-allocated full path for reads.""")
patch(FS, """    char* bundleFull = joinPath(ofs->bundlePath, normalized);
    free(normalized);
    return bundleFull;
""", """    char* bundleFull = joinPath(ofs->bundlePath, normalized);
    if (!pathExists(bundleFull)) {
        char* other = findIgnoringCase(ofs->savePath, normalized);
        if (other == nullptr) other = findIgnoringCase(ofs->bundlePath, normalized);
        if (other != nullptr) {
            free(bundleFull);
            bundleFull = other;
        } else {
            noteMissingFile(normalized);
        }
    }
    free(normalized);
    return bundleFull;
""")

# Name everything the game can call that the runner lacks as soon as it loads, not only when reached
MAPPED = '    logInfo("VM: Initialized with %u functions mapped\\n", (uint32_t) shlen(ctx->codeIndexByName));\n'
patch("src/vm.c", MAPPED, MAPPED + r"""#ifdef PLATFORM_IOS
    repeat(dataWin->func.functionCount, i) {
        if (ctx->funcCallCache[i].builtin == nullptr && 0 > ctx->funcCallCache[i].scriptCodeIndex)
            logWarn("Missing function: %s\n", dataWin->func.functions[i].name);
    }
#endif
""")

# For graphics reports: each sprite's name and place the first time it is drawn, and the game's shader source
H = "src/renderer.h"
def note_sprite(signature_start, call):
    text = (root / H).read_text(encoding="utf-8")
    lines = [l for l in text.splitlines() if l.startswith(signature_start) and l.endswith("{")]
    if len(lines) != 1:
        sys.exit(f"{H}: expected one definition of {signature_start!r}, found {len(lines)}")
    patch(H, lines[0] + "\n", lines[0] + f"\n#ifdef PLATFORM_IOS\n    {call}\n#endif\n")

note_sprite("static inline void Renderer_drawSpriteExt(",
            "iosNoteSprite(renderer->dataWin, spriteIndex, x, y, xscale, yscale, -1, -1);")
note_sprite("static inline void Renderer_drawSpriteStretched(",
            "iosNoteSprite(renderer->dataWin, spriteIndex, x, y, 1, 1, w, h);")
note_sprite("static inline void Renderer_drawSpritePartExt(",
            "iosNoteSprite(renderer->dataWin, spriteIndex, x, y, xscale, yscale, width, height);")
note_sprite("static inline void Renderer_drawSpriteGeneral(",
            "iosNoteSprite(renderer->dataWin, spriteIndex, x, y, xscale, yscale, width, height);")
patch(H, '#include "instance.h"\n', '#include "instance.h"\n#ifdef PLATFORM_IOS\nvoid iosNoteSprite(DataWin* dw, int32_t sprite, float x, float y, float xscale, float yscale, float w, float h);\n#endif\n')
patch(GL, "char iosLastDraw[256];\n", r"""char iosLastDraw[256];

void iosNoteSprite(DataWin* dw, int32_t sprite, float x, float y, float xscale, float yscale, float w, float h) {
    static uint8_t seen[8192];
    static int logged = 0;
    if (sprite < 0 || (uint32_t) sprite >= dw->sprt.count || sprite >= 65536 || logged >= 400) return;
    if (seen[sprite / 8] & (1 << (sprite % 8))) return;
    seen[sprite / 8] |= (uint8_t) (1 << (sprite % 8));
    logged++;
    if (w < 0) w = (float) dw->sprt.sprites[sprite].width;
    if (h < 0) h = (float) dw->sprt.sprites[sprite].height;
    logInfo("Sprite %s (%d) drawn at %.0f,%.0f size %.0fx%.0f\n", dw->sprt.sprites[sprite].name, (int) sprite, x, y, w * xscale, h * yscale);
}
""")
FRAGMENT = '    logInfo("GL: Compiling %s fragment shader\\n", name);\n'
patch(GL, FRAGMENT, FRAGMENT + '#ifdef PLATFORM_IOS\n    logInfo("%s\\n", fragmentShaderSource);\n#endif\n')

# Room objects take their layer's depth and visibility, as in GameMaker's own web runner. The runner skips this for
# GameMaker 2024.14, so hidden helper objects were drawn over the screen and the player sat behind the scenery.
patch("src/runner.c", """    if (DataWin_isVersionAtLeast(runner->dataWin, 2, 0, 0, 0) && DataWin_isVersionOlder(runner->dataWin, 2024, 14, 0, 0)) {
        repeat(room->layerCount, li) {
            RoomLayer* layer = &room->layers[li];
            if (layer->type != RoomLayerType_Instances || layer->instancesData == nullptr) continue;
            RoomLayerInstancesData* layerData = layer->instancesData;
""", """    if (DataWin_isVersionAtLeast(runner->dataWin, 2, 0, 0, 0)) {
        repeat(room->layerCount, li) {
            RoomLayer* layer = &room->layers[li];
            if (layer->type != RoomLayerType_Instances || layer->instancesData == nullptr) continue;
            RoomLayerInstancesData* layerData = layer->instancesData;
#ifdef PLATFORM_IOS
            logInfo("Layer %s: depth %d, visible %d, %u instances\\n", layer->name, (int) layer->depth,
                (int) layer->visible, (unsigned) layerData->instanceCount);
#endif
""")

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
