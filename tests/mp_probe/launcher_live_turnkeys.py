# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""End Turn in two running games, by every way Civ V offers and against each thing that can hold it.

CHM_TEST_TURNKEYS selects one scenario.
"""
from contextlib import ExitStack
import json
import os
from pathlib import Path
import tempfile
from time import monotonic, sleep

from launcher_live_reopen import ReopenPlayer, Turns
import launcher_live_rules
from online import arguments


class KeysPlayer(ReopenPlayer):
    def _launch(self, args, settings):
        with (self.run / "peer.lua").open("a", encoding="utf-8") as script:
            script.write("""
do
local previous = DuelRequest
function DuelRequest(text, state)
    if text == "duel view force" then
        Game.DoControl(GameInfoTypes.CONTROL_FORCEENDTURN)
        return "[" .. table.concat({Game.ChmProbeTurnOrder()}, ",") .. "]"
    end
    if text == "duel view focusend" then
        -- The order and End Turn fall within one frame. Its answer has not come yet.
        local order = DuelRequest("duel view focus", state)
        Game.DoControl(GameInfoTypes.CONTROL_ENDTURN)
        return order
    end
    local clicks = text:match("^duel view clicks (.+)$")
    if clicks then
        -- All of them fall within one frame.
        for click in clicks:gmatch("[^;]+") do
            local focus = tonumber(click:match("^focus (%d)$"))
            if focus then Game.ChmProbeSubmitCitizen(Players[Game.GetActivePlayer()]:GetCapitalCity(), 0, focus)
            elseif click == "end" then Game.DoControl(GameInfoTypes.CONTROL_ENDTURN)
            else DuelRequest(click, state) end
        end
        return "true"
    end
    if text == "duel view capital" then return tostring(Players[Game.GetActivePlayer()]:GetCapitalCity():GetID()) end
    if text == "duel view turn" then return tostring(Game.GetGameTurn()) end
    if text == "duel view blocker" then
        local player = Players[Game.GetActivePlayer()]
        for name, kind in pairs(EndTurnBlockingTypes) do
            if kind == player:GetEndTurnBlockingType() then return '"' .. name .. '"' end
        end
    end
    return previous(text, state)
end
end
""")
        super()._launch(args, settings)


launcher_live_rules.RulesPlayer = KeysPlayer


def warrior(table, seat):
    return next(u for u in table.games[seat].send(f"duel view {seat}")["player"]["units"] if u["type"] == "UNIT_WARRIOR")


def idle(table):
    """Shift+Enter ends the turn while a unit still has moves, as in Civ V. The button asks for an order first."""
    table.ready(1)
    zero, unit = table.games[0], warrior(table, 0)
    assert zero.send(f"duel view posture {unit['id']} COMMAND_WAKE")["order"]
    print(table.collect(), flush=True)
    sleep(.3)
    assert zero.send("duel view needs")["ready"] == [unit["id"]]
    assert zero.send("duel view blocker") == "ENDTURN_BLOCKING_UNITS"
    # The button waits for the unit. The test host has no such button state, so here the server says no.
    zero.send("duel view told")
    zero.send("duel view endnow")
    event = table.links[0].event(10)
    sleep(.2)
    assert event["refused"] == "complete" and zero.send("duel view told") == ["turn"], event
    order = zero.send("duel view force")
    assert order == [2, 1, 0, 15], order
    assert table.collect() == "duel complete 0"
    table.finished(True, False)
    table.ended(1, 1)
    table.opening(2)
    # The unit is still idle and is asked for again.
    assert unit["id"] in zero.send("duel view needs")["ready"]
    # Without another press, Shift+Enter also waits for a unit that is on its way.
    for x, y in zero.send(f"duel view far {unit['id']}"):
        assert zero.send(f"duel click {unit['id']} {x} {y}")["order"]
        if len(table.collect().split()) > 3:
            break
    else:
        raise AssertionError("No reachable tile")
    table.ready(2)
    table.ended(0, 2)
    table.ended(1, 2)
    table.opening(3)
    zero.send("duel view told")
    zero.send("duel view force")
    decisions = [table.collect() for _ in range(2)]
    assert decisions[0].startswith(f"duel resume 3 0 {unit['id']} ") and decisions[1] == "duel complete 0", decisions
    assert zero.send("duel view told") == []
    table.ready(3)
    table.ended(1, 3)
    table.opening(4)


def pending(table):
    """End Turn pressed right after an order follows it, without a second press."""
    table.ready(1)
    zero = table.games[0]
    for tries in range(3):
        zero.send("duel view told")
        expected = table.order(0, "focusend")
        assert [table.collect() for _ in range(2)] == [expected, "duel complete 0"]
        table.finished(True, False)
        # The same while the first order also has to take back End Turn.
        expected = table.order(0, "focusend")
        assert [table.collect() for _ in range(3)] == ["duel reopen 0", expected, "duel complete 0"]
        table.finished(True, False)
        assert zero.send("duel view button")
        assert table.collect() == "duel reopen 0"
        assert zero.send("duel view told") == []
    # A connection that is gone for longer than the click is kept: nothing ends the turn later by itself.
    table.cables[0].unplug()
    expected = table.order(0, "focusend")
    sleep(9)
    assert zero.send("duel view told") == ["endPending"]
    table.cables[0].plugged = True
    assert table.collect() == expected
    table.finished(False, False)
    sleep(1)
    assert all(link.events.empty() for link in table.links)
    for seat in table.seats:
        table.end(seat, 1, 6 if not seat else 0)
        assert table.collect() == f"duel complete {seat}"
    table.opening(2)


def late(table):
    """The last End Turn closes the turn while another player's click is still on its way to the server."""
    zero, one = table.games
    for turn, what in enumerate(("focus", "wake", "move", "button", "focus"), 1):
        table.ready(turn)
        unit = warrior(table, 1)
        x, y = one.send(f"duel view far {unit['id']}")[0]
        table.ended(1, turn)
        one.send("duel view told")
        table.cables[1].delay = .8
        table.end(0, turn)
        until = monotonic() + 20
        while zero.send("duel view turn") == turn:
            assert monotonic() < until, "The last End Turn did not close the turn"
            sleep(.02)
        one.send(dict(move=f"duel click {unit['id']} {x} {y}", wake=f"duel view posture {unit['id']} COMMAND_WAKE").get(
            what, "duel view " + what))
        assert one.send("duel view turn") == turn, "The click came too late for this test"
        table.cables[1].delay = 0
        event = table.receipt(1)
        assert event["refused"] == "choice" and event["turn"] == turn, event
        assert table.collect() == "duel complete 0"
        table.opening(turn + 1)
        told = one.send("duel view told")
        print("Turn", turn, what, told, flush=True)
        assert told == ["closed"], told


