# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Upgrade one damaged archer from the normal unit panel and check both replacement rosters."""
import json
import os
from pathlib import Path
import sys
import tempfile

from launcher_live import play
from launcher_live_opening import collect
from online import arguments
from peer import Peer
from run import DLL


class Archer(Peer):
    def _launch(self, args, settings):
        with (self.run / "peer.lua").open("a", encoding="utf-8") as f:
            f.write("""
local old = DuelRequest
local archer
function DuelRequest(text, state)
    local p = Players[1]
    if text == "duel view archer" then
        local c = p:GetCapitalCity()
        -- The draft put another warrior inside the capital. Use the forest north of it.
        archer = p:InitUnit(GameInfoTypes.UNIT_ARCHER, c:GetX(), c:GetY()-1)
        assert(archer:GetPlot():GetOwner() == 1)
        archer:SetDamage(23, -1)
        archer:SetLevel(2)
        archer:SetExperience(12)
        archer:SetHasPromotion(GameInfoTypes.PROMOTION_BARRAGE_1, true)
        local target = archer:GetUpgradeUnitType()
        return string.format("[%d,%d,%d,%d]", archer:GetID(), archer:GetPlot():GetPlotIndex(),
            target, archer:UpgradePrice(target))
    elseif text == "duel view construction" then
        Teams[p:GetTeam()]:SetHasTech(GameInfoTypes.TECH_CONSTRUCTION, true, 1, false)
        return "true"
    elseif text == "duel view funds" then
        p:ChangeGold(200)
        return tostring(archer:CanUpgradeRightNow())
    end
    return old(text, state)
end
""")
        super()._launch(args, settings)


def prepare(stage):
    folder = Path(tempfile.mkdtemp(prefix="upgrade-", dir=stage.parent))
    source = stage / "seed/saves/Probe.Civ5Save"
    env = dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server")
    with Archer(stage.parent, DLL, folder / "seed", source, env, "duel") as server:
        for i in (0, 1):
            player = server.send(f"duel view {i}")["player"]
            hand = player["draft"]
            server.duel_order(f"duel draft {i} pick {hand['round']} {2-i} {hand['revision']}", 0, False)
            u = next(u for u in player["units"] if u["type"] == "UNIT_SETTLER")
            server.duel_order(f"duel found {i} {u['id']} {u['x']} {u['y']}", 0, False)
        uid, tile, target, cost = server.send("duel view archer")
        assert cost > 0 and not server.send(f"duel upgrade 1 {uid} {tile} {target} {cost}")
        assert server.send("duel view construction")
        assert not server.send(f"duel upgrade 1 {uid} {tile} {target} {cost}")
        assert server.send("duel view funds")
        before = server.send("duel view 1")
        for seat, plot, item, price in ((0, tile, target, cost), (1, tile+1, target, cost),
                                        (1, tile, target+1, cost), (1, tile, target, cost-1)):
            assert not server.send(f"duel upgrade {seat} {uid} {plot} {item} {price}")
        assert server.send("duel view 1") == before
        (folder / "baseline.json").write_text(json.dumps(server.send("state")))
        server.send("save")
    return folder


class Player(Peer):
    def _launch(self, args, settings):
        ui = Path(args[args.index("--game-dir")+1]) / "Assets/DLC/Expansion2/UI/InGame/WorldView/UnitPanel.lua"
        if os.getenv("CHM_TEST_EUI"):
            ui = Path(os.environ["CHM_TEST_EUI"]) / "UnitPanel/UnitPanel.lua"
        source = ui.read_text(encoding="utf-8-sig")
        start = source.index("function OnUnitActionClicked(")
        callback = source[start:source.index("\nend", start)+4]
        with (self.run / "peer.lua").open("a", encoding="utf-8") as f:
            f.write("""
do
local old, changes = DuelRequest, {}
GameEvents.UnitUpgraded.Add(function(owner, before, after, ruin)
    changes[#changes+1] = string.format("[%d,%d,%d,%s]", owner, before, after, tostring(ruin))
end)
function DuelRequest(text, state)
    if text == "duel view replacements" then return "[" .. table.concat(changes, ",") .. "]" end
    local action, id = text:match("^duel view upgrade (%a+) (%d+)$")
    if not id then return old(text, state) end
    local g_activePlayer = Players[Game.GetActivePlayer()]
    local unit = Players[1]:GetUnitByID(tonumber(id))
    if action == "check" then
        return string.format("[%d,%s]", unit:GetLevel(), tostring(unit:IsHasPromotion(GameInfoTypes.PROMOTION_BARRAGE_1)))
    end
    assert(ProbeSelect(tonumber(id)))
    local bOkayToProcess = true
    local """ + callback + """
    for index, info in pairs(GameInfoActions) do
        if info.Type == "COMMAND_UPGRADE" then
            local target = unit:GetUpgradeUnitType()
            local price = unit:UpgradePrice(target)
            OnUnitActionClicked(index)
            return string.format('{"target":%d,"cost":%d,"tile":%d,"sent":%d,"order":[%s]}',
                target, price, unit:GetPlot():GetPlotIndex(), ProbeNativeSends(),
                table.concat({Game.ChmProbeOrder(Game.GetActivePlayer())}, ","))
        end
    end
    error("Missing upgrade button")
end
end
""")
        super()._launch(args, settings)


def upgrade(games, receipt, report, outage):
    game = games[1]
    before = game.send("duel view 1")
    other = games[0].send("duel view 0")
    units = before["player"]["units"]
    actor = next(u for u in units if u["type"] == "UNIT_ARCHER")
    uid = actor["id"]
    click = game.send(f"duel view upgrade click {uid}")
    tile, target, price = (click[key] for key in ("tile", "target", "cost"))
    assert not click["sent"] and click["order"] == [0, 1, -31, uid, tile, target, price, 0], click
    assert collect(receipt, report) == f"duel upgrade 1 {uid} {tile} {target} {price}"
    if outage == "upgrade":
        assert all(len(events) == 1 and events[0]["joined"] == 1 for events in report["recoveries"])
    after = game.send("duel view 1")
    seen = games[0].send("duel view 0")
    assert seen.pop("whole") != other.pop("whole")  # The only part of this report that covers the other player's units
    assert seen == other, {k: (other.get(k), seen.get(k)) for k in {*seen, *other} if seen.get(k) != other.get(k)}
    assert after["gold100"] == before["gold100"] - price * 100
    current = after["player"]["units"]
    new = next(u for u in current if u["type"] == "UNIT_COMPOSITE_BOWMAN")
    assert uid != new["id"] and new["moves"] == 0
    assert [u for u in current if u != new] == [u for u in units if u != actor]
    assert all(new[k] == actor[k] for k in ("owner", "x", "y", "hp", "xp"))
    for observer in games:
        assert observer.send("duel view replacements") == [[1, uid, new["id"], False]]
        assert observer.send(f"duel view upgrade check {new['id']}") == [2, True]
    print("Archer", uid, "became", new["id"], "for", price, "gold with", new["hp"], "HP and", new["xp"], "XP")


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--prepare":
        print(prepare(Path(sys.argv[2]).resolve()))
    else:
        play(arguments(__doc__), upgrade, Player, assigned=True)
