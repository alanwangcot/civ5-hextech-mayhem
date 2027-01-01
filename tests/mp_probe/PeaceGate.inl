// Copyright (c) 2026 Alan Wang
// SPDX-License-Identifier: GPL-3.0-only
// Keep the real SDK proposal, so notifications, save/load and treaty expiry
// continue to use the same deals as two human trade screens.
    namespace
    {
        // A counter answers the offer on the table and replaces it.
        enum DealAction { OFFER, ACCEPT, DECLINE, WITHDRAW, COUNTER };

        // Every term travels with the order, so a reply can only settle the
        // exact proposal its player saw. Four integers describe one item:
        // SDK type * 4 + repeal * 2 + giver, then the SDK's three values.
        // The giver is 0 for the player who made the proposal.
        struct Term
        {
            int kind, a, b, c;
            TradeableItems type() const { return (TradeableItems)(kind >> 2); }
            bool repeal() const { return (kind & 2) != 0; }
            int giver() const { return kind & 1; }
            // The SDK applies items in order and expects peace last. A war
            // comes just before it, because it can end the deal's other terms.
            int rank() const
            {
                return type() == TRADE_ITEM_PEACE_TREATY ? 1000 : type() == TRADE_ITEM_THIRD_PARTY_WAR ? 999 : type();
            }
            // One player can give several resources, cities, wars or treaties,
            // but only one of anything else and never the same one twice.
            int compare(const Term& other) const
            {
                if (rank() != other.rank()) return rank() - other.rank();
                if (giver() != other.giver()) return giver() - other.giver();
                const bool several = type() == TRADE_ITEM_RESOURCES || type() == TRADE_ITEM_CITIES ||
                    type() == TRADE_ITEM_THIRD_PARTY_PEACE || type() == TRADE_ITEM_THIRD_PARTY_WAR;
                if (several && a != other.a) return a - other.a;
                return type() == TRADE_ITEM_CITIES ? b - other.b : 0;
            }
        };

        // -2 marks an item that people cannot trade with each other.
        int termDuration(TradeableItems type)
        {
            switch (type) {
            case TRADE_ITEM_GOLD: case TRADE_ITEM_CITIES: case TRADE_ITEM_ALLOW_EMBASSY:
            case TRADE_ITEM_DECLARATION_OF_FRIENDSHIP: case TRADE_ITEM_THIRD_PARTY_WAR:
            case TRADE_ITEM_VOTE_COMMITMENT: return 0;
            case TRADE_ITEM_GOLD_PER_TURN: case TRADE_ITEM_RESOURCES: case TRADE_ITEM_OPEN_BORDERS:
            case TRADE_ITEM_DEFENSIVE_PACT: case TRADE_ITEM_RESEARCH_AGREEMENT: return GC.getGame().GetDealDuration();
            case TRADE_ITEM_PEACE_TREATY: case TRADE_ITEM_THIRD_PARTY_PEACE: return GC.getGame().GetPeaceDuration();
            default: return -2;
            }
        }

        // Both players make these promises, or neither does.
        bool mutualTerm(TradeableItems type)
        {
            return type == TRADE_ITEM_PEACE_TREATY || type == TRADE_ITEM_DEFENSIVE_PACT ||
                   type == TRADE_ITEM_RESEARCH_AGREEMENT || type == TRADE_ITEM_DECLARATION_OF_FRIENDSHIP;
        }

        struct DealTerms
        {
            int count;
            Term items[MAX_DEAL_INTS / 4];

            DealTerms() : count(0) { memset(items, 0, sizeof(items)); }

            bool operator==(const DealTerms& other) const
            {
                return count == other.count && !memcmp(items, other.items, count * sizeof(Term));
            }

            bool add(const Term& term)
            {
                if (count == MAX_DEAL_INTS / 4 || term.kind < 0 || term.a < 0 || term.b < 0 || term.c < 0) return false;
                int at = count;
                while (at && term.compare(items[at-1]) <= 0) {
                    if (!term.compare(items[at-1])) return false;
                    items[at] = items[at-1];
                    --at;
                }
                items[at] = term;
                ++count;
                return true;
            }

            bool has(TradeableItems type, int giver) const
            {
                for (int i = 0; i < count; ++i)
                    if (items[i].type() == type && items[i].giver() == giver) return true;
                return false;
            }

            // Accept only the one spelling that read() gives these terms.
            bool parse(const int* data, int size)
            {
                if (size <= 0 || size > MAX_DEAL_INTS || size % 4) return false;
                for (int i = 0; i < size; i += 4) {
                    const Term term = {data[i], data[i+1], data[i+2], data[i+3]};
                    if (!add(term)) return false;
                }
                return !memcmp(items, data, size * sizeof(int)) && sound();
            }

            bool read(CvDeal& deal, PlayerTypes proposer, PlayerTypes other)
            {
                if (deal.m_eSurrenderingPlayer != NO_PLAYER || deal.m_eDemandingPlayer != NO_PLAYER ||
                    deal.m_eRequestingPlayer != NO_PLAYER) return false;
                for (TradedItemList::iterator it = deal.m_TradedItems.begin(); it != deal.m_TradedItems.end(); ++it) {
                    if ((it->m_eFromPlayer != proposer && it->m_eFromPlayer != other) ||
                        it->m_iDuration != termDuration(it->m_eItemType)) return false;
                    const Term term = {it->m_eItemType * 4 + (it->m_bFlag1 ? 2 : 0) + (it->m_eFromPlayer == other ? 1 : 0),
                                       it->m_iData1, it->m_iData2, it->m_iData3};
                    if (!add(term)) return false;
                }
                return sound();
            }

            // Limits that hold for every deal. The SDK trusts its own trade
            // screen with these and would index a player or a team by them.
            bool sound() const
            {
                for (int i = 0; i < count; ++i) {
                    const Term& term = items[i];
                    const TradeableItems type = term.type();
                    if (termDuration(type) < 0 || (term.repeal() && type != TRADE_ITEM_VOTE_COMMITMENT) ||
                        (mutualTerm(type) && !has(type, 1 - term.giver()))) return false;
                    bool known = false;
                    if (type == TRADE_ITEM_GOLD || type == TRADE_ITEM_GOLD_PER_TURN)
                        known = term.a > 0 && !term.b && !term.c;
                    else if (type == TRADE_ITEM_RESOURCES) {
                        const CvResourceInfo* info = term.a >= 0 && term.a < GC.getNumResourceInfos() ?
                            GC.getResourceInfo((ResourceTypes)term.a) : NULL;
                        // One copy of a luxury already gives all its happiness.
                        known = info && term.b > 0 && !term.c &&
                            (term.b == 1 || info->getResourceUsage() != RESOURCEUSAGE_LUXURY);
                    } else if (type == TRADE_ITEM_CITIES)
                        known = GC.getMap().isPlot(term.a, term.b) && !term.c;
                    else if (type == TRADE_ITEM_THIRD_PARTY_PEACE || type == TRADE_ITEM_THIRD_PARTY_WAR)
                        known = term.a >= 0 && term.a < MAX_CIV_TEAMS && !term.b && !term.c;
                    else if (type == TRADE_ITEM_VOTE_COMMITMENT)
                        known = term.a >= 0 && term.b >= 0 && term.c > 0;
                    else known = !term.a && !term.b && !term.c;
                    if (!known) return false;
                }
                return count > 0;
            }

            // Recheck every item through the SDK on acceptance as well as on
            // offer: treasury, income, copies, techs, embassies and Congress.
            bool build(CvDeal& deal, PlayerTypes from, PlayerTypes to) const
            {
                deal.ClearItems();
                deal.SetFromPlayer(from);
                deal.SetToPlayer(to);
                for (int i = 0; i < count; ++i) {
                    CvTradedItem item;
                    item.m_eItemType = items[i].type();
                    item.m_iDuration = termDuration(item.m_eItemType);
                    item.m_iFinalTurn = -1;
                    item.m_iData1 = items[i].a;
                    item.m_iData2 = items[i].b;
                    item.m_iData3 = items[i].c;
                    item.m_bFlag1 = items[i].repeal();
                    item.m_eFromPlayer = items[i].giver() ? to : from;
                    deal.m_TradedItems.push_back(item);
                }
                const bool peace = has(TRADE_ITEM_PEACE_TREATY, 0);
                CvTeam& a = GET_TEAM(GET_PLAYER(from).getTeam());
                CvTeam& b = GET_TEAM(GET_PLAYER(to).getTeam());
                if (!a.isHasMet(b.GetID()) || (a.isAtWar(b.GetID()) != peace)) return false;
                if (peace && (!a.canChangeWarPeace(b.GetID()) || !b.canChangeWarPeace(a.GetID()) ||
                    a.GetNumTurnsLockedIntoWar(b.GetID()) || b.GetNumTurnsLockedIntoWar(a.GetID()))) return false;
                for (int i = 0; i < count; ++i) {
                    const Term& term = items[i];
                    const PlayerTypes giver = term.giver() ? to : from, taker = term.giver() ? from : to;
                    const TradeableItems type = term.type();
                    // The recipient chooses what to do with the city this turn.
                    if (type == TRADE_ITEM_CITIES && TurnGate::closed(taker)) return false;
                    if ((type == TRADE_ITEM_THIRD_PARTY_PEACE || type == TRADE_ITEM_THIRD_PARTY_WAR) &&
                        (term.a == GET_PLAYER(taker).getTeam() || GET_TEAM((TeamTypes)term.a).isBarbarian())) return false;
                    if (type == TRADE_ITEM_VOTE_COMMITMENT && !votes(term, giver)) return false;
                    if (!deal.IsPossibleToTradeItem(giver, taker, type, term.a, term.b, term.c, term.repeal(), true, true))
                        return false;
                }
                return true;
            }

            static bool votes(const Term& term, PlayerTypes giver)
            {
                CvLeague* league = GC.getGame().GetGameLeagues()->GetActiveLeague();
                if (!league || term.c > league->GetCoreVotesForMember(giver)) return false;
                CvEnactProposal* enact = term.repeal() ? NULL : league->GetEnactProposal(term.a);
                CvRepealProposal* repeal = term.repeal() ? league->GetRepealProposal(term.a) : NULL;
                if (!enact && !repeal) return false;
                const ResolutionDecisionTypes type = enact ? enact->GetVoterDecision()->GetType() :
                    repeal->GetRepealDecision()->GetType();
                const std::vector<int> valid = league->GetChoicesForDecision(type, giver);
                return std::find(valid.begin(), valid.end(), term.b) != valid.end();
            }
        };

        // Only two living people make deals. City-states have their own orders.
        bool rivals(int owner, int other)
        {
            if (owner < 0 || other < 0 || owner >= MAX_MAJOR_CIVS || other >= MAX_MAJOR_CIVS || owner == other) return false;
            const CvPlayer& a = GET_PLAYER((PlayerTypes)owner);
            const CvPlayer& b = GET_PLAYER((PlayerTypes)other);
            return a.isAlive() && a.isHuman() && b.isAlive() && b.isHuman();
        }

        void dealNotice(PlayerTypes owner, PlayerTypes other, bool received, bool counter)
        {
            // RECIEVED is the spelling in Civ V's localization database.
            Localization::String title = Localization::Lookup(counter ?
                (received ? "TXT_KEY_DEAL_COUNTER_RECIEVED" : "TXT_KEY_DEAL_COUNTER_SENT") : "TXT_KEY_DEAL_OFFERED");
            Localization::String body = Localization::Lookup(counter ?
                (received ? "TXT_KEY_DEAL_COUNTER_BY_THEM" : "TXT_KEY_DEAL_COUNTER_BY_YOU") :
                (received ? "TXT_KEY_DEAL_OFFERED_BY_THEM" : "TXT_KEY_DEAL_OFFERED_BY_YOU"));
            body << GET_PLAYER(other).getNickName();
            GET_PLAYER(owner).GetNotifications()->Add(received ? NOTIFICATION_PLAYER_DEAL_RECEIVED :
                NOTIFICATION_PLAYER_DEAL, body.toUTF8(), title.toUTF8(), other, -1, -1);
        }

        // Deals the SDK has carried out, including any that ended since.
        uint signedDeals(PlayerTypes owner)
        {
            CvGameDeals* deals = GC.getGame().GetGameDeals();
            return deals->GetNumCurrentDeals(owner) + deals->GetNumHistoricDeals(owner);
        }

        bool settleProposal(PlayerTypes from, PlayerTypes to, PlayerTypes actor, bool accept)
        {
            const uint before = signedDeals(actor);
            ApprovedOrder approval(actor);
            CvDllGameContext::GetSingleton()->GetNetMessageHandler()->ResponsePlayerDealFinalized(from, to, actor, accept);
            return !GC.getGame().GetGameDeals()->ProposedDealExists(from, to) &&
                (!accept || signedDeals(actor) == before + 1);
        }

        bool negotiate(int owner, int other, int action, const DealTerms& asked, bool apply)
        {
            if (!rivals(owner, other) || action < OFFER || action > COUNTER || finished()) return false;
            const PlayerTypes actor = (PlayerTypes)owner, rival = (PlayerTypes)other;
            CvPlayer& player = GET_PLAYER(actor);
            if (!player.isTurnActive() || player.isEndTurn() || TurnGate::closed(owner) || Regency::runs(owner))
                return false;
            const bool offer = action == OFFER || action == COUNTER, mine = offer || action == WITHDRAW;
            const PlayerTypes from = mine ? actor : rival, to = mine ? rival : actor;
            CvGameDeals* deals = GC.getGame().GetGameDeals();
            if (offer) {
                // BNW leaves each player one open offer at a time. An offer
                // that crossed theirs on the way must not answer it.
                if (deals->HasMadeProposal(actor) != NO_PLAYER ||
                    deals->ProposedDealExists(rival, actor) != (action == COUNTER)) return false;
            } else {
                CvDeal* pending = deals->GetProposedDeal(from, to);
                DealTerms shown;
                if (!pending || !shown.read(*pending, from, to) || !(shown == asked)) return false;
            }
            CvDeal deal;
            if ((offer || action == ACCEPT) && !asked.build(deal, from, to)) return false;
            if (!apply) return true;
            if (!offer) {
                if (!settleProposal(from, to, actor, action == ACCEPT)) return false;
                // Their promise of a war can also bring in an ally.
                if (action == ACCEPT) declineProposals(owner);
                return true;
            }
            const bool counter = action == COUNTER;
            // Replace the incoming proposal without the network handler's rejection notices.
            // FinalizeDeal removes it even when the old terms have expired.
            if (counter) deals->FinalizeDeal(rival, actor, false);
            deals->AddProposedDeal(deal);
            dealNotice(from, to, false, counter);
            dealNotice(to, from, true, counter);
            return true;
        }

        // The order names the action, the other player and the number of
        // integers in its terms, which follow it on the wire.
        bool applyDeal(const Order& order, const int* data, int count, bool prior)
        {
            DealTerms terms;
            if (!active() || order.sequence != sequence || order.turn != turn || order.shift || order.y ||
                order.flags != count || !terms.parse(data, count)) return false;
            const Order& local = orders[liveSeat];
            if (order.owner == liveSeat) {
                if (memcmp(&local, &order, sizeof(Order)) || memcmp(dealInts, data, count * sizeof(int))) return false;
            } else if (local.sequence && !prior) return false;
            if (!negotiate(order.owner, order.x, order.mission, terms, true)) return false;
            resolved = true;
            resultCount = 0;
            return true;
        }
    }

    namespace
    {
        // BNW only lets a person denounce a computer player, but its rule
        // works between any two. It ends their friendship and closes both
        // embassies. As on the leader screen, it needs peace.
        bool denounce(int owner, int other, bool apply)
        {
            if (!rivals(owner, other) || finished()) return false;
            CvPlayer& player = GET_PLAYER((PlayerTypes)owner);
            const PlayerTypes rival = (PlayerTypes)other;
            CvTeam& team = GET_TEAM(player.getTeam());
            const TeamTypes theirs = GET_PLAYER(rival).getTeam();
            if (!player.isTurnActive() || player.isEndTurn() || TurnGate::closed(owner) || Regency::runs(owner) ||
                theirs == team.GetID() || !team.isHasMet(theirs) || team.isAtWar(theirs) ||
                player.GetDiplomacyAI()->IsDenouncedPlayer(rival)) return false;
            if (apply) player.GetDiplomacyAI()->DoDenouncePlayer(rival);
            return !apply || player.GetDiplomacyAI()->IsDenouncedPlayer(rival);
        }
    }

    // The button asks whether it can appear, then submits the confirmed click.
    int submitDenounce(lua_State* L)
    {
        if (!BoundSeat::active()) return 0;
        const int other = luaL_checkint(L, 1);
        const bool confirmed = lua_toboolean(L, 2) != 0;
        const bool possible = liveInput() && denounce(liveSeat, other, false);
        if (possible && confirmed) submitChoice(liveSeat, -111, other, 0, 0, 0);
        else if (confirmed) orderNotice(liveSeat, "unavailable");
        lua_pushboolean(L, possible);
        return 1;
    }

    int submitDeal(lua_State* L)
    {
        if (!BoundSeat::active()) return 0;
        const int owner = luaL_checkint(L, 1), other = luaL_checkint(L, 2);
        int action = luaL_checkint(L, 3);
        bool queued = false;
        if (liveInput() && owner == liveSeat && rivals(owner, other)) {
            // The stock screen can show us first in the scratch deal, even
            // when the proposal came from them. Read it from its proposer.
            const PlayerTypes us = (PlayerTypes)owner, them = (PlayerTypes)other;
            const bool mine = action == OFFER || action == WITHDRAW;
            CvGameDeals* deals = GC.getGame().GetGameDeals();
            const PlayerTypes open = deals->HasMadeProposal(us);
            if (action == OFFER && deals->ProposedDealExists(them, us)) action = COUNTER;
            DealTerms terms;
            if (!terms.read(*CvLuaDeal::GetInstance(L, 4), mine ? us : them, mine ? them : us)) orderNotice(owner, "deal");
            else if (mine && action != WITHDRAW && open != NO_PLAYER) orderNotice(owner, "openOffer");
            else if (!negotiate(owner, other, action, terms, false)) orderNotice(owner, "unavailable");
            else if (!choicePending()) {
                memcpy(dealInts, terms.items, sizeof(dealInts));
                queued = submitChoice(owner, DEAL, action, other, 0, terms.count * 4);
            } else orderNotice(owner, "pending");
        }
        lua_pushboolean(L, queued);
        return 1;
    }

    // The server's order: the player, the action, the other player, the terms.
    int dealOrder(lua_State* L)
    {
        int data[MAX_DEAL_INTS];
        const int count = lua_gettop(L) - 3;
        bool valid = isReferee() && !liveInput() && count > 0 && count <= MAX_DEAL_INTS;
        for (int i = 0; valid && i < count; ++i) data[i] = luaL_checkint(L, i + 4);
        DealTerms terms;
        lua_pushboolean(L, valid && terms.parse(data, count) &&
            negotiate(luaL_checkint(L, 1), luaL_checkint(L, 3), luaL_checkint(L, 2), terms, true));
        return 1;
    }

    static void addRow(std::string& rows, const int* values, int count)
    {
        rows += rows.size() > 1 ? ",[" : "[";
        for (int i = 0; i < count; ++i) {
            char text[16];
            sprintf_s(text, i ? ",%d" : "%d", values[i]);
            rows += text;
        }
        rows += ']';
    }

    static void addDeal(std::string& rows, CvDeal* deal, bool open)
    {
        DealTerms terms;
        if (!deal || !terms.read(*deal, deal->GetFromPlayer(), deal->GetToPlayer())) return;
        int row[3 + MAX_DEAL_INTS] = {deal->GetFromPlayer(), deal->GetToPlayer(), open ? -1 : deal->GetEndTurn()};
        memcpy(row + 3, terms.items, terms.count * sizeof(Term));
        addRow(rows, row, 3 + terms.count * 4);
    }

    // Everything one player has open or signed with the others.
    int dealStatus(lua_State* L)
    {
        const int seat = luaL_checkint(L, 1);
        if (seat < 0 || seat >= MAX_MAJOR_CIVS) return luaL_error(L, "Expected a player");
        const PlayerTypes us = (PlayerTypes)seat;
        CvPlayer& player = GET_PLAYER(us);

        // [from, to, last turn or -1 for an offer, terms]
        CvGameDeals* deals = GC.getGame().GetGameDeals();
        std::string rows = "[";
        for (int i = 0; i < MAX_MAJOR_CIVS; ++i) {
            addDeal(rows, deals->GetProposedDeal(us, (PlayerTypes)i), true);
            addDeal(rows, deals->GetProposedDeal((PlayerTypes)i, us), true);
        }
        for (uint i = 0; i < deals->GetNumCurrentDeals(us); ++i) addDeal(rows, deals->GetCurrentDeal(us, i), false);
        lua_pushstring(L, (rows + "]").c_str());

        // [player, war, peace treaty, turns locked into war, our embassy with
        // them, theirs with us, our borders open, theirs open, defensive pact,
        // research agreement, friends, turns as friends, denounced by us, by them]
        CvTeam& team = GET_TEAM(player.getTeam());
        CvDiplomacyAI* ours = player.GetDiplomacyAI();
        rows = "[";
        for (int i = 0; i < MAX_MAJOR_CIVS; ++i) {
            const PlayerTypes them = (PlayerTypes)i;
            CvPlayer& other = GET_PLAYER(them);
            if (i == seat || !other.isAlive()) continue;
            CvTeam& rival = GET_TEAM(other.getTeam());
            const bool friends = ours->IsDoFAccepted(them);
            const int row[] = {i, team.isAtWar(rival.GetID()), team.isForcePeace(rival.GetID()),
                team.GetNumTurnsLockedIntoWar(rival.GetID()), team.HasEmbassyAtTeam(rival.GetID()),
                rival.HasEmbassyAtTeam(team.GetID()), team.IsAllowsOpenBordersToTeam(rival.GetID()),
                rival.IsAllowsOpenBordersToTeam(team.GetID()), team.IsHasDefensivePact(rival.GetID()),
                team.IsHasResearchAgreement(rival.GetID()), friends, friends ? ours->GetDoFCounter(them) : 0,
                ours->IsDenouncedPlayer(them), other.GetDiplomacyAI()->IsDenouncedPlayer(us)};
            const int size = sizeof(row) / sizeof(row[0]);
            if (std::count(row + 1, row + size, 0) != size - 1) addRow(rows, row, size);
        }
        lua_pushstring(L, (rows + "]").c_str());

        // [resource, copies sent, copies received]
        rows = "[";
        for (int i = 0; i < GC.getNumResourceInfos(); ++i) {
            const int row[] = {i, player.getResourceExport((ResourceTypes)i), player.getResourceImport((ResourceTypes)i)};
            if (row[1] || row[2]) addRow(rows, row, 3);
        }
        lua_pushstring(L, (rows + "]").c_str());
        return 3;
    }

    // The test host does not implement UI.GetScratchDeal or UI.LoadProposedDeal.
    int tradeFixture(lua_State* L)
    {
        if (!getenv("CHM_TEST_PEER")) return 0;
        CvGameDeals* deals = GC.getGame().GetGameDeals();
        if (lua_gettop(L) == 2) {
            CvDeal* deal = deals->GetProposedDeal((PlayerTypes)luaL_checkint(L, 1), (PlayerTypes)luaL_checkint(L, 2));
            if (!deal) return 0;
            deals->SetTempDeal(deal);
        }
        CvLuaDeal::Push(L, deals->GetTempDeal());
        return 1;
    }
