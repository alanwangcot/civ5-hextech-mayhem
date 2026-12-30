# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Buy the same border tile from two cities through the stock and EUI city screens."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import sys
import tempfile

from join_ui import queue_controls
from launcher_live import play
from launcher_live_opening import collect
from link import ms
from online import arguments
from peer import Peer
from run import DLL
from windows import WINDOW, midpoint


class Border(Peer):
    def _launch(self, args, settings):
        # Bring the second settler four hexes from the first on Quick Duel.
        # Both cities are founded using normal in-game orders.
        with (self.run / "peer.lua").open("a", encoding="utf-8") as f:
            f.write("""
local duel = DuelRequest
function DuelRequest(text, state)
    if text == "duel view border" then
        for u in Players[1]:Units() do
            if u:GetUnitType() == GameInfoTypes.UNIT_SETTLER then u:SetXY(12, 8) end
        end
        return "true"
    elseif text == "duel view cost" then
        local prices = {}
        for i = 0, 1 do
            local c = Players[i]:GetCapitalCity()
            assert(c:CanBuyPlotAt(10, 8, true))
            prices[i+1] = c:GetBuyPlotCost(10, 8)
        end
        return "[" .. table.concat(prices, ",") .. "]"
    elseif text == "duel view fund" then
        for i = 0, 1 do Players[i]:ChangeGold(200) end
        return "true"
    end
    return duel(text, state)
end
""")
        super()._launch(args, settings)


def prepare(stage):
    folder = Path(tempfile.mkdtemp(prefix="plot-", dir=stage.parent))
    source = stage / "seed/saves/Probe.Civ5Save"
    env = dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server")
    with Border(stage.parent, DLL, folder / "seed", source, env, "duel") as server:
        assert server.send("duel view border")
        for i in (0, 1):
            player = server.send(f"duel view {i}")["player"]
            hand = player["draft"]
            server.duel_order(f"duel draft {i} pick {hand['round']} {2-i} {hand['revision']}", 0, False)
            unit = next(u for u in player["units"] if u["type"] == "UNIT_SETTLER")
            server.duel_order(f"duel found {i} {unit['id']} {unit['x']} {unit['y']}", 0, False)
        prices = server.send("duel view cost")
        for i, price in enumerate(prices):
            assert server.send(f"duel view {i}")["gold100"] < price * 100
            assert server.send(f"duel plot {i} 8192 10 8 {price} 100") is False
        assert server.send("duel view fund")
        for i, price in enumerate(prices):
            before = server.send(f"duel view {i}")
            for city, x, y, cost in ((8192, 10, 8, price-1), (8193, 10, 8, price),
                                     (8192, 500, 8, price), (8192, 25, 12, price)):
                assert server.send(f"duel plot {i} {city} {x} {y} {cost} 100") is False
            assert server.send(f"duel view {i}") == before
        (folder / "baseline.json").write_text(json.dumps(server.send("state")))
        server.send("save")
    return folder


class Buyer(Peer):
    def _launch(self, args, settings):
        eui = Path(os.environ["CHM_TEST_EUI"]) if self.run.name == "1" and os.getenv("CHM_TEST_EUI") else None
        game = Path(args[args.index("--game-dir")+1])
        source = queue_controls(game, eui).decode("utf-8-sig", errors="replace").replace("\r\n", "\n")
        start = source.index("function BuyPlotAnchorButtonClicked(")
        callback = source[start:source.index("\nend\n", start)+5]
        with (self.run / "peer.lua").open("a", encoding="utf-8") as f:
            f.write("""
do
local selected
local function GetSelectedModifiableCity() return selected end
local UI = {GetHeadSelectedCity=GetSelectedModifiableCity}
local Network, Events = {}, {AudioPlay2DSound=function() end}
local BuyPlotAnchorButtonClicked
""" + callback + """
local duel = DuelRequest
function DuelRequest(text, state)
    local owner, index = text:match("^duel view tile ([01]) (%d+)$")
    local seat = Game.GetActivePlayer()
    if owner then
        selected = Players[tonumber(owner)]:GetCapitalCity()
        BuyPlotAnchorButtonClicked(tonumber(index))
        return "[" .. table.concat({Game.ChmProbeOrder(seat)}, ",") .. "]"
    end
    if text ~= "duel view tiles" then return duel(text, state) end
    local c, choices = Players[seat]:GetCapitalCity(), {}
    for i = 1, c:GetNumCityPlots()-1 do
        local p = c:GetCityIndexPlot(i)
        if p and c:CanBuyPlotAt(p:GetX(), p:GetY(), false) then
            choices[#choices+1] = string.format("[%d,%d,%d,%d]", i, p:GetX(), p:GetY(), c:GetBuyPlotCost(p:GetX(), p:GetY()))
        end
    end
    local tile = Map.GetPlot(10, 8)
    return string.format('{"choices":[%s],"owner":%d,"city":%d}', table.concat(choices, ","),
        tile:GetOwner(), tile:GetCityPurchaseID())
end
end
""")
        super()._launch(args, settings)


