# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Automate a scout and a worker per seat across turns. Set CHM_TEST_OUTAGE=automate to lose the first stop."""
import json
from pathlib import Path
import sys
import tempfile
import time

from launcher_live import play, shared_opening
from launcher_live_opening import collect
from launcher_live_turns import Player
from online import arguments
from run import DLL

START, STOP = 2, 6  # COMMAND_AUTOMATE, COMMAND_STOP_AUTOMATION
ACTIONS = dict(worker="AUTOMATE_BUILD", scout="AUTOMATE_EXPLORE")


class Automated(Player):
    def _launch(self, args, settings):
        settings.pop("CHM_PROBE_STEP_FAULT", None)
        with (self.run / "peer.lua").open("a", encoding="utf8") as script:
            script.write("""
do
    local old = DuelRequest
    local function place(seat, kind)
        local home = Players[seat]:GetCapitalCity()
        local unit = Players[seat]:InitUnit(kind, home:GetX(), home:GetY())
        for direction = 0, 5 do
            local plot = Map.PlotDirection(home:GetX(), home:GetY(), direction)
            if plot and plot:GetNumUnits() == 0 and not plot:IsWater() and not plot:IsMountain() and not plot:IsGoody()
                and unit:CanMoveThrough(plot) then
                unit:SetXY(plot:GetX(), plot:GetY())
                return unit:GetID()
            end
        end
        error("No open tile beside the capital")
    end
    function DuelRequest(text, state)
        if text == "duel view automation setup" then
            assert(CommandTypes.COMMAND_AUTOMATE == 2 and CommandTypes.COMMAND_STOP_AUTOMATION == 6)
            local rows = {}
            for seat = 0, 1 do
                Teams[Players[seat]:GetTeam()]:SetHasTech(GameInfoTypes.TECH_MINING, true, seat, false)
                rows[#rows+1] = string.format('{"scout":%d,"worker":%d}',
                    place(seat, GameInfoTypes.UNIT_SCOUT), place(seat, GameInfoTypes.UNIT_WORKER))
            end
            return string.format('{"kinds":{"worker":%d,"scout":%d},"units":[%s]}', GameInfo.Automates.AUTOMATE_BUILD.ID,
                GameInfo.Automates.AUTOMATE_EXPLORE.ID, table.concat(rows, ","))
        end
        local owner, id = text:match("^duel view automated ([01]) (%d+)$")
        if not owner then return old(text, state) end
        local unit = Players[tonumber(owner)]:GetUnitByID(tonumber(id))
        if not unit then return "null" end
        return string.format('{"tile":%d,"moves":%d,"automated":%s,"build":%d}',
            unit:GetPlot():GetPlotIndex(), unit:GetMoves(), tostring(unit:IsAutomated()), unit:GetBuildType())
    end
end
""")
        super()._launch(args, settings)


def settled(game, i, uid):
    # A client can report the receipt just before its units finish moving.
    for _ in range(500):
        if not game.send("duel view units busy"):
            return game.send(f"duel view automated {i} {uid}")
        time.sleep(.01)
    raise AssertionError(f"Automation stalled for seat {i} unit {uid}")


