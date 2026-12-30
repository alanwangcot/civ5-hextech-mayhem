# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Click End Turn a second time in both interfaces. The turn is taken back, also when Civ V itself may not reopen it."""
import json
import os
from pathlib import Path
import sys
import tempfile

from join_ui import server_status
from launcher_live import play, shared_opening
from launcher_live_opening import collect
from launcher_live_turns import Player
from online import arguments
from run import DLL


class Ended(Player):
    def _launch(self, args, settings):
        settings.pop("CHM_PROBE_STEP_FAULT", None)
        if self.run.name == "1" and os.environ.get("CHM_TEST_EUI"):
            self.eui = Path(os.environ["CHM_TEST_EUI"])
        panels = self.run / "panels"
        panels.mkdir()
        server_status(Path(args[args.index("--game-dir") + 1]), self.eui, panels)
        panel = (panels / "ActionInfoPanel.lua").read_bytes()
        start, helper = panel.index(b"function OnEndTurnClicked("), panel.index(b"local function chmTurnEnded()")
        draw = panel.index(b"function OnEndTurnDirty()")
        draw = panel[draw:panel.index(b"\nend", draw) + 5].replace(b"function OnEndTurnDirty()", b"function draw()")
        with (self.run / "peer.lua").open("ab") as script:
            script.write(b"""
do
    local old = DuelRequest
    local notices, reopened = {}, -1
    GameEvents.ChmProbeOrderNotice.Add(function(reason) notices[#notices+1] = '"' .. reason .. '"' end)
    local Network = {HasSentNetTurnComplete=function() error("The engine never sends End Turn here") end,
                     SendTurnUnready=function() error("Asked the engine instead of the server") end}
    -- Civ V loads a match as a local game, and these scripts see it as one.
    local g_isNetworkMultiPlayer = PreGame.IsMultiplayerGame()
    local function OnEndTurnDirty() end
    local OnEndTurnClicked
""" + panel[helper:panel.index(b"\nend", helper) + 5] + panel[start:panel.index(b"\nend", start) + 5] + b"""
    local draw, shown
    do
        local function waiting() shown = "waiting" end
        local setEndTurnWaiting, SetEndTurnWaiting = waiting, waiting
        local any = setmetatable({}, {__index=function() return function() end end})
        local Controls = setmetatable({EndTurnText={SetText=function() shown = "open" end}}, {__index=function() return any end})
        local UI, Locale, EndTurnState = {WaitingForRemotePlayers=function() return false end}, any, {}
        local function L(key) return key end
        local function SetEndTurnFlashing() end
        """ + draw + b"""
    end
    function DuelRequest(text, state)
        if text == "duel view button" then
            assert(not PreGame.IsMultiplayerGame())
            draw()
            return '"' .. shown .. '"'
        end
        if text == "duel view endagain" then
            notices = {}
            OnEndTurnClicked()
            return string.format('{"notices":[%s],"held":[%s],"native":%d}', table.concat(notices, ","),
                table.concat({Game.ChmProbeOrder(Game.GetActivePlayer())}, ","), ProbeNativeSends())
        end
        if text == "duel view latechoice" then
            -- A farm that finishes in the end-of-turn pass. At that moment a
            -- city falls to its owner, which opens the capture popup.
            local T, player = GameInfoTypes, Players[0]
            Teams[player:GetTeam()]:SetHasTech(T.TECH_AGRICULTURE, true, 0, false)
            local worker, site
            for i = 0, Map.GetNumPlots()-1 do
                local plot = Map.GetPlotByIndex(i)
                local clear = plot:GetOwner() == -1 and not plot:IsWater() and not plot:IsMountain() and plot:GetNumUnits() == 0
                for owner = 0, GameDefines.MAX_CIV_PLAYERS-1 do
                    for city in Players[owner]:Cities() do
                        clear = clear and Map.PlotDistance(plot:GetX(), plot:GetY(), city:GetX(), city:GetY()) >= 4
                    end
                end
                if clear then site = plot end
                if not worker and plot:GetOwner() == 0 and plot:GetNumUnits() == 0 and not plot:IsCity() then
                    local unit = player:InitUnit(T.UNIT_WORKER, plot:GetX(), plot:GetY())
                    if unit:CanBuild(plot, T.BUILD_FARM) then
                        worker = unit
                        plot:ChangeBuildProgress(T.BUILD_FARM, math.max(1, plot:GetBuildTime(T.BUILD_FARM, 0)
                            - 2 * unit:WorkRate(true) + 1), 0)
                    else unit:Kill(false, -1) end
                end
            end
            local town = Players[1]:InitCity(site:GetX(), site:GetY())
            GameEvents.BuildFinished.Add(function()
                if town then
                    local taken = town
                    town = nil
                    player:AcquireCity(taken, true, false)
                    local _, _, _, _, _, early, late = ProbeTurnStatus()
                    reopened = early + late
                end
            end)
            return string.format("[%d,%d,%d,%d]", worker:GetID(), T.BUILD_FARM, worker:GetX(), worker:GetY())
        end
        if text == "duel view reopened" then return tostring(reopened) end
        return old(text, state)
    end
end
""")
        super()._launch(args, settings)


