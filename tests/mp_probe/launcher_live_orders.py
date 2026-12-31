# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Press the unit panel's buttons in random order in two games and compare every unit, tile and city with the server's."""
from collections import Counter
import json
import os
from pathlib import Path
import random
import sys
import tempfile
import time

import local_launcher
from launcher_live import play, shared_opening
from launcher_live_turns import Player
from online import arguments
from peer import Peer
from run import DLL

LUA = r"""
do
    local old, notices, actions, promotions, jobKinds, tiles = DuelRequest, {}
    if GameEvents.ChmProbeOrderNotice then
        GameEvents.ChmProbeOrderNotice.Add(function(reason) notices[#notices+1] = '"' .. reason .. '"' end)
    end

    -- Everything that a later turn can depend on, for every player.
    local function digest()
        if not promotions then
            promotions, jobKinds, tiles = {}, {}, {}
            for row in GameInfo.UnitPromotions() do promotions[#promotions+1] = row.ID end
            for row in GameInfo.Builds() do jobKinds[#jobKinds+1] = row.ID end
            for id = 0, Map.GetNumPlots()-1 do
                local p = Map.GetPlotByIndex(id)
                for seat = 0, 1 do
                    local home = Players[seat]:GetCapitalCity()
                    if home and Map.PlotDistance(p:GetX(), p:GetY(), home:GetX(), home:GetY()) <= 8 then tiles[id] = p end
                end
            end
        end
        local out = {}
        local function put(key, ...)
            local row = {...}
            for i = 1, select("#", ...) do row[i] = tostring(row[i]) end
            out[#out+1] = string.format('"%s":"%s"', key, table.concat(row, " "))
        end
        put("seed", string.format("%.0f", ProbeSeed()))
        for id = 0, GameDefines.MAX_PLAYERS-1 do
            local p = Players[id]
            if p and p:IsAlive() then
                for u in p:Units() do
                    if not u:IsDelayedDeath() then
                        local has, last = {}, u:LastMissionPlot()
                        for _, item in ipairs(promotions) do if u:IsHasPromotion(item) then has[#has+1] = item end end
                        put("unit " .. id .. " " .. u:GetID(), GameInfo.Units[u:GetUnitType()].Type, u:GetX(), u:GetY(), u:GetMoves(),
                            u:GetDamage(), u:GetExperience(), u:GetLevel(), "act", u:GetActivityType(), u:IsReadyToMove(), "auto",
                            u:IsAutomated(), u:IsWork(), u:GetBuildType(), last and last:GetPlotIndex() or -1, u:IsEmbarked(), "fort",
                            u:GetFortifyTurns(), u:IsSetUpForRangedAttack(), u:IsOutOfAttacks(), u:GetUnitAIType(), u:GetOriginalOwner(),
                            "faith", u:GetReligion(), u:GetSpreadsLeft(), u:GetCargo(), u:GetNameNoDesc(),
                            "has", table.concat(has, ","))
                    end
                end
                for c in p:Cities() do
                    local built = {}
                    for row in GameInfo.Buildings() do
                        if c:GetNumBuilding(row.ID) > 0 then built[#built+1] = row.ID end
                    end
                    put("city " .. id .. " " .. c:GetID(), c:GetX(), c:GetY(), c:GetPopulation(), c:GetFoodTimes100(), c:GetProductionTimes100(),
                        c:GetDamage(), c:GetJONSCultureStored(), c:GetReligiousMajority(), c:GetOrderQueueLength(), "built", table.concat(built, ","))
                end
                local g = {}
                for row in GameInfo.Resources() do
                    local n = p:GetNumResourceTotal(row.ID, true)
                    if n ~= 0 then g[#g+1] = row.ID .. "=" .. n .. "/" .. p:GetNumResourceAvailable(row.ID, true) end
                end
                put("player " .. id, "gold", p:GetGold(), "faith", p:GetFaith(), "culture", p:GetJONSCulture(), "golden",
                    p:GetGoldenAgeProgressMeter(), p:GetGoldenAgeTurns(), p:GetNumUnitGoldenAges(), "units", p:GetNumUnits(),
                    p:GetNumMilitaryUnits(), "general", p:GetCombatExperience(), p:GetNavalCombatExperience(), "happy", p:GetExcessHappiness(),
                    "routes", p:GetNumInternationalTradeRoutesUsed(), "influence", p.GetInfluenceOn and p:GetInfluenceOn(id == 0 and 1 or 0) or 0,
                    "research", p:GetCurrentResearch(), p:GetOverflowResearch(), "score", p:GetScore(), "goods", table.concat(g, ","))
                -- Rewards which the player's last ruins do not rule out.
                local home, any = p:GetCapitalCity()
                for u in p:Units() do any = any or not u:IsDelayedDeath() and u end
                if id < GameDefines.MAX_MAJOR_CIVS and home and any then
                    local free = {}
                    for _, kind in ipairs({"GOLD", "CULTURE", "MAP", "POPULATION"}) do
                        if p:CanGetGoody(home:Plot(), GameInfoTypes["GOODY_" .. kind], any) then free[#free+1] = kind end
                    end
                    put("ruins " .. id, table.concat(free, " "))
                end
                if id < GameDefines.MAX_MAJOR_CIVS then
                    for i, r in ipairs(p:GetTradeRoutes()) do
                        put("route " .. id .. " " .. i, r.FromCity:Plot():GetPlotIndex(), r.ToCity:Plot():GetPlotIndex(), r.Domain, r.TurnsLeft, r.FromGPT)
                    end
                end
            end
        end
        local seats = Game.ChmProbeSeats()
        for id, p in pairs(tiles) do
            local jobs, seen = {}, {}
            for _, item in ipairs(jobKinds) do
                local n = p:GetBuildProgress(item)
                if n > 0 then jobs[#jobs+1] = item .. "=" .. n end
            end
            for seat = 0, seats-1 do
                local team = Players[seat]:GetTeam()
                seen[#seen+1] = (p:IsRevealed(team, false) and 1 or 0) .. (p:IsVisible(team, false) and 1 or 0)
            end
            put("plot " .. id, p:GetOwner(), p:GetTerrainType(), p:GetPlotType(), p:GetFeatureType(), "built", p:GetImprovementType(), p:IsImprovementPillaged(),
                p:GetRouteType(), p:IsRoutePillaged(), "goods", p:GetResourceType(-1), p:GetNumResource(), "city", p:GetCityPurchaseID(),
                "jobs", table.concat(jobs, ","), "seen", table.concat(seen, " "), "dig", p:GetArchaeologyArtifactType())
        end
        return "{" .. table.concat(out, ",") .. "}"
    end

    local function catalog()
        if not actions then
            actions = {}
            for index, info in pairs(GameInfoActions) do
                if info.Type and (info.MissionType and info.MissionType >= 0 or info.CommandType and info.CommandType >= 0) then
                    actions[#actions+1] = index
                end
            end
            table.sort(actions)
        end
        return actions
    end

    -- The buttons which both unit panels show as usable, and the keys for a build and a city, which also work without movement left.
    local function buttons(id)
        local rows = {}
        for u in Players[Game.GetActivePlayer()]:Units() do
            if not u:IsDelayedDeath() and (not id or id == u:GetID()) and ProbeSelect(u:GetID()) then
                local can = {}
                for _, index in ipairs(id and catalog() or {}) do
                    local info = GameInfoActions[index]
                    if info.Visible and (u:MovesLeft() > 0 or info.Type == "COMMAND_CANCEL" or info.Type == "COMMAND_STOP_AUTOMATION" or
                        info.SubType == ActionSubTypes.ACTIONSUBTYPE_PROMOTION or info.SubType == ActionSubTypes.ACTIONSUBTYPE_BUILD or
                        info.Type == "MISSION_FOUND") and Game.CanHandleAction(index, 0, false) then
                        can[#can+1] = string.format('[%d,"%s"]', index, info.Type)
                    end
                end
                rows[#rows+1] = string.format('{"id":%d,"type":"%s","moves":%d,"activity":%d,"auto":%s,"queue":%s,"embarked":%s,"road":%s,"can":[%s]}',
                    u:GetID(), GameInfo.Units[u:GetUnitType()].Type, u:GetMoves(), u:GetActivityType(), tostring(u:IsAutomated()),
                    tostring(u:CanDoCommand(CommandTypes.COMMAND_CANCEL, -1, -1)), tostring(u:IsEmbarked()), tostring(u:CanBuildRoute()), table.concat(can, ","))
            end
        end
        return "[" .. table.concat(rows, ",") .. "]"
    end

    local function push(mission, a, b, shift)
        Game.SelectionListGameNetMessage(GameMessageTypes.GAMEMESSAGE_PUSH_MISSION, mission, a, b, 0, false, shift or false)
    end

    local function reply(note)
        local held = {Game.ChmProbeOrder(Game.GetActivePlayer())}
        local text = string.format('{"order":[%s],"notices":[%s],"sent":%d,"note":"%s"}', table.concat(held, ","),
            table.concat(notices, ","), ProbeNativeSends(), note or "")
        notices = {}
        return text
    end

    -- Press one button. Where Civ V opens a popup, answer it with choice n.
    local function press(id, index, n, alt)
        assert(ProbeSelect(id))
        notices = {}
        local seat = Game.GetActivePlayer()
        local player, info = Players[seat], GameInfoActions[index]
        local unit, note = player:GetUnitByID(id), ""
        Game.HandleAction(index)
        if #{Game.ChmProbeOrder(seat)} > 0 or #notices > 0 then return reply() end
        if info.CommandType and info.CommandType >= 0 then
            if info.ConfirmCommand then
                Game.SelectionListGameNetMessage(GameMessageTypes.GAMEMESSAGE_DO_COMMAND, info.CommandType, info.CommandData, -1, 0, false)
            end
        elseif info.MissionType == GameInfoTypes.MISSION_ESTABLISH_TRADE_ROUTE then
            local goals = player:GetPotentialInternationalTradeRouteDestinations(unit)
            note = "goals " .. #goals
            if #goals > 0 then
                local g = goals[n % #goals + 1]
                push(info.MissionType, Map.GetPlot(g.X, g.Y):GetPlotIndex(), g.TradeConnectionType)
            end
        elseif info.MissionType == GameInfoTypes.MISSION_CHANGE_TRADE_UNIT_HOME_CITY then
            local goals = player:GetPotentialTradeUnitNewHomeCity(unit)
            note = "homes " .. #goals
            if #goals > 0 then push(info.MissionType, goals[n % #goals + 1].X, goals[n % #goals + 1].Y) end
        elseif info.MissionType == GameInfoTypes.MISSION_CHANGE_ADMIRAL_PORT then
            local goals = player:GetPotentialAdmiralNewPort(unit)
            note = "ports " .. #goals
            if #goals > 0 then push(info.MissionType, goals[n % #goals + 1].X, goals[n % #goals + 1].Y) end
        else
            note = "confirm"
            push(info.MissionType, info.MissionData, -1)
        end
        return reply(note)
    end

    -- A right click, or one of the map modes, on a random tile where the unit panel would accept it.
    local function map(id, kind, n, shift)
        assert(ProbeSelect(id))
        notices = {}
        local player = Players[Game.GetActivePlayer()]
        local unit, team = player:GetUnitByID(id), player:GetTeam()
        local mission = GameInfoTypes[kind]
        local goals = {}
        for i = 0, Map.GetNumPlots()-1 do
            local p = Map.GetPlotByIndex(i)
            if p:IsRevealed(team, false) and Map.PlotDistance(p:GetX(), p:GetY(), unit:GetX(), unit:GetY()) <=
                ((kind == "MISSION_MOVE_TO" or kind == "MISSION_ROUTE_TO") and 3 or 40)
                and unit:CanStartMission(mission, p:GetX(), p:GetY()) then
                if kind ~= "MISSION_MOVE_TO" or (unit:CanMoveThrough(p) and not p:IsVisibleEnemyUnit(unit:GetOwner())
                    and (p:GetNumUnits() == 0 or unit:CanMoveOrAttackInto(p, 1))) then goals[#goals+1] = p end
            end
        end
        -- Prefer a ruin, and for a settler a tile on which a city can stand.
        local better = {}
        for _, p in ipairs(goals) do
            if kind == "MISSION_MOVE_TO" and (p:IsGoody(-1) or unit:IsFound() and player:CanFound(p:GetX(), p:GetY())) then better[#better+1] = p end
        end
        if #better > 0 then goals = better end
        if #goals == 0 then return reply("nowhere") end
        local p = goals[n % #goals + 1]
        if kind == "MISSION_MOVE_TO" then Game.SelectionListMove(p, false, shift, false)
        else push(mission, p:GetX(), p:GetY(), shift) end
        return reply(p:GetX() .. "," .. p:GetY() .. " of " .. #goals)
    end

    local function setup()
        local function open(p, water)
            return p and p:IsWater() == water and not p:IsMountain() and not p:IsCity() and p:GetNumUnits() == 0 and not p:IsGoody(-1)
                and p:GetFeatureType() ~= GameInfoTypes.FEATURE_ICE
        end
        for seat = 0, 1 do
            local player, home = Players[seat], Players[seat]:GetCapitalCity()
            local team = Teams[player:GetTeam()]
            for row in GameInfo.Technologies() do
                -- The modern era asks for an ideology, which would hold up every End Turn.
                if GameInfo.Eras[row.Era].ID <= GameInfo.Eras.ERA_INDUSTRIAL.ID and not team:IsHasTech(row.ID) then
                    team:SetHasTech(row.ID, true, seat, false, false)
                end
            end
            player:SetGold(20000)
            if player:GetBeliefInPantheon() < 0 then Game.FoundPantheon(seat, Game.GetAvailablePantheonBeliefs()[seat+1]) end
            for row in GameInfo.Resources() do
                if row.ResourceUsage == 1 then player:ChangeNumResourceTotal(row.ID, 30) end
            end
            home:SetPopulation(8, true)
            -- A second city, on the coast if there is one within reach.
            local near = {}
            for i = 0, Map.GetNumPlots()-1 do
                local p = Map.GetPlotByIndex(i)
                local far = Map.PlotDistance(p:GetX(), p:GetY(), home:GetX(), home:GetY())
                if far <= 7 then near[#near+1] = {p, far} end
            end
            table.sort(near, function(a, b) if a[2] ~= b[2] then return a[2] < b[2] end return a[1]:GetPlotIndex() < b[1]:GetPlotIndex() end)
            local site
            for _, coast in ipairs({true, false}) do
                for _, it in ipairs(near) do
                    if not site and it[2] >= 4 and open(it[1], false) and (not coast or it[1]:IsCoastalLand(10)) then site = it[1] end
                end
            end
            local town = player:InitCity(site:GetX(), site:GetY())
            town:SetPopulation(3, true)
            for _, it in ipairs(near) do
                local p = it[1]
                if it[2] <= 4 and p:GetOwner() == -1 then p:SetOwner(seat, home:GetID()) end
                p:SetRevealed(player:GetTeam(), true)
            end
            for _, kind in ipairs({"BUILDING_AMPHITHEATER", "BUILDING_WRITERS_GUILD", "BUILDING_MUSEUM", "BUILDING_OPERA_HOUSE", "BUILDING_AIRPORT"}) do
                home:SetNumRealBuilding(GameInfoTypes[kind], 1)
                if kind == "BUILDING_AIRPORT" then town:SetNumRealBuilding(GameInfoTypes[kind], 1) end
            end
            town:SetNumRealBuilding(GameInfoTypes.BUILDING_HARBOR, 1)
            for city in player:Cities() do
                while city:GetOrderQueueLength() > 0 do city:PopOrder() end
                city:PushOrder(OrderTypes.ORDER_MAINTAIN, GameInfoTypes.PROCESS_WEALTH, -1, 0, false, true)
            end
            -- Improvements to repair, replace and remove.
            local sites = 0
            for _, it in ipairs(near) do
                local p = it[1]
                if open(p, false) and p:GetOwner() == seat and p:GetFeatureType() == -1 and p:GetResourceType(-1) == -1 and sites < 8 then
                    sites = sites + 1
                    if sites <= 5 then p:SetImprovementType(GameInfoTypes[sites % 2 == 0 and "IMPROVEMENT_FARM" or "IMPROVEMENT_TRADING_POST"]) end
                    if sites <= 2 then p:SetImprovementPillaged(true) end
                    if sites == 3 or sites >= 6 then p:SetRouteType(GameInfoTypes.ROUTE_ROAD) end
                    if sites == 4 then p:SetFeatureType(GameInfoTypes.FEATURE_FALLOUT) end
                end
            end
            if json_ruins then
                for _, it in ipairs(near) do
                    if it[2] >= 2 and open(it[1], false) then it[1]:SetImprovementType(GameInfoTypes.IMPROVEMENT_GOODY_HUT) end
                end
            end
            local kinds = json_units
            for n, kind in ipairs(kinds) do
                local type = GameInfoTypes[kind]
                if type then
                    local info = GameInfo.Units[type]
                    local sea, put = info.Domain == "DOMAIN_SEA", nil
                    if info.Domain == "DOMAIN_AIR" or info.Trade then put = (sea and town or home):Plot() end
                    if not put then
                        for _, it in ipairs(near) do
                            if not put and it[2] > 0 and open(it[1], sea) and (not sea or not it[1]:IsLake()) and
                                (not info.Found or player:CanFound(it[1]:GetX(), it[1]:GetY())) and
                                (it[1]:GetOwner() == seat or it[1]:GetOwner() == -1) then put = it[1] end
                        end
                    end
                    if put then
                        local u = player:InitUnit(type, put:GetX(), put:GetY())
                        if u and u:IsCombatUnit() then
                            if n % 2 == 0 then u:SetExperience(60) end
                            if n % 3 == 0 then u:SetDamage(40, -1) end
                        end
                    end
                end
            end
        end
        return "true"
    end

    function DuelRequest(text, state)
        if text == "duel view digest" then return digest() end
        if text == "duel view buttons" then return buttons() end
        local one = text:match("^duel view buttons (%d+)$")
        if one then return buttons(tonumber(one)) end
        if text == "duel view held" then
            return string.format('{"held":%s,"busy":%s,"completed":%s,"notices":[%s]}', tostring(#{Game.ChmProbeOrder(Game.GetActivePlayer())} > 0),
                tostring(Players[0]:HasBusyUnit() or Players[1]:HasBusyUnit() or Game.ChmProbeAutomating()), tostring(Game.ChmProbeResolved()),
                table.concat(notices, ","))
        end
        if text == "duel view ideology" then
            return tostring(Game.ChmProbeSubmitIdeology(GameInfoTypes[Game.GetActivePlayer() == 0 and "POLICY_BRANCH_FREEDOM" or "POLICY_BRANCH_ORDER"]))
        end
        if text == "duel view idle city" then
            for city in Players[Game.GetActivePlayer()]:Cities() do
                if city:GetOrderQueueLength() == 0 and not city:IsPuppet() and not city:IsResistance() then
                    for _, item in ipairs({GameInfoTypes.UNIT_WARRIOR, GameInfoTypes.UNIT_SCOUT, GameInfoTypes.UNIT_WORKER}) do
                        if city:CanTrain(item) then Game.CityPushOrder(city, OrderTypes.ORDER_TRAIN, item, false, false, true) return "true" end
                    end
                end
            end
            return "false"
        end
        if text == "duel view tenet" then
            for row in GameInfo.Policies() do
                if Players[Game.GetActivePlayer()]:CanAdoptPolicy(row.ID) then return tostring(Game.ChmProbeSubmitPolicy(row.ID, true, true)) end
            end
            return "false"
        end
        if text == "duel fixture orders" then return setup() end
        local id, index, n = text:match("^duel view press (%d+) (%d+) (%d+)$")
        if id then return press(tonumber(id), tonumber(index), tonumber(n)) end
        local who, kind, m, shift = text:match("^duel view map (%d+) ([%u_]+) (%d+) ([01])$")
        if who then return map(tonumber(who), kind, tonumber(m), shift == "1") end
        return old(text, state)
    end
end
"""