def contest(games, receipt, report, outage):
    offers = [g.send("duel view tiles") for g in games]
    targets = [next(t for t in offer["choices"] if t[1:3] == [10, 8]) for offer in offers]
    before = [g.send(f"duel view {i}") for i, g in enumerate(games)]
    for i, g in enumerate(games):
        assert offers[i]["owner"] == -1
        assert not g.send(f"duel view tile {1-i} {targets[1-i][0]}")
    deadline = sum(r["deadline"] for r in report["openings"][0]) / 2
    deadline += max(10, int((ms() - deadline) / WINDOW) + 8) * WINDOW

    # EUI marks its price, so that its city chooses its tiles again.
    def price(i, cost):
        return ~cost if i == 1 and os.getenv("CHM_TEST_EUI") else cost

    def click(i):
        index, x, y, cost = targets[i]
        pending = games[i].send(f"at {deadline:.4f} duel view tile {i} {index}")
        assert pending == [0, i, -29, before[i]["city"]["id"], x, y, price(i, cost), 0], pending
        return pending

    with ThreadPoolExecutor(2) as pool:
        report["clicks"] = list(pool.map(click, (0, 1)))
    clicks = [g.send("duel view timing")["selection"][6] for g in games]
    command = collect(receipt, report).removesuffix(" fill").split()
    winner = int(command[2])
    loser = 1 - winner
    for clicked, opened in zip(clicks, report["openings"][0]):
        assert midpoint(clicked + opened["server"] - opened["deadline"]) == int(command[-1]), clicks
    assert command[:2] == ["duel", "plot"]
    assert list(map(int, command[2:-1])) == [winner, before[winner]["city"]["id"], *targets[winner][1:]]
    assert receipt(loser) == dict(refused="choice", turn=0, settled=1)

    after = [g.send(f"duel view {i}") for i, g in enumerate(games)]
    for i, g in enumerate(games):
        tile = g.send("duel view tiles")
        assert (tile["owner"], tile["city"]) == (winner, before[winner]["city"]["id"]), tile
        assert targets[i] not in tile["choices"]
        assert (targets[i][0] in after[i]["city"]["land"]) == (i == winner)
        assert after[i]["plotsBought"] == before[i]["plotsBought"] + (i == winner)
        cost = targets[i][3] if i == winner else 0
        assert after[i]["gold100"] == before[i]["gold100"] - cost * 100
        assert not g.send(f"duel view tile {i} {targets[i][0]}")
    print("Tile (10, 8) went to", winner, "balances", [v["gold100"]/100 for v in after])
    game = games[loser]
    index, x, y, cost = game.send("duel view tiles")["choices"][0]
    assert game.send(f"duel view tile {loser} {index}")
    assert collect(receipt, report).startswith(f"duel plot {loser} {before[loser]['city']['id']} {x} {y} {cost} ")
    retry = game.send(f"duel view {loser}")
    assert retry["gold100"] == before[loser]["gold100"] - cost * 100
    assert index in retry["city"]["land"] and retry["plotsBought"] == 1


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--prepare":
        print(prepare(Path(sys.argv[2]).resolve()))
    else:
        play(arguments(__doc__), contest, Buyer, assigned=True)
