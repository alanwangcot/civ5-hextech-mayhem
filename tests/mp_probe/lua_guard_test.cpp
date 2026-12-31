// Copyright (c) 2026 Alan Wang
// SPDX-License-Identifier: GPL-3.0-only
// Standalone check of LuaGuard.cpp with the game's own lua51_Win32.dll.
//   lua_guard_test plain    ends in Lua's panic, as Civ V did on 31 December 2026
//   lua_guard_test guarded  keeps the block and goes on
#include "CvGameCoreDLLPCH.h"
extern "C" {
#include "lua.h"
#include "lauxlib.h"
}
#include "LuaGuard.cpp"

static bool refuse = false;
static int refusals = 0;

static void* gameMemory(void*, void* block, size_t old, size_t size)
{
    if (!size) { free(block); return NULL; }
    if (refuse && block && size < old) { ++refusals; return NULL; }
    return realloc(block, size);
}

static int panic(lua_State*)
{
    printf("Lua ended the program after %d refusals\n", refusals);
    fflush(stdout);
    ExitProcess(3);
    return 0;
}

static int touch(lua_State* L)
{
    LuaGuard::install(L);
    return 0;
}

static int deep(lua_State* L)
{
    lua_checkstack(L, 300);
    for (int i = 0; i < 300; ++i) lua_pushinteger(L, i);
    return 0;
}

int main(int argc, char** argv)
{
    const bool guard = argc > 1 && !strcmp(argv[1], "guarded");
    lua_State* L = lua_newstate(gameMemory, NULL);
    lua_atpanic(L, panic);
    if (guard && lua_cpcall(L, touch, NULL)) return 1;
    // A screen's script that needed a deep stack once, then went idle.
    lua_State* screen = lua_newthread(L);
    for (int i = 0; i < 3; ++i) lua_pushinteger(screen, i);
    for (int round = 0; round < 200; ++round) {
        refuse = false;
        if (lua_cpcall(screen, deep, NULL)) return 6;
        refuse = true;
        lua_gc(L, LUA_GCCOLLECT, 0);
        for (int i = 0; i < 3; ++i)
            if (lua_tointeger(screen, i + 1) != i) return 2;
    }
    refuse = false;
    if (!refusals || kept != refusals || refused || !lastRoom) return 4;
    LuaGuard::remove();
    void* data;
    if (lua_getallocf(L, &data) != gameMemory) return 5;
    lua_close(L);
    // Civ V can close Lua before it unloads the core.
    L = lua_newstate(gameMemory, NULL);
    LuaGuard::install(L);
    lua_close(L);
    LuaGuard::remove();
    printf("Kept %d blocks that could not shrink\n", refusals);
    return 0;
}
