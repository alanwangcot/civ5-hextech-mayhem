# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Assign, recall and move spies through BNW, then earn and choose one technology."""
import json
from pathlib import Path
import sys
import tempfile

from join_ui import espionage_input
from launcher_live import play, shared_opening
from launcher_live_opening import collect
from launcher_retail import companion
from online import arguments
from peer import Peer
from promotion_live import PromotionPlayer
from research_live import seed
from run import DLL


class Renaissance(Peer):
    def _launch(self, args, settings):
        with (self.run / "peer.lua").open("a", encoding="utf8") as script:
            script.write("""
do
local previous = DuelRequest
function DuelRequest(text, state)
    if text == "duel view last theft" then
        -- The first player knows everything the other could learn meanwhile, except Pottery.
        for tech in GameInfo.Technologies() do
            if (tech.Era == "ERA_ANCIENT" or tech.Era == "ERA_CLASSICAL") and tech.ID ~= GameInfoTypes.TECH_POTTERY then
                Teams[0]:SetHasTech(tech.ID, true, 0, false, false)
            end
        end
        return tostring(GameInfoTypes.TECH_THEOLOGY)
    elseif text == "duel view renaissance" then
        Teams[0]:SetCurrentEra(GameInfoTypes.ERA_RENAISSANCE)
        Teams[0]:Meet(1, true)
        Teams[1]:SetHasTech(GameInfoTypes.TECH_POTTERY, true, 1, false, false)
        Players[1]:GetCapitalCity():ChangeBaseYieldRateFromMisc(YieldTypes.YIELD_SCIENCE, 20)
        return tostring(GameInfoTypes.TECH_MINING)
    elseif text == "duel view reveal" then
        for i = 0, 1 do
            Players[i]:GetCapitalCity():Plot():SetRevealed(1-i, true)
        end
        return "true"
    end
    return previous(text, state)
end
end
""")
        super()._launch(args, settings)


def prepare(stage, last=False):
    folder = Path(tempfile.mkdtemp(prefix="espionage-", dir=stage.parent))
    env = dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server")
    with Renaissance(stage.parent, DLL, folder / "seed", seed(stage, folder), env, "duel") as game:
        # Advance the era, expose an early technology and boost the target
        # city's science. The SDK creates both spies and earns the actual theft.
        assert not game.send("duel spy 0 0 0 8192 0")
        mining = game.send("duel view renaissance")
        assert not game.send("duel spy 0 0 1 8192 0")
        assert game.send("duel view reveal")
        topics = [game.send("duel view last theft") if last else mining, mining]
        for i in (0, 1):
            game.duel_order(f"duel research {i} {topics[i]}", 0, False)
            assert game.send(f"duel view {i}")["agents"][0]["state"].endswith("UNASSIGNED")
        for choice in ("spy 0 1 1 8192 0", "spy 0 0 0 8192 1", "spy 0 0 1 8193 0", "spy 0 0 -1 -1 0",
                       "steal 0 1 1 1"):
            assert not game.send("duel " + choice), choice
        (folder / "baseline.json").write_text(json.dumps(game.send("state")))
        game.send("save")
    return folder


class Agents(PromotionPlayer):
    def _launch(self, args, settings):
        game = Path(args[args.index("--game-dir") + 1])
        espionage_input(game, self.run)
        ui = (self.run / "EspionageOverview.lua").read_text(encoding="utf8")
        # Run the actual city-selection and hideout confirmation callbacks.
        bridge = ui[:ui.index("\nend\n") + 5]
        own = ui.index("cityEntry.CitySelectButton:RegisterCallback", ui.index("g_MyCityButtonManager:GetInstance()"))
        home = ui[own:ui.index("end);", own) + 5]
        foreign = ui.index("g_ConfirmAction = function()", ui.index("if (bCheckDiplomat) then"))
        choices = ui[foreign:ui.index("Controls.ConfirmText:", foreign)]
        hide = ui.index("g_ConfirmAction = function()", ui.index("Controls.UnassignButton:RegisterCallback"))
        recall = ui[hide:ui.index("g_DenyAction = nil", hide)]
        with (self.run / "peer.lua").open("a", encoding="utf8") as script:
            script.write("""
do
local Network = {SendMoveSpy = function() error("Native spy order escaped") end}
""" + bridge + """
local prior = DuelRequest
function DuelRequest(text, state)
    local seat = Game.GetActivePlayer()
    local player = Players[seat]
    if text == "duel view theft" then
        return string.format("[%d,%s,%s]", player:GetNumTechsToSteal(1-seat),
            tostring(player:GetEndTurnBlockingType() == EndTurnBlockingTypes.ENDTURN_BLOCKING_STEAL_TECH),
            tostring(Teams[player:GetTeam()]:IsHasTech(GameInfoTypes.TECH_POTTERY)))
    end
    local role, target, city = text:match("^duel view agent (%a+) (%-?%d+) (%-?%d+)$")
    if not role then return prior(text, state) end
    local selectedAgentIndex, g_SelectedAgentID = 0, 0
    local v = {PlayerID=tonumber(target), CityID=tonumber(city)}
    local g_ConfirmAction, g_DenyAction
    local function Refresh() end
    if role == "home" then
        local Mouse, cityEntry = {eLClick=1}, {CitySelectButton={}}
        function cityEntry.CitySelectButton:RegisterCallback(_, callback) callback() end
""" + home + """
    elseif role == "recall" then
""" + recall + """
        g_ConfirmAction()
    else
""" + choices + """
        if role == "diplomat" then g_ConfirmAction() else g_DenyAction() end
    end
    return "[" .. table.concat({Game.ChmProbeOrder(seat)}, ",") .. "]"
end
end
""")
        super()._launch(args, settings)


