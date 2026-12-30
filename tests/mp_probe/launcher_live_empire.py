# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Play a turn with an empire whose state no longer fits in one network packet.

Prepare it from a two-player stage. The turn closes by itself, so run it with
CHM_MATCH_RULES='{"timer":20,"remakeBefore":15}'.
"""
from contextlib import ExitStack
import json
from pathlib import Path
import sys
import tempfile

from launcher_live_rules import RulesPlayer, Table
from online import arguments
from run import DLL

PACKET = 65507  # Bytes in the largest one
SETUP = """
do
    local old = DuelRequest
    function DuelRequest(text, state)
        if text ~= "duel view empire" then return old(text, state) end
        local player, home = Players[0], Players[0]:GetCapitalCity()
        for tech in GameInfo.Technologies() do Teams[player:GetTeam()]:SetHasTech(tech.ID, true, 0, false, false) end
        local learned, made, towns = {}, 0, 0
        for p in GameInfo.UnitPromotions() do
            if p.Type:match("^PROMOTION_SHOCK_") or p.Type:match("^PROMOTION_DRILL_") or p.Type:match("^PROMOTION_COVER_") or
                p.Type:match("^PROMOTION_BARRAGE_") or p.Type:match("^PROMOTION_ACCURACY_") or p.Type:match("^PROMOTION_TARGETING_") or
                p.Type:match("^PROMOTION_BOMBARDMENT_") then
                learned[#learned+1] = p.ID
            end
        end
        for i = 0, Map.GetNumPlots()-1 do
            local plot = Map.GetPlotByIndex(i)
            local land = not plot:IsWater() and not plot:IsMountain() and not plot:IsCity() and plot:GetNumUnits() == 0
            local far = Map.PlotDistance(plot:GetX(), plot:GetY(), Players[1]:GetCapitalCity():GetX(), Players[1]:GetCapitalCity():GetY())
            if land and far > 5 then
                if towns < 12 and plot:GetX() % 4 == 0 and plot:GetY() % 4 == 0 then
                    local city = player:InitCity(plot:GetX(), plot:GetY())
                    city:SetPopulation(10, true)
                    towns = towns + 1
                else
                    for _, kind in ipairs{"UNIT_INFANTRY", "UNIT_WORKER"} do
                        local unit = made < 400 and player:InitUnit(GameInfoTypes[kind], plot:GetX(), plot:GetY())
                        if unit then
                            made = made + 1
                            if unit:IsCombatUnit() then for _, id in ipairs(learned) do unit:SetHasPromotion(id, true) end end
                        end
                    end
                end
            end
        end
        return string.format("[%d,%d]", towns, made)
    end
end
"""


class Emperor(RulesPlayer):
    def _launch(self, args, settings):
        with (self.run / "peer.lua").open("a", encoding="utf-8") as script:
            script.write(SETUP)
        super()._launch(args, settings)


def prepare(stage):
    folder = Path(tempfile.mkdtemp(prefix="empire-", dir=stage.parent))
    env = dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server")
    with Emperor(stage.parent, DLL, folder / "seed", stage / "seed/saves/Probe.Civ5Save", env, "duel") as game:
        for i in (0, 1):
            view = game.send(f"duel view {i}")["player"]
            hand, settler = view["draft"], next(u for u in view["units"] if u["type"] == "UNIT_SETTLER")
            game.duel_order(f"duel draft {i} pick {hand['round']} {2-i} {hand['revision']}", 0, False)
            game.duel_order(f"duel found {i} {settler['id']} {settler['x']} {settler['y']}", 0, False)
        print("Cities and units", game.send("duel view empire"), flush=True)
        # The first turn has no clock.
        game.duel_order("duel complete 0", 0, False)
        game.duel_order("duel complete 1", 0, True)
        (folder / "baseline.json").write_text(json.dumps(game.send("state")))
        game.send("save")
    return folder


def size(table):
    return len(json.dumps(table.games[0].send("duel view 0"), separators=(",", ":")))


def main():
    args = arguments(__doc__)
    args.stage = args.stage.resolve()
    run = Path(tempfile.mkdtemp(prefix="empire-", dir=args.stage))
    with ExitStack() as stack:
        table = Table(args, stack, run)
        for seat in table.seats:
            table.join(seat)
        table.opening(1)
        assert table.timer(0)[2] == 20000, "Start the server with the timer"
        assert size(table) > PACKET, size(table)
        print("Turn 1 opened with a state of", size(table), "bytes", flush=True)
        choice = table.games[1].send("duel choices")[0]
        assert table.games[1].send(f"duel click {choice['unit']} {choice['toX']} {choice['toY']}")["order"]
        assert table.collect().startswith("duel steps")
        assert sorted(table.collect() for _ in table.seats) == ["duel complete 0", "duel complete 1"]
        table.opening(2)
        print("The turn closed and turn 2 opened", flush=True)
        assert not any(check["correction"] for checks in table.report["checks"] for check in checks)
        assert size(table) > PACKET
    print("Passed", flush=True)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--prepare"]:
        print(prepare(Path(sys.argv[2]).resolve()))
    else:
        main()
