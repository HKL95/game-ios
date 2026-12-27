// Earlier builds saved the lists inside the game's JSON files as "<struct:123>". The game loads those as nothing, and
// then reads jump, start, left and right as held down forever. App data survives an update, so such files are moved
// aside at launch. Nothing is deleted: each one is renamed to <name>.broken.
//
// Also moves saves from Documents into Documents/save/. Plain C so it can all be tested without iOS.
#ifndef MMX_SAVE_REPAIR_H
#define MMX_SAVE_REPAIR_H

#include <dirent.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <sys/stat.h>

static inline bool saveIsDamaged(const char* path) {
    FILE* file = fopen(path, "rb");
    if (file == NULL) return false;
    bool damaged = false;
    long size = fseek(file, 0, SEEK_END) == 0 ? ftell(file) : -1;
    if (size > 0 && size < 16 * 1024 * 1024 && fseek(file, 0, SEEK_SET) == 0) {
        char* text = malloc((size_t)size + 1);
        if (text != NULL) {
            size_t length = fread(text, 1, (size_t)size, file);
            text[length] = '\0';
            const char* start = text + strspn(text, " \t\r\n");
            damaged = *start == '{' && strstr(start, "\"<struct:") != NULL;
            free(text);
        }
    }
    fclose(file);
    return damaged;
}

// Renames path to path.broken, or .broken2 and so on if an earlier one is there. Returns false if it could not.
static inline bool saveMoveAside(const char* path) {
    char aside[1200];
    struct stat existing;
    for (int n = 1; n < 100; n++) {
        if (n == 1) snprintf(aside, sizeof(aside), "%s.broken", path);
        else snprintf(aside, sizeof(aside), "%s.broken%d", path, n);
        if (stat(aside, &existing) != 0) return rename(path, aside) == 0;
    }
    return false;
}

// The app's own things, which stay at the top of Documents
static inline bool saveStaysInDocuments(const char* name) {
    static const char* const stays[] = { "save", "env.txt", "butterscotch.log", "butterscotch.previous.log", "Inbox" };
    if (name[0] == '.') return true;
    for (size_t i = 0; i < sizeof(stays) / sizeof(stays[0]); i++)
        if (strcasecmp(name, stays[i]) == 0) return true;
    return false;
}

// iOS names the same place both /var/... and /private/var/...
static inline const char* savePlainPath(const char* path) {
    return strncmp(path, "/private/", 9) == 0 ? path + 8 : path;
}

// True if Documents is not this app's own folder. LiveContainer keeps the apps it runs, this one included, in ITS
// Documents folder: moving things out of that one would take every other app and its data along.
static inline bool saveDocumentsIsShared(const char* documents, const char* app) {
    const char* folder = savePlainPath(documents);
    size_t length = strlen(folder);
    if (app != NULL && strncmp(savePlainPath(app), folder, length) == 0 && savePlainPath(app)[length] == '/') return true;
    char applications[1200];
    struct stat existing;
    snprintf(applications, sizeof(applications), "%s/Applications", documents);
    return stat(applications, &existing) == 0;
}

// Earlier builds saved straight into Documents. Once, move everything that is not the app's own into the save folder.
// Nothing is overwritten: a name already in the save folder stays where it was. app is where the program is.
static inline void SaveFolder_adopt(const char* documents, const char* save, const char* app) {
    char marker[1200];
    struct stat existing;
    snprintf(marker, sizeof(marker), "%s/.saves-moved", documents);
    if (stat(marker, &existing) == 0) return;
    if (saveDocumentsIsShared(documents, app)) {
        fprintf(stderr, "Saves: Documents is not only this app's, leaving everything in it where it is\n");
        return;
    }
    DIR* directory = opendir(documents);
    if (directory == NULL) return;
    char** names = NULL;
    int count = 0, room = 0, moved = 0;
    bool failed = false;
    for (struct dirent* entry; (entry = readdir(directory)) != NULL;) {
        if (saveStaysInDocuments(entry->d_name)) continue;
        if (count == room) {
            char** more = realloc(names, sizeof(char*) * (size_t)(room = room * 2 + 16));
            if (more == NULL) { failed = true; break; }
            names = more;
        }
        if ((names[count] = strdup(entry->d_name)) != NULL) count++;
        else failed = true;
    }
    closedir(directory);
    for (int i = 0; i < count; i++) {
        char from[1200], to[1200];
        snprintf(from, sizeof(from), "%s/%s", documents, names[i]);
        snprintf(to, sizeof(to), "%s/%s", save, names[i]);
        if (stat(to, &existing) == 0) fprintf(stderr, "Saves: %s is already in save/, leaving the other copy\n", names[i]);
        else if (rename(from, to) == 0) moved++;
        else {
            fprintf(stderr, "Saves: could not move %s into save/\n", names[i]);
            failed = true;
        }
        free(names[i]);
    }
    free(names);
    if (moved) fprintf(stderr, "Saves: moved %d item(s) into save/\n", moved);
    FILE* done = failed ? NULL : fopen(marker, "w"); // a failed move is tried again next time
    if (done != NULL) fclose(done);
}

static inline void SaveRepair_run(const char* folder) {
    DIR* directory = opendir(folder);
    if (directory == NULL) return;
    // Collect first: renaming while reading a directory can list an entry twice or skip one
    char* names[256];
    int count = 0;
    for (struct dirent* entry; count < 256 && (entry = readdir(directory)) != NULL;) {
        size_t length = strlen(entry->d_name);
        if (length < 4 || strcasecmp(entry->d_name + length - 4, ".txt") != 0) continue;
        if (strcasecmp(entry->d_name, "env.txt") == 0) continue;
        if ((names[count] = strdup(entry->d_name)) != NULL) count++;
    }
    closedir(directory);
    for (int i = 0; i < count; i++) {
        char path[1100];
        snprintf(path, sizeof(path), "%s/%s", folder, names[i]);
        if (saveIsDamaged(path))
            fprintf(stderr, "Save repair: %s was damaged by an earlier build, %s\n", names[i],
                saveMoveAside(path) ? "moved aside so the game starts it fresh" : "and could not be moved");
        free(names[i]);
    }
}

#endif
