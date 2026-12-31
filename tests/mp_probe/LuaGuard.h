// Copyright (c) 2026 Alan Wang
// SPDX-License-Identifier: GPL-3.0-only
#pragma once

// Lua shrinks the stacks of idle scripts while it collects garbage and relies on
// that never failing. Civ V's memory function passes on a refusal from Windows,
// and Lua then ends the whole program. A smaller block fits where the old one is,
// so keep the old one instead.
namespace LuaGuard
{
    // Call from a Lua call, which holds the game's Lua lock.
    void install(lua_State* L);
    // The game must not keep calling into a core that is being unloaded.
    void remove();
    // Game thread only. Write what was refused to Logs/CHMLua.log.
    void update();
}