def prepare(stage):
    folder = Path(tempfile.mkdtemp(prefix="ended-", dir=stage.parent))
    env = dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server")
    # Outside a room, Civ V reopens the turn for a late popup. A match must not.
    for seed, room, expected in (("control", {}, dict(reopened=1, advanced=False)),
                                 ("seed", dict(CHM_TEST_ROOM="0" * 32), dict(reopened=0, advanced=True))):
        with Ended(stage.parent, DLL, folder / seed, stage / "seed/saves/Probe.Civ5Save", env | room, "duel") as game:
            for i in (0, 1):
                hand = game.send(f"duel view {i}")["player"]["draft"]
                game.duel_order(f"duel draft {i} pick {hand['round']} {2-i} {hand['revision']}", 0, False)
            game.duel_order("duel prepare", 0, False)
            (folder / "baseline.json").write_text(json.dumps(game.send("state")))
            game.send("save")
            worker, farm, x, y = game.send("duel view latechoice")
            game.duel_order(f"duel build 0 {worker} {farm} {x} {y}", 0, False)
            game.duel_order("duel complete 0", 0, False)
            game.duel_order("duel complete 1", 0, True)
            assert game.send("duel view reopened") == -1
            game.duel_order("duel complete 0", 1, False)
            try:
                game.duel_order("duel complete 1", 1, True)
                advanced = True
            except RuntimeError as stalled:
                advanced = False
                print(stalled, flush=True)
            result = dict(reopened=game.send("duel view reopened"), advanced=advanced)
            print(seed, result, flush=True)
            assert result == expected, result
    return folder


def ended(games, receipt, report, outage):
    for i, game in enumerate(games):
        science = game.send("duel view research")
        if science:
            assert game.send(f"duel view science popup {min(science)}")
            assert collect(receipt, report) == f"duel research {i} {min(science)}"
        for uid in game.send("duel view needs")["ready"]:
            assert game.send(f"duel view action {uid} 4")["order"]
            assert collect(receipt, report).startswith(f"duel skip {i} {uid} ")
    for turn, first in ((0, 0), (1, 1)):
        game, last = games[first], 1 - first
        assert game.send("duel view endnow") == [turn+1, turn, first, 13], game.send("duel view needs")
        assert collect(receipt, report) == f"duel complete {first}"
        assert [g.send("duel view button") for g in games] == ["waiting" if i == first else "open" for i in (0, 1)]
        again = game.send("duel view endagain")
        assert again["held"][:4] == [turn, first, -114, 0] and not again["notices"] and not again["native"], again
        assert collect(receipt, report) == f"duel reopen {first}"
        assert game.send("duel view button") == "open"
        # The button ends the turn again. Its new number keeps the two clicks apart.
        assert game.send("duel view endnow") == [turn+1+65536, turn, first, 13], game.send("duel view needs")
        assert collect(receipt, report) == f"duel complete {first}"
        assert games[last].send("duel view endnow") == [turn+1, turn, last, 13], games[last].send("duel view needs")
        # Everyone has finished now, so this click comes too late.
        late = games[last].send("duel view endagain")
        assert late == dict(notices=["closed"], held=[], native=0), late
        assert collect(receipt, report) == f"duel complete {last}"
        shared_opening(turn + 1, receipt, report)
        for i, game in enumerate(games):
            for uid in game.send("duel view needs")["ready"]:
                assert game.send(f"duel view action {uid} 4")["order"]
                assert collect(receipt, report).startswith(f"duel skip {i} {uid} ")
    print("A second click took back both first End Turns and neither last one", flush=True)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--prepare":
        print(prepare(Path(sys.argv[2]).resolve()))
    else:
        play(arguments(__doc__), ended, Ended, assigned=True)
