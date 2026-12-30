// Copyright (c) 2026 Alan Wang
// SPDX-License-Identifier: GPL-3.0-only
// -38 (found) and -39 (enhance) carry the Prophet's mission and then its confirmation.
// The name typed for a new religion follows its confirmation (RenameGate.inl).
// The SDK saves the pending city in its own required notification.
namespace
{
    int religionTile(PlayerTypes seat, bool enhance)
    {
        CvPlayer& player = GET_PLAYER(seat);
        CvGameReligions* religions = GC.getGame().GetGameReligions();
        CvNotifications* notices = player.GetNotifications();
        const CvNotifications::Notification* offer = notices ? notices->ChmPendingNotice(
            enhance ? NOTIFICATION_ENHANCE_RELIGION : NOTIFICATION_FOUND_RELIGION) : NULL;
        if (!offer) return -1;
        if (enhance) {
            const CvReligion* faith = religions->GetReligion(religions->GetReligionCreatedByPlayer(seat), seat);
            if (!faith || faith->m_bEnhanced || faith->m_iHolyCityX != offer->m_iX || faith->m_iHolyCityY != offer->m_iY ||
                religions->GetAvailableFollowerBeliefs().empty() || religions->GetAvailableEnhancerBeliefs().empty())
                return -1;
        } else if (!player.GetReligions()->IsFoundingReligion() || religions->GetNumReligionsStillToFound() <= 0)
            return -1;
        // The Prophet is gone and the notice blocks End Turn, so a city lost
        // since then does not end the choice. As in the SDK, founding needs any
        // city on this tile and enhancing needs none.
        CvPlot* plot = GC.getMap().plot(offer->m_iX, offer->m_iY);
        return plot && (enhance || plot->getPlotCity()) ? plot->GetPlotIndex() : -1;
    }

    bool available(const std::vector<BeliefTypes>& choices, BeliefTypes belief)
    {
        return std::find(choices.begin(), choices.end(), belief) != choices.end();
    }

    // Both buttons act on the unit's tile or its adjacent city. Pin the
    // SDK target when the player clicks, then recheck it after earlier orders.
    bool faithMission(int owner, int id, int remove, int origin, int target)
    {
        if (!BoundSeat::isSeat(owner) || (remove != 0 && remove != 1) ||
            GC.getGame().isOption(GAMEOPTION_NO_RELIGION) || Regency::runs(owner)) return false;
        CvUnit* actor = controlledUnit(owner, id);
        if (!actor || !redirects(*actor) || actor->plot()->GetPlotIndex() != origin) return false;
        CvCity* city = actor->GetSpreadReligionTargetCity();
        if (!city || city->plot()->GetPlotIndex() != target) return false;
        // Both SDK actions return false even on success. Inspect the actual
        // charge or delayed removal and keep CHM's Apostle and cleansing rules.
        if (remove) {
            if (city->getOwner() != owner || !actor->CanRemoveHeresy(actor->plot())) return false;
            actor->DoRemoveHeresy();
            return actor->isDelayedDeath();
        }
        const int charges = actor->GetReligionData()->GetSpreadsLeft();
        if (charges <= 0 || !actor->CanSpreadReligion(actor->plot())) return false;
        actor->DoSpreadReligion();
        return actor->GetReligionData()->GetSpreadsLeft() == charges - 1;
    }

