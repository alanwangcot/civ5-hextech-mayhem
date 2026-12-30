# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Play a fresh or resumed Quick Duel to its configured turn limit through in-game controls."""
from launcher_live import play, shared_opening
from launcher_live_greatperson import PersonClient
from launcher_live_ideology import IdeologyClient
from launcher_live_opening import collect
from launcher_live_pantheon import BeliefClient
from launcher_retail import develop, finish_turn, research
from league_live import LeagueClient
from online import arguments
from promotion_live import PromotionPlayer


class Player(LeagueClient, PromotionPlayer, BeliefClient, IdeologyClient, PersonClient):
    def _launch(self, args, settings):
        if settings.get("CHM_PROBE_STEP_FAULT") == "1":
            del settings["CHM_PROBE_STEP_FAULT"]
        with (self.run / "peer.lua").open("a", encoding="utf8") as script:
            script.write("""
do
    local previous = DuelRequest
    function DuelRequest(text, state)
        if text == "duel view travel" then
            local owner = Game.GetActivePlayer()
            for u in Players[owner]:Units() do
                local head = {Game.ChmProbeAutoOrder(owner, u:GetID())}
                if #head > 0 and head[6] < Game.GetGameTurn() then
                    -- Auto Moves is also available while a different unit
                    -- still needs orders and the End Turn button is disabled.
                    if not Game.ChmProbeOrder(owner) then Game.DoControl(GameInfoTypes.CONTROL_AUTOMOVES) end
                    local pending = {Game.ChmProbeOrder(owner)}
                    assert(pending[3] == -16 and pending[4] == u:GetID())
                    return "[" .. table.concat(head, ",") .. "]"
                end
            end
            return "[]"
        end
        local id = text:match("^duel view standby (%d+)$")
        if not id then return previous(text, state) end
        local player = Players[Game.GetActivePlayer()]
        local unit = player:GetUnitByID(tonumber(id))
        if not unit or not unit:IsReadyToMove() then return "[]" end
        local plot = unit:GetPlot()
        if unit:GetUnitType() == GameInfoTypes.UNIT_SCIENTIST and unit:CanDiscover(plot) then
            return string.format("[24,%d,%d]", plot:GetPlotIndex(), player:GetCurrentResearch())
        end
        if unit:GetUnitType() == GameInfoTypes.UNIT_MERCHANT and unit:CanTrade(plot) then
            return string.format("[26,%d,%d]", plot:GetPlotIndex(), plot:GetOwner())
        end
        if unit:GetUnitType() == GameInfoTypes.UNIT_WRITER and unit:GetGivePoliciesCulture() > 0 then
            return string.format("[56,%d,%d]", plot:GetPlotIndex(), unit:GetGivePoliciesCulture())
        end
        if unit:GetUnitType() == GameInfoTypes.UNIT_ARTIST and unit:CanGoldenAge(plot) then
            return string.format("[32,%d,%d]", plot:GetPlotIndex(), unit:GetGoldenAgeTurns())
        end
        local city = plot:GetPlotCity()
        if unit:GetUnitType() == GameInfoTypes.UNIT_ENGINEER and city and city:GetProductionBuilding() >= 0
            and city:GetProductionTurnsLeft() > 1 and unit:GetHurryProduction(plot) > 0 then
            return string.format("[25,%d,%d]", plot:GetPlotIndex(), city:GetProductionBuilding())
        end
        if unit:CanFortify(plot) then return "[7]" end
        if unit:CanSleep(plot) then return "[5]" end
        if unit:CanHold(plot) then return "[]" end
        -- A city can fill every adjacent civilian slot. Find the shortest
        -- line of sleeping units that can shift one tile to make room.
        local queue, seen = {{u=unit, moves=""}}, {[unit:GetID()]=true}
        for _, entry in ipairs(queue) do
            local u = entry.u
            for dir=0,5 do
                local p = Map.PlotDirection(u:GetX(), u:GetY(), dir)
                if p and not p:IsCity() and p:IsVisible(player:GetTeam(), false)
                    and not p:HasBarbarianCamp() and not p:IsGoody(-1) and u:CanMoveThrough(p) then
                    local move = string.format("[%d,%d,%d]", u:GetID(), p:GetX(), p:GetY())
                    if entry.moves ~= "" then move = move .. "," .. entry.moves end
                    if p:GetNumFriendlyUnitsOfType(u) == 0 then
                        return '{"moves":[' .. move .. ']}'
                    end
                    for j=0,p:GetNumUnits()-1 do
                        local other = p:GetUnit(j)
                        if other:GetOwner() == player:GetID() and not seen[other:GetID()]
                            and other:IsWaiting() and other:CanMove() and not other:IsTrade()
                            and other:IsCombatUnit() == u:IsCombatUnit() then
                            seen[other:GetID()] = true
                            queue[#queue+1] = {u=other, moves=move}
                        end
                    end
                end
            end
        end
        error("No open tile for " .. id)
    end
end
""")
        super()._launch(args, settings)


