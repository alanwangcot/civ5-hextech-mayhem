// Copyright (c) 2027 Alan Wang
// SPDX-License-Identifier: GPL-3.0-only
// Build with cl /EHsc tests\MatchDispatchTest.cpp. The SDK host itself runs
// on one thread, so model Civ V's Lua and game core locks separately here.
#include <cassert>
#include <mutex>
#include <thread>

struct Order { int sequence; };
struct lua_State {};
static std::recursive_mutex lua;
static bool core = false;

struct ICvEngineScriptSystem1 {
    lua_State state;
    lua_State* CreateLuaThread(const char*) { assert(!core); return &state; }
    bool CallCFunction(lua_State* L, int (*call)(lua_State*), void*) {
        assert(!core);
        std::lock_guard<std::recursive_mutex> guard(lua);
        return call(L) == 0;
    }
};

struct Engine {
    ICvEngineScriptSystem1 scripts;
    ICvEngineScriptSystem1* GetScriptSystem() { return &scripts; }
    bool HasGameCoreLock() { return core; }
    void GetGameCoreLock() { assert(!core); core = true; }
    void ReleaseGameCoreLock() { assert(core); core = false; }
} engine, *gDLL = &engine;

// A UI reader tries to enter at an exact point in dispatch, without sleeps.
static bool canRead() {
    bool entered = false;
    std::thread ui([&] {
        std::unique_lock<std::recursive_mutex> lock(lua, std::try_to_lock);
        entered = lock.owns_lock();
    });
    ui.join();
    return entered;
}

static int orders, views;
static void receive(Order& view) {
    assert(core);
    if (++orders == 2) { view.sequence = 7; return; }
    assert(!canRead()); // Between addUnit() and initialization.
    gDLL->ReleaseGameCoreLock(); // SDK Lua hook inside an order.
    assert(!canRead());
    gDLL->GetGameCoreLock();
}

static int readView(lua_State*, const Order& view) {
    assert(!core && view.sequence == 7 && !canRead());
    ++views;
    return 0;
}

#include "mp_probe/LiveDispatch.inl"

int main() {
    assert(canRead());
    gDLL->GetGameCoreLock();
    dispatchLive();
    assert(core && orders == 1 && !views);
    gDLL->ReleaseGameCoreLock();
    assert(canRead());
    dispatchLive();
    assert(!core && orders == 2 && views == 1 && canRead());
}
