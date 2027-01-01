// Copyright (c) 2027 Alan Wang
// SPDX-License-Identifier: GPL-3.0-only

    // Lua can enumerate a player's units while the SDK is still initializing a
    // new one. Keep the Lua lock across the entire order, including SDK hooks
    // that temporarily drop the game core lock to call Lua.
    static int receiveLive(lua_State* L)
    {
        Order view = {};
        const bool acquire = !gDLL->HasGameCoreLock();
        if (acquire) gDLL->GetGameCoreLock();
        receive(view);
        if (acquire) gDLL->ReleaseGameCoreLock();

        // readView loads Lua code before taking the core lock and can raise a
        // Lua error. Keep that work outside the lock taken for dispatch.
        return view.sequence ? readView(L, view) : 0;
    }

    static void dispatchLive()
    {
        ICvEngineScriptSystem1* scripts = gDLL->GetScriptSystem();
        if (!scripts) return;
        // Same lock order as LuaSupport: enter Lua without the core lock.
        const bool locked = gDLL->HasGameCoreLock();
        if (locked) gDLL->ReleaseGameCoreLock();
        static lua_State* L = NULL;
        if (!L) L = scripts->CreateLuaThread("CHM state");
        if (L) scripts->CallCFunction(L, receiveLive, NULL);
        if (locked) gDLL->GetGameCoreLock();
    }