    bool religionAction(int owner, int religion, int x, int y, int flags, bool enhance, const char* name, int length)
    {
        if (!BoundSeat::isSeat(owner) || !validName(NAMED_RELIGION, name, length) || GC.getGame().isOption(GAMEOPTION_NO_RELIGION)) return false;
        const PlayerTypes seat = (PlayerTypes)owner;
        CvPlayer& player = GET_PLAYER(seat);
        if (!player.isAlive() || !player.isHuman() || !player.isTurnActive() ||
            player.isEndTurn() || TurnGate::closed(owner) || Regency::runs(owner)) return false;
        if (!religion) {
            CvUnit* prophet = controlledUnit(owner, x);
            if (flags || !prophet || !redirects(*prophet) || prophet->plot()->GetPlotIndex() != y) return false;
            // Both missions return false even on success. The SDK consumes
            // the Prophet and posts a mandatory notification for this city.
            if (enhance) {
                if (religionTile(seat, true) >= 0 || !prophet->CanEnhanceReligion(prophet->plot())) return false;
                prophet->DoEnhanceReligion();
            } else {
                if (!prophet->CanFoundReligion(prophet->plot())) return false;
                prophet->DoFoundReligion();
            }
            return religionTile(seat, enhance) == y;
        }

        if (religion <= RELIGION_PANTHEON || religion >= GC.getNumReligionInfos() ||
            x < 0 || x != religionTile(seat, enhance) || y < 0 || flags < 0) return false;
        const ReligionTypes type = (ReligionTypes)religion;
        if (!GC.getReligionInfo(type)) return false;
        CvGameReligions* religions = GC.getGame().GetGameReligions();
        const CvPlot* holy = GC.getMap().plotByIndex(x);
        if (enhance) {
            const BeliefTypes follower = (BeliefTypes)y, enhancer = (BeliefTypes)flags;
            if (type != religions->GetReligionCreatedByPlayer(seat) || follower == enhancer ||
                !available(religions->GetAvailableFollowerBeliefs(), follower) ||
                !available(religions->GetAvailableEnhancerBeliefs(), enhancer) ||
                religions->CanEnhanceReligion(seat, type, follower, enhancer) != CvGameReligions::FOUNDING_OK)
                return false;
            ApprovedOrder approved(owner);
            ICvNetMessageHandler1* handler = CvDllGameContext::GetSingleton()->GetNetMessageHandler();
            static_cast<ICvNetMessageHandler2*>(handler)->ResponseEnhanceReligion(seat, type, NULL,
                follower, enhancer, holy->getX(), holy->getY());
            return religions->GetReligion(type, seat)->m_bEnhanced;
        }
        // Two belief IDs per word, stored as ID + 1 so NO_BELIEF is zero.
        BeliefTypes beliefs[] = {(BeliefTypes)((y & 65535) - 1), (BeliefTypes)((y >> 16) - 1),
                                 (BeliefTypes)((flags & 65535) - 1), (BeliefTypes)((flags >> 16) - 1)};
        const bool pantheon = !player.GetReligions()->HasCreatedPantheon();
        const bool bonus = player.GetPlayerTraits()->IsBonusReligiousBelief();
        const int count = 2 + pantheon + bonus;
        for (int i = 0; i < 4; ++i) {
            if (i >= count) {
                if (beliefs[i] != NO_BELIEF) return false;
            } else {
                if (beliefs[i] < 0 || beliefs[i] >= GC.getNumBeliefInfos()) return false;
                for (int j = 0; j < i; ++j) if (beliefs[i] == beliefs[j]) return false;
            }
        }
        // CanFoundReligion checks conflicts, but the normal chooser also
        // restricts every selection to its proper list.
        if ((pantheon && !religions->IsPantheonBeliefAvailable(beliefs[0])) ||
            !available(religions->GetAvailableFounderBeliefs(), beliefs[pantheon]) ||
            !available(religions->GetAvailableFollowerBeliefs(), beliefs[pantheon+1]) ||
            (bonus && !available(religions->GetAvailableBonusBeliefs(), beliefs[count-1]))) return false;
        if (religions->CanFoundReligion(seat, type, name, beliefs[0], beliefs[1], beliefs[2], beliefs[3],
                                       holy->getPlotCity()) != CvGameReligions::FOUNDING_OK) return false;
        ApprovedOrder approved(owner);
        ICvNetMessageHandler1* handler = CvDllGameContext::GetSingleton()->GetNetMessageHandler();
        static_cast<ICvNetMessageHandler2*>(handler)->ResponseFoundReligion(seat, type, name, beliefs[0], beliefs[1],
            beliefs[2], beliefs[3], holy->getX(), holy->getY());
        return religions->GetReligionCreatedByPlayer(seat) == type;
    }
}

int submitReligion(lua_State* L)
{
    if (BoundSeat::active() && liveInput()) {
        const int religion = luaL_checkint(L, 1), x = luaL_checkint(L, 6), y = luaL_checkint(L, 7);
        int packed[2] = {0, 0};
        if (religion <= RELIGION_PANTHEON || !GC.getMap().isPlot(x, y)) return 0;
        for (int i = 0; i < 4; ++i) {
            const int id = luaL_checkint(L, 2+i);
            if (id < NO_BELIEF || id >= GC.getNumBeliefInfos() || id >= 32767) return 0;
            packed[i/2] |= (id+1) << (16*(i%2));
        }
        size_t typed = 0;
        const char* name = luaL_optlstring(L, 8, "", &typed);
        const int length = wholeName(NAMED_RELIGION, name, (int)typed);
        if (!roster.notice || !validName(NAMED_RELIGION, name, length)) {
            orderNotice(liveSeat, roster.notice ? "name" : "opening");
            return 0;
        }
        keepName(name, length);
        submitChoice(liveSeat, -38, religion, GC.getMap().plot(x, y)->GetPlotIndex(), packed[0], packed[1]);
    }
    return 0;
}

int submitEnhancement(lua_State* L)
{
    if (BoundSeat::active() && liveInput()) {
        const int religion = luaL_checkint(L, 1), x = luaL_checkint(L, 4), y = luaL_checkint(L, 5);
        if (religion <= RELIGION_PANTHEON || !GC.getMap().isPlot(x, y)) return 0;
        submitChoice(liveSeat, -39, religion, GC.getMap().plot(x, y)->GetPlotIndex(),
                     luaL_checkint(L, 2), luaL_checkint(L, 3));
    }
    return 0;
}

int faithMissionOrder(lua_State* L)
{
    lua_pushboolean(L, isReferee() && !liveInput() && faithMission(luaL_checkint(L, 1), luaL_checkint(L, 2),
        luaL_checkint(L, 3), luaL_checkint(L, 4), luaL_checkint(L, 5)));
    return 1;
}

int religionOrder(lua_State* L)
{
    size_t length = 0;
    const char* name = luaL_optlstring(L, 7, "", &length);
    lua_pushboolean(L, isReferee() && !liveInput() && religionAction(luaL_checkint(L, 1), luaL_checkint(L, 2),
        luaL_checkint(L, 3), luaL_checkint(L, 4), luaL_checkint(L, 5), lua_toboolean(L, 6) != 0, name, (int)length));
    return 1;
}

int pendingReligion(lua_State* L)
{
    const int owner = luaL_checkint(L, 1);
    if (!BoundSeat::isSeat(owner) || (owner != GC.getGame().getActivePlayer() && !isReferee())) return 0;
    const PlayerTypes seat = (PlayerTypes)owner;
    const int tile = religionTile(seat, GET_PLAYER(seat).GetReligions()->HasCreatedReligion());
    if (tile < 0) return 0;
    lua_pushinteger(L, tile);
    return 1;
}