UNITS = """WORKER WORKER WORKER SETTLER WORKBOAT WARRIOR SPEARMAN ARCHER CATAPULT CANNON SCOUT MUSKETMAN CAVALRY PARATROOPER
PROPHET ENGINEER MERCHANT SCIENTIST WRITER ARTIST MUSICIAN GREAT_GENERAL GREAT_ADMIRAL MISSIONARY INQUISITOR ARCHAEOLOGIST
CARAVAN CARAVAN CARGO_SHIP CARGO_SHIP TRIREME CARAVEL IRONCLAD FIGHTER BOMBER ROMAN_LEGION ANTI_AIRCRAFT_GUN""".split()


# These come up for every unit, and a disbanded one can do nothing else.
COMMON = dict(COMMAND_DELETE=7, MISSION_SKIP=3, MISSION_SLEEP=2, MISSION_FORTIFY=2, MISSION_ALERT=2)


def write(run):
    units = "{" + ",".join(f'"UNIT_{name}"' for name in os.environ.get("CHM_TEST_UNITS", " ".join(UNITS)).split()) + "}"
    with (run / "peer.lua").open("a", encoding="utf-8") as script:
        script.write(LUA.replace("json_units", units).replace("json_ruins", "true" if os.environ.get("CHM_TEST_RUINS") else "false"))


