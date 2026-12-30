// Copyright (c) 2026 Alan Wang
// SPDX-License-Identifier: GPL-3.0-only
// Two members may each submit one proposal. A special session replaces the
// regular agenda. A session therefore has at most two resolutions to vote on.
namespace
{
    // A negative allocation is choice 0 (No or player 0). A positive one is
    // choice 1, plus one for each whole VOTE_STEP. The election of a host or a
    // world leader has one choice for every player.
    const int VOTE_STEP = 4096;

    int votesIn(int allocation)
    {
        return allocation < 0 ? -allocation : allocation % VOTE_STEP;
    }

    int choiceIn(int allocation)
    {
        return allocation < 0 ? 0 : 1 + allocation / VOTE_STEP;
    }

    bool leagueAction(int owner, int marker, int first, int a, int second, int b)
    {
        if (!BoundSeat::isSeat(owner)) return false;
        const PlayerTypes seat = (PlayerTypes)owner;
        CvPlayer& player = GET_PLAYER(seat);
        CvLeague* league = GC.getGame().GetGameLeagues()->GetActiveLeague();
        if (!league || !player.isAlive() || !player.isHuman() || !player.isTurnActive() ||
            player.isEndTurn() || TurnGate::closed(owner) || Regency::runs(owner)) return false;
        const LeagueTypes id = league->GetID();
        ICvNetMessageHandler3* handler = static_cast<ICvNetMessageHandler3*>(
            CvDllGameContext::GetSingleton()->GetNetMessageHandler());
        if (marker == -51) {
            if (id != first || !league->CanPropose(seat) || second < 0) return false;
            const int before = league->GetRemainingProposalsForMember(seat);
            ApprovedOrder approved(owner);
            if (a == 0) {
                if (second >= GC.getNumResolutionInfos() ||
                    !league->CanProposeEnact((ResolutionTypes)second, seat, b)) return false;
                handler->ResponseLeagueProposeEnact(id, (ResolutionTypes)second, seat, b);
            } else {
                if (a != 1 || b != LeagueHelpers::CHOICE_NONE || !league->CanProposeRepeal(second, seat)) return false;
                handler->ResponseLeagueProposeRepeal(id, second, seat);
            }
            return league->GetRemainingProposalsForMember(seat) == before - 1;
        }

        // Each stock confirmation includes both allocations and abstentions.
        // Check every entry before spending the first delegate.
        if ((marker != -52 && marker != -53) || !league->IsInSession() || !league->CanVote(seat)) return false;
        int left = league->GetRemainingVotesForMember(seat);
        const int items[] = {first, second}, votes[] = {a, b};
        bool enact[2];
        for (int i = 0; i < 2; ++i) {
            if (!votes[i]) {
                if (items[i] != -1 || (!i && b)) return false;
                continue;
            }
            if (items[i] < 0 || (i && first == second) || !votesIn(votes[i]) || votesIn(votes[i]) > left) return false;
            CvEnactProposal* proposal = league->GetEnactProposal(items[i]);
            CvRepealProposal* repeal = league->GetRepealProposal(items[i]);
            if (!proposal && !repeal) return false;
            enact[i] = proposal != NULL;
            const ResolutionDecisionTypes type = proposal ? proposal->GetVoterDecision()->GetType() :
                repeal->GetRepealDecision()->GetType();
            const std::vector<int> valid = league->GetChoicesForDecision(type, seat);
            if (std::find(valid.begin(), valid.end(), choiceIn(votes[i])) == valid.end()) return false;
            left -= votesIn(votes[i]);
        }
        if ((left > 0) != (marker == -53)) return false;

        // The network handler consumes one authorization per call.
        for (int i = 0; i < 2 && votes[i]; ++i) {
            ApprovedOrder approved(owner);
            const int choice = choiceIn(votes[i]), count = votesIn(votes[i]);
            if (enact[i]) handler->ResponseLeagueVoteEnact(id, items[i], seat, count, choice);
            else handler->ResponseLeagueVoteRepeal(id, items[i], seat, count, choice);
        }
        if (left) {
            ApprovedOrder approved(owner);
            handler->ResponseLeagueVoteAbstain(id, seat, left);
        }
        return league->GetRemainingVotesForMember(seat) == 0;
    }
}

int submitProposal(lua_State* L)
{
    if (BoundSeat::active() && liveInput())
        submitChoice(luaL_checkint(L, 2), -51, luaL_checkint(L, 1), luaL_checkint(L, 3),
                     luaL_checkint(L, 4), luaL_checkint(L, 5));
    return 0;
}

int submitBallot(lua_State* L)
{
    if (BoundSeat::active() && liveInput()) {
        const int id = luaL_checkint(L, 1), voter = luaL_checkint(L, 2), unused = luaL_checkint(L, 3);
        const int a = luaL_checkint(L, 5), b = luaL_checkint(L, 7);
        CvLeague* league = GC.getGame().GetGameLeagues()->GetActiveLeague();
        if (voter != liveSeat || !league || league->GetID() != id || unused < 0 ||
            league->GetRemainingVotesForMember((PlayerTypes)voter) != unused + votesIn(a) + votesIn(b))
            orderNotice(liveSeat, "unavailable");
        else submitChoice(voter, unused ? -53 : -52, luaL_checkint(L, 4), a, luaL_checkint(L, 6), b);
    }
    return 0;
}

int leagueOrder(lua_State* L)
{
    lua_pushboolean(L, isReferee() && !liveInput() && leagueAction(luaL_checkint(L, 1), luaL_checkint(L, 2),
        luaL_checkint(L, 3), luaL_checkint(L, 4), luaL_checkint(L, 5), luaL_checkint(L, 6)));
    return 1;
}
