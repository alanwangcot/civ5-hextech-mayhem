# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Use a fresh 1750/11750 Quick Duel with Shoshone in seat 0 and Rome in seat 1."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from join_ui import goody_popup
from launcher_live import play
from launcher_live_opening import collect
from online import arguments
from peer import Peer
from run import DLL


class Ruin(Peer):
    def _launch(self, args, settings):
        game = Path(args[args.index("--game-dir")+1])
        popup = goody_popup(game).decode("utf-8-sig")
        submit = popup[popup.index('CommitItems["GoodyHutBonuses"] = function'):popup.index('function DisplayPopup(')]
        with (self.run / "peer.lua").open("a", encoding="utf-8") as script:
            script.write("""
do
    local before, CommitItems = DuelRequest, {}
    local m_PopupInfo, chmPlot = {}
    local Network = {SendGoodyChoice=function() error("Native goody bypass") end}
""" + submit + """
    function DuelRequest(text, state)
        if text == "duel fixture ruin" then
            local p = Map.GetPlot(26, 15)
            assert(not p:IsWater() and not p:IsMountain() and p:GetNumUnits()==0)
            p:SetImprovementType(GameInfoTypes.IMPROVEMENT_GOODY_HUT)
            return tostring(p:IsGoody(-1))
        end
        if text == "duel view reward" then
            local seat, reward = Game.GetActivePlayer(), GameInfoTypes.GOODY_GOLD
            m_PopupInfo.Data2, chmPlot = Game.ChmProbePendingUnitChoice(seat, ButtonPopupTypes.BUTTONPOPUP_CHOOSE_GOODY_HUT_REWARD)
            local u = Players[seat]:GetUnitByID(m_PopupInfo.Data2)
            assert(u and Players[seat]:CanGetGoody(u:GetPlot(), reward, u))
            assert(CommitItems.GoodyHutBonuses({{reward}}, seat))
            return "[" .. table.concat({Game.ChmProbeOrder(seat)}, ",") .. "]"
        end
        return before(text, state)
    end
end
""")
        super()._launch(args, settings)


def enter(games, receipt, report, outage):
    scout, = [u for u in games[0].send("duel view 0")["player"]["units"] if u["type"] == "UNIT_SHOSHONE_PATHFINDER"]
    click = games[0].send(f"duel click {scout['id']} 26 15")
    assert click["order"][2:6] == [scout["id"], 0, 26, 15], click
    assert collect(receipt, report).startswith("duel steps ")
    assert games[0].send("duel view 0")["goody"] == [scout["id"], 626]
    assert "goody" not in games[1].send("duel view 1")
    assert all(len(r) == 1 for r in report["recoveries"])


def claim(games, receipt, report, outage):
    view = games[0].send("duel view 0")
    unit, tile = view["goody"]
    gold = view["player"]["gold"]
    games[0].send("rng fault")
    click = games[0].send("duel view reward")
    assert click == [0, 0, -70, unit, tile, 6, 0, 0], click
    assert collect(receipt, report) == f"duel goody 0 {unit} {tile} 6"
    settled = games[0].send("duel view 0")
    assert "goody" not in settled and settled["player"]["gold"] > gold
    print("One ruin reward after rejoin", gold, "->", settled["player"]["gold"], flush=True)


def test(stage, folder):
    seed = Path("seed/saves/Probe.Civ5Save")
    env = dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server")
    with Ruin(stage.parent, DLL, folder / "seed", stage / seed, env, "duel") as game:
        assert game.send("duel fixture ruin")
        (folder / "baseline.json").write_text(json.dumps(game.send("state")))
        game.send("save")
    subprocess.check_call([sys.executable, "-B", Path(__file__).with_name("local_launcher.py"),
                           "--stage", folder, "--dedicated", Path(__file__).stem],
                          env=dict(os.environ, CHM_TEST_OUTAGE="step"))
    reports = sorted((json.loads(p.read_bytes()) for p in folder.glob("live-games-*/results.json")),
                     key=lambda r: r.get("initialSequence", 0))
    first, second = reports
    with Peer(stage.parent, DLL, folder / "replay", folder / seed, env, "duel") as game:
        game.duel_order(first["decisions"][0]["receipts"][0]["command"], 0, False)
        unit, tile = game.send("duel view 0")["goody"]
        pending = game.send("save")
    with Peer(stage.parent, DLL, folder / "resume", pending, env, "duel") as game:
        assert game.send("duel view 0")["goody"] == [unit, tile]
        assert not game.send(f"duel goody 1 {unit} {tile} 6")
        assert not game.send(f"duel goody 0 {unit} {tile+1} 6")
        assert not game.send(f"duel goody 0 {unit} {tile} 9999")
        assert not game.send(f"duel judge 2 0 0 {unit} 0 26 14 0 0")["accepted"]
        command = second["decisions"][0]["receipts"][0]["command"]
        game.duel_order(command, 0, False)
        assert not game.send(command)
        assert game.send("duel view 0") == second["views"][0]
        print("Pending reward survived save/load. Rejected wrong owner, tile, reward, move and duplicate.")


if __name__ == "__main__":
    if os.getenv("CHM_TEST_LOCAL_PORT_0"):
        args = arguments(__doc__)
        play(args, enter, Ruin, assigned=True)
        play(args, claim, Ruin, assigned=True, continuing=True)
    else:
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--stage", type=Path, required=True)
        stage = parser.parse_args().stage.resolve()
        with TemporaryDirectory(prefix="ruin-choice-", dir=stage.parent) as tmp:
            test(stage, Path(tmp))