class Client(Player):
    def _launch(self, args, settings):
        settings.pop("CHM_PROBE_STEP_FAULT", None)
        write(self.run)
        super()._launch(args, settings)


class Referee(Peer):
    def _launch(self, args, settings):
        write(self.run)
        super()._launch(args, settings)


class Match(local_launcher.Match):
    """Keep what the server's game looked like after each order, and what a refused one left behind."""
    folder = None

    def digest(self):
        return self.game.send("duel view digest")

    def record(self, command, *args, **kwargs):
        value = self.digest()
        # The players see the order only after this returns.
        (self.folder / f"{self.sequence + 1}.json").write_text(json.dumps(dict(command=command, digest=value)))
        super().record(command, *args, **kwargs)

    def duel(self, seat, req, **kwargs):
        before, sequence = self.digest(), self.sequence
        super().duel(seat, req, **kwargs)
        if self.sequence == sequence and self.digest() != before:
            now = self.digest()
            changes = {k: (before.get(k), now.get(k)) for k in {*before, *now} if before.get(k) != now.get(k)}
            with (self.folder / "refused.txt").open("a") as out:
                out.write(f"{sequence + 1} {seat} {json.dumps(req)} {json.dumps(changes)}\n")


def differences(a, b):
    return {k: (a.get(k), b.get(k)) for k in sorted({*a, *b}) if a.get(k) != b.get(k)}


