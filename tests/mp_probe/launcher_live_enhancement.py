# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Enhance existing religions without replacing their earlier beliefs."""
import json
from pathlib import Path
import sys
import tempfile

from launcher_live import play, shared_opening
from launcher_live_opening import collect
from launcher_live_religion import Founder
from online import arguments
from peer import Peer
from run import DLL


class Fixture(Peer):
    def _launch(self, args, settings):
        with (self.run / "peer.lua").open("a", encoding="utf8") as script:
            script.write("""
do
local old = DuelRequest
function DuelRequest(text, state)
    local seat = text:match("^duel view prophet ([01])$")
    if not seat then return old(text, state) end
    local p = Players[tonumber(seat)]
    local city = p:GetCapitalCity()
    local unit = p:InitUnit(GameInfoTypes.UNIT_PROPHET, city:GetX(), city:GetY())
    return string.format("[%d,%d,%d,%d,%d]", unit:GetID(), city:Plot():GetPlotIndex(),
        Game.GetAvailableReformationBeliefs()[1], Game.GetAvailableFollowerBeliefs()[1],
        Game.GetAvailableEnhancerBeliefs()[1])
end
end
""")
        super()._launch(args, settings)


def prepare(stage):
    # Start from launcher_live_reformation's two existing religions.
    folder = Path(tempfile.mkdtemp(prefix="enhance-", dir=stage.parent))
    env = dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server")
    with Fixture(stage.parent, DLL, folder / "seed", stage / "seed/saves/Probe.Civ5Save", env, "duel") as server:
        for i in (0, 1):
            uid, tile, belief, follower, enhancer = server.send(f"duel view prophet {i}")
            server.duel_order(f"duel policy {i} policy 22", 0, False)
            server.duel_order(f"duel reformation {i} {belief} 100", 0, False)
            assert not server.send(f"duel prophet {i} {uid} {tile}")
            assert not server.send(f"duel enhance {i} {i+1} {tile} {follower} {enhancer} 100")
        (folder / "baseline.json").write_text(json.dumps(server.send("state")))
        server.send("save")

        # A second Prophet cannot be consumed for the same pending choice.
        spare = server.send("duel view prophet 1")[0]
        server.duel_order(f"duel prophet 1 {uid} {tile} enhance", 0, False)
        server.send("duel state")
        before = server.send("duel view 1")
        assert not server.send(f"duel prophet 1 {spare} {tile} enhance")
        for religion, city, first, last in ((1, tile, follower, enhancer), (2, tile+1, follower, enhancer),
                                            (2, tile, enhancer, follower), (2, tile, follower, follower)):
            assert not server.send(f"duel enhance 1 {religion} {city} {first} {last} 100")
        assert server.send("duel view 1") == before
        server.duel_order(f"duel enhance 1 2 {tile} {follower} {enhancer} 100", 0, False)
        assert not server.send(f"duel prophet 1 {spare} {tile} enhance")
    return folder


def exercise(games, receipt, report, outage):
    religions = []
    for i, game in enumerate(games):
        view = game.send(f"duel view {i}")
        religions.append(view["religion"])
        tile = view["religion"]["holy"]
        uid, = [u["id"] for u in view["player"]["units"] if u["type"] == "UNIT_PROPHET"]
        click = game.send(f"duel view posture {uid} MISSION_ENHANCE_RELIGION")
        assert click == dict(sent=0, order=[0, i, -39, 0, uid, tile, 0, 0]), click
        report["clicks"].append(click)
        assert collect(receipt, report) == f"duel prophet {i} {uid} {tile} enhance"
        view = game.send(f"duel view {i}")
        assert view["enhancing"] == tile and view["religion"] == religions[i]
        assert not game.send(f"duel view can end {i}")
        assert not any(u["type"] == "UNIT_PROPHET" for u in view["player"]["units"])

    # Seat 1's popup was already open when seat 0 took these choices.
    first, last = games[1].send("duel view enhance options")
    for i, game in enumerate(games):
        if i:
            assert game.send(f"duel view enhance {first} {last}")
            assert receipt(1) == dict(refused="choice", turn=0, settled=3)
            assert not game.send("duel view can end 1")
            assert game.send("duel view 1")["religion"] == religions[1]
            first, last = game.send("duel view enhance options")
        tile = religions[i]["holy"]
        click = game.send(f"duel view enhance {first} {last}")
        assert click == [0, i, -39, i+1, tile, first, last, 0], click
        report["clicks"].append(click)
        assert collect(receipt, report).split()[:-1] == ["duel", "enhance", str(i), str(i+1),
                                                        str(tile), str(first), str(last)]
        religions[i]["beliefs"].extend([first, last])
        after = game.send(f"duel view {i}")
        assert "enhancing" not in after and after["religion"] == religions[i]
        assert game.send(f"duel view can end {i}")
        print("Seat", i, "enhanced", after["religion"], flush=True)
    if outage == "enhance":
        assert all(len(events) == 1 and events[0]["joined"] == 3 for events in report["recoveries"])
    for i, game in enumerate(games):
        assert game.send("duel view endnow") == [1, 0, i, 13]
        assert collect(receipt, report) == f"duel complete {i}"
    shared_opening(1, receipt, report)
    for i, game in enumerate(games):
        assert game.send(f"duel view {i}")["religion"] == religions[i]


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--prepare":
        print(prepare(Path(sys.argv[2]).resolve()))
    else:
        play(arguments(__doc__), exercise, Founder, assigned=True)
