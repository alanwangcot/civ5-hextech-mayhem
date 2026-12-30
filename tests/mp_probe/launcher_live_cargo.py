# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Move a Cargo Ship to a second port, start a sea route and rejoin."""
import json
from pathlib import Path
import sys
import tempfile

from launcher_live import Network, play, shared_opening
from launcher_live_opening import collect
from launcher_live_trade import Player
from online import arguments
from peer import Peer
from run import DLL


class Coast(Peer):
    def _launch(self, args, settings):
        with (self.run / "peer.lua").open("a", encoding="utf8") as script:
            script.write("""
local old = DuelRequest
function DuelRequest(text, state)
    local i, x, y = text:match("^duel view settler ([01]) (%d+) (%d+)$")
    if i then
        local p = Players[tonumber(i)]
        assert(p:CanFound(tonumber(x), tonumber(y)))
        local settler = p:InitUnit(GameInfoTypes.UNIT_SETTLER, tonumber(x), tonumber(y))
        return string.format("[%d,%d]", settler:GetID(), GameInfoTypes.UNIT_SCOUT)
    end
    if text ~= "duel view ship" then return old(text, state) end
    -- The paired map has an ocean between Carthage and Rome. Leave its terrain intact.
    local p, team = Players[0], Teams[0]
    team:SetHasTech(GameInfoTypes.TECH_SAILING, true, 0, false)
    team:SetHasTech(GameInfoTypes.TECH_ASTRONOMY, true, 0, false)
    team:Meet(1, true)
    for x = 17, 26 do for y = 6, 10 do Map.GetPlot(x, y):SetRevealed(0, true) end end
    local cap = p:GetCapitalCity()
    assert(cap:CanTrain(GameInfoTypes.UNIT_CARGO_SHIP))
    local ship = p:InitUnit(GameInfoTypes.UNIT_CARGO_SHIP, cap:GetX(), cap:GetY())
    return tostring(ship:GetID())
end
""")
        super()._launch(args, settings)


def prepare(stage):
    folder = Path(tempfile.mkdtemp(prefix="cargo-", dir=stage.parent))
    env = dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server")
    with Coast(stage.parent, DLL, folder / "seed", stage / "seed/saves/Probe.Civ5Save", env, "duel") as server:
        for i in (0, 1):
            hand = server.send(f"duel view {i}")["player"]["draft"]
            server.duel_order(f"duel draft {i} pick {hand['round']} {2-i} {hand['revision']}", 0, False)
        server.duel_order("duel prepare", 0, False)
        for i, x, y in ((0, 17, 8), (0, 12, 9), (1, 26, 8)):
            settler, scout = server.send(f"duel view settler {i} {x} {y}")
            server.duel_order(f"duel found {i} {settler} {x} {y}", 0, False)
            city = server.send(f"duel view {i}")["otherCities"][-1]["id"]
            server.duel_order(f"duel produce {i} {city} train {scout}", 0, False)
        uid = server.send("duel view ship")
        before = server.send("duel view 0")
        # Wrong seat, stale origin, same city, inland city and rival port.
        for i, origin, target in ((1, 328, 337), (0, 337, 328), (0, 328, 328), (0, 328, 372), (0, 328, 346)):
            assert not server.send(f"duel traderoute {i} {uid} {origin} {target} -1")
        assert server.send("duel view 0") == before
        (folder / "baseline.json").write_text(json.dumps(server.send("state")))
        server.send("save")
        server.duel_order(f"duel traderoute 0 {uid} 328 337 -1", 0, False)
        assert not server.send(f"duel traderoute 0 {uid} 328 337 -1")
        assert not server.send(f"duel traderoute 0 {uid} 337 346 0")  # Moves already spent.
    return folder


def ship(view):
    unit, = [u for u in view["player"]["units"] if u["type"] == "UNIT_CARGO_SHIP"]
    return unit


def cargo(games, receipt, report, outage):
    def end(turn):
        for i, game in enumerate(games):
            if turn:
                warrior, = [u for u in game.send(f"duel view {i}")["player"]["units"] if u["type"] == "UNIT_WARRIOR"]
                assert game.send(f"duel view action {warrior['id']} 4")["order"]
                assert collect(receipt, report).startswith(f"duel skip {i} {warrior['id']} ")
            click = game.send("turngate click")
            assert click["held"] == [turn + 1, turn, i, 13], click
            assert collect(receipt, report) == f"duel complete {i}"
        shared_opening(turn + 1, receipt, report)

    player = games[0]
    uid = ship(player.send("duel view 0"))["id"]
    click = player.send(f"duel view send home {uid}")
    assert not click["sent"] and click["order"] == [0, 0, -34, uid, 328, 337, -1, 0], click
    assert collect(receipt, report) == f"duel traderoute 0 {uid} 328 337 -1"
    view = player.send("duel view 0")
    moved = ship(view)
    assert (moved["id"], moved["x"], moved["y"], moved["moves"]) == (uid, 17, 8, 0)
    assert not view["routes"] and not player.send("duel view cargo income 337")
    end(0)
    click = player.send(f"duel view send cargo {uid}")
    assert not click["sent"] and click["order"] == [1, 0, -34, uid, 337, 346, 0, 0], click
    assert collect(receipt, report) == f"duel traderoute 0 {uid} 337 346 0"
    view = player.send("duel view 0")
    route, = view["routes"]
    assert route[:4] == [337, 346, 1, 0] and route[4] > 0 and ship(view)["id"] != uid
    assert route[5:] == [click["gold"], click["science"], 0, 0]
    assert route[5] == player.send("duel view cargo income 337") > 0
    assert not player.send("duel view caravan income") and not games[1].send("duel view 1")["routes"]
    expected = view["gold100"] + player.send("duel view cargo net")
    end(1)
    paid = player.send("duel view 0")
    later, = paid["routes"]
    assert paid["gold100"] == expected, (paid["gold100"], expected)
    assert later[:4] == route[:4] and later[4] == route[4] - 1
    return paid


def test(args):
    saved = []
    play(args, lambda *a: saved.append(cargo(*a)), Player, assigned=True)
    stage = args.stage.resolve()
    with tempfile.TemporaryDirectory(dir=stage, prefix="return-") as tmp, Network(args, stage, Path(tmp), 0, True) as link:
        info = link.event()
        assert info["next"] == 9 and info["turn"] == 2
        with Player(stage.parent, DLL, Path(tmp) / "game", Path(tmp) / "Match.Civ5Save",
                    dict(CHM_TEST_LIVE_FRAMES="1"), "duel") as game:
            link.bind(game)
            view = game.send("duel view 0")
            assert view == saved[0] and link.event()["joined"] == 8
            assert game.send("duel view cargo income 337") == view["routes"][0][5]
            print("The returning ship still has one sea route from the new port", view["routes"][0], flush=True)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--prepare":
        print(prepare(Path(sys.argv[2]).resolve()))
    else:
        test(arguments(__doc__))
