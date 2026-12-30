# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""One player's workers keep every forest, the other's may clear them. All copies must agree on both."""
import json
from pathlib import Path
import sys
import tempfile

from launcher_live import play, shared_opening
from launcher_live_automation import Automated, settled
from launcher_live_opening import collect
from online import arguments
from run import DLL

TURNS = 6


class Choosy(Automated):
    def _launch(self, args, settings):
        # Seat 0's own settings. The test host starts everyone with the other option.
        if self.run.name == "0":
            args = [*args, "--player-option", "PLAYEROPTION_LEAVE_FORESTS=1"]
        with (self.run / "peer.lua").open("a", encoding="utf8") as script:
            script.write("""
do
    local old = DuelRequest
    function DuelRequest(text, state)
        if text == "duel view options" then
            local rows = {}
            for seat = 0, 1 do
                rows[#rows+1] = string.format("[%s,%s]", tostring(Players[seat]:IsOption(5)), tostring(Players[seat]:IsOption(7)))
            end
            return "[" .. table.concat(rows, ",") .. "]"
        elseif text == "duel view options forests" or text == "duel view options setup" then
            local rows = {}
            for seat = 0, 1 do
                local home, trees = Players[seat]:GetCapitalCity(), 0
                if text == "duel view options setup" then
                    Teams[Players[seat]:GetTeam()]:SetHasTech(GameInfoTypes.TECH_MINING, true, seat, false)
                end
                for i = 1, home:GetNumCityPlots() - 1 do
                    local plot = home:GetCityIndexPlot(i)
                    if plot and Map.PlotDistance(plot:GetX(), plot:GetY(), home:GetX(), home:GetY()) <= 2 then
                        -- Neither option holds for a tile with a resource.
                        if text == "duel view options setup" and not plot:IsWater() and not plot:IsMountain()
                            and plot:GetResourceType(-1) == -1 then
                            plot:SetFeatureType(FeatureTypes.FEATURE_FOREST, -1)
                        end
                        if plot:GetFeatureType() == FeatureTypes.FEATURE_FOREST and plot:GetResourceType(-1) == -1 then trees = trees + 1 end
                    end
                end
                local uid = -1
                if text == "duel view options setup" then
                    uid = Players[seat]:InitUnit(GameInfoTypes.UNIT_WORKER, home:GetX(), home:GetY()):GetID()
                end
                rows[#rows+1] = string.format("[%d,%d]", trees, uid)
            end
            return "[" .. table.concat(rows, ",") .. "]"
        end
        return old(text, state)
    end
end
""")
        super()._launch(args, settings)


def prepare(stage):
    folder = Path(tempfile.mkdtemp(prefix="options-", dir=stage.parent))
    referee = dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server")
    with Choosy(stage.parent, DLL, folder / "seed", stage / "seed/saves/Probe.Civ5Save", dict(referee), "duel") as game:
        for i in (0, 1):
            hand = game.send(f"duel view {i}")["player"]["draft"]
            game.duel_order(f"duel draft {i} pick {hand['round']} {2-i} {hand['revision']}", 0, False)
        game.duel_order("duel prepare", 0, False)
        rows = game.send("duel view options setup")
        plan = dict(trees=[r[0] for r in rows], workers=[r[1] for r in rows])
        assert min(plan["trees"]) >= 2, plan
        (folder / "options.json").write_text(json.dumps(plan))
        (folder / "baseline.json").write_text(json.dumps(game.send("state")))
        game.send("save")
        print("Referee's own options after loading:", game.send("duel view options"), flush=True)
        # A match that is saved and loaded again must still know what each player chose.
        uid = plan["workers"][0]
        tile = game.send(f"duel view automated 0 {uid}")["tile"]
        game.duel_order(f"duel automate 0 {uid} {tile} 2 48", 0, False)
        chosen = game.send("duel view options")
        assert chosen == [[True, True], [False, False]], chosen
        (folder / "later").mkdir()
        kept = (folder / "seed/saves/Probe.Civ5Save").read_bytes()
        game.send("save")
        (folder / "later/Later.Civ5Save").write_bytes((folder / "seed/saves/Probe.Civ5Save").read_bytes())
        (folder / "seed/saves/Probe.Civ5Save").write_bytes(kept)
    with Choosy(stage.parent, DLL, folder / "again", folder / "later/Later.Civ5Save", dict(referee), "duel") as game:
        assert game.send("duel view options") == chosen, game.send("duel view options")
        print("The same after saving and loading:", chosen, flush=True)
    return folder


def options(games, receipt, report, outage, plan):
    def unit(i):
        a, b = [settled(game, i, plan["workers"][i]) for game in games]
        assert a and a == b, (i, a, b)
        return a

    print("Before automating:", [game.send("duel view options") for game in games], flush=True)
    for i, game in enumerate(games):
        before, uid = unit(i), plan["workers"][i]
        held = game.send(f"duel view posture {uid} AUTOMATE_BUILD")
        assert not held["sent"] and held["order"][:3] == [0, i, -81], held
        print("Sent:", held["order"], collect(receipt, report), unit(i), flush=True)
    known = [game.send("duel view options") for game in games]
    print("After automating:", known, flush=True)

    for turn in range(TURNS):
        for i, game in enumerate(games):
            science = game.send("duel view research")
            if science:
                assert game.send(f"duel view science popup {min(science)}")
                assert collect(receipt, report) == f"duel research {i} {min(science)}"
            for row in game.send("duel view production")[:1]:
                assert game.send("duel view livepopup {city} {kind} {item}".format(**row))
                assert collect(receipt, report) == "duel produce {} {city} {kind} {item}".format(i, **row)
            for uid in game.send("duel view needs")["ready"]:
                assert game.send(f"duel view action {uid} 4")["order"]
                assert collect(receipt, report).startswith(f"duel skip {i} {uid} ")
        for i, game in enumerate(games):
            assert game.send("duel view endnow") == [turn+1, turn, i, 13], game.send("duel view needs")
            assert collect(receipt, report) == f"duel complete {i}"
        shared_opening(turn + 1, receipt, report)
        trees = [game.send("duel view options forests") for game in games]
        print(turn + 1, [unit(i) for i in (0, 1)], trees, flush=True)
        assert trees[0] == trees[1], trees
    left = [row[0] for row in trees[0]]
    assert left[0] == plan["trees"][0], "A worker cleared a forest its player keeps"
    assert left[1] < plan["trees"][1], "The other worker never cleared a forest, so this proves nothing"
    assert known[0] == known[1] == [[True, True], [True, False]], known


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--prepare":
        print(prepare(Path(sys.argv[2]).resolve()))
    else:
        args = arguments(__doc__)
        plan = json.loads((args.stage.resolve() / "options.json").read_text())
        play(args, lambda *rest: options(*rest, plan), Choosy, assigned=True)
