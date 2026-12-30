# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Adopt Reformation in-game and choose a belief in the BNW popup."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys
import tempfile

from launcher_live import play, shared_opening
from launcher_live_opening import collect
from launcher_live_pantheon import BeliefClient
from launcher_live_turns import Player
from link import ms
from online import arguments
from peer import Peer
from run import DLL
from windows import WINDOW, midpoint


class Fixture(Peer):
    def _launch(self, args, settings):
        with (self.run / "peer.lua").open("a", encoding="utf8") as script:
            script.write("""
do
local old = DuelRequest
function DuelRequest(text, state)
    local seat = text:match("^duel view beliefs ([01])$")
    if seat then
        local p = Players[tonumber(seat)]
        local selected = {}
        if not p:HasCreatedPantheon() then selected[1] = Game.GetAvailablePantheonBeliefs()[1] end
        selected[#selected+1] = Game.GetAvailableFounderBeliefs()[1]
        selected[#selected+1] = Game.GetAvailableFollowerBeliefs()[1]
        if p:IsTraitBonusReligiousBelief() then
            for _, belief in ipairs(Game.GetAvailableBonusBeliefs()) do
                if belief ~= selected[1] and belief ~= selected[2] and belief ~= selected[3] then
                    selected[#selected+1] = belief
                    break
                end
            end
        end
        return string.format("[%d,%s]", p:GetCapitalCity():Plot():GetPlotIndex(), table.concat(selected, ","))
    end
    seat = text:match("^duel view culture ([01])$")
    if seat then
        local p = Players[tonumber(seat)]
        p:SetJONSCulture(p:GetNextPolicyCost())
        return tostring(Game.GetAvailableReformationBeliefs()[1])
    end
    return old(text, state)
end
end
""")
        super()._launch(args, settings)


def found(server, seat):
    view = server.send(f"duel view {seat}")
    uid, = [u["id"] for u in view["player"]["units"] if u["type"] == "UNIT_PROPHET"]
    tile, *beliefs = server.send(f"duel view beliefs {seat}")
    server.duel_order(f"duel prophet {seat} {uid} {tile}", 0, False)
    server.send("duel state")
    first, last = [sum((b+1) << (16*i) for i, b in enumerate(beliefs[j:j+2])) for j in (0, 2)]
    server.duel_order(f"duel religion {seat} {seat+1} {tile} {first} {last} 100", 0, False)


def prepare(stage):
    # Start with the two Great Prophets prepared by launcher_live_religion.
    folder = Path(tempfile.mkdtemp(prefix="reform-", dir=stage.parent))
    env = dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server")
    with Fixture(stage.parent, DLL, folder / "seed", stage / "seed/saves/Probe.Civ5Save", env, "duel") as server:
        for seat in (0, 1):
            found(server, seat)
            # Piety, Organized Religion, Religious Tolerance.
            for choice in ("branch 3", "policy 19", "policy 23"):
                server.send(f"duel view culture {seat}")
                server.duel_order(f"duel policy {seat} {choice}", 0, False)
            belief = server.send(f"duel view culture {seat}")
            assert not server.send(f"duel reformation {seat} {belief} 100")
            assert server.send(f"duel view can end {seat}")
        (folder / "baseline.json").write_text(json.dumps(server.send("state")))
        server.send("save")
        server.duel_order("duel policy 0 policy 22", 0, False)
        assert not server.send("duel view can end 0")
        assert not server.send(f"duel pantheon 0 {belief} 100")
        assert not server.send("duel reformation 0 1 100")
        server.duel_order(f"duel reformation 0 {belief} 100", 0, False)
        assert not server.send(f"duel reformation 0 {belief+1} 100")
        assert server.send("duel view can end 0")
    return folder


class Reformer(BeliefClient, Player):
    """Exercise the policy and belief popups in the same assigned game."""


def exercise(games, receipt, report, outage):
    before = [game.send(f"duel view {i}")["religion"] for i, game in enumerate(games)]
    belief, other = games[0].send("duel view reform")["available"][:2]
    faith = []
    for i, game in enumerate(games):
        assert not game.send(f"duel view reform {belief}")["pending"]
        assert 22 in game.send(f"duel view civic {i}")["options"]
        assert game.send("duel view choose policy 22") == [0, i, -14, 1, 22, 0, 0, 0]
        assert collect(receipt, report) == f"duel policy {i} policy 22"
        assert not game.send(f"duel view can end {i}")
        faith.append(game.send("duel view reform")["faith"])

    deadline = sum(r["deadline"] for r in report["openings"][0]) / 2
    deadline += max(10, int((ms() - deadline) / WINDOW) + 8) * WINDOW

    def confirm(i):
        selected = games[i].send(f"at {deadline:.4f} duel view reform {belief}")
        assert selected["blocked"] and selected["pending"] == [0, i, -27, belief, 1, 0, 0, 0], selected
        return selected

    with ThreadPoolExecutor(2) as pool:
        report["clicks"].extend(pool.map(confirm, (0, 1)))
    clicks = [game.send("duel view timing")["selection"][6] for game in games]
    command = collect(receipt, report).split()
    for clicked, opened in zip(clicks, report["openings"][0]):
        assert midpoint(clicked + opened["server"] - opened["deadline"]) == int(command[-1]), clicks
    winner = int(command[2])
    loser = 1 - winner
    assert command[:4] == ["duel", "reformation", str(winner), str(belief)]
    assert receipt(loser) == dict(refused="choice", turn=0, settled=3)
    assert not games[loser].send(f"duel view can end {loser}")
    assert games[loser].send(f"duel view {loser}")["religion"] == before[loser]
    assert not games[loser].send(f"duel view reform {belief}")["pending"]
    assert games[loser].send(f"duel view reform {other}")["pending"]
    assert collect(receipt, report).split()[:4] == ["duel", "reformation", str(loser), str(other)]
    if outage == "reformation":
        assert all(len(events) == 1 and events[0]["joined"] == 3 for events in report["recoveries"])
    for i, game in enumerate(games):
        view = game.send(f"duel view {i}")
        before[i]["beliefs"].append(belief if i == winner else other)
        assert view["religion"] == before[i] and view["faith"] == faith[i]
        assert game.send(f"duel view can end {i}")
        print("Seat", i, "reformed", view["religion"], "faith", view["faith"], flush=True)
        assert game.send("duel view endnow") == [1, 0, i, 13]
        assert collect(receipt, report) == f"duel complete {i}"
    shared_opening(1, receipt, report)
    for i, game in enumerate(games):
        assert game.send(f"duel view {i}")["religion"] == before[i]


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--prepare":
        print(prepare(Path(sys.argv[2]).resolve()))
    else:
        play(arguments(__doc__), exercise, Reformer, assigned=True)
