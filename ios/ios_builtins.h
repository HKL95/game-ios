// Included by vm_builtins.c: built-ins this game calls that the runner doesn't have
#include "ios_csv.h"

static void csvStore(void* user, int32_t column, int32_t row, const char* text) {
    DsGrid* grid = (DsGrid*) user;
    RValue* slot = &grid->items[column + row * grid->width];
    RValue_free(slot);
    *slot = RValue_makeOwnedString(safeStrdup(text));
}

// The game's text (locale_*.csv) is read with this; without it every line shows as its key
static RValue builtin_load_csv(VMContext* ctx, RValue* args, int32_t argCount) {
    REQUIRE_ARGC_AT_LEAST("load_csv", 1, RValue_makeReal(-1.0));
    const char* path = (args[0].type == RVALUE_STRING ? args[0].string : "");
    FileSystem* fs = ctx->runner->fileSystem;
    char* content = fs->vtable->readFileText(fs, path);
    if (content == nullptr) {
        logWarn("load_csv: can't read \"%s\"\n", path);
        return RValue_makeReal(-1.0);
    }
    int32_t columns = 0;
    int32_t rows = csvParse(content, nullptr, nullptr, &columns);
    RValue size[2] = { RValue_makeReal(columns), RValue_makeReal(rows) };
    RValue id = builtin_ds_grid_create(ctx, size, 2);
    DsGrid* grid = dsGridGet(ctx->runner, RValue_toInt32(id));
    // Short rows still need a string in every column
    repeat((size_t) columns * (size_t) rows, i) grid->items[i] = RValue_makeOwnedString(safeStrdup(""));
    csvParse(content, csvStore, grid, &columns);
    logInfo("load_csv: \"%s\", %d columns x %d rows\n", path, columns, rows);
    free(content);
    return id;
}
