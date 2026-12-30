# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Sell a Congress vote for gold per turn. The next session casts it on every copy."""
import json
from pathlib import Path
import sys
import tempfile

from deal_terms import INCOME, VOTES, click, command, deal
from launcher_live import play, shared_opening
from launcher_live_espionage import Agents
from launcher_live_opening import collect
from launcher_retail import companion
from league_live import LeagueClient
from online import arguments
from run import DLL


class Delegate(LeagueClient, Agents):
    def _launch(self, args, settings):
        with (self.run / "peer.lua").open("a", encoding="utf-8") as script:
            script.write("""
do
    local old = DuelRequest
    function DuelRequest(text, state)
        if text == "duel view salon" then
            Teams[0]:Meet(1, true)
            Teams[0]:SetHasTech(GameInfoTypes.TECH_PRINTING_PRESS, true, 0, false)
            for i = 0, 1 do Players[i]:GetCapitalCity():Plot():SetRevealed(1-i, true) end
            return "true"
        elseif text == "duel view lobby" then
            -- The buyer's trade screen: every vote it lists for the other player, as [proposal, choice, votes].
            local seat, league, rows = Game.GetActivePlayer(), Game.GetActiveLeague(), {}
            local deal = Game.ChmProbeTradeFixture()
            deal:ClearItems()
            deal:SetFromPlayer(seat)
            deal:SetToPlayer(1-seat)
            for _, proposal in ipairs(league and league:GetEnactProposals() or {}) do
                local decision = GameInfo.ResolutionDecisions[GameInfo.Resolutions[proposal.Type].VoterDecision].ID
                for _, choice in ipairs(league:GetChoicesForDecision(decision)) do
                    local votes = league:GetCoreVotesForMember(1-seat)
                    if deal:IsPossibleToTradeItem(1-seat, seat, TradeableItems.TRADE_ITEM_VOTE_COMMITMENT, proposal.ID, choice, votes, false) then
                        rows[#rows+1] = string.format("[%d,%d,%d]", proposal.ID, choice, votes)
                    end
                end
            end
            return "[" .. table.concat(rows, ",") .. "]"
        end
        local id, choice, votes = text:match("^duel view buy (%d+) (%d+) (%d+)$")
        if id then
            local seat, deal = Game.GetActivePlayer(), Game.ChmProbeTradeFixture()
            deal:ClearItems()
            deal:SetFromPlayer(seat)
            deal:SetToPlayer(1-seat)
            deal:AddVoteCommitment(1-seat, tonumber(id), tonumber(choice), tonumber(votes), false)
            deal:AddGoldPerTurnTrade(seat, 1, Game.GetDealDuration())
            assert(deal:GetNumItems() == 2)
            Game.ChmProbeSubmitDeal(seat, 1-seat, 0, deal)
        elseif text == "duel view sell" then
            local seat = Game.GetActivePlayer()
            Game.ChmProbeSubmitDeal(seat, 1-seat, 1, Game.ChmProbeTradeFixture(1-seat, seat))
        else return old(text, state) end
        return "[" .. table.concat({Game.ChmProbeOrder(Game.GetActivePlayer())}, ",") .. "]"
    end
end
""")
        super()._launch(args, settings)


def prepare(stage):
    folder = Path(tempfile.mkdtemp(prefix="promise-", dir=stage.parent))
    with Delegate(stage.parent, DLL, folder / "seed", stage / "seed/saves/Probe.Civ5Save",
                  dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server"), "duel") as game:
        for i in (0, 1):
            hand = game.send(f"duel view {i}")["player"]["draft"]
            game.duel_order(f"duel draft {i} pick {hand['round']} {2-i} {hand['revision']}", 0, False)
        game.duel_order("duel prepare", 0, False)
        assert game.send("duel view salon")
        (folder / "baseline.json").write_text(json.dumps(game.send("state")))
        game.send("save")
    return folder


def exercise(games, receipt, report, outage):
    def league(i):
        return games[i].send(f"duel view {i}")["league"]

    city = games[1].send("duel view 1")["city"]["id"]
    assert games[0].send(f"duel view agent diplomat 1 {city}")
    assert collect(receipt, report) == f"duel spy 0 0 1 {city} 1"
    sold = None
    for turn in range(30):
        for i in (0, 1):
            if turn and league(i)["proposals"]:
                assert games[i].send("duel view congress choose")[2] == -51
                assert collect(receipt, report).startswith(f"duel proposal {i} ")
        offers = games[0].send("duel view lobby") if turn and not sold else []
        if offers:
            assert not games[1].send("duel view lobby"), "Seat 1 has no diplomat"
            sold = offers[0]
            terms = deal((VOTES, 1, *sold), (INCOME, 0, 1))
            assert games[0].send("duel view buy {} {} {}".format(*sold)) == click(0, "offer", 1, terms, turn)
            assert collect(receipt, report) == command(0, "offer", 1, terms)
            assert games[1].send("duel view sell") == click(1, "accept", 0, terms, turn)
            assert collect(receipt, report) == command(1, "accept", 0, terms)
            assert not [row for row in games[0].send("duel view lobby") if row[0] == sold[0]], "Sold twice"
            print("Turn", turn, "sold", sold, flush=True)
        if turn and league(0)["session"]:
            assert sold and [league(1)["spent"], league(0)["spent"]] == [sold[2], 0], (league(0), league(1))
            for i in (0, 1):
                if league(i)["votes"]:
                    assert games[i].send("duel view congress abstain")[2] == -53
                    assert collect(receipt, report).startswith(f"duel ballot {i} 1 ")
        for i, game in enumerate(games):
            for expected in companion(game, i, turn):
                assert collect(receipt, report) == expected
        shared_opening(turn+1, receipt, report)
        if sold and league(0)["active"]:
            assert league(0)["active"] == league(1)["active"]
            print("The promised votes passed", league(0)["active"], flush=True)
            return
    raise AssertionError("No session")


if __name__ == "__main__":
    if sys.argv[1:2] == ["--prepare"]:
        print(prepare(Path(sys.argv[2]).resolve()))
    else:
        play(arguments(__doc__), exercise, Delegate, assigned=True)