def press(games, receipt, report, outage):
    folder = Path(os.environ["CHM_TEST_DIGESTS"])
    seed, steps = int(os.environ.get("CHM_TEST_SEED", 1)), int(os.environ.get("CHM_TEST_STEPS", 60))
    only = os.environ.get("CHM_TEST_ONLY", "").split()
    rng, seen, turn, sequence = random.Random(seed), Counter(), 0, 0
    problems, began, doubts, known = [], time.monotonic(), {}, set()

    def problem(kind, text):
        problems.append(f"{kind}: {text}")
        print("PROBLEM", problems[-1], flush=True)

    def answers():
        rows = []
        for k in (0, 1):
            while "command" not in (row := receipt(k)):
                assert row.get("refused"), row
            rows.append(row)
        return rows

    def settle(i, label):
        """Wait for the answer, then compare the three games."""
        nonlocal sequence
        until, told = time.monotonic() + 8, []
        while True:
            now = games[i].send("duel view held")
            told += now["notices"]
            if not now["held"] and not now["busy"]:
                break
            if time.monotonic() > until:
                problem("freeze", f"{label} never came back {now}")
                raise SystemExit("\n".join(problems))
            time.sleep(.01)
        command = None
        while (folder / f"{sequence + 1}.json").exists():
            rows = answers()
            sequence += 1
            assert rows[0]["settled"] == rows[1]["settled"] == sequence, rows
            report["decisions"].append(dict(receipts=rows))
            # The server also continues a queued route by itself.
            if not rows[0]["command"].startswith("duel resume "):
                command = rows[0]["command"]
            elif " -1 -1 " in rows[0]["command"]:
                before, now = [json.loads((folder / f"{n}.json").read_text())["digest"] for n in (sequence - 1, sequence)]
                town = [key for key in now if key.startswith("city ") and key not in before]
                # As in Civ V, a settler drops its order near an enemy or when the tile is no longer free.
                print("Founded a city ordered before" if town else "A settler dropped its order", rows[0]["command"], town, flush=True)
        if command:
            compare(label)
            rewards(command)
        return command

    def rewards(command):
        """What each ruin gave, by the server's game. Civ V never repeats one of a player's last two."""
        if sequence < 2 or command.split()[1] not in ("steps", "race"):
            return
        rows = [json.loads((folder / f"{n}.json").read_text())["digest"] for n in (sequence - 1, sequence)]
        for i in (0, 1):
            before, now = [set(row[f"ruins {i}"].split()) for row in rows]
            if before != now:
                # The reward of the ruin before the last one is free again.
                print("Ruin for seat", i, "gave", " ".join(before - now) or "another reward", "allowed", sorted(before), flush=True)

    def compare(label):
        nonlocal doubts
        previous, doubts = doubts, {}
        wanted = json.loads((folder / f"{sequence}.json").read_text())["digest"]
        for k, game in enumerate(games):
            until = time.monotonic() + 1
            while (found := differences(wanted, game.send("duel view digest"))) and time.monotonic() < until:
                time.sleep(.05)
            # The server's game finishes a unit's animation with its next order.
            doubts.update({(k, key): (label, value) for key, value in found.items()})
            for key in [key for key in doubts if key[0] == k and key in previous and key not in known]:
                known.add(key)
                problem("split", f"{sequence} server against seat {key[0]} {key[1]} {doubts[key][1]} after {previous[key][0]}")

    def answer():
        for i, game in enumerate(games):
            hand = game.send(f"duel view {i}")["player"]["draft"]
            if hand and not hand["locked"]:
                game.send(f"duel view hand pick {2-i}")
                settle(i, "card")
            for _ in range(80):
                science = game.send("duel view research")
                if science:
                    game.send(f"duel view science popup {min(science)}")
                    settle(i, "research")
                need = game.send("duel view needs")
                if need["blocker"] == 23:
                    game.send("duel view ideology")
                    settle(i, "ideology")
                    need = game.send("duel view needs")
                while need["blocker"] == 9:
                    for unit in game.send("duel view buttons"):
                        can = [c for c in game.send(f"duel view buttons {unit['id']}")[0]["can"] if c[1].startswith("PROMOTION_")]
                        if can:
                            game.send(f"duel view press {unit['id']} {can[0][0]} 0")
                            settle(i, "promotion")
                            break
                    need = game.send("duel view needs")
                while need["blocker"] == 2 and game.send("duel view idle city"):
                    settle(i, "production")
                    need = game.send("duel view needs")
                while need["blocker"] == 11 and game.send("duel view tenet"):
                    settle(i, "free policy")
                    need = game.send("duel view needs")
                if need["policy"]:
                    civic = game.send(f"duel view civic {i}")
                    kind, choices = ("policy", civic["options"]) if civic["options"] else ("branch", civic["available"])
                    game.send(f"duel view choose {kind} {min(choices)}")
                    settle(i, "policy")
                if not need["ready"]:
                    break
                for uid in need["ready"]:
                    held = game.send(f"duel view action {uid} 4")
                    if not held["order"]:
                        problem("missing", f"Skip for unit {uid} {need}")
                    settle(i, "skip")

    def close():
        nonlocal turn, sequence
        # An automated unit can earn a promotion while the other seat answers, and a city
        # ordered on an earlier turn appears once nothing else blocks End Turn.
        for _ in range(8):
            answer()
            time.sleep(.3)
            settled = sequence
            settle(0, "a queued order")
            if settled == sequence and all(g.send("duel view needs")["blocker"] < 0 for g in games):
                break
        for i, game in enumerate(games):
            held = game.send("duel view endnow")
            if not held or held[:3] != [turn + 1, turn, i]:
                print("Cannot end the turn", i, held, game.send("duel view needs"), flush=True)
                return False
            sequence += 1
            rows = answers()
            assert all(r["command"] == f"duel complete {i}" for r in rows), rows
            report["decisions"].append(dict(receipts=rows))
        turn += 1
        shared_opening(turn, receipt, report)
        for _ in range(400):
            if not any(g.send("duel view held")["busy"] for g in games):
                break
            time.sleep(.01)
        a, b = [g.send("duel view digest") for g in games]
        if a != b:
            problem("split", f"turn {turn} between the players: {json.dumps(dict(list(differences(a, b).items())[:6]))}")
        return True

    founding = set()
    every = steps // int(os.environ.get("CHM_TEST_TURNS", 3))
    for step in range(1, steps + 1):
        i = rng.randrange(2)
        game, choices = games[i], []
        crew = game.send("duel view buttons")
        crew = sorted(crew, key=lambda u: seen[u["type"]] + rng.random() * 3)[:4]
        for unit in [game.send(f"duel view buttons {u['id']}")[0] for u in crew]:
            if (i, unit["id"]) in founding:
                continue  # Its city comes by itself on the next turn.
            state = (unit["type"], unit["moves"] > 0, unit["activity"], unit["auto"], unit["queue"], unit["embarked"])
            for index, name in unit["can"]:
                if (not only or any(o in name for o in only)) and not (unit["auto"] and name.startswith("AUTOMATE_")):
                    # A settler rarely waits for its last step. Prefer to found a city then.
                    early = 12 * (name == "MISSION_FOUND" and unit["moves"] > 0)
                    choices.append((seen[(unit["type"], name)] * 3 + seen[(*state, name)] + rng.random() * 2 + COMMON.get(name, 0) + early,
                                    unit, index, name, state))
            if os.environ.get("CHM_TEST_RUINS") and unit["moves"] <= 0:
                continue
            for kind in ("MISSION_MOVE_TO", "MISSION_ROUTE_TO", "MISSION_EMBARK", "MISSION_DISEMBARK", "MISSION_PARADROP", "MISSION_AIRLIFT", "MISSION_REBASE"):
                if (not only or kind in only) and \
                        (kind != "MISSION_ROUTE_TO" or unit["road"]) and not any(w in unit["type"] for w in ("CARAVAN", "CARGO")):
                    choices.append((seen[(unit["type"], kind)] * 3 + seen[(*state, kind)] + 1 + rng.random() * 2, unit, None, kind, state))
        if not choices:
            if not close():
                break
            continue
        _, unit, index, name, state = min(choices, key=lambda c: c[0])
        seen[(unit["type"], name)] += 1
        seen[unit["type"]] += 1
        seen[(*state, name)] += 1
        n = rng.randrange(1000)
        label = f"seat {i} {unit['type']} {unit['id']} {name} moves {unit['moves']} activity {unit['activity']}" + \
            " automated" * unit["auto"] + " queued" * unit["queue"] + " embarked" * unit["embarked"]
        if index is None:
            shift = rng.random() < .25
            click = game.send(f"duel view map {unit['id']} {name} {n} {int(shift)}")
            label += " shift" * shift + " " + click["note"]
            if click["note"] == "nowhere":
                continue
        else:
            click = game.send(f"duel view press {unit['id']} {index} {n}")
            label += " " + click["note"]
        if name == "MISSION_FOUND":
            founding.add((i, unit["id"]))
        if click["sent"]:
            problem("bypass", label)
        command = settle(i, label) if click["order"] else None
        told = click["notices"] + game.send("duel view held")["notices"]
        print(f"{time.monotonic() - began:.1f}", step, label, "->", command or ("DECLINED" if click["order"] else "NOTHING"), told, flush=True)
        if not command and not click["note"].endswith(" 0") and not set(told) & {"wakeUnit", "shift"} and \
                (index is not None or name not in ("MISSION_MOVE_TO", "MISSION_ROUTE_TO", "MISSION_DISEMBARK")): # There may be no way to a tile on the map.
            problem("missing", f"{label} {'declined' if click['order'] else 'not sent'} {told}")
        if every and step % every == 0 and not close():
            break
    refused = folder / "refused.txt"
    if refused.exists():
        for line in refused.read_text().splitlines():
            problem("hidden split", line[:600])
    print(len(problems), "problems", flush=True)
    for line in problems:
        print("*", line[:700], flush=True)


