// Copyright (c) 2026 Alan Wang
// SPDX-License-Identifier: GPL-3.0-only
// Preserve the SDK distinction between a normal branch (0), a policy or
// tenet (1), first ideology (2) and revolution under public pressure (3).
    namespace
    {
        // Liberty and Long Count can both be pending. Each popup spends
        // only its own entitlement and uses the civ's unit replacements.
        int greatPeopleLeft(CvPlayer& player, bool maya)
        {
            return maya ? player.GetNumMayaBoosts() : player.GetNumFreeGreatPeople();
        }

        bool chooseGreatPerson(int owner, int item, int remaining, bool maya, bool apply)
        {
            if (!BoundSeat::isSeat(owner) || item < 0 || item >= GC.getNumUnitInfos() || remaining <= 0)
                return false;
            CvPlayer& player = GET_PLAYER((PlayerTypes)owner);
            if (!player.isHuman() || !player.isTurnActive() || player.isEndTurn() || TurnGate::closed(owner) ||
                Regency::runs(owner) ||
                greatPeopleLeft(player, maya) != remaining) return false;
            const UnitTypes type = (UnitTypes)item;
            const CvUnitEntry* unit = GC.getUnitInfo(type);
            if (!unit || unit->GetSpecialUnitType() != GC.getInfoTypeForString("SPECIALUNIT_PEOPLE") ||
                !player.canTrain(type, true, true, true, false)) return false;
            CvPlayerTraits* traits = player.GetPlayerTraits();
            if (maya) {
                if (!traits->IsUsingMayaCalendar() ||
                    (traits->GetUnitBaktun(type) > 0 && !traits->IsFreeMayaGreatPersonChoice())) return false;
            } else if (unit->IsFoundReligion() &&
                       GC.getGame().GetGameReligions()->GetBeliefInPantheon(player.GetID()) == NO_BELIEF) return false;
            if (!apply) return true;
            // A player without a city still has to answer. The SDK then spends
            // the choice and gives nobody.
            // Let the handler choose the spawn city once. Great Admirals
            // can consume synchronized random draws when selecting a port.
            ApprovedOrder approval(owner);
            ICvNetMessageHandler1* handler = CvDllGameContext::GetSingleton()->GetNetMessageHandler();
            if (maya) {
                // Saves store previous choices but not the cached current
                // date used by SetUnitBaktun. Recompute it on every peer.
                traits->ComputeMayaDate();
                static_cast<ICvNetMessageHandler2*>(handler)->ResponseMayaBonusChoice(player.GetID(), type);
            } else handler->ResponseGreatPersonChoice(player.GetID(), type);
            return greatPeopleLeft(player, maya) == remaining - 1;
        }

        // The notice blocks End Turn until a tree is chosen, even when the
        // factories which raised it are gone. The SDK then accepts any choice.
        bool ideologyDue(CvPlayer& player)
        {
            CvNotifications* notices = player.GetNotifications();
            CvPlayerPolicies* policies = player.GetPlayerPolicies();
            return notices && notices->ChmPendingNotice(NOTIFICATION_CHOOSE_IDEOLOGY) &&
                   policies->GetLateGamePolicyTree() == NO_POLICY_BRANCH_TYPE;
        }

        bool choosePolicy(int owner, int kind, int item, bool apply, int previous = 0, int tenets = 0)
        {
            if (!BoundSeat::isSeat(owner) || item < 0 || kind < 0 || kind > 3) return false;
            CvPlayer& player = GET_PLAYER((PlayerTypes)owner);
            if (!player.isHuman() || !player.isTurnActive() || player.isEndTurn() ||
                TurnGate::closed(owner) || Regency::runs(owner)) return false;
            CvPlayerPolicies* policies = player.GetPlayerPolicies();
            const PolicyTypes policy = (PolicyTypes)item;
            const PolicyBranchTypes branch = (PolicyBranchTypes)item;
            if (kind == 3) {
                // BNW's handler acts on the current preference without checking
                // consent. Bind it to the change and tenet cost shown to the player.
                const PolicyBranchTypes from = policies->GetLateGamePolicyTree();
                CvPlayerCulture* culture = player.GetCulture();
                if (!player.isAlive() || from == NO_POLICY_BRANCH_TYPE || from != previous || from == branch ||
                    culture->GetPublicOpinionUnhappiness() <= 0 || culture->GetPublicOpinionPreferredIdeology() != branch ||
                    policies->GetNumPoliciesOwnedInBranch(from) != tenets) return false;
            } else if (kind == 1) {
                if (item >= GC.getNumPolicyInfos() || !player.canAdoptPolicy(policy) ||
                    policies->IsPolicyBlocked(policy)) return false;
            } else if (item >= GC.getNumPolicyBranchInfos() || !GC.getPolicyBranchInfo(branch) ||
                       policies->IsPolicyBranchUnlocked(branch) || policies->IsPolicyBranchBlocked(branch) ||
                       (kind == 2 ? !GC.getPolicyBranchInfo(branch)->IsPurchaseByLevel() || !ideologyDue(player)
                                  : !policies->CanUnlockPolicyBranch(branch))) return false;
            if (!apply) return true;
            ICvNetMessageHandler1* handler = CvDllGameContext::GetSingleton()->GetNetMessageHandler();
            ApprovedOrder approval(owner);
            if (kind == 3) {
                static_cast<ICvNetMessageHandler3*>(handler)->ResponseChangeIdeology(player.GetID());
                return policies->GetLateGamePolicyTree() == branch;
            }
            if (kind == 2) {
                // SetPolicyBranchUnlocked calculates the award from prior
                // adopters. Do not add free tenets a second time here.
                static_cast<ICvNetMessageHandler3*>(handler)->ResponseIdeologyChoice(player.GetID(), branch);
                return policies->GetLateGamePolicyTree() == branch;
            }
            handler->ResponseUpdatePolicies(player.GetID(), kind != 0, item, true);
            return kind == 1 ? policies->HasPolicy(policy) : policies->IsPolicyBranchUnlocked(branch);
        }

        bool applyPolicy(const Order& order)
        {
            if (order.mission != 3 && (order.y || order.flags)) return false;
            if (!choosePolicy(order.owner, order.mission, order.x, true, order.y, order.flags)) return false;
            resolved = true;
            resultCount = 0;
            return true;
        }
    }

    // Without Policy Saving, Civ V's reminder blocks End Turn until a policy is chosen.
    // Culture gained during the turn asks on the next one.
    int policyPending(lua_State* L)
    {
        const int owner = luaL_checkint(L, 1);
        CvPlayer* player = BoundSeat::isSeat(owner) ? &GET_PLAYER((PlayerTypes)owner) : NULL;
        const CvNotifications* notices = player ? player->GetNotifications() : NULL;
        lua_pushboolean(L, notices && !GC.getGame().isOption(GAMEOPTION_POLICY_SAVING) &&
            notices->ChmPendingNotice(NOTIFICATION_POLICY) && player->getJONSCulture() >= player->getNextPolicyCost() &&
            player->GetPlayerPolicies()->GetNumPoliciesCanBeAdopted() > 0);
        return 1;
    }

    int submitGreatPerson(lua_State* L)
    {
        const int owner = luaL_checkint(L, 1), item = luaL_checkint(L, 2);
        if (BoundSeat::active() && liveInput() && owner == liveSeat) {
            const bool maya = lua_toboolean(L, 3) != 0;
            const int remaining = greatPeopleLeft(GET_PLAYER((PlayerTypes)owner), maya);
            if (chooseGreatPerson(owner, item, remaining, maya, false))
                submitChoice(owner, -47, item, remaining, maya ? 1 : 0, 0);
            else orderNotice(owner, "unavailable");
        }
        lua_pushboolean(L, BoundSeat::active());
        return 1;
    }

    int greatPersonOrder(lua_State* L)
    {
        const int owner = luaL_checkint(L, 1), item = luaL_checkint(L, 2), remaining = luaL_checkint(L, 3);
        lua_pushboolean(L, isReferee() && !liveInput() && chooseGreatPerson(owner, item, remaining, lua_toboolean(L, 4) != 0, true));
        return 1;
    }

    int pendingIdeology(lua_State* L)
    {
        const int owner = luaL_checkint(L, 1);
        lua_pushboolean(L, BoundSeat::isSeat(owner) && ideologyDue(GET_PLAYER((PlayerTypes)owner)));
        return 1;
    }

    int submitIdeology(lua_State* L)
    {
        const int branch = luaL_checkint(L, 1);
        if (BoundSeat::active() && liveInput()) {
            const int kind = lua_gettop(L) == 1 ? 2 : 3;
            const int previous = luaL_optint(L, 2, 0), tenets = luaL_optint(L, 3, 0);
            if (choosePolicy(liveSeat, kind, branch, false, previous, tenets))
                submitChoice(liveSeat, -14, kind, branch, previous, tenets);
            else orderNotice(liveSeat, "unavailable");
        }
        lua_pushboolean(L, BoundSeat::active());
        return 1;
    }

    int submitPolicy(lua_State* L)
    {
        const int item = luaL_checkint(L, 1), kind = lua_toboolean(L, 2) ? 1 : 0;
        const bool live = liveInput();
        if (live && lua_toboolean(L, 3) && choosePolicy(liveSeat, kind, item, false))
            submitChoice(liveSeat, -14, kind, item, 0, 0);
        else if (live) orderNotice(liveSeat, "unavailable");
        lua_pushboolean(L, live);
        return 1;
    }

    int policyOrder(lua_State* L)
    {
        const int owner = luaL_checkint(L, 1), kind = luaL_checkint(L, 2);
        const int item = luaL_checkint(L, 3);
        lua_pushboolean(L, isReferee() && !liveInput() && choosePolicy(owner, kind, item, true,
            luaL_optint(L, 4, 0), luaL_optint(L, 5, 0)));
        return 1;
    }
