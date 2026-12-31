// Copyright (c) 2026 Alan Wang
// Chat shares the helper endpoint, never the gameplay decision sequence.
// The header names the sender in mission and the reader in x: one player,
// -1 for everyone or -2 for the sender's side. The server decides who gets it.
namespace
{
    struct Chat
    {
        Order header;
        char text[255 * 4];  // BNW ChatEntry permits 255 Unicode characters.
    };

    void receiveChat(const Chat& message, int size)
    {
        const int sender = message.header.mission;
        const int length = size - sizeof(Order);
        if (!BoundSeat::active() || message.header.owner != liveSeat ||
            (length ? (!BoundSeat::isSeat(sender) && sender != BoundSeat::WATCHER && sender != -2) : sender != -1)) return;
        ICvEngineScriptSystem1* scripts = gDLL->GetScriptSystem();
        if (!scripts) return;
        CvLuaArgsHandle args;
        args->Push(sender);
        args->Push(message.text, length);
        args->Push(message.header.x);
        bool handled = false;
        LuaSupport::CallHook(scripts, "ChmProbeChat", args.get(), handled);
    }
}

static bool sendLine(const char* text, size_t length, int reader)
{
    Chat message = {};
    // The administrator has no seat, so any report of the players shows that the link works.
    const bool joined = BoundSeat::watches() ? (roster.connected | roster.joined) != 0 : (roster.joined & (1 << liveSeat)) != 0;
    if (channel == INVALID_SOCKET || !joined || !length || length > sizeof(message.text) ||
        reader < -2 || reader >= MAX_MAJOR_CIVS || reader == liveSeat) return false;
    message.header.owner = liveSeat;
    message.header.unit = -25;
    message.header.x = reader;
    memcpy(message.text, text, length);
    const int size = sizeof(Order) + (int)length;
    return send(channel, (const char*)&message, size, 0) == size;
}

int sendChat(lua_State* L)
{
    if (!BoundSeat::active()) return 0;
    size_t length = 0;
    const char* text = luaL_checklstring(L, 1, &length);
    lua_pushboolean(L, sendLine(text, length, luaL_optint(L, 2, -1)));
    return 1;
}

// The administrator's click in the developer panel. match_rules.py reads it like a typed command.
bool sendTool(bool revoke, int card, int round, int seat)
{
    char text[64];
    if (revoke) sprintf_s(text, sizeof(text), "/revoke %d %d", seat, card);
    else sprintf_s(text, sizeof(text), "/grant %d %d %d", seat, card, round);
    return BoundSeat::tools() && sendLine(text, strlen(text), -1);
}
