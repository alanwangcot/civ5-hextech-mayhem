# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Both donors cross the protection lock, withdraw, pledge again and rejoin."""
import json
import os
from pathlib import Path
import sys
import tempfile

from launcher_live import Network, play, shared_opening
from launcher_live_opening import collect
from launcher_live_tribute import Tribute
from launcher_live_turns import Player
from online import arguments
from run import DLL


class Protector(Tribute, Player):
    def _launch(self, args, settings):
        game = Path(args[args.index("--game-dir")+1])
        if self.run.name == "1" and os.getenv("CHM_TEST_EUI"):
            src = (Path(os.environ["CHM_TEST_EUI"]) / "CityStatePopup/CityStateDiploPopup.lua").read_bytes()
            start = src.index(b"Controls.PledgeButton:RegisterCallback")
            end = src.index(b"\nend)", src.index(b"Controls.RevokePledgeButton:RegisterCallback", start))+5
            buttons = src[start:end].decode("ascii")
        else:
            src = (game / "Assets/DLC/Expansion2/UI/InGame/Popups/CityStateDiploPopup.lua").read_text(encoding="utf-8-sig")
            buttons = src[src.index("function OnPledgeButtonClicked"):src.index("function OnBuyoutButtonClicked")]
        with (self.run / "peer.lua").open("a", encoding="utf8") as script:
            script.write("""
do
    local g_iMinorCivID, g_minorCivID, gk_mode = nil, nil, true
    local Mouse, Controls = {eLClick=1}, {}
    for _, name in ipairs({"PledgeButton","RevokePledgeButton"}) do
        Controls[name] = {RegisterCallback=function(self, _, handler) self.click=handler end}
    end
    local function AutoClosePopup() end
""" + buttons + """
    local old = DuelRequest
    function DuelRequest(text, state)
        if text == "duel view ninth" then Game.SetGameTurn(9); return "true" end
        local id, action = text:match("^duel view protect (%d+) (%a+)$")
        if id then
            g_iMinorCivID, g_minorCivID = tonumber(id), tonumber(id)
            Controls[action.."Button"].click()
            return "[" .. table.concat({Game.ChmProbeOrder(Game.GetActivePlayer())}, ",") .. "]"
        end
        return old(text, state)
    end
end
""")
        super()._launch(args, settings)


def prepare(stage):
    folder = Path(tempfile.mkdtemp(prefix="pledge-", dir=stage.parent))
    with Protector(stage.parent, DLL, folder / "seed", stage / "seed/saves/Probe.Civ5Save",
                   dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server"), "duel") as game:
        for i in (0, 1):
            hand = game.send(f"duel view {i}")["player"]["draft"]
            game.duel_order(f"duel draft {i} pick {hand['round']} {2-i} {hand['revision']}", 0, False)
        game.duel_order("duel prepare", 0, False)
        minor, team, _ = game.send("duel view settle")
        assert not game.send(f"duel pledge 0 {minor} 1")
        assert game.send(f"duel view minor {minor} meet")
        assert not game.send("duel pledge 0 1 1")
        for i in (0, 1):
            assert not game.send(f"duel pledge {i} {minor} 0")
            game.duel_order(f"duel pledge {i} {minor} 1", 0, False)
            assert not game.send(f"duel pledge {i} {minor} 1")
        # Leave one actual turn until the SDK's ten-turn pledge lock expires.
        assert game.send("duel view ninth")
        assert not game.send(f"duel pledge 0 {minor} 0")
        (folder / "baseline.json").write_text(json.dumps(game.send("state")))
        game.send("save")
    return folder


def exercise(games, receipt, report, outage):
    def row(i):
        return games[i].send(f"duel view {i}")["cityStates"][0]

    minor = row(0)[0]
    for i, game in enumerate(games):
        assert row(i)[8:10] == [0, -1]
        assert not game.send(f"duel view protect {minor} RevokePledge")
        for uid in game.send("duel view needs")["ready"]:
            assert game.send(f"duel view action {uid} 4")["order"]
            assert collect(receipt, report).startswith(f"duel skip {i} {uid} ")
    for i, game in enumerate(games):
        assert game.send("duel view endnow")[1:] == [9, i, 13], game.send("duel view needs")
        assert collect(receipt, report) == f"duel complete {i}"
    shared_opening(10, receipt, report)
    first = len(report["decisions"])+1
    for label, enable in (("RevokePledge", 0), ("Pledge", 1)):
        for i in (1, 0):
            other = row(1-i)[8:10]
            order = games[i].send(f"duel view protect {minor} {label}")
            assert order == [10, i, -68, minor, enable, 0, 0, 0], order
            assert collect(receipt, report) == f"duel pledge {i} {minor} {enable}"
            assert row(i)[8:10] == [10 if enable else -1, -1]
            assert row(1-i)[8:10] == other
            assert not games[i].send(f"duel view protect {minor} {label}")
            print(label, i, row(i))
    if outage == "pledge":
        assert all(len(rows) == 1 and rows[0]["joined"] == first for rows in report["recoveries"])


def test(args):
    stage = args.stage.resolve()
    runs = set(stage.glob("live-games-*"))
    play(args, exercise, Protector, assigned=True, continuing=True)
    run, = set(stage.glob("live-games-*")) - runs
    report = json.loads((run / "results.json").read_bytes())
    for i in (0, 1):
        with tempfile.TemporaryDirectory(dir=stage) as tmp, Network(args, stage, Path(tmp), i, True) as link:
            assert link.event()["next"] == len(report["decisions"])+1
            with Protector(stage.parent, DLL, Path(tmp) / str(i), Path(tmp) / "Match.Civ5Save",
                       dict(CHM_TEST_LIVE_FRAMES="1"), "duel") as game:
                link.bind(game)
                view = game.send(f"duel view {i}")
                assert link.event()["joined"] == len(report["decisions"]) and view == report["views"][i]
                print("Rejoined", i, view["cityStates"])


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--prepare":
        print(prepare(Path(sys.argv[2]).resolve()))
    else:
        test(arguments(__doc__))