def mission(games, receipt, report, outage):
    def view(i):
        return games[i].send(f"duel view {i}")

    def accept(expected):
        actual = collect(receipt, report)
        assert actual == expected, (actual, expected)

    def assign(i, role, target):
        city = view(target)["city"] if target >= 0 else None
        uid = city["id"] if city else -1
        other = view(1-i)
        mode = int(role == "diplomat")
        click = games[i].send(f"duel view agent {role} {target} {uid}")
        assert click == [turn, i, -56, 0, target, uid, mode, 0], click
        accept(f"duel spy {i} 0 {target} {uid} {mode}")
        result, = view(i)["agents"]
        # Merely assigning an agent reveals no new details to the opponent.
        assert view(1-i) == other
        if city:
            assert (result["x"], result["y"]) == (city["x"], city["y"])
            assert result["diplomat"] == bool(mode) and result["state"].endswith("TRAVELLING")
        else:
            assert result["state"].endswith("UNASSIGNED")

    states = set()
    for turn in range(11):
        if turn == 0:
            assert not games[0].send("duel view science steal 1")
            assign(0, "home", 0)
            assert not games[0].send("duel view agent home 0 8192")  # Already assigned here.
            assign(1, "home", 1)
        elif turn == 1:
            assert all(view(i)["agents"][0]["state"].endswith("COUNTER_INTEL") for i in (0, 1))
            assign(1, "recall", -1)
            assign(1, "diplomat", 0)
            assign(0, "spy", 1)
        elif turn == 2:
            assert view(1)["agents"][0]["state"].endswith("MAKING_INTRODUCTIONS")
            assign(1, "recall", -1)
        agent = view(0)["agents"][0]
        states.add(agent["state"])
        print("Turn", turn, agent["state"], agent["progress"], flush=True)
        earned = view(0).get("steals")
        if earned:
            assert earned == 1 and "steals" not in view(1)
            assert {"TXT_KEY_SPY_STATE_SURVEILLANCE", "TXT_KEY_SPY_STATE_GATHERING_INTEL"} <= states
            game = games[0]
            assert game.send("duel view theft") == [1, True, False]
            assert not game.send("duel view can end 0")
            assert not games[1].send("duel view science steal 1")
            assert not game.send("duel view science steal 4")  # Already researched Mining.
            assert game.send("duel view science steal 1") == [turn, 0, -57, 1, 1, 1, 0, 0]
            accept("duel steal 0 1 1 1")
            # The SDK counts to -1 when this was the last technology left to steal.
            assert game.send("duel view theft") in ([0, False, True], [-1, False, True])
            assert not game.send("duel view science steal 1")
            assert all(g.send("duel view grants").count([0, 1, turn]) == 1 for g in games)
        for i, game in enumerate(games):
            for expected in companion(game, i, turn):
                accept(expected)
        shared_opening(turn+1, receipt, report)
        if earned:
            assert all("steals" not in view(i) for i in (0, 1))
            if outage:
                expected = next(n for n, row in enumerate(report["decisions"], 1)
                                if row["receipts"][0]["command"].split()[1] == outage)
                assert all(len(rows) == 1 and rows[0]["joined"] == expected for rows in report["recoveries"])
            print("The SDK awarded Pottery once and both players advanced.", flush=True)
            return
    raise AssertionError("Spy did not complete the mission")


if __name__ == "__main__":
    if len(sys.argv) in (3, 4) and sys.argv[1] == "--prepare":
        print(prepare(Path(sys.argv[2]).resolve(), sys.argv[3:] == ["last"]))
    else:
        play(arguments(__doc__), mission, Agents, assigned=True)
