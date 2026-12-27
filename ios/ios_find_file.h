// Included by overlay_file_system.c. Windows games don't care about letter case in file names; iOS does.
#include <dirent.h>
#include <stdbool.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>

// Returns the real path of base + relative, matching each part without regard to case, or NULL
static char* findIgnoringCase(const char* base, const char* relative) {
    char* found = (char*) malloc(strlen(base) + strlen(relative) + 2);
    strcpy(found, base);
    size_t length = strlen(found);
    if (length > 0 && found[length - 1] == '/') found[--length] = '\0';
    const char* part = relative;
    while (*part) {
        size_t n = strcspn(part, "/");
        if (n == 0 || (n == 1 && part[0] == '.')) { part += n + (part[n] == '/'); continue; }
        DIR* dir = opendir(found);
        bool matched = false;
        struct dirent* entry;
        while (dir && (entry = readdir(dir))) {
            if (strlen(entry->d_name) == n && strncasecmp(entry->d_name, part, n) == 0) {
                found[length++] = '/';
                memcpy(found + length, entry->d_name, n + 1);
                length += n;
                matched = true;
                break;
            }
        }
        if (dir) closedir(dir);
        if (!matched) { free(found); return NULL; }
        part += n + (part[n] == '/');
    }
    return found;
}