def prepare(stage):
    folder = Path(tempfile.mkdtemp(prefix="orders-", dir=stage.parent))
    with Client(stage.parent, DLL, folder / "seed", stage / "seed/saves/Probe.Civ5Save",
                dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server"), "duel") as game:
        for i in (0, 1):
            hand = game.send(f"duel view {i}")["player"]["draft"]
            game.duel_order(f"duel draft {i} pick {hand['round']} {2-i} {hand['revision']}", 0, False)
        game.duel_order("duel prepare", 0, False)
        assert game.send("duel fixture orders")
        game.send("duel state")
        for u in game.send("duel view 0")["player"]["units"]:
            print(u["id"], u["type"], u["x"], u["y"])
        (folder / "baseline.json").write_text(json.dumps(game.send("state")))
        game.send("save")
    return folder


if __name__ == "__main__":
    if sys.argv[1:2] == ["--prepare"]:
        print(prepare(Path(sys.argv[2]).resolve()))
    elif os.getenv("CHM_TEST_LOCAL_PORT_0"):
        play(arguments(__doc__), press, Client, assigned=True)
    else:
        local_launcher.__file__ = __file__
        local_launcher.Match, local_launcher.Peer = Match, Referee
        if sys.argv[1:2] == ["--serve"]:
            Match.folder = Path(os.environ["CHM_TEST_DIGESTS"])
            local_launcher.asyncio.run(local_launcher.serve(Path(sys.argv[2]), list(map(int, sys.argv[3:]))))
        else:
            stage = Path(sys.argv[sys.argv.index("--stage") + 1])
            os.environ["CHM_TEST_DIGESTS"] = tempfile.mkdtemp(prefix="digests-", dir=stage)
            local_launcher.main()
