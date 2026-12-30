// Copyright (c) 2026 Alan Wang
// SPDX-License-Identifier: GPL-3.0-only
namespace
{
    bool espionageAction(int owner, int marker, int item, int target, int value, int mode, bool apply)
    {
        if (!BoundSeat::isSeat(owner) || item < 0 || GC.getGame().isOption(GAMEOPTION_NO_ESPIONAGE))
            return false;
        const PlayerTypes seat = (PlayerTypes)owner;
        CvPlayer& player = GET_PLAYER(seat);
        if (!player.isAlive() || !player.isHuman() || !player.isTurnActive() || player.isEndTurn() ||
            TurnGate::closed(owner) || Regency::runs(owner)) return false;
        CvPlayerEspionage* spies = player.GetEspionage();
        if (marker == -56) {
            if (item >= spies->GetNumSpies() || spies->m_aSpyList[item].m_eSpyState == SPY_STATE_DEAD ||
                (mode != 0 && mode != 1)) return false;
            CvCity* city = NULL;
            if (value == -1) {
                // The stock hideout button recalls only an assigned agent.
                if (target != -1 || mode || !spies->IsSpyInCity(item)) return false;
            } else {
                if (target < 0 || target >= MAX_CIV_PLAYERS || value < 0) return false;
                CvPlayer& other = GET_PLAYER((PlayerTypes)target);
                if (!other.isAlive() || (mode && other.isMinorCiv())) return false;
                city = other.getCity(value);
                // Includes first contact, revealed plot, CHM exclusions, an
                // existing agent, and the capital/peace rules for diplomats.
                if (!city || city->GetID() != value || city->getOwner() != target ||
                    !spies->CanMoveSpyTo(city, item, mode != 0)) return false;
            }
            if (!apply) return true;
            ApprovedOrder approval(owner);
            ICvNetMessageHandler1* handler = CvDllGameContext::GetSingleton()->GetNetMessageHandler();
            static_cast<ICvNetMessageHandler2*>(handler)->ResponseMoveSpy(seat, item, target, value, mode != 0);
            return city ? spies->GetCityWithSpy(item) == city && spies->IsDiplomat(item) == (mode != 0)
                        : !spies->IsSpyInCity(item);
        }
        // The BNW handler asserts rather than rejects an invalid technology.
        // Match the popup's live CanResearch and rival ownership checks.
        if (marker != -57 || mode || target == owner || !BoundSeat::isSeat(target) || value <= 0 || item >= GC.getNumTechInfos())
            return false;
        const PlayerTypes rival = (PlayerTypes)target;
        const TechTypes tech = (TechTypes)item;
        if (spies->GetNumTechsToSteal(rival) != value || !player.canStealTech(rival, tech) ||
            GET_TEAM(player.getTeam()).GetTeamTechs()->HasTech(tech)) return false;
        if (!apply) return true;
        ApprovedOrder approval(owner);
        ICvNetMessageHandler1* handler = CvDllGameContext::GetSingleton()->GetNetMessageHandler();
        static_cast<ICvNetMessageHandler2*>(handler)->ResponseResearch(seat, tech, 0, rival, false);
        // Do not judge by the number of thefts left. When nothing remains to be
        // stolen the SDK clears it first and then takes one more away.
        return GET_TEAM(player.getTeam()).GetTeamTechs()->HasTech(tech);
    }

    // The confirmation names the city-state and its ally. A coup is final, so
    // both must still be the same when the order arrives.
    bool stageCoup(int owner, int spy, int minor, int ally, bool apply)
    {
        if (!BoundSeat::isSeat(owner) || spy < 0 || GC.getGame().isOption(GAMEOPTION_NO_ESPIONAGE)) return false;
        const PlayerTypes seat = (PlayerTypes)owner;
        CvPlayer& player = GET_PLAYER(seat);
        if (!player.isAlive() || !player.isHuman() || !player.isTurnActive() || player.isEndTurn() ||
            TurnGate::closed(owner) || Regency::runs(owner)) return false;
        CvPlayerEspionage* spies = player.GetEspionage();
        if (spy >= spies->GetNumSpies() || !spies->CanStageCoup(spy) ||
            spies->GetCityWithSpy(spy)->getOwner() != minor ||
            GET_PLAYER((PlayerTypes)minor).GetMinorCivAI()->GetAlly() != ally) return false;
        if (!apply) return true;
        ApprovedOrder approval(owner);
        ICvNetMessageHandler1* handler = CvDllGameContext::GetSingleton()->GetNetMessageHandler();
        static_cast<ICvNetMessageHandler2*>(handler)->ResponseStageCoup(seat, spy);
        return true; // The SDK decides between the new ally and a dead spy.
    }
}

int submitCoup(lua_State* L)
{
    const int owner = luaL_checkint(L, 1), spy = luaL_checkint(L, 2);
    if (BoundSeat::active() && liveInput() && owner == liveSeat) {
        CvPlayerEspionage* spies = GET_PLAYER((PlayerTypes)owner).GetEspionage();
        CvCity* city = spy >= 0 && spy < spies->GetNumSpies() && spies->CanStageCoup(spy) ?
            spies->GetCityWithSpy(spy) : NULL;
        const int ally = city ? GET_PLAYER(city->getOwner()).GetMinorCivAI()->GetAlly() : NO_PLAYER;
        if (city && stageCoup(owner, spy, city->getOwner(), ally, false))
            submitChoice(owner, COUP, spy, city->getOwner(), ally, 0);
        else orderNotice(owner, "unavailable");
    }
    lua_pushboolean(L, BoundSeat::active());
    return 1;
}

int submitSpy(lua_State* L)
{
    const int owner = luaL_checkint(L, 1), spy = luaL_checkint(L, 2), target = luaL_checkint(L, 3);
    const int city = luaL_checkint(L, 4), diplomat = lua_toboolean(L, 5) ? 1 : 0;
    if (BoundSeat::active() && liveInput() && owner == liveSeat) {
        if (espionageAction(owner, -56, spy, target, city, diplomat, false))
            submitChoice(owner, -56, spy, target, city, diplomat);
        else orderNotice(owner, "unavailable");
    }
    lua_pushboolean(L, BoundSeat::active());
    return 1;
}

int espionageOrder(lua_State* L)
{
    lua_pushboolean(L, isReferee() && !liveInput() &&
        espionageAction(luaL_checkint(L, 1), luaL_checkint(L, 2), luaL_checkint(L, 3),
                        luaL_checkint(L, 4), luaL_checkint(L, 5), luaL_optint(L, 6, 0), true));
    return 1;
}
