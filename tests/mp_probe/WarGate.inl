// Copyright (c) 2026 Alan Wang
// SPDX-License-Identifier: GPL-3.0-only
// Both popup and leader controls submit a team. Only the referee and its
// matching receipts can change the teams' diplomatic state.
    namespace
    {
        // The SDK ends active deals when war starts but leaves an outstanding
        // trade proposal in the slot needed to negotiate peace. Every guarded
        // native call uses up its approval, so approve each refusal separately.
        // A defensive pact can bring any other player into the same war.
        void declineProposals(int owner)
        {
            CvGameDeals* deals = GC.getGame().GetGameDeals();
            for (int i = 0; i < MAX_MAJOR_CIVS; ++i)
                for (int j = 0; j < MAX_MAJOR_CIVS; ++j) {
                    const PlayerTypes from = (PlayerTypes)i, to = (PlayerTypes)j;
                    CvDeal* deal = i == j ? NULL : deals->GetProposedDeal(from, to);
                    if (!deal || deal->IsPeaceTreatyTrade(from) ||
                        !GET_TEAM(GET_PLAYER(from).getTeam()).isAtWar(GET_PLAYER(to).getTeam())) continue;
                    ApprovedOrder approval(owner);
                    CvDllGameContext::GetSingleton()->GetNetMessageHandler()->ResponsePlayerDealFinalized(
                        from, to, (PlayerTypes)owner, false);
                }
        }

        bool changeWar(int owner, int target, bool war, bool apply)
        {
            if (!BoundSeat::isSeat(owner) || target < 0 || target >= MAX_CIV_TEAMS) return false;
            CvPlayer& actor = GET_PLAYER((PlayerTypes)owner);
            if (!actor.isAlive() || !actor.isHuman() || !actor.isTurnActive() ||
                actor.isEndTurn() || TurnGate::closed(owner)) return false;
            CvTeam& team = GET_TEAM(actor.getTeam());
            const TeamTypes rival = (TeamTypes)target;
            CvTeam& other = GET_TEAM(rival);
            if (war) {
                if (!team.canDeclareWar(rival)) return false;
            } else {
                // Human opponents negotiate a treaty through the trade screen.
                if (!other.isMinorCiv() || !team.isHasMet(rival) || !team.isAtWar(rival) ||
                    !team.canChangeWarPeace(rival)) return false;
                if (GET_PLAYER(other.getLeaderID()).GetMinorCivAI()->IsPeaceBlocked(actor.getTeam())) return false;
            }
            if (!apply) return true;
            ApprovedOrder approval(owner);
            ICvNetMessageHandler1* handler = CvDllGameContext::GetSingleton()->GetNetMessageHandler();
            handler->ResponseChangeWar(actor.GetID(), rival, war);
            if (team.isAtWar(rival) != war || other.isAtWar(actor.getTeam()) != war) return false;
            if (war) declineProposals(owner);
            return true;
        }

        bool requestWar(int target, bool war = true)
        {
            if (!BoundSeat::active()) return false;
            if (!liveInput()) return true;
            if (changeWar(liveSeat, target, war, false)) submitChoice(liveSeat, war ? -18 : -77, target, 0, 0, 0);
            else orderNotice(liveSeat, "unavailable");
            return true;
        }
    }

    bool holdLeaderWar(int rival)
    {
        if (!BoundSeat::active()) return false;
        if (rival >= 0 && rival < MAX_CIV_PLAYERS && GET_PLAYER((PlayerTypes)rival).isAlive())
            requestWar(GET_PLAYER((PlayerTypes)rival).getTeam());
        return true;
    }

    bool holdLeader()
    {
        if (!BoundSeat::active()) return false;
        orderNotice(liveSeat, "computer");
        return true;
    }

    int submitWar(lua_State* L)
    {
        const bool war = lua_gettop(L) < 2 || lua_toboolean(L, 2) != 0;
        lua_pushboolean(L, requestWar(luaL_checkint(L, 1), war));
        return 1;
    }
