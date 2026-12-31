// Copyright (c) 2026 Alan Wang
// SPDX-License-Identifier: GPL-3.0-only
#include "CvGameCoreDLLPCH.h"
#include "Regency.h"
#include "BoundSeat.h"
#include "MissionGate.h"
#include "CvGameCoreUtils.h"
#include "CvPlayerAI.h"
#include "CvTeam.h"
#include "pool/ChmConcept.h"

// BNW saves three spare integers with every game. The first holds one bit for
// each seat: who Civ V plays this turn, from the next turn on, and for good.
// The second is the turn of the last change. The third is one side of the match.
static const int NEXT = 8, GONE = 16, SEATS = 255;

bool Regency::active(int seat)
{
    const CvGame& game = GC.getGame();
    const int state = game.m_iUnused1;
    if (!state || seat < 0 || seat >= BoundSeat::MAX_SEATS) return false;
    return ((game.getElapsedGameTurns() > game.m_iUnused2 ? state >> NEXT : state) >> seat & 1) != 0;
}

bool Regency::removed(int seat)
{
    return seat >= 0 && seat < BoundSeat::MAX_SEATS && (GC.getGame().m_iUnused1 >> (GONE + seat) & 1) != 0;
}

bool Regency::runs(int seat)
{
    return active(seat) || ChmConcept::Window(seat, 266);
}

// The administrator adds or removes an augment in a tournament match.
static bool augment(int seat, bool revoke, int value)
{
#ifdef CHM_PLAIN_MATCH
    return false;
#else
    const int GRANT_CARD = 1174, REVOKE_CARD = 1175;  // ChmEngine's commands
    // The watching copy's own slot stands for the administrator in every game.
    return BoundSeat::isSeat(seat) && GC.getGame().GetChmEngine().receive(MAX_MAJOR_CIVS - 1, revoke ? REVOKE_CARD : GRANT_CARD,
        value / 10, value % 10, seat, 0);
#endif
}

bool Regency::apply(int seat, int kind, int value)
{
    if (kind == GRANT || kind == REVOKE) return augment(seat, kind == REVOKE, value);
    const int side = value;
    if (!BoundSeat::isSeat(seat) || kind < BACK || kind > REMOVED || side < 0 || side > SEATS || (side && kind != REMOVED) ||
        !GET_PLAYER((PlayerTypes)seat).isAlive() || (kind == REMOVED && removed(seat))) return false;
    CvGame& game = GC.getGame();
    int now = 0, next = game.m_iUnused1 >> NEXT & SEATS, gone = game.m_iUnused1 >> GONE & SEATS;
    for (int i = 0; i < BoundSeat::MAX_SEATS; ++i) now |= active(i) << i;
    next = kind == BACK ? next & ~(1 << seat) : next | 1 << seat;
    gone &= ~(1 << seat);  // The administrator can undo a removal.
    if (kind == REMOVED) {
        gone |= 1 << seat;
        game.m_iUnused3 = side;
    }
    game.m_iUnused1 = now | next << NEXT | gone << GONE;
    game.m_iUnused2 = game.getElapsedGameTurns();
    return true;
}

bool Regency::holdsPeace(int seat, int other)
{
    return other >= 0 && other < MAX_MAJOR_CIVS && active(seat);
}

void Regency::fight(int seat)
{
    if (!removed(seat) || !active(seat)) return;
    const int side = GC.getGame().m_iUnused3;
    CvTeam& team = GET_TEAM(GET_PLAYER((PlayerTypes)seat).getTeam());
    for (int i = 0; BoundSeat::isSeat(i); ++i) {
        const CvPlayer& other = GET_PLAYER((PlayerTypes)i);
        if ((side >> i & 1) == (side >> seat & 1) || !other.isAlive() || !team.canDeclareWar(other.getTeam())) continue;
        team.declareWar(other.getTeam());
    }
}

CvHandicapInfo& Regency::handicap(int seat)
{
    if (active(seat)) return *GC.getHandicapInfo((HandicapTypes)GC.getInfoTypeForString("HANDICAP_DEITY"));
#ifdef CHM_PLAIN_MATCH
    return GC.getGame().getHandicapInfo();
#else
    return ChmConcept::AIHandicap(seat);
#endif
}

int Regency::order(lua_State* L)
{
    lua_pushboolean(L, MissionGate::isReferee() && apply(luaL_checkint(L, 1), luaL_checkint(L, 2), luaL_checkint(L, 3)));
    return 1;
}

// What the last order for this seat said.
int Regency::kind(lua_State* L)
{
    const int seat = luaL_checkint(L, 1);
    lua_pushinteger(L, !BoundSeat::isSeat(seat) ? BACK : removed(seat) ? REMOVED :
        GC.getGame().m_iUnused1 >> (NEXT + seat) & 1 ? ABSENT : BACK);
    return 1;
}
