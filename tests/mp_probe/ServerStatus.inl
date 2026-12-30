// Copyright (c) 2026 Alan Wang
// A live roster comes from the coordinator, independent of gameplay receipts.
namespace
{
    struct Roster
    {
        int notice, connected, joined, clock;
        bool held;
        DWORD seen;
    };
    Roster roster = {};

    void setRoster(int connected, int joined, bool held = false)
    {
        if (roster.connected == connected && roster.joined == joined && roster.held == held) return;
        const bool alert = held && !roster.held;
        roster.connected = connected;
        roster.joined = joined;
        roster.held = held;
        GC.GetEngineUserInterface()->setDirty(GameData_DIRTY_BIT, true);
        if (alert) orderNotice(liveSeat, "hold");
    }

    void noteRoster(const Order& report)
    {
        if (!BoundSeat::active() || report.owner != liveSeat || report.turn != turn ||
            report.sequence <= roster.notice || (report.mission >> BoundSeat::seats()) || (report.x & ~report.mission) ||
            (report.y & ~1) || (report.flags & ~1) || report.shift) return;
        roster.notice = report.sequence;
        roster.seen = GetTickCount();
        setRoster(report.mission, report.x, report.y == 1);
        if (report.flags && (report.x & (1 << liveSeat))) TurnGate::repeatRequest();
    }

    void noteClock(const Order& report)
    {
        // A pause applies to any turn. BoundSeat checks the turn for the rest.
        if (!BoundSeat::active() || report.owner != liveSeat || report.sequence <= roster.clock ||
            report.y < 0 || (report.flags & ~3) || report.shift) return;
        roster.clock = report.sequence;
        BoundSeat::setClock(report.turn, (unsigned)report.mission, report.x, report.y, report.flags);
    }
}

int serverStatus(lua_State* L)
{
    if (!BoundSeat::active()) return 0;
    const int seat = BoundSeat::settings().seat;
    lua_pushinteger(L, seat);
    const int seats = BoundSeat::seats();
    // The helper reports nobody at all once its link is lost.
    const bool linked = BoundSeat::watches() ? (roster.connected | roster.joined) != 0 : (roster.joined & (1 << seat)) != 0;
    for (int i = 0; i < seats; ++i) {
        // A lost local link cannot tell us whether another player is online.
        const int status = !linked ? -1 :
            (i == seat && roster.held) ? 3 :
            (roster.joined & (1 << i)) ? 2 : (roster.connected & (1 << i)) ? 1 : 0;
        lua_pushinteger(L, status);
    }
    return 1 + seats;
}

static bool submitChoice(int owner, int marker, int command, int a, int b, int c);

// A second click on End Turn takes it back while others are still playing.
int reopenTurn(lua_State* L)
{
    const bool live = BoundSeat::active();
    if (live && !BoundSeat::watches() && TurnGate::waiting() && liveInput()) submitChoice(liveSeat, REOPEN, 0, 0, 0, 0);
    lua_pushboolean(L, live);
    return 1;
}

// The engine never sends End Turn in a server game, so its own flag stays off.
int turnEnded(lua_State* L)
{
    if (!BoundSeat::active()) return 0;
    lua_pushboolean(L, TurnGate::waiting());
    return 1;
}
