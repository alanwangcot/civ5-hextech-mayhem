# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Play with named augments and compare the complete state of both players' games every turn.

--prepare STAGE CARD... grants the cards to both players before the match. CHM_TEST_TURNS sets the length.
With card 266 the AI plays turns 1 to 3 for both players, who then take over its workers in the middle of a build."""
import json
import os
from pathlib import Path
import sys
import tempfile
import time

from launcher_live import play, shared_opening
from launcher_live_opening import collect
from launcher_retail import develop, finish_turn
from online import arguments
from peer import Peer
from promotion_live import PromotionPlayer
from run import DLL


# Reads everything both games simulate, not only what one player sees.
AUDIT = """
do
local function quoted(rows)
    for i, row in ipairs(rows) do rows[i] = '"' .. row .. '"' end
    return "[" .. table.concat(rows, ",") .. "]"
end
local function audit()
    local parts = {}
    for i = 0, GameDefines.MAX_CIV_PLAYERS do
        local p = Players[i]
        if p and p:IsAlive() then
            local units, cities = {}, {}
            for u in p:Units() do
                local promotions = {}
                for row in GameInfo.UnitPromotions() do
                    if u:IsHasPromotion(row.ID) then promotions[#promotions+1] = row.ID end
                end
                units[#units+1] = table.concat({u:GetID(), GameInfo.Units[u:GetUnitType()].Type, u:GetX(), u:GetY(), "hp",
                    u:GetCurrHitPoints(), "moves", u:MovesLeft(), "xp", u:GetExperience(), u:GetLevel(), "strength",
                    u:GetBaseCombatStrength(), "embarked", tostring(u:IsEmbarked()), "build", u:GetBuildType(), "p", unpack(promotions)}, " ")
            end
            for c in p:Cities() do
                local row = {c:GetID(), c:GetX(), c:GetY(), "pop", c:GetPopulation(), "food", c:GetFoodTimes100(), "production",
                    c:GetProductionTimes100(), "culture", c:GetJONSCultureStored(), c:GetJONSCultureLevel(), c:GetJONSCulturePerTurn(),
                    "faith", c:GetFaithPerTurn(), "damage", c:GetDamage(), "strength", c:GetStrengthValue(), "tourism", c:GetBaseTourism(),
                    "yields"}
                for y = 0, 5 do row[#row+1] = c:GetYieldRateTimes100(y) end
                row[#row+1] = "people"
                for s in GameInfo.Specialists() do row[#row+1] = c:GetSpecialistGreatPersonProgressTimes100(s.ID) end
                row[#row+1] = "buildings"
                for b in GameInfo.Buildings() do if c:IsHasBuilding(b.ID) then row[#row+1] = b.ID end end
                cities[#cities+1] = table.concat(row, " ")
            end
            parts[#parts+1] = string.format('"player %d":{"totals":"%s","units":%s,"cities":%s}', i, table.concat({
                "gold", p:GetGold(), p:CalculateGoldRate(), "faith", p:GetFaith(), "culture", p:GetJONSCulture(),
                p:GetTotalJONSCulturePerTurn(), "science", p:GetScience(), "happiness", p:GetExcessHappiness(), "golden",
                p:GetGoldenAgeProgressMeter(), p:GetGoldenAgeTurns(), "policies", p:GetNumPolicies(), "techs",
                Teams[p:GetTeam()]:GetTeamTechs():GetNumTechsKnown(), "supply", p:GetNumUnitsSupplied()}, " "), quoted(units), quoted(cities))
        end
    end
    local plots, builds = {}, {}
    for row in GameInfo.Builds() do builds[#builds+1] = row.ID end
    for i = 0, Map.GetNumPlots()-1 do
        local t = Map.GetPlotByIndex(i)
        local work = 0
        for _, id in ipairs(builds) do work = work + t:GetBuildProgress(id) end
        plots[#plots+1] = table.concat({i, t:GetOwner(), t:GetTerrainType(), t:GetPlotType(), t:GetFeatureType(), t:GetImprovementType(),
            t:GetRouteType(), t:GetResourceType(-1), t:GetNumResource(), t:IsImprovementPillaged() and 1 or 0, "work", work,
            t:IsRevealed(0, false) and 1 or 0, t:IsRevealed(1, false) and 1 or 0,
            t:IsVisible(0, false) and 1 or 0, t:IsVisible(1, false) and 1 or 0}, " ")
    end
    return "{" .. table.concat(parts, ",") .. ',"plots":' .. quoted(plots) .. "}"
end
local old = DuelRequest
function DuelRequest(text, state)
    if text == "duel view audit" then return audit() end
    if text == "duel view window" then return tostring(Game.ChmHasAugment(266) and true or false) end
    if text == "duel view levy" then return tostring(Game.ChmHasAugment(268) and true or false) end
    if text == "duel view allies" then
        local rows = {}
        for m = GameDefines.MAX_MAJOR_CIVS, GameDefines.MAX_CIV_PLAYERS-1 do
            local p = Players[m]
            if p:IsAlive() then
                rows[#rows+1] = string.format('"%d ally %d friendship %d %d units %d cities %d"', m, p:GetAlly(),
                    p:GetMinorCivFriendshipWithMajor(0), p:GetMinorCivFriendshipWithMajor(1), p:GetNumUnits(), p:GetNumCities())
            end
        end
        return "[" .. table.concat(rows, ",") .. "]"
    end
    local card, target, option = text:match("^duel view activate (%d+) (%-?%d+) (%-?%d+)$")
    if card then
        local seat = Game.GetActivePlayer()
        assert(Game.ChmCanUse(tonumber(card), tonumber(target), tonumber(option)), text)
        assert(Game.ChmSubmitUse(tonumber(card), tonumber(target), tonumber(option), Game.ChmGetUseRevision(seat)))
        return "[" .. table.concat({Game.ChmProbeOrder(seat)}, ",") .. "]"
    end
    if text == "duel view full" then
        -- The newest soldier in a full capital, one of ours next to it and a free tile next to that one.
        local me = Players[Game.GetActivePlayer()]
        local home = me:GetCapitalCity():Plot()
        local inside, count = nil, 0
        for i = 0, home:GetNumUnits()-1 do
            local u = home:GetUnit(i)
            if u:IsCombatUnit() and u:GetDomainType() == DomainTypes.DOMAIN_LAND then count = count + 1; if not inside or u:GetID() > inside:GetID() then inside = u end end
        end
        if count < 2 then return "[]" end
        for d = 0, 5 do
            local t = Map.PlotDirection(home:GetX(), home:GetY(), d)
            for i = 0, (t and t:GetNumUnits() or 0)-1 do
                local u = t:GetUnit(i)
                if u:GetOwner() == me:GetID() and u:IsCombatUnit() and u:IsReadyToMove() and not t:IsWater() then
                    for e = 0, 5 do
                        local free = Map.PlotDirection(t:GetX(), t:GetY(), e)
                        if free and not free:IsWater() and not free:IsMountain() and not free:IsUnit() and not free:IsCity() then
                            return string.format("[%d,%d,%d,%d,%d,%d]", inside:GetID(), u:GetID(), t:GetX(), t:GetY(), free:GetX(), free:GetY())
                        end
                    end
                end
            end
        end
        return "[]"
    end
    card = text:match("^duel view aside (%d+)$")
    if card then
        local u = Players[Game.GetActivePlayer()]:GetUnitByID(tonumber(card))
        for d = 0, 5 do
            local t = Map.PlotDirection(u:GetX(), u:GetY(), d)
            if t and not t:IsWater() and not t:IsMountain() and not t:IsUnit() then return string.format("[%d,%d]", t:GetX(), t:GetY()) end
        end
        error("No free tile")
    end
    card = text:match("^duel view targets (%d+)$")
    if card then
        local rows = {}
        for target = -1, GameDefines.MAX_CIV_PLAYERS-1 do
            if Game.ChmCanUse(tonumber(card), target, 0) then rows[#rows+1] = target end
        end
        return "[" .. table.concat(rows, ",") .. "]"
    end
    -- setup
    return old(text, state)
end
end
"""
SETUP = """
    if text == "duel view develop" then
        for i = 0, Game.ChmProbeSeats()-1 do
            local p = Players[i]
            local c, team = p:GetCapitalCity(), Teams[p:GetTeam()]
            for row in GameInfo.Technologies() do
                if GameInfo.Eras[row.Era].ID <= 1 and not team:IsHasTech(row.ID) then team:SetHasTech(row.ID, true, i, false, false) end
            end
            p:ChangeGold(2000)
            p:ChangeFaith(150)
            c:SetPopulation(6, true)
            for _, name in ipairs({"MONUMENT", "GRANARY", "LIBRARY", "BARRACKS", "WALLS", "MARKET", "TEMPLE"}) do
                local class = GameInfo.BuildingClasses["BUILDINGCLASS_" .. name]
                local own
                for row in GameInfo.Civilization_BuildingClassOverrides{CivilizationType=GameInfo.Civilizations[p:GetCivilizationType()].Type,
                    BuildingClassType=class.Type} do own = row.BuildingType end
                c:SetNumRealBuilding(GameInfoTypes[own or class.DefaultBuilding], 1)
            end
            -- A garrison, another soldier outside and a new one from the city next turn.
            for d = 0, 5 do
                local n = Map.PlotDirection(c:GetX(), c:GetY(), d)
                if n and not n:IsWater() and not n:IsMountain() and not n:IsUnit() then
                    p:InitUnit(GameInfoTypes.UNIT_SWORDSMAN, n:GetX(), n:GetY())
                    p:InitUnit(GameInfoTypes.UNIT_ARCHER, c:GetX(), c:GetY())
                    c:PushOrder(OrderTypes.ORDER_TRAIN, GameInfoTypes.UNIT_SPEARMAN, -1, 0, false, false)
                    c:ChangeProduction(500)
                    break
                end
            end
            local names, at = {"UNIT_WORKER", "UNIT_ARCHER", "UNIT_HORSEMAN", "UNIT_CATAPULT", "UNIT_SETTLER", "UNIT_SPEARMAN"}, 1
            for index = 1, c:GetNumCityPlots()-1 do
                local t = c:GetCityIndexPlot(index)
                if t and names[at] and not t:IsWater() and not t:IsMountain() and not t:IsUnit() then
                    p:InitUnit(GameInfoTypes[names[at]], t:GetX(), t:GetY())
                    at = at + 1
                end
            end
            -- A warship on dry land beside a soldier, for Land Ahoy. Ships land on their own ground near water.
            local function open(t)
                if not t or t:IsWater() or t:IsMountain() or t:IsUnit() or t:IsCity() then return end
                if t:IsRiver() then return true end
                for d = 0, 5 do
                    local n = Map.PlotDirection(t:GetX(), t:GetY(), d)
                    if n and n:IsWater() then return true end
                end
            end
            for index = 1, c:GetNumCityPlots()-1 do
                local t = c:GetCityIndexPlot(index)
                local beside
                for d = 0, 5 do
                    local n = t and Map.PlotDirection(t:GetX(), t:GetY(), d)
                    if open(n) then beside = n end
                end
                if open(t) and beside then
                    for _, own in ipairs({t, beside}) do
                        if own:GetOwner() ~= i then own:SetOwner(i, c:GetID(), true, true) end
                    end
                    p:InitUnit(GameInfoTypes.UNIT_TRIREME, t:GetX(), t:GetY())
                    p:InitUnit(GameInfoTypes.UNIT_SPEARMAN, beside:GetX(), beside:GetY())
                    break
                end
            end
            -- An ally with an army, for the levy.
            for m = GameDefines.MAX_MAJOR_CIVS + 2*i, GameDefines.MAX_CIV_PLAYERS-1 do
                if Players[m]:IsAlive() then
                    team:Meet(Players[m]:GetTeam(), true)
                    Players[m]:ChangeMinorCivFriendshipWithMajor(i, 200)
                    local town = Players[m]:GetCapitalCity()
                    for _, name in ipairs({"UNIT_SPEARMAN", "UNIT_ARCHER"}) do
                        if town then Players[m]:InitUnit(GameInfoTypes[name], town:GetX(), town:GetY()) end
                    end
                    break
                end
            end
        end
        return "true"
    end
    local card = text:match("^duel view grant (%d+)$")
    if card then return tostring(Game.ChmProbeScientistFixture(tonumber(card), 2)) end
"""


class Fixture(Peer):
    def _launch(self, args, settings):
        with (self.run / "peer.lua").open("a", encoding="utf8") as script:
            script.write(AUDIT.replace("    -- setup\n", SETUP))
        super()._launch(args, settings)


class Player(PromotionPlayer):
    def _launch(self, args, settings):
        settings.pop("CHM_PROBE_STEP_FAULT", None)
        with (self.run / "peer.lua").open("a", encoding="utf8") as script:
            script.write(AUDIT)
        super()._launch(args, settings)


def differences(a, b, path=""):
    if isinstance(a, dict) and isinstance(b, dict):
        return [row for k in sorted(a.keys() | b.keys()) for row in differences(a.get(k), b.get(k), f"{path}/{k}")]
    if isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        return [row for i, (x, y) in enumerate(zip(a, b)) for row in differences(x, y, f"{path}/{i}")]
    return [] if a == b else [f"{path}\n   {a}\n   {b}"]


def compare(games, turn):
    rows = differences(*(game.send("duel view audit") for game in games))
    assert not rows, f"Turn {turn}: {len(rows)} differences\n" + "\n".join(rows[:12])


def prepare(stage, cards):
    folder = Path(tempfile.mkdtemp(prefix="augments-", dir=stage.parent))
    env = dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server", CHM_TEST_P06_FIXTURE="1")
    with Fixture(stage.parent, DLL, folder / "seed", stage / "seed/saves/Probe.Civ5Save", env, "duel") as server:
        for i in (0, 1):
            hand = server.send(f"duel view {i}")["player"]["draft"]
            server.duel_order(f"duel draft {i} pick {hand['round']} {2-i} {hand['revision']}", 0, False)
        server.duel_order("duel prepare manual", 0, False)
        refused = [card for card in cards if not server.send(f"duel view grant {card}")]
        assert server.send("duel view develop")
        print("Not granted", *refused, flush=True)
        server.duel_order("duel prepare manual", 0, False)
        (folder / "baseline.json").write_text(json.dumps(server.send("state")))
        server.send("save")
    return folder


def orders(game, seat, turn):
    """A unit still on its way when the AI hands over needs its next order only when it arrives."""
    yield from develop(game, seat, turn)
    for wait in range(20):
        try:
            yield from finish_turn(game, seat, turn)
            return
        except RuntimeError:
            time.sleep(.5)
    raise AssertionError(f"Seat {seat} cannot end turn {turn}: {game.send('duel view needs')}")


def exercise(games, receipt, report, outage):
    def levy(turn, i, game):
        # City-state levy: the soldiers of an ally change sides.
        for ally in game.send("duel view targets 268"):
            before = {u["id"] for u in game.send(f"duel view {i}")["player"]["units"]}
            order = game.send(f"duel view activate 268 {ally} 0")
            assert order[:6] == [turn, i, -13, 268, ally, 0], order
            assert collect(receipt, report).startswith(f"duel use {i} 268 {ally} 0 ")
            levied = [u for u in game.send(f"duel view {i}")["player"]["units"] if u["id"] not in before]
            print("Seat", i, "levied", [u["type"] for u in levied], "from", ally, flush=True)
            assert levied
            count[2] += 1
            compare(games, turn)
            # They stand in one city. As in Civ V, two soldiers on a tile cannot rest there.
            for u in levied[1:]:
                x, y = game.send(f"duel view aside {u['id']}")
                assert game.send(f"duel click {u['id']} {x} {y}")["order"][2] == u["id"]
                print("Levied soldier leaves the city", collect(receipt, report), flush=True)

    def leave(turn, i, game):
        # Civ V lets a new soldier in a full city swap with one outside. The other one finds no room, so both stand outside.
        full = game.send("duel view full")
        if not full:
            return 0
        inside, outside, x, y, awayX, awayY = full
        click = game.send(f"duel click {inside} {x} {y}")
        assert click["order"] == [turn, i, inside, 3, x, y, outside, 0], click
        print("Swap out of a full city", collect(receipt, report), flush=True)
        units = {u["id"]: u for u in game.send(f"duel view {i}")["player"]["units"]}
        assert [units[uid][k] for uid in (inside, outside) for k in "xy"] == [x, y] * 2, units
        compare(games, turn)
        assert game.send(f"duel click {outside} {awayX} {awayY}")["order"][2] == outside
        print("Make room again", collect(receipt, report), flush=True)
        return 1

    def ashore(turn, i, game):
        # Land Ahoy: a warship ashore changes places with the soldier beside it.
        units = game.send(f"duel view {i}")["player"]["units"]
        ship = next((u for u in units if u["type"] == "UNIT_TRIREME"), None)
        if not ship:
            return 0
        soldier = next(u for u in units if u["type"] == "UNIT_SPEARMAN" and u["moves"] and
                       max(abs(u[k] - ship[k]) for k in "xy") == 1)
        click = game.send(f"duel click {ship['id']} {soldier['x']} {soldier['y']}")
        assert click["order"] == [turn, i, ship["id"], 3, soldier["x"], soldier["y"], soldier["id"], 0], (click, ship, soldier)
        print("Ship and soldier", collect(receipt, report), flush=True)
        units = {u["id"]: u for u in game.send(f"duel view {i}")["player"]["units"]}
        assert [units[ship["id"]][k] for k in "xy"] == [soldier[k] for k in "xy"], units
        assert [units[soldier["id"]][k] for k in "xy"] == [ship[k] for k in "xy"], units
        compare(games, turn)
        return 1

    compare(games, 0)
    count = [0, 0, 0]
    window = games[0].send("duel view window")
    for turn in range(int(os.getenv("CHM_TEST_TURNS", "8"))):
        if window and turn in (1, 2, 3):
            # The AI plays. No game can be compared while its orders arrive.
            assert sorted(collect(receipt, report) for _ in games) == ["duel complete 0", "duel complete 1"]
            shared_opening(turn+1, receipt, report)
            if turn == 3:
                compare(games, 4)
                state = games[0].send("duel view audit")
                building = [u for i in (0, 1) for u in state[f"player {i}"]["units"] if " build -1 " not in u]
                print("Taken over while building", building, flush=True)
                assert building
            continue
        for i, game in enumerate(games):
            levy(turn, i, game)
            if turn == 1 and os.getenv("CHM_TEST_SHIP"):
                count[1] += ashore(turn, i, game)
            if turn:
                count[0] += leave(turn, i, game)
            for command in orders(game, i, turn):
                # A unit the AI sent somewhere may take another step first.
                while (result := collect(receipt, report)).startswith("duel resume "):
                    pass
                assert result.split()[:4] == command.split()[:4], (result, command)
        shared_opening(turn+1, receipt, report)
        if not window or turn:
            compare(games, turn+1)
        if turn == 1:
            print("City-states", games[0].send("duel view allies"), flush=True)
    print("Swaps out of a full city", count[0], "and ashore", count[1], "and levies", count[2], flush=True)
    assert count[2] or not games[0].send("duel view levy")
    assert window or count[0] and (count[1] or not os.getenv("CHM_TEST_SHIP"))


if __name__ == "__main__":
    if len(sys.argv) > 3 and sys.argv[1] == "--prepare":
        print(prepare(Path(sys.argv[2]).resolve(), sys.argv[3:]))
    else:
        play(arguments(__doc__), exercise, Player, assigned=True)
