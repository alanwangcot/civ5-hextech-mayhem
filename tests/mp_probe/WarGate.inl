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

        // CvUnit::UnitAttack asks before a move or attack that needs a war.
        // A held click never gets there, so ask the same question here.
        bool askWar(int owner, int id, int x, int y)
        {
            const CvUnit* unit = controlledUnit(owner, id);
            if (!unit || !GC.getMap().isPlot(x, y)) return false;
            CvPlot* plot = GC.getMap().plot(x, y);
            const TeamTypes rival = plot->isVisible(unit->getTeam()) ? unit->GetDeclareWarMove(*plot) : NO_TEAM;
            if (rival == NO_TEAM) return false;
            CvPopupInfo popup(BUTTONPOPUP_DECLAREWARMOVE);
            popup.iData1 = rival;
            popup.iData2 = x;
            popup.iData3 = y;
            popup.bOption1 = false;
            popup.bOption2 = plot->getTeam() != rival;
            popup.iFlags = plot->isCity() ? DOW_MOVE_ONTO_CITY :
                plot->isVisibleOtherUnit((PlayerTypes)owner) ? DOW_MOVE_ONTO_UNIT : DOW_MOVE_INTO_TERRITORY;
            GC.GetEngineUserInterface()->AddPopup(popup);
            return true;
        }

        bool atWar(int rival)
        {
            return rival >= 0 && rival < MAX_CIV_TEAMS &&
                GET_TEAM(GET_PLAYER((PlayerTypes)liveSeat).getTeam()).isAtWar((TeamTypes)rival);
        }

        // Once the war has begun, the click goes out and is judged like any other.
        void followWar()
        {
            if (!warClick.sequence) return;
            const bool open = warClick.turn == GC.getGame().getGameTurn();
            if (open && (orders[liveSeat].sequence || !active() || BoundSeat::waiting())) return;
            const Order click = warClick;
            warClick.sequence = 0;
            if (!open) orderNotice(liveSeat, "closed");
            else if (atWar(click.flags)) hold(liveSeat, click.unit, click.mission, click.x, click.y, 0, false, true);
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
        const int rival = luaL_checkint(L, 1);
        const bool war = lua_gettop(L) < 2 || lua_toboolean(L, 2) != 0;
        // The confirmation also names the move or shot that opened it. The
        // rival can have declared war while it was on the screen.
        const bool click = war && lua_isnumber(L, 3) && BoundSeat::active() && liveInput();
        const bool live = (click && atWar(rival)) || requestWar(rival, war);
        if (click && (atWar(rival) || (orders[liveSeat].sequence && orders[liveSeat].unit == -18 &&
                                       orders[liveSeat].mission == rival))) {
            auto_ptr<ICvUnit1> selectedUnit(GC.GetEngineUserInterface()->GetHeadSelectedUnit());
            const CvUnit* actor = GC.UnwrapUnitPointer(selectedUnit.get());
            // An air strike is a move, as in WorldView.
            const int mission = actor && actor->getDomainType() == DOMAIN_AIR ? CvTypes::getMISSION_MOVE_TO() : luaL_checkint(L, 3);
            const Order order = {1, GC.getGame().getGameTurn(), liveSeat, actor ? actor->GetID() : -1, mission,
                                 luaL_checkint(L, 4), luaL_checkint(L, 5), rival, 0};
            if (actor) warClick = order;
        }
        lua_pushboolean(L, live);
        return 1;
    }
