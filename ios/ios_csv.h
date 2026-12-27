// CSV as GameMaker's load_csv reads it: quoted cells may hold commas, newlines and doubled quotes
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

// Calls cell() for every cell (pass NULL to only measure). Returns the row count; *outColumns is the widest row.
static int32_t csvParse(const char* text, void (*cell)(void*, int32_t, int32_t, const char*), void* user, int32_t* outColumns) {
    const char* p = text;
    if (strncmp(p, "\xEF\xBB\xBF", 3) == 0) p += 3; // UTF-8 byte order mark
    char* buffer = (char*) malloc(strlen(p) + 1);
    int32_t row = 0, column = 0, widest = 0;
    while (*p) {
        size_t length = 0;
        if (*p == '"') {
            p++;
            while (*p) {
                if (*p == '"') {
                    if (p[1] != '"') { p++; break; }
                    p++;
                }
                buffer[length++] = *p++;
            }
        }
        while (*p && *p != ',' && *p != '\n' && *p != '\r') buffer[length++] = *p++;
        buffer[length] = '\0';
        if (cell) cell(user, column, row, buffer);
        if (++column > widest) widest = column;
        if (*p == ',') {
            p++;
            if (!*p) { // a comma at the very end still starts an empty cell
                if (cell) cell(user, column, row, "");
                if (++column > widest) widest = column;
            }
            continue;
        }
        if (*p == '\r') p++;
        if (*p == '\n') p++;
        row++;
        column = 0;
    }
    if (column > 0) row++;
    free(buffer);
    *outColumns = widest;
    return row;
}