def clicks(table):
    """Clicks made before the server has answered the one before them all follow, in the order they were made."""
    table.ready(1)
    zero, one = table.games
    unit = warrior(table, 0)
    x, y = zero.send(f"duel view far {unit['id']}")[0]
    city = [game.send("duel view capital") for game in table.games]

    def focus(seat, *values):
        return [f"duel citizen {seat} {city[seat]} focus {value}" for value in values]

    def click(seat, *what):
        table.games[seat].send("duel view clicks " + ";".join(what))

    def settled(count):
        rows = [table.collect() for _ in range(count)]
        sleep(.5)
        assert all(link.events.empty() for link in table.links)
        return rows

    # The repeated click counts once. End Turn follows them all.
    click(0, f"duel view posture {unit['id']} COMMAND_WAKE", f"duel click {unit['id']} {x} {y}",
          "focus 1", "focus 2", "focus 2", "end")
    rows = settled(5)
    assert rows[0] == "duel wake 0 {id} {x} {y}".format(**unit) and rows[1].startswith("duel steps "), rows
    assert rows[2:] == focus(0, 1, 2) + ["duel complete 0"], rows
    table.finished(True, False)
    # The first of them takes back End Turn.
    click(0, "focus 1", "focus 2")
    assert settled(3) == ["duel reopen 0"] + focus(0, 1, 2)
    # An order after End Turn takes it back, also while the press still waits for an earlier order.
    click(0, "focus 1", "end", "focus 2")
    assert settled(2) == focus(0, 1, 2)
    table.finished(False, False)
    for seat in table.seats:
        click(seat, *["focus 1", "focus 2"] * 2)
    rows = settled(8)
    assert all([r for r in rows if r.split()[2] == str(seat)] == focus(seat, 1, 2, 1, 2) for seat in table.seats), rows
    # They wait through a lost connection.
    table.cables[0].unplug()
    click(0, "focus 1", "focus 2", "focus 1")
    sleep(3)
    table.cables[0].plugged = True
    assert settled(3) == focus(0, 1, 2, 1)
    assert [game.send("duel view told") for game in table.games] == [[], []]
    # Eight can wait.
    click(0, *["focus 2", "focus 1"] * 5)
    assert settled(9) == focus(0, *[2, 1] * 4, 2)
    assert zero.send("duel view told") == ["pending"]
    # The turn closes while the first is on its way and the second still waits.
    table.ended(1, 1)
    table.cables[1].delay = .8
    table.end(0, 1, 1)
    until = monotonic() + 20
    while zero.send("duel view turn") == 1:
        assert monotonic() < until, "The last End Turn did not close the turn"
        sleep(.02)
    click(1, "focus 1", "focus 2")
    assert one.send("duel view turn") == 1, "The clicks came too late for this test"
    table.cables[1].delay = 0
    event = table.receipt(1)
    assert event["refused"] == "choice" and event["turn"] == 1, event
    assert table.collect() == "duel complete 0"
    table.opening(2)
    assert one.send("duel view told") == ["closed", "closed"]


def main():
    args = arguments(__doc__)
    args.stage = args.stage.resolve()
    name = os.environ["CHM_TEST_TURNKEYS"]
    run = Path(tempfile.mkdtemp(prefix=f"turnkeys-{name}-", dir=args.stage))
    print(run, flush=True)
    with ExitStack() as stack:
        table = Turns(args, stack, run)
        for seat in table.seats:
            table.join(seat)
        table.opening(0)
        table.play(0)
        table.opening(1)
        dict(idle=idle, pending=pending, late=late, clicks=clicks)[name](table)
        (run / "results.json").write_text(json.dumps(table.report, indent=2))
    print("Passed", name, flush=True)


if __name__ == "__main__":
    main()
