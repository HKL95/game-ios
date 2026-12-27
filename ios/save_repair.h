// Earlier builds saved the lists inside the game's JSON files as "<struct:123>". The game loads those as nothing, and
// then reads jump, start, left and right as held down forever. App data survives an update, so such files are moved
// aside at launch. Nothing is deleted: each one is renamed to <name>.broken. Plain C so it can be tested without iOS.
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
