// Copyright (c) 2026 Alan Wang
// SPDX-License-Identifier: GPL-3.0-only
    namespace
    {
        enum CaptureDecision { Annex, Puppet, Raze, Liberate };

        // acquireCity records a bought city-state as founded by its buyer, so
        // it has no previous owner, is never occupied and has nobody to liberate.
        bool boughtCity(const CvCity& city)
        {
            return city.getPreviousOwner() == NO_PLAYER && city.getOriginalOwner() == city.getOwner() &&
                !city.IsOccupied();
        }

        // Venice also chooses after retaking its own city, which is never occupied.
        bool pendingCapture(const CvCity& city)
        {
            const PlayerTypes previous = city.getPreviousOwner();
            const bool taken = (previous != city.getOwner() && BoundSeat::isSeat(previous)) ||
                (previous >= MAX_MAJOR_CIVS && previous < MAX_CIV_PLAYERS);
            return !finished() && city.IsIgnoreCityForHappiness() && BoundSeat::isSeat(city.getOwner()) &&
                (taken || boughtCity(city)) && !city.IsPuppet() && !city.IsRazing();
        }

        // The same offer acquireCity makes. A city-state can return from
        // defeat, but an eliminated player's seat stays closed for the match.
        PlayerTypes liberationTarget(const CvCity& city)
        {
            const PlayerTypes original = city.getOriginalOwner();
            if (original == NO_PLAYER || original == city.getOwner() || original == city.getPreviousOwner() ||
                (!GET_PLAYER(original).isAlive() && !GET_PLAYER(original).isMinorCiv()) ||
                !GET_PLAYER(city.getOwner()).CanLiberatePlayerCity(original)) return NO_PLAYER;
            return original;
        }

        bool decideCapture(int owner, int id, int decision, bool apply)
        {
            if (!BoundSeat::isSeat(owner) || id < 0) return false;
            CvPlayer& player = GET_PLAYER((PlayerTypes)owner);
            CvCity* city = player.getCity(id);
            if (!player.isHuman() || !player.isTurnActive() || player.isEndTurn() || TurnGate::closed(owner) ||
                !city || city->GetID() != id || city->getOwner() != owner || !pendingCapture(*city)) return false;

            ICvNetMessageHandler1* handler = CvDllGameContext::GetSingleton()->GetNetMessageHandler();
            if (decision == Liberate) {
                const PlayerTypes target = liberationTarget(*city);
                if (target == NO_PLAYER || !apply) return target != NO_PLAYER;
                // The handover deletes this city and creates the owner's copy.
                CvPlot* plot = city->plot();
                ApprovedOrder approval(owner);
                handler->ResponseLiberatePlayer((PlayerTypes)owner, target, id);
                const CvCity* freed = plot->getPlotCity();
                return freed && freed->getOwner() == target;
            }

            TaskTypes task;
            if (decision == Annex && !player.GetPlayerTraits()->IsNoAnnexing()) task = TASK_ANNEX_PUPPET;
            else if (decision == Puppet) task = TASK_CREATE_PUPPET;
            else if (decision == Raze && player.canRaze(city)) task = TASK_RAZE;
            else return false;
            if (!apply) return true;

            ApprovedOrder approval(owner);
            handler->ResponseCityDoTask((PlayerTypes)owner, id, task, -1, -1, false, false, false, false);
            if (city->IsIgnoreCityForHappiness() || city->IsPuppet() != (decision == Puppet) ||
                city->IsRazing() != (decision == Raze)) return false;
            if (decision == Annex) city->chooseProduction();
            return true;
        }

        bool applyCapture(const Order& order)
        {
            if (order.y || order.flags || !decideCapture(order.owner, order.mission, order.x, true)) return false;
            resolved = true;
            resultCount = 0;
            return true;
        }
    }

    bool saveCapture(const CvCity& city)
    {
        return (BoundSeat::active() || isReferee()) && pendingCapture(city);
    }

    void restoreCaptures()
    {
        CvPlayer& player = GET_PLAYER(GC.getGame().getActivePlayer());
        int index;
        for (CvCity* city = player.firstCity(&index); city; city = player.nextCity(&index)) {
            if (!pendingCapture(*city)) continue;
            // The capture and its rewards have already been applied.
            int data[5] = {city->GetID(), 0, 0, 0, liberationTarget(*city)};
            const bool bought = boughtCity(*city);
            bool options[2] = {bought, !bought};
            GC.GetEngineUserInterface()->AddPopup(BUTTONPOPUP_CITY_CAPTURED, POPUP_PARAM_INT_ARRAY(data),
                                                   POPUP_PARAM_BOOL_ARRAY(options));
        }
    }

    // Returns whether a decision is due, then the player it can liberate or -1.
    int capturePending(lua_State* L)
    {
        CvCity* city = CvLuaCity::GetInstance(L, 1);
        const bool waiting = city && pendingCapture(*city);
        lua_pushboolean(L, waiting);
        lua_pushinteger(L, waiting ? liberationTarget(*city) : NO_PLAYER);
        return 2;
    }

    int submitCapture(lua_State* L)
    {
        const bool live = liveInput();
        if (live) {
            CvCity* city = CvLuaCity::GetInstance(L, 1);
            const int action = luaL_checkint(L, 2);
            if (city && city->getOwner() == liveSeat && decideCapture(liveSeat, city->GetID(), action, false))
                submitChoice(liveSeat, -28, city->GetID(), action, 0, 0);
            else orderNotice(liveSeat, "unavailable");
        }
        lua_pushboolean(L, live);
        return 1;
    }

    int captureOrder(lua_State* L)
    {
        const int owner = luaL_checkint(L, 1), id = luaL_checkint(L, 2), action = luaL_checkint(L, 3);
        lua_pushboolean(L, isReferee() && !liveInput() && decideCapture(owner, id, action, true));
        return 1;
    }