def prepare(stage):
    folder = Path(tempfile.mkdtemp(prefix="automation-", dir=stage.parent))
    with Automated(stage.parent, DLL, folder / "seed", stage / "seed/saves/Probe.Civ5Save",
                   dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server"), "duel") as game:
        for i in (0, 1):
            hand = game.send(f"duel view {i}")["player"]["draft"]
            game.duel_order(f"duel draft {i} pick {hand['round']} {2-i} {hand['revision']}", 0, False)
        game.duel_order("duel prepare", 0, False)
        plan = game.send("duel view automation setup")
        (folder / "automation.json").write_text(json.dumps(plan))
        (folder / "baseline.json").write_text(json.dumps(game.send("state")))
        game.send("save")

        def order(uid, tile, command, kind):
            return f"duel automate 0 {uid} {tile} {command} {kind}"

        explore, build = plan["kinds"]["scout"], plan["kinds"]["worker"]
        uid, worker = plan["units"][0]["scout"], plan["units"][0]["worker"]
        tile = game.send(f"duel view automated 0 {uid}")["tile"]
        site = game.send(f"duel view automated 0 {worker}")["tile"]
        for bad in (order(uid, tile + 1, START, explore),  # The unit has moved
                    order(uid, tile, START, build),        # Scouts cannot build
                    order(worker, site, START, explore),   # Workers cannot explore
                    order(uid, tile, STOP, explore)):      # Not automated yet
            assert game.send(bad) is False, bad

        game.duel_order(order(uid, tile, START, explore), 0, False)
        for _ in range(500):
            game.send("duel state")
            if not game.send("duel view units busy"):
                break
        else:
            raise AssertionError("The automated scout never settled")
        after = game.send(f"duel view automated 0 {uid}")
        assert after["automated"] and after["tile"] != tile, after
        tile = after["tile"]
        assert game.send(order(uid, tile, START, explore)) is False
        assert game.send(order(uid, tile, STOP, build)) is False
        game.duel_order(order(uid, tile, STOP, explore), 0, False)
        assert game.send(order(uid, tile, STOP, explore)) is False
        assert not game.send(f"duel view automated 0 {uid}")["automated"]
    return folder


def automate(games, receipt, report, outage, plan):
    def unit(i, name):
        # Each SDK moved this unit itself. Both must reach the same result.
        a, b = [settled(game, i, plan["units"][i][name]) for game in games]
        assert a and a == b, (i, name, a, b)
        return a

    def click(turn, i, name, command):
        uid, before = plan["units"][i][name], unit(i, name)
        action = "COMMAND_STOP_AUTOMATION" if command == STOP else ACTIONS[name]
        # The test host leaves "automated workers don't replace improvements" on.
        options = 16 if name == "worker" and command == START else 0
        fields = [uid, before["tile"], command, plan["kinds"][name] + options]
        held = games[i].send(f"duel view posture {uid} {action}")
        assert held == dict(sent=0, order=[turn, i, -81, *fields, 0]), held
        assert collect(receipt, report) == f"duel automate {i} " + " ".join(map(str, fields))
        after = unit(i, name)
        assert after["automated"] == (command == START), after
        return before, after

    def close(turn):
        for i, game in enumerate(games):
            science = game.send("duel view research")
            if science:  # A ruin can finish the current technology.
                assert game.send(f"duel view science popup {min(science)}")
                assert collect(receipt, report) == f"duel research {i} {min(science)}"
            for uid in game.send("duel view needs")["ready"]:
                assert game.send(f"duel view action {uid} 4")["order"]
                assert collect(receipt, report).startswith(f"duel skip {i} {uid} ")
        for i, game in enumerate(games):
            assert game.send("duel view endnow") == [turn+1, turn, i, 13], game.send("duel view needs")
            assert collect(receipt, report) == f"duel complete {i}"
        # This also proves that no further order reached the journal.
        shared_opening(turn + 1, receipt, report)

    for i in (0, 1):
        before, after = click(0, i, "scout", START)
        assert after["tile"] != before["tile"], (before, after)
        before, after = click(0, i, "worker", START)
        assert after["tile"] != before["tile"] or after["build"] >= 0, (before, after)
        # A second click on the same button sends nothing.
        uid = plan["units"][i]["worker"]
        assert games[i].send(f"duel view posture {uid} AUTOMATE_BUILD") == dict(sent=0, order=[])

    scouts = [unit(i, "scout") for i in (0, 1)]
    close(0)
    for i in (0, 1):
        assert unit(i, "scout")["automated"] and unit(i, "worker")["automated"]
        assert unit(i, "scout")["tile"] != scouts[i]["tile"], "The scout did not act at the turn opening"

    # With an outage, the server records this stop but neither game hears of
    # it until the coordinator has replayed the automated turn.
    first = len(report["decisions"]) + 1
    click(1, 0, "scout", STOP)
    if outage == "automate":
        assert all(len(rows) == 1 and rows[0]["joined"] == first for rows in report["recoveries"]), report["recoveries"]
    click(1, 1, "worker", STOP)
    stopped = unit(0, "scout"), unit(1, "worker")
    roaming = unit(1, "scout")
    close(1)
    for before, after in zip(stopped, (unit(0, "scout"), unit(1, "worker"))):
        assert not after["automated"] and after["tile"] == before["tile"] and after["build"] < 0, (before, after)
    assert unit(0, "worker")["automated"] and unit(1, "scout")["automated"]
    assert unit(1, "scout")["tile"] != roaming["tile"]
    close(2)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--prepare":
        print(prepare(Path(sys.argv[2]).resolve()))
    else:
        args = arguments(__doc__)
        plan = json.loads((args.stage.resolve() / "automation.json").read_text())
        play(args, lambda *rest: automate(*rest, plan), Automated, assigned=True)
