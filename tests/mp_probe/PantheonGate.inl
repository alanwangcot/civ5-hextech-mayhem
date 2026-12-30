// Copyright (c) 2026 Alan Wang
// SPDX-License-Identifier: GPL-3.0-only
namespace
{
    // The two modes share the SDK chooser and ResponseFoundPantheon, but
    // the Reformation branch needs an explicit entitlement and its own list.
    bool chooseBelief(int owner, int item, bool reform, bool apply)
    {
        if (!BoundSeat::isSeat(owner) || item < 0 || item >= GC.getNumBeliefInfos()) return false;
        const PlayerTypes seat = (PlayerTypes)owner;
        CvPlayer& player = GET_PLAYER(seat);
        if (!player.isAlive() || !player.isHuman() || !player.isTurnActive() ||
            player.isEndTurn() || TurnGate::closed(owner) || GC.getGame().isOption(GAMEOPTION_NO_RELIGION))
            return false;
        // A previous decision can claim this belief or raise the faith cost.
        const BeliefTypes belief = (BeliefTypes)item;
        CvGameReligions* religions = GC.getGame().GetGameReligions();
        if (reform) {
            if (!religions->HasCreatedReligion(seat) || religions->HasAddedReformationBelief(seat) ||
                !player.GetPlayerPolicies()->HasPolicyGrantingReformationBelief()) return false;
            const std::vector<BeliefTypes> choices = religions->GetAvailableReformationBeliefs();
            if (std::find(choices.begin(), choices.end(), belief) == choices.end()) return false;
        } else if (religions->CanCreatePantheon(seat, true) != CvGameReligions::FOUNDING_OK ||
                   !religions->IsPantheonBeliefAvailable(belief)) return false;
        if (!apply) return true;
        ApprovedOrder approved(owner);
        ICvNetMessageHandler1* handler = CvDllGameContext::GetSingleton()->GetNetMessageHandler();
        static_cast<ICvNetMessageHandler2*>(handler)->ResponseFoundPantheon(seat, belief);
        return reform ? religions->HasAddedReformationBelief(seat) : religions->GetBeliefInPantheon(seat) == belief;
    }

    void declinePantheon(int item)
    {
        const PlayerTypes seat = (PlayerTypes)liveSeat;
        CvGameReligions* religions = GC.getGame().GetGameReligions();
        CvGameReligions::FOUNDING_RESULT cause = religions->CanCreatePantheon(seat, true);
        if (cause == CvGameReligions::FOUNDING_OK && item >= 0 && item < GC.getNumBeliefInfos() &&
            !religions->IsPantheonBeliefAvailable((BeliefTypes)item))
            cause = CvGameReligions::FOUNDING_BELIEF_IN_USE;
        if (cause != CvGameReligions::FOUNDING_OK) CvGameReligions::NotifyPlayer(seat, cause);
        else orderNotice(liveSeat, "unavailable");
    }

    bool applyPantheon(const Order& order)
    {
        if ((order.x != 0 && order.x != 1) || order.y || order.flags ||
            !chooseBelief(order.owner, order.mission, order.x != 0, true)) return false;
        resolved = true;
        resultCount = 0;
        return true;
    }
}

int submitPantheon(lua_State* L)
{
    const int item = luaL_checkint(L, 1);
    if (BoundSeat::active() && liveInput()) {
        const bool reform = lua_toboolean(L, 2) != 0;
        if (chooseBelief(liveSeat, item, reform, false)) submitChoice(liveSeat, -27, item, reform ? 1 : 0, 0, 0);
        else if (reform) orderNotice(liveSeat, "unavailable");
        else declinePantheon(item);
    }
    lua_pushboolean(L, BoundSeat::active());
    return 1;
}

int pantheonPending(lua_State* L)
{
    // A CHM reward can grant enough faith mid-turn before the game has
    // presented a choice. Only an existing SDK blocker prevents End Turn.
    const int owner = luaL_checkint(L, 1);
    CvNotifications* notices = BoundSeat::isSeat(owner) ?
        GET_PLAYER((PlayerTypes)owner).GetNotifications() : NULL;
    CvGameReligions* religions = GC.getGame().GetGameReligions();
    lua_pushboolean(L, notices &&
        ((notices->ChmPendingNotice(NOTIFICATION_FOUND_PANTHEON) &&
          religions->CanCreatePantheon((PlayerTypes)owner, true) == CvGameReligions::FOUNDING_OK) ||
         (notices->ChmPendingNotice(NOTIFICATION_ADD_REFORMATION_BELIEF) &&
          !religions->HasAddedReformationBelief((PlayerTypes)owner))));
    return 1;
}

int pantheonOrder(lua_State* L)
{
    const int owner = luaL_checkint(L, 1), item = luaL_checkint(L, 2);
    lua_pushboolean(L, isReferee() && !liveInput() && chooseBelief(owner, item, lua_toboolean(L, 3) != 0, true));
    return 1;
}
