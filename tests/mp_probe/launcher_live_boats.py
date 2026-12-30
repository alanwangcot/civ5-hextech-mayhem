# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Improve the Quick Duel map's fish and offshore oil through the stock and EUI panels."""
import json
from pathlib import Path
import sys
import tempfile

from launcher_live import Network, play, shared_opening
from launcher_live_cargo import Coast
from launcher_live_opening import collect
from launcher_live_turns import Player
from online import arguments
from run import DLL


class Fleet(Coast):
    def _launch(self, args, settings):
        with (self.run / "peer.lua").open("a", encoding="utf8") as script:
            script.write("""
local old = DuelRequest
function DuelRequest(text, state)
    if text == "duel view sailors" then
        for i = 0, 1 do Teams[i]:SetHasTech(GameInfoTypes.TECH_SAILING, true, i, false) end
        Players[1]:ChangeGold(500)
        Teams[1]:SetHasTech(GameInfoTypes.TECH_ASTRONOMY, true, 1, false)
        Teams[1]:SetHasTech(GameInfoTypes.TECH_BIOLOGY, true, 1, false)
        return "true"
    end
    if text == "duel view refrigeration" then
        Teams[1]:SetHasTech(GameInfoTypes.TECH_REFRIGERATION, true, 1, false)
        return "true"
    end
    local x = tonumber(text:match("^duel view cost (%d+)$"))
    if x then
        local city = Map.GetPlot(17, 8):GetPlotCity()
        assert(city:CanBuyPlotAt(x, 8, true))
        return tostring(city:GetBuyPlotCost(x, 8))
    end
    local i, type, tile = text:match("^duel view vessel ([01]) (%u+) (%d+)$")
    if i then
        local plot = Map.GetPlotByIndex(tonumber(tile))
        local p = Players[tonumber(i)]
        local unit = p:InitUnit(type == "WORK" and GameInfoTypes.UNIT_WORKBOAT or GameInfoTypes.UNIT_CARGO_SHIP,
            plot:GetX(), plot:GetY())
        return tostring(unit:GetID())
    end
    return old(text, state)
end
""")
        super()._launch(args, settings)


def prepare(stage):
    folder = Path(tempfile.mkdtemp(prefix="boats-", dir=stage.parent))
    env = dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server")
    with Fleet(stage.parent, DLL, folder / "seed", stage / "seed/saves/Probe.Civ5Save", env, "duel") as server:
        for i in (0, 1):
            hand = server.send(f"duel view {i}")["player"]["draft"]
            server.duel_order(f"duel draft {i} pick {hand['round']} {2-i} {hand['revision']}", 0, False)
        server.duel_order("duel prepare", 0, False)
        for i, x, y in ((0, 7, 4), (1, 17, 8)):
            uid, scout = server.send(f"duel view settler {i} {x} {y}")
            server.duel_order(f"duel found {i} {uid} {x} {y}", 0, False)
            city = server.send(f"duel view {i}")["otherCities"][0]["id"]
            server.duel_order(f"duel produce {i} {city} train {scout}", 0, False)
        assert server.send("duel view sailors")
        for x in (19, 20):
            cost = server.send(f"duel view cost {x}")
            server.duel_order(f"duel plot 1 {city} {x} 8 {cost} 100", 0, False)
        fish = server.send("duel view vessel 0 WORK 127")
        oil = server.send("duel view vessel 1 WORK 340")
        assert not server.send(f"duel build 1 {oil} 11 20 8")  # Refrigeration still locked.
        assert server.send("duel view refrigeration")
        (folder / "baseline.json").write_text(json.dumps(server.send("state")))
        server.send("save")

        # Only the disposable verifier gets extra vessels on the original fish and in port.
        cargo = server.send("duel view vessel 0 CARGO 127")
        port = server.send("duel view vessel 0 WORK 167")
        spare = server.send("duel view vessel 0 WORK 127")
        before = server.send("duel view 0")
        for i, uid, build, x, y in ((0, cargo, 12, 7, 3), (0, port, 12, 7, 4), (0, fish, 34, 7, 3),
                                    (0, fish, 12, 7, 4), (1, fish, 12, 7, 3), (1, oil, 12, 20, 8)):
            assert not server.send(f"duel build {i} {uid} {build} {x} {y}")
        assert server.send("duel view 0") == before
        server.duel_order(f"duel build 0 {fish} 12 7 3", 0, False)
        server.send("duel state")
        settled = server.send("duel view 0")
        assert settled["terrain"]["127"][5:] == [11, 1]
        for uid in (fish, spare):
            assert not server.send(f"duel build 0 {uid} 12 7 3")
        assert server.send("duel view 0") == settled
    return folder


def build(games, receipt, report, outage):
    # The existing fish and offshore deposit are on opposite halves of the paired map.
    for i, x, y, tile, build_id, improvement, resource, copies in (
            (0, 7, 3, "127", 12, 9, 11, 1), (1, 20, 8, "340", 11, 13, 3, 4)):
        game = games[i]
        before = game.send(f"duel view {i}")
        assert before["terrain"][tile][1:] == [-1, 0, -1, 0, resource, 0]
        crew = before["player"]["units"]
        boat, = [u for u in crew if u["type"] == "UNIT_WORKBOAT"]
        uid = boat["id"]
        click = game.send(f"duel view improve {uid} {build_id}")
        assert click == dict(sent=0, order=[0, i, uid, 33, x, y, build_id, 0]), click
        assert collect(receipt, report) == f"duel build {i} {uid} {build_id} {x} {y}"
        after = game.send(f"duel view {i}")
        assert after["player"]["units"] == [u for u in crew if u != boat]
        assert after["terrain"][tile][1:] == [improvement, 0, -1, 0, resource, copies]
    for i, game in enumerate(games):
        assert game.send("turngate click")["held"] == [1, 0, i, 13]
        assert collect(receipt, report) == f"duel complete {i}"
    shared_opening(1, receipt, report)


def test(args):
    play(args, build, Player, assigned=True)
    stage = args.stage.resolve()
    run, = stage.glob("live-games-*")
    saved = json.loads((run / "results.json").read_bytes())["views"]
    for i, tile in enumerate(("127", "340")):
        with tempfile.TemporaryDirectory(dir=stage) as tmp, Network(args, stage, Path(tmp), i, True) as link:
            info = link.event()
            assert info["next"] == 5 and info["turn"] == 1
            with Player(stage.parent, DLL, Path(tmp) / str(i), Path(tmp) / "Match.Civ5Save",
                        dict(CHM_TEST_LIVE_FRAMES="1"), "duel") as game:
                link.bind(game)
                view = game.send(f"duel view {i}")
                assert view == saved[i] and link.event()["joined"] == 4
                assert not any(u["type"] == "UNIT_WORKBOAT" for u in view["player"]["units"])
                assert view["terrain"][tile][1:] == ([9, 0, -1, 0, 11, 1] if i == 0 else [13, 0, -1, 0, 3, 4])
                print("Returned to tile", tile, view["terrain"][tile], flush=True)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--prepare":
        print(prepare(Path(sys.argv[2]).resolve()))
    else:
        test(arguments(__doc__))
