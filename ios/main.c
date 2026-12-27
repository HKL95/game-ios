#include <loop.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>

#include <SDL3/SDL.h>
#include <SDL3/SDL_main.h>

#include "log.h"
#include "controls.h"
#include "launcher.h"
#include "save_repair.h"

ControlsConfig iosControls;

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

void platformLog(const logType type, const char *format, va_list va) {
    const char* textPrefix = "";
    switch (type) {
        case LOG_TYPE_NORMAL:  break;
        case LOG_TYPE_WARNING: textPrefix = "Warning: "; break;
        case LOG_TYPE_ERROR:   textPrefix = "Error: "; break;
        case LOG_TYPE_DEBUG:   textPrefix = "Debug: "; break;
    }
    fputs(textPrefix, stderr);
    vfprintf(stderr, format, va);
}

int main(int argc, char* argv[]) {
    (void)argc;
    setbuf(stdout, NULL);
    setbuf(stderr, NULL);

    // Hide the home indicator and require a second swipe for system gestures, so swiping on the D-pad doesn't leave the game
    SDL_SetHint(SDL_HINT_IOS_HIDE_HOME_INDICATOR, "2");
    SDL_SetHint(SDL_HINT_ORIENTATIONS, "LandscapeLeft LandscapeRight");
    // Touches are handled by the on-screen controls, don't also turn them into mouse clicks
    SDL_SetHint(SDL_HINT_TOUCH_MOUSE_EVENTS, "0");

    // data.win and the external music .ogg files are copied into the root of the .app bundle
    static char dataWinPath[1024];
    snprintf(dataWinPath, sizeof(dataWinPath), "%sdata.win", SDL_GetBasePath());

    // Documents is exposed in the Files app. Settings and logs sit at its top, the game's saves in Documents/save/
    static char documentsFolder[1024];
    static char saveFolder[1100];
    const char* documents = SDL_GetUserFolder(SDL_FOLDER_DOCUMENTS);
    if (documents == NULL) {
        logError("Could not resolve the Documents folder: %s\n", SDL_GetError());
        return 1;
    }
    snprintf(documentsFolder, sizeof(documentsFolder), "%s", documents);
    size_t length = strlen(documentsFolder);
    if (length > 1 && documentsFolder[length - 1] == '/') documentsFolder[length - 1] = '\0';
    mkdir(documentsFolder, 0755);
    startLog(documentsFolder);
    snprintf(saveFolder, sizeof(saveFolder), "%s/save", documentsFolder);
    mkdir(saveFolder, 0755);
    SaveFolder_adopt(documentsFolder, saveFolder, SDL_GetBasePath());
    SaveRepair_run(saveFolder);
    Launcher_run(documentsFolder);

    CommandLineArgs args = {0};

    args.exitAtFrame = -1;
#ifdef ENABLE_VM_TRACING
    args.traceBytecodeAfterFrame = 0;
#endif
    args.speedMultiplier = 1.0;
    args.fastForwardSpeed = 0.0;
    args.osType = OS_WINDOWS;
    args.profilerFramesBetween = 0;
    args.loadType = DATAWINLOADTYPE_LOAD_IN_MEMORY_AHEAD_OF_TIME;
    args.renderer = MODERN_GL;
    args.dataWinPath = dataWinPath;
    args.saveFolder = saveFolder;

    int ret = loop(args, argv[0]);
    freeCommandLineArgs(&args);
    return ret;
}
