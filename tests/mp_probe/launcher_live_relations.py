# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Two players deal, fight, denounce and court every city-state at random. A split stops the match.

CHM_TEST_SEED repeats a run, CHM_TEST_TURNS sets its length. Prepare it from a stage with city-states.
"""
from collections import Counter
import json
import os
from pathlib import Path
from random import Random
import sys
import tempfile

from launcher_live import play, shared_opening
from launcher_live_opening import collect
from launcher_retail import companion
from online import arguments
from promotion_live import PromotionPlayer
from run import DLL

ACTIONS = ("gift", "gift", "pledge", "gold", "worker", "war", "war", "units", "present", "present", "tile",
           "fight", "denounce", "deal", "deal", "deal", "deal", "deal", "deal")


class Neighbours(PromotionPlayer):
    def _launch(self, args, settings):
        with (self.run / "peer.lua").open("a", encoding="utf-8") as script:
            script.write("""
do
    local old = DuelRequest
    local deal, long, treaty = Game.ChmProbeTradeFixture(), Game.GetDealDuration(), Game.GetPeaceDuration()
    local T = TradeableItems
    local function minors(seat)
        local found = {}
        for id = GameDefines.MAX_MAJOR_CIVS, GameDefines.MAX_CIV_PLAYERS-1 do
            local minor = Players[id]
            -- A pantheon would keep the turn open, so stay away from faith.
            if minor:IsAlive() and minor:IsMinorCiv() and Teams[seat]:IsHasMet(minor:GetTeam()) and minor:GetCapitalCity() and
               minor:GetMinorCivTrait() ~= MinorCivTraitTypes.MINOR_CIV_TRAIT_RELIGIOUS then
                found[#found+1] = id
            end
        end
        return found
    end
    local function open(from)
        for a, b, last in Game.ChmProbeDealStatus(from):gmatch("%[(%d+),(%d+),(%-?%d+)") do
            if tonumber(a) == from and last == "-1" then return true end
        end
    end
    -- Two kinds of goods, chosen as a player would from what the trade screen allows.
    local function bargain(me, other, m, n)
        if open(me) then
            assert(Game.ChmProbeTradeFixture(me, other))
            return Game.ChmProbeSubmitDeal(me, other, 3, deal)
        elseif open(other) and n % 4 > 0 then
            assert(Game.ChmProbeTradeFixture(other, me))
            return Game.ChmProbeSubmitDeal(me, other, n % 4 == 3 and 2 or 1, deal)
        end
        deal:ClearItems()
        deal:SetFromPlayer(me)
        deal:SetToPlayer(other)
        local function can(from, kind, a, b)
            return deal:IsPossibleToTradeItem(from, from == me and other or me, kind, a or -1, b or -1)
        end
        if Teams[me]:IsAtWar(other) then
            deal:AddPeaceTreaty(me, treaty)
            deal:AddPeaceTreaty(other, treaty)
        end
        local rival = Players[m]:GetTeam()
        local iron, dye = GameInfoTypes.RESOURCE_IRON, GameInfoTypes.RESOURCE_DYE
        for i = 0, 1 do
            local kind, from, to = math.floor(n / 11^i) % 11, i == 0 and me or other, i == 0 and other or me
            if kind == 0 and can(me, T.TRADE_ITEM_DECLARATION_OF_FRIENDSHIP) and i == 0 then
                deal:AddDeclarationOfFriendship(me)
                deal:AddDeclarationOfFriendship(other)
            elseif kind == 1 and can(from, T.TRADE_ITEM_ALLOW_EMBASSY) then deal:AddAllowEmbassy(from)
            elseif kind == 2 and can(from, T.TRADE_ITEM_OPEN_BORDERS, long) then deal:AddOpenBorders(from, long)
            elseif kind == 3 and can(from, T.TRADE_ITEM_GOLD_PER_TURN, 3, long) then deal:AddGoldPerTurnTrade(from, 3, long)
            elseif kind == 4 and can(from, T.TRADE_ITEM_RESOURCES, iron, 1) then deal:AddResourceTrade(from, iron, 1, long)
            elseif kind == 5 and can(from, T.TRADE_ITEM_RESOURCES, dye, 1) then deal:AddResourceTrade(from, dye, 1, long)
            elseif kind == 6 and can(from, T.TRADE_ITEM_GOLD, 40) then deal:AddGoldTrade(from, 40)
            elseif kind == 7 and can(from, T.TRADE_ITEM_THIRD_PARTY_WAR, rival) then deal:AddThirdPartyWar(from, rival)
            elseif kind == 8 and can(from, T.TRADE_ITEM_THIRD_PARTY_PEACE, rival, treaty) then
                deal:AddThirdPartyPeace(from, rival, treaty)
            elseif kind == 9 and i == 0 and can(me, T.TRADE_ITEM_DEFENSIVE_PACT, long) and can(other, T.TRADE_ITEM_DEFENSIVE_PACT, long) then
                deal:AddDefensivePact(me, long)
                deal:AddDefensivePact(other, long)
            elseif kind == 10 and i == 0 and can(me, T.TRADE_ITEM_RESEARCH_AGREEMENT, long) and can(other, T.TRADE_ITEM_RESEARCH_AGREEMENT, long) then
                deal:AddResearchAgreement(me, long)
                deal:AddResearchAgreement(other, long)
            end
        end
        if deal:GetNumItems() > 0 then Game.ChmProbeSubmitDeal(me, other, 0, deal) end
    end

    local act = {
        gift = function(me, _, m, n) Game.DoMinorGoldGift(m, ({250, 500, 1000})[n % 3 + 1]) end,
        pledge = function(me, _, m, n) Game.DoMinorPledgeProtection(me, m, n % 2 == 0) end,
        gold = function(me, _, m) Game.DoMinorBullyGold(me, m) end,
        worker = function(me, _, m) Game.DoMinorBullyUnit(me, m) end,
        war = function(me, _, m, n)
            local team = Players[m]:GetTeam()
            if Teams[me]:IsAtWar(team) or n % 3 == 0 then Game.ChmProbeSubmitWar(team, not Teams[me]:IsAtWar(team)) end
        end,
        units = function(me, _, m, n) Game.ChmProbeSubmitMinorUnits(m, n % 2 == 0) end,
        present = function(me, _, m, n)
            local army = {}
            for unit in Players[me]:Units() do if unit:IsCombatUnit() then army[#army+1] = unit:GetID() end end
            if #army > 0 then Game.ChmProbeSubmitUnitGift(me, m, army[n % #army + 1]) end
        end,
        tile = function(me, _, m)
            local x, y = Players[m]:GetCapitalCity():GetX(), Players[m]:GetCapitalCity():GetY()
            for i = 0, Map.GetNumPlots()-1 do
                local plot = Map.GetPlotByIndex(i)
                if plot:GetOwner() == m and Players[m]:CanMajorGiftTileImprovementAtPlot(me, plot:GetX(), plot:GetY()) then
                    return Game.DoMinorGiftTileImprovement(me, m, plot:GetX(), plot:GetY())
                end
            end
        end,
        fight = function(me, other, _, n) if n % 4 == 0 then Game.ChmProbeSubmitWar(Players[other]:GetTeam(), true) end end,
        denounce = function(me, other, _, n) if n % 4 == 0 then Game.ChmProbeSubmitDenounce(other, true) end end,
        deal = bargain,
    }

    function DuelRequest(text, state)
        if text == "duel view neighbours" then
            Teams[0]:Meet(1, true)
            for i = 0, 1 do
                local start = Players[i]:GetStartingPlot()
                Players[i]:ChangeGold(20000)
                Players[i]:ChangeNumResourceTotal(GameInfoTypes[i == 0 and "RESOURCE_DYE" or "RESOURCE_IRON"], 4)
                for _, tech in ipairs {"TECH_WRITING", "TECH_CIVIL_SERVICE", "TECH_CHIVALRY", "TECH_EDUCATION"} do
                    Teams[i]:SetHasTech(GameInfoTypes[tech], true, i, false)
                end
                for id = GameDefines.MAX_MAJOR_CIVS, GameDefines.MAX_CIV_PLAYERS-1 do
                    if Players[id]:IsAlive() and Players[id]:IsMinorCiv() then
                        Teams[i]:Meet(Players[id]:GetTeam(), true)
                        local near = Players[id]:GetStartingPlot()
                        for _ = 1, 3 do
                            Players[i]:InitUnit(GameInfoTypes.UNIT_MODERN_ARMOR, near:GetX(), near:GetY()):JumpToNearestValidPlot()
                        end
                    end
                end
                for id = GameDefines.MAX_MAJOR_CIVS, GameDefines.MAX_CIV_PLAYERS-1 do
                    if Players[id]:IsAlive() and Players[id]:IsMinorCiv() then
                        for quest = 0, MinorCivQuestTypes.NUM_MINOR_CIV_QUEST_TYPES-1 do Players[id]:AddMinorCivQuestIfAble(i, quest) end
                    end
                end
                Players[i]:SetFaith(0)
            end
            return "true"
        elseif text == "duel view standing" then
            -- What the server's comparison leaves out: quests, contests and promises.
            local rows = {}
            local function row(...)
                local values = {...}
                for i, value in ipairs(values) do values[i] = tostring(value) end
                rows[#rows+1] = table.concat(values, " ")
            end
            for i = 0, 1 do
                local player, other = Players[i], Players[1-i]
                row(i, player:GetGold(), player:CalculateGoldRate(), player:GetJONSCulture(), player:GetExcessHappiness(),
                    player:GetDoFCounter(1-i), player:IsDoF(1-i), player:IsDenouncedPlayer(1-i))
                for id = GameDefines.MAX_MAJOR_CIVS, GameDefines.MAX_CIV_PLAYERS-1 do
                    local minor = Players[id]
                    if minor:IsAlive() and minor:IsMinorCiv() then
                        local team = minor:GetTeam()
                        row(i, id, minor:GetMinorCivFriendshipWithMajor(i), minor:GetMinorCivFriendshipAnchorWithMajor(i),
                            minor:IsProtectedByMajor(i), minor:IsAllies(i), minor:IsMinorCivUnitSpawningDisabled(i),
                            minor:GetCurrentSpawnEstimate(i), minor:GetMinorCivBullyGoldAmount(i), minor:IsPeaceBlocked(i),
                            Teams[i]:IsAtWar(team), Teams[i]:IsForcePeace(team), Teams[i]:GetNumTurnsLockedIntoWar(team),
                            minor:GetNumUnits(), minor:GetMilitaryMight())
                        for quest = 0, MinorCivQuestTypes.NUM_MINOR_CIV_QUEST_TYPES-1 do
                            if minor:IsMinorCivActiveQuestForPlayer(i, quest) then
                                row(i, id, "quest", quest, minor:GetQuestData1(i, quest), minor:GetQuestData2(i, quest),
                                    minor:GetQuestTurnsRemaining(i, quest, Game.GetGameTurn()),
                                    minor:GetMinorCivContestValueForPlayer(i, quest))
                            end
                        end
                    end
                end
            end
            return '"' .. table.concat(rows, "|") .. '"'
        end
        local kind, a, n = text:match("^duel view relate (%a+) (%d+) (%d+)$")
        if not kind then return old(text, state) end
        local seat = Game.GetActivePlayer()
        local known = minors(seat)
        if #known > 0 then act[kind](seat, 1 - seat, known[a % #known + 1], tonumber(n)) end
        return "[" .. table.concat({Game.ChmProbeOrder(seat)}, ",") .. "]"
    end
end
""")
        super()._launch(args, settings)


def prepare(stage):
    folder = Path(tempfile.mkdtemp(prefix="relations-", dir=stage.parent))
    with Neighbours(stage.parent, DLL, folder / "seed", stage / "seed/saves/Probe.Civ5Save",
                    dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server"), "duel") as game:
        for i in (0, 1):
            hand = game.send(f"duel view {i}")["player"]["draft"]
            game.duel_order(f"duel draft {i} pick {hand['round']} {2-i} {hand['revision']}", 0, False)
        game.duel_order("duel prepare", 0, False)
        assert game.send("duel view neighbours")
        (folder / "baseline.json").write_text(json.dumps(game.send("state")))
        game.send("save")
    return folder


def exercise(games, receipt, report, outage):
    seed = int(os.getenv("CHM_TEST_SEED", "1"))
    rng, done = Random(seed), Counter()
    count = int(os.getenv("CHM_TEST_ORDERS", "24"))

    def relate(i):
        kind = rng.choice(ACTIONS)
        held = games[i].send(f"duel view relate {kind} {rng.randrange(1000)} {rng.randrange(1000)}")
        if held:
            words = collect(receipt, report).split()
            done[words[1] + (" " + words[3] if words[1] == "deal" else "")] += 1

    for turn in range(int(os.getenv("CHM_TEST_TURNS", "8"))):
        if turn:
            shared_opening(turn, receipt, report)
        ours, theirs = [game.send("duel view standing").split("|") for game in games]
        assert ours == theirs, [pair for pair in zip(ours, theirs) if pair[0] != pair[1]]
        done["quests"] += sum(" quest " in row for row in ours)
        for _ in range(count):
            relate(rng.randrange(2))
        first = rng.randrange(2)
        for i in (first, 1 - first):
            for command in companion(games[i], i, turn):
                assert collect(receipt, report) == command
            for _ in range(count // 4 if i == first else 0):  # The other player goes on alone.
                relate(1 - first)
    print("Seed", seed, dict(done), flush=True)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--prepare"]:
        print(prepare(Path(sys.argv[2]).resolve()))
    else:
        play(arguments(__doc__), exercise, Neighbours, assigned=True)
