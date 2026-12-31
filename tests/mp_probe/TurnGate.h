#pragma once

class CvUnit;
struct lua_State;
struct MissionData;

namespace TurnGate
{
    bool delegated(int owner);
    int isDelegated(lua_State* L);
    void restore();
    void grant();
    bool waiting();
    bool reopens();
    void forget();
    void repeatRequest();
    bool record(int turn, int owner, int control);
    bool reopen(int turn, int owner, bool button);
    bool localDone();
    bool received(int id);
    bool closed(int id);
    bool allDone();
    bool allFor(int id);
    void reset();
    void update();
    bool hold(int control, bool manual = false);
    const MissionData* pendingRoute(int owner, int id);
    bool holdAuto(int selected = -1);
    bool holdAutoMoves();
    void proceed(CvUnit& unit);
    int enableAutoMoves(lua_State* L);
    int autoOrder(lua_State* L);
    int begin(lua_State* L);
    int pending(lua_State* L);
    int confirm(lua_State* L);
}
