// Copyright (c) 2026 Alan Wang
// SPDX-License-Identifier: GPL-3.0-only
#pragma once

class CvHandicapInfo;
struct lua_State;

// Civ V plays the seat of someone who left. The server's journal hands a seat
// over and back, always from the next turn, and the state lives in the save.
struct Regency
{
    enum Kind { BACK, ABSENT, REMOVED };
    static bool active(int seat);
    static bool removed(int seat);
    // Also true while card S66 lets Civ V play.
    static bool runs(int seat);
    // One side of the match travels with a removal, one bit for each seat.
    static bool apply(int seat, int kind, int side);
    // These computer players leave war and peace between people alone.
    static bool holdsPeace(int seat, int other);
    // A removed player's side cannot lose its war to a computer's diplomacy.
    static void fight(int seat);
    static CvHandicapInfo& handicap(int seat);
    static int order(lua_State* L);
    static int kind(lua_State* L);
};
