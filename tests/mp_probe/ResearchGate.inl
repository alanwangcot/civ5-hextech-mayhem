// Copyright (c) 2026 Alan Wang
// SPDX-License-Identifier: GPL-3.0-only
// The normal SDK handler builds the prerequisite chain and keeps the
// science already spent on each technology. Shift appends to that queue.
    namespace
    {
        bool canSelectResearch(CvPlayer& player, int discover = 0)
        {
            return player.isHuman() && player.isTurnActive() && !player.isEndTurn() &&
                   !TurnGate::closed(player.GetID()) && !Regency::runs(player.GetID()) &&
                   discover >= 0 && player.GetNumFreeTechs() == discover;
        }

        // Founding a city calls chooseTech only on the active seat. A save
        // from the referee can lack the other seat's prompt. The SDK ignores
        // redundant NOTIFICATION_TECH requests.
        void restoreResearchPrompt()
        {
            CvPlayer& player = GET_PLAYER((PlayerTypes)liveSeat);
            if (canSelectResearch(player) && !player.getLengthResearchQueue() &&
                player.GetPlayerTechs()->GetCurrentResearch() == NO_TECH && player.GetScienceTimes100() > 0 &&
                player.GetPlayerTechs()->GetNumTechsCanBeResearched() > 0)
                player.chooseTech();
        }

        bool canChooseResearch(int owner, int tech, int discover, bool append)
        {
            if (!BoundSeat::isSeat(owner) || tech < 0 || tech >= GC.getNumTechInfos()) return false;
            CvPlayer& player = GET_PLAYER((PlayerTypes)owner);
            if (!canSelectResearch(player, discover)) return false;
            // A Great Library award may complete the current topic or a different one.
            const TechTypes target = (TechTypes)tech;
            CvPlayerTechs* science = player.GetPlayerTechs();
            if (discover) return !append && science->CanResearchForFree(target);
            if (!science->IsResearch() || GET_TEAM(player.getTeam()).GetTeamTechs()->HasTech(target) ||
                !science->CanEverResearch(target)) return false;
            if (append) return !science->IsResearchingTech(target);
            // Clicking the current topic normally drops any queued successors.
            return science->GetCurrentResearch() != target || player.getLengthResearchQueue() > 1;
        }

        bool chooseResearch(int owner, int tech, int discover, bool append)
        {
            ICvNetMessageHandler1* handler = CvDllGameContext::GetSingleton()->GetNetMessageHandler();
            ApprovedOrder approval(owner);
            handler->ResponseResearch((PlayerTypes)owner, (TechTypes)tech, discover, append);
            CvPlayer& player = GET_PLAYER((PlayerTypes)owner);
            if (discover) {
                if (player.GetNumFreeTechs() != discover - 1 ||
                    !GET_TEAM(player.getTeam()).GetTeamTechs()->HasTech((TechTypes)tech)) return false;
                recordDispatch(owner, -4, tech, discover, 0);
                return true;
            }
            return player.getQueuePosition((TechTypes)tech) == player.getLengthResearchQueue();
        }

        bool applyResearch(const Order& order)
        {
            if ((order.y != 0 && order.y != 1) || order.flags ||
                !canChooseResearch(order.owner, order.mission, order.x, order.y != 0)) return false;
            resolved = true;
            resultCount = 0;
            dispatchFailed = !chooseResearch(order.owner, order.mission, order.x, order.y != 0);
            return true;
        }
    }

    static void clickResearch(int tech, int discover, int target, bool append)
    {
        const Order asked = {RESEARCH, turn, liveSeat, tech, discover, target, append ? 1 : 0, 0, 0};
        if (takeInput(asked) != SEND) return;
        const Taken mark;
        if (target == NO_PLAYER && canChooseResearch(liveSeat, tech, discover, append))
            submitChoice(liveSeat, -4, tech, discover, append ? 1 : 0, 0);
        else if (!discover && target != liveSeat && BoundSeat::isSeat(target)) {
            const int count = GET_PLAYER((PlayerTypes)liveSeat).GetEspionage()->GetNumTechsToSteal((PlayerTypes)target);
            if (espionageAction(liveSeat, -57, tech, target, count, 0, false))
                submitChoice(liveSeat, -57, tech, target, count, 0);
            else orderNotice(liveSeat, "unavailable");
        } else {
            // Clicking a topic already under way changes nothing.
            if (!discover && tech >= 0 && tech < GC.getNumTechInfos() &&
                GET_PLAYER((PlayerTypes)liveSeat).GetPlayerTechs()->IsResearchingTech((TechTypes)tech))
                inputClosed(liveSeat);
            else orderNotice(liveSeat, "unavailable");
        }
    }

    int submitResearch(lua_State* L)
    {
        const int tech = luaL_checkint(L, 1), discover = luaL_checkint(L, 2);
        const bool live = liveInput();
        // A free technology is taken at once. Shift means nothing there.
        const bool append = !discover && lua_toboolean(L, 4) != 0;
        const int target = luaL_checkint(L, 3);
        if (live) clickResearch(tech, discover, target, append);
        lua_pushboolean(L, live);
        return 1;
    }

    int researchOrder(lua_State* L)
    {
        const int owner = luaL_checkint(L, 1), tech = luaL_checkint(L, 2);
        const bool apply = lua_toboolean(L, 3) != 0;
        const int discover = luaL_optint(L, 4, 0);
        const bool append = lua_toboolean(L, 5) != 0;
        const bool legal = canChooseResearch(owner, tech, discover, append);
        lua_pushboolean(L, legal && (!apply || (!liveInput() && chooseResearch(owner, tech, discover, append))));
        return 1;
    }
