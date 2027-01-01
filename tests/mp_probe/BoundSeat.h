// Copyright (c) 2026 Alan Wang
// SPDX-License-Identifier: GPL-3.0-only
#pragma once

struct lua_State;

namespace BoundSeat
{
    // The players of a match are the first player numbers of the game.
    const int MAX_SEATS = 8;
    bool isSeat(int id);
    int seats();
    int countSeats(lua_State* L);

    // Civ V goes through the players by number when a turn opens, so the first
    // seat would win every wonder that two cities finish together. The seats
    // take a new order each turn. This is the player who acts at a place in it.
    int inTurn(int place);
    int seatOrder(lua_State* L);

    // The administrator's copy has no seat. It binds as the number after the
    // last one and looks through Civ V's unused last major slot.
    const int WATCHER = MAX_SEATS;
    bool watches();
    bool tools();  // It may change augments. The match server decides on each click.
    int player();
    void prepareObserverMap();
    bool refreshObserverMap();

    // Little-endian 68-byte PID assignment written by the private launcher.
    struct Settings {
        int seat, sequence, missionPort, turnPort, turn;
        unsigned long seed;
        char room[32];
        int completed, held, seats;
    };
    bool load();
    void reset();
    bool active();
    bool announce(int turn, unsigned low, int high);
    bool waiting();
    // The server owns the turn clock. While paused, the first value is the
    // time left. Otherwise it is a deadline on this PC's performance counter.
    void setClock(int turn, unsigned low, int high, int length, int flags);
    bool paused();
    bool expired();
    int turnClock(lua_State* L);
    void update();
    const Settings& settings();
}
