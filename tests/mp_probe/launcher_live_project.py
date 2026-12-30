# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Build Apollo through the stock production popup and the city queue in a dedicated duel."""
import json
from pathlib import Path
import sys
import tempfile

from coordinator import local_differences
from launcher_live import play, shared_opening
from launcher_live_opening import collect
from launcher_live_turns import Player
from online import arguments
from peer import Peer
from run import DLL


class Fixture(Peer):
    def _launch(self, args, settings):
        with (self.run / "peer.lua").open("a", encoding="utf-8") as script:
            script.write("""
local prior = DuelRequest
function DuelRequest(text, state)
    local seat = tonumber(text:match("^duel view unlock ([01])$"))
    if not seat then return prior(text, state) end
    local p = Players[seat]
    local city, team = p:GetCapitalCity(), Teams[p:GetTeam()]
    local id = GameInfoTypes.PROJECT_APOLLO_PROGRAM
    local function allowed(project)
        return Game.ChmProbeProductionOrder(seat, city:GetID(), OrderTypes.ORDER_CREATE, project, 0, false)
    end
    assert(not allowed(id))
    team:SetHasTech(GameInfoTypes.TECH_ROCKETRY, true, seat, false)
    assert(city:CanCreate(id) and allowed(id))
    assert(not allowed(GameInfoTypes.PROJECT_SS_BOOSTER) and not allowed(999999))
    city:SetOverflowProduction(city:GetProjectProductionNeeded(id) - 1)
    return tostring(id)
end
""")
        super()._launch(args, settings)


def prepare(stage):
    folder = Path(tempfile.mkdtemp(prefix="project-", dir=stage.parent))
    source = stage / "seed/saves/Probe.Civ5Save"
    with Fixture(stage.parent, DLL, folder / "seed", source,
                 dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server"), "duel") as server:
        for i in (0, 1):
            p = server.send(f"duel view {i}")["player"]
            hand = p["draft"]
            server.duel_order(f"duel draft {i} pick {hand['round']} {2-i} {hand['revision']}", 0, False)
            settler = next(u for u in p["units"] if u["type"] == "UNIT_SETTLER")
            server.duel_order(f"duel found {i} {settler['id']} {settler['x']} {settler['y']}", 0, False)
            server.send(f"duel view unlock {i}")
        (folder / "baseline.json").write_text(json.dumps(server.send("state")))
        server.send("save")
    return folder


def repair(game, receipt, report, city, apollo, scout):
    # The stock popup chose Apollo. Keep a real second order behind it.
    assert game.send(f"duel view append {city} train {scout}")
    assert collect(receipt, report) == f"duel produce 0 {city} train {scout} append"
    before = game.send("duel view 0")
    job = before["city"]
    assert job["project"] == apollo and job["tail"] == [[0, scout]] and job["queue"] == 2
    stored, limit = job["production100"], job["needed"] * 100
    changed = dict(job, production100=stored + 100)
    # A change behind the same project, a different project and completion
    # must all stop the server before it issues a correction.
    for other in (dict(changed, tail=[[0, scout+1]]), dict(changed, project=apollo+1),
                  dict(job, production100=limit)):
        assert local_differences(0, 0, dict(before, city=other), before, True) is None
    # Exercise the DLL's checks too, including a stale queue length, a
    # building-shaped grant and an intervening change to the stored value.
    for item, size, seen, amount in ((apollo+1, 2, stored, 1), (apollo, 1, stored, 1),
                                      (-1, apollo, stored, 1), (apollo, 2, stored+1, 1),
                                      (apollo, 2, stored, limit)):
        rejected = game.send(f"city repair 0 0 {city} {item} {size} {seen} {amount}")
        assert rejected["production100"] == stored
    assert game.send("city fault")["production100"] == changed["production100"]
    check = receipt(0, during=True)
    assert check["correction"] == "city" and check["settled"] == len(report["decisions"]), check
    assert game.send("duel view 0") == before
    assert game.send(f"duel view modify {city} 1 -1")
    assert collect(receipt, report) == f"duel queue 0 {city} 1"
    print("Apollo progress restored", changed["production100"], "to", stored, "with tail", job["tail"], flush=True)


def projects(games, receipt, report, outage):
    for i, game in enumerate(games):
        tech = min(game.send("duel view research"))
        assert game.send(f"duel view science popup {tech}")
        assert collect(receipt, report) == f"duel research {i} {tech}"
        city = game.send(f"duel view {i}")["city"]["id"]
        choices = {r["name"]: r["item"] for r in game.send("duel view production")}
        apollo = choices["PROJECT_APOLLO_PROGRAM"]
        if i:
            scout = choices["UNIT_SCOUT"]
            assert game.send(f"duel view livepopup {city} train {scout}")
            assert collect(receipt, report) == f"duel produce {i} {city} train {scout}"
        mode = "append" if i else "livepopup"
        held = game.send(f"duel view {mode} {city} create {apollo}")
        assert held[:6] == [0, i, -3, 2, city, apollo], held
        assert collect(receipt, report) == f"duel produce {i} {city} create {apollo}" + (" append" if i else "")
        if i:
            assert game.send(f"duel view {i}")["city"]["tail"] == [[2, apollo]]
            assert game.send(f"duel view modify {city} 0 -1")
            assert collect(receipt, report) == f"duel queue {i} {city} 0"
        active = game.send(f"duel view {i}")
        assert active["city"]["project"] == apollo and "projects" not in active
        assert not game.send(f"duel view append {city} create {apollo}")
        assert game.send(f"duel view {i}") == active
        if not i:
            repair(game, receipt, report, city, apollo, choices["UNIT_SCOUT"])
            assert game.send(f"duel view {i}") == active
        for uid in game.send("duel view needs")["ready"]:
            assert game.send(f"duel view action {uid} 4")["order"]
            assert collect(receipt, report).startswith(f"duel skip {i} {uid} ")
    for i, game in enumerate(games):
        assert game.send("duel view endnow") == [1, 0, i, 13], game.send("duel view needs")
        assert collect(receipt, report) == f"duel complete {i}"
    shared_opening(1, receipt, report)
    for i, game in enumerate(games):
        view = game.send(f"duel view {i}")
        assert view["projects"] == {str(apollo): 1} and view["city"]["queue"] == 0
        assert not game.send(f"duel view livepopup {view['city']['id']} create {apollo}")
        corrected = [check["correction"] for check in report["checks"][i] if check["correction"]]
        assert corrected == ([] if i else ["city"]), corrected
        if outage == "production":
            assert len(report["recoveries"][i]) == 1
        print("Seat", i, "completed Apollo once", flush=True)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--prepare":
        print(prepare(Path(sys.argv[2]).resolve()))
    else:
        play(arguments(__doc__), projects, Player, assigned=True)