def prepare_turn(game, i, turn, receipt, report):
    view = game.send(f"duel view {i}")
    if "league" in view:
        while choice := game.send("duel view congress choose"):
            assert choice[:2] == [turn, i], choice
            command = collect(receipt, report)
            if choice[2] == -51:
                assert command.rsplit(" ", 1)[0] == f"duel proposal {i} " + " ".join(map(str, choice[3:7]))
            else:
                assert choice[2] == -53 and command == f"duel ballot {i} 1 -1 0 -1 0", choice
    if view.get("pendingIdeology"):
        branch = game.send("duel view order id")
        assert game.send(f"duel view ideology {branch}") == [turn, i, -14, 2, branch, 0, 0, 0]
        assert collect(receipt, report).split()[:4] == ["duel", "ideology", str(i), str(branch)]
    for expected in develop(game, i, turn):
        actual = collect(receipt, report)
        assert actual == expected, (actual, expected)
    while True:
        awards = game.send(f"duel view {i}")
        maya = awards.get("maya", {})
        ordinary = awards.get("freePeople", 0)
        remaining = ordinary or maya.get("remaining", 0)
        if not remaining:
            break
        menu = game.send("duel view people" if ordinary else "duel view maya")
        if not ordinary and not maya["repeatable"]:
            assert not any(item in menu["choices"] for item, _ in maya["chosen"])
        item = menu["scientist"] if menu["scientist"] in menu["choices"] else menu["choices"][0]
        click = game.send(f"duel view {'person' if ordinary else 'maya'} {item}")
        assert click == [turn, i, -47, item, remaining, int(not ordinary), 0, 0], click
        suffix = "" if ordinary else " maya"
        assert collect(receipt, report) == f"duel greatperson {i} {item} {remaining}{suffix}"
    needs = game.send("duel view needs")
    if needs["pantheon"]:
        belief = game.send("duel view belief")["available"][0]
        assert game.send(f"duel view belief {belief}")["pending"]
        assert collect(receipt, report).split()[:4] == ["duel", "pantheon", str(i), str(belief)]
    for uid in needs["ready"]:
        action = game.send(f"duel view standby {uid}")
        if isinstance(action, dict):
            for mover, x, y in action["moves"]:
                if mover != uid:
                    wake = game.send(f"duel view posture {mover} COMMAND_WAKE")["order"]
                    assert wake[:4] == [turn, i, -15, mover], wake
                    assert collect(receipt, report) == f"duel wake {i} {mover} {wake[4]} {wake[5]}"
                click = game.send(f"duel click {mover} {x} {y}")["order"]
                assert click == [turn, i, mover, 0, x, y, 0, 0], click
                step = collect(receipt, report).split()
                assert list(map(int, step[3:10])) == [i, mover, 0, x, y, x, y], step
        elif len(action) == 3:
            mission, tile, target = action
            name = {24: "MISSION_DISCOVER", 25: "MISSION_HURRY", 26: "MISSION_TRADE",
                    32: "MISSION_GOLDEN_AGE", 56: "MISSION_GIVE_POLICIES"}[mission]
            click = game.send(f"duel view posture {uid} {name}")["order"]
            assert click == [turn, i, -35, uid, tile, mission, target, 0], click
            assert collect(receipt, report) == f"duel expend {i} {uid} {tile} {mission} {target}"
            if mission == 24:
                for expected in research(game, i, turn):
                    assert collect(receipt, report) == expected
        elif action:
            mission, = action
            name = {5: "MISSION_SLEEP", 7: "MISSION_FORTIFY"}[mission]
            click = game.send(f"duel view posture {uid} {name}")["order"]
            assert click[:4] == [turn, i, uid, mission], click
            assert collect(receipt, report) == f"duel stance {i} {uid} {mission} {click[4]} {click[5]}"


def match(games, receipt, report, outage):
    def read_limit():
        a, b = [game.send("duel view limit") for game in games]
        assert a == b, (a, b)
        return a

    start = read_limit()
    initial = report["initialTurn"]
    assert start["turns"] >= start["minimum"] and initial == start["elapsed"] and start["time"] >= 0, start
    print("Playing from turn", initial, "through", start["turns"], flush=True)
    for i, game in enumerate(games):
        if initial:
            assert game.send(f"duel view {i}")["player"]["turn"] == initial
            continue
        view = game.send(f"duel view {i}")
        hand = view["player"]["draft"]
        assert not view["city"] and not view["picks"] and "result" not in view
        assert hand["round"] == 1 and not hand["locked"] and len(hand["slots"]) == 3
        assert all(card and not used for card, used in hand["slots"]), hand
    for turn in range(initial, start["turns"]):
        if turn > initial:
            shared_opening(turn, receipt, report)
        # Civ V may wake a unit instead of continuing its previous route.
        # Only wait for an AutoMoves order that still exists this turn.
        while True:
            routes = [game.send("duel view travel") for game in games]
            pending = {"duel resume " + " ".join(map(str, order)) for order in routes if order}
            if not pending:
                break
            while pending:
                pending.remove(collect(receipt, report))
        for i, game in enumerate(games):
            prepare_turn(game, i, turn, receipt, report)
            for expected in finish_turn(game, i, turn):
                actual = collect(receipt, report)
                assert actual == expected, (actual, expected)

    final = [receipt(i) for i in (0, 1)]
    assert final[0] == final[1] and final[0]["settled"] == report["initialSequence"] + len(report["decisions"]), final
    result = final[0]["finished"]
    assert result["victory"] == start["time"] and result["team"] in (0, 1), result
    end = read_limit()
    assert end["elapsed"] == end["turns"] == initial + len(report["openings"]) == start["turns"], end
    assert end["scores"][result["team"]] > end["scores"][1-result["team"]], end
    for i, game in enumerate(games):
        view = game.send(f"duel view {i}")
        assert view["result"] == result and view["player"]["turn"] == end["elapsed"]
    report.update(timeVictory=final, scores=end["scores"])
    print("Time victory", result, "after", end["elapsed"], "turns with scores", end["scores"], flush=True)


if __name__ == "__main__":
    play(arguments(__doc__), match, Player, assigned=True, continuing=True)
