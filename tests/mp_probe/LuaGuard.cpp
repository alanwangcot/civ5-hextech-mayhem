// Copyright (c) 2026 Alan Wang
// SPDX-License-Identifier: GPL-3.0-only
#include "CvGameCoreDLLPCH.h"
#include "LuaGuard.h"

namespace
{
    lua_State* guarded = NULL;
    lua_Alloc original = NULL;
    volatile LONG kept = 0, refused = 0;
    LONG reported = 0;
    volatile size_t lastOld = 0, lastNew = 0;
    volatile DWORD lastError = 0;
    volatile bool lastRoom = false;

    void* memory(void* data, void* block, size_t old, size_t size)
    {
        void* result = original(data, block, old, size);
        if (result || !size) return result;
        lastError = GetLastError();
        lastOld = old;
        lastNew = size;
        // Is there no memory, or is something wrong with this block?
        void* other = original(data, NULL, 0, size);
        lastRoom = other != NULL;
        if (other) original(data, other, size, 0);
        if (!block || size > old) {
            InterlockedIncrement(&refused);
            return NULL;
        }
        InterlockedIncrement(&kept);
        return block;
    }

    // Civ V may have closed Lua already when it is quitting.
    void restore()
    {
        __try {
            void* data = NULL;
            if (lua_getallocf(guarded, &data) == memory) lua_setallocf(guarded, original, data);
        } __except (EXCEPTION_EXECUTE_HANDLER) {}
    }
}

void LuaGuard::install(lua_State* L)
{
    if (guarded) return;
    void* data = NULL;
    original = lua_getallocf(L, &data);
    guarded = L;
    lua_setallocf(L, memory, data);
}

void LuaGuard::remove()
{
    if (guarded) restore();
    guarded = NULL;
}

void LuaGuard::update()
{
    const LONG total = kept + refused;
    if (total == reported) return;
    reported = total;
    FILogFile* log = LOGFILEMGR.GetLog("CHMLua.log", 0);
    if (log)
        log->Msg("Lua memory: %d blocks could not shrink and were kept, %d requests were refused. "
                 "Last one %d to %d bytes, error %d, a new block of that size: %s",
                 (int)kept, (int)refused, (int)lastOld, (int)lastNew, (int)lastError, lastRoom ? "yes" : "no");
}
