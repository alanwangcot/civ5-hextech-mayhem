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
            (length ? (!BoundSeat::isSeat(sender) && sender != -2) : sender != -1)) return;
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

int sendChat(lua_State* L)
{
    if (!BoundSeat::active()) return 0;
    size_t length = 0;
    const char* text = luaL_checklstring(L, 1, &length);
    const int reader = luaL_optint(L, 2, -1);
    Chat message = {};
    bool sent = false;
    if (channel != INVALID_SOCKET && (roster.joined & (1 << liveSeat)) && length && length <= sizeof(message.text) &&
        reader >= -2 && reader < MAX_MAJOR_CIVS && reader != liveSeat) {
        message.header.owner = liveSeat;
        message.header.unit = -25;
        message.header.x = reader;
        memcpy(message.text, text, length);
        const int size = sizeof(Order) + (int)length;
        sent = send(channel, (const char*)&message, size, 0) == size;
    }
    lua_pushboolean(L, sent);
    return 1;
}
