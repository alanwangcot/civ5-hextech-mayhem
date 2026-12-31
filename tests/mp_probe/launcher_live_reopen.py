# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Go on after End Turn in two running games: every kind of click, races, lost connections and new copies.

CHM_TEST_REOPEN selects orders, race, slow, crossing or lost. With CHM_TEST_OUTAGE=reopen the server
restarts just after the first turn was given back.
"""
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import json
import os
from pathlib import Path
import tempfile
from time import monotonic, sleep

from launcher_live_rules import RulesPlayer, Table
import launcher_live_rules
from launcher_retail import finish_turn
from link import wait_until
from online import arguments

STEP = 1 << 16  # Each End Turn after a taken back one has its own number


class ReopenPlayer(RulesPlayer):
    def _launch(self, args, settings):
        with (self.run / "peer.lua").open("a", encoding="utf-8") as script:
            script.write("""
do
local previous, notices = DuelRequest, {}
GameEvents.ChmProbeOrderNotice.Add(function(reason) notices[#notices+1] = '"' .. reason .. '"' end)
local function pending() return "[" .. table.concat({Game.ChmProbeOrder(Game.GetActivePlayer())}, ",") .. "]" end
local function focus()
    local city = Players[Game.GetActivePlayer()]:GetCapitalCity()
    assert(Game.ChmProbeSubmitCitizen(city, 0, city:GetFocusType() == 1 and 2 or 1))
    return pending()
end
function DuelRequest(text, state)
    if text == "duel view focus" then return focus() end
    if text == "duel view endfocus" then
        -- Both clicks fall within one frame, before any answer to End Turn.
        Game.DoControl(GameInfoTypes.CONTROL_ENDTURN)
        return focus()
    end
    if text == "duel view endslow" then
        -- One slow frame between the two clicks. The answer to End Turn is waiting when the second one is made.
        Game.DoControl(GameInfoTypes.CONTROL_ENDTURN)
        local start = os.clock()
        while os.clock() < start + .15 do end
        return focus()
    end
    if text == "duel view button" then
        assert(Game.ChmProbeReopenTurn())
        return pending()
    end
    if text == "duel view finished" then
        local rows = {}
        for seat = 0, Game.ChmProbeSeats() - 1 do rows[#rows+1] = tostring(Players[seat]:HasReceivedNetTurnComplete()) end
        return string.format('{"players":[%s],"waiting":%s}', table.concat(rows, ","), tostring(Game.ChmProbeTurnEnded()))
    end
    if text == "duel view told" then
        local told = "[" .. table.concat(notices, ",") .. "]"
        notices = {}
        return told
    end
    return previous(text, state)
end
end
""")
        super()._launch(args, settings)


launcher_live_rules.RulesPlayer = ReopenPlayer


class Turns(Table):
    def __init__(self, *args):
        super().__init__(*args)
        self.scopes, self.ends = [None] * len(self.games), {}

    def join(self, seat):
        whole, self.stack = self.stack, self.stack.enter_context(ExitStack())
        try:
            self.scopes[seat] = self.stack
            return super().join(seat)
        finally:
            self.stack = whole

    def finished(self, *expected):
        # A game takes its own confirmed End Turn one frame after the receipt.
        want = [dict(players=list(expected), waiting=expected[seat]) for seat in self.seats]
        until = monotonic() + 1
        while (views := [game.send("duel view finished") for game in self.games]) != want:
            assert monotonic() < until, (views, want)
            sleep(.02)

    def end(self, seat, turn, tries=0):
        assert self.games[seat].send("duel view endnow") == [turn + 1 + tries * STEP, turn, seat, 13], self.games[seat].send("duel view needs")

    def ended(self, seat, turn, tries=0):
        self.end(seat, turn, tries)
        assert self.collect() == f"duel complete {seat}"

    def order(self, seat, request="focus"):
        order = self.games[seat].send("duel view " + request)
        assert order[1:3] == [seat, -19], order
        return f"duel citizen {seat} {order[3]} focus {order[5]}"

    def skip(self, seat, turn):
        # Everything finish_turn does before End Turn.
        steps = finish_turn(self.games[seat], seat, turn)
        for expected in steps:
            if expected.startswith("duel complete"):
                raise AssertionError("End Turn was pressed already")
            assert self.collect() == expected
            if not self.games[seat].send("duel view needs")["ready"] and not self.games[seat].send("duel view promotion"):
                steps.close()
                return

    def ready(self, turn):
        for seat in self.seats:
            self.play(turn, end=False, seats=(seat,))
            if self.games[seat].send("duel view needs")["ready"] or self.games[seat].send("duel view promotion"):
                self.skip(seat, turn)


def orders(table):
    """The next click takes back End Turn, in the order of the two clicks, and a second End Turn works."""
    table.ready(1)
    zero = table.games[0]
    table.finished(False, False)
    table.ended(0, 1)
    table.finished(True, False)
    zero.send("duel view told")

    began = monotonic()
    expected = table.order(0)
    assert table.collect() == "duel reopen 0"
    assert table.collect() == expected
    print("One click took back the turn and applied after", round((monotonic() - began) * 1000), "ms", flush=True)
    table.finished(False, False)
    assert zero.send("duel view told") == []

    table.ended(0, 1, 1)
    table.finished(True, False)
    assert zero.send("duel view button")[1:4] == [0, -114, 0]
    assert table.collect() == "duel reopen 0"
    table.finished(False, False)
    # A second press of the same button arrives when there is nothing to take back.
    zero.send("duel view button")
    table.finished(False, False)

    table.ended(0, 1, 2)
    scout = next(u for u in zero.send("duel view 0")["player"]["units"] if u["type"] == "UNIT_WARRIOR")
    first = True
    for x, y in zero.send(f"duel view far {scout['id']}"):
        assert zero.send(f"duel click {scout['id']} {x} {y}")["order"]
        if first:
            assert table.collect() == "duel reopen 0"
            first = False
        if len(table.collect().split()) > 3:
            break
    else:
        raise AssertionError("No reachable tile")
    table.finished(False, False)
    # A tile out of reach says so, but no click was called too late.
    assert set(zero.send("duel view told")) <= {"move"}
    if zero.send("duel view needs")["ready"]:
        table.skip(0, 1)

    # Both players act before either has seen the other's order.
    expected = table.order(0, "endfocus")
    assert [table.collect() for _ in range(3)] == ["duel complete 0", "duel reopen 0", expected]
    table.finished(False, False)
    for tries in range(4, 10):
        table.ended(0, 1, tries)
        expected = table.order(0)
        assert [table.collect() for _ in range(2)] == ["duel reopen 0", expected]
    told = zero.send("duel view told")
    assert told == [], told
    table.ended(0, 1, 10)
    table.ended(1, 1)
    table.opening(2)
    # A new turn starts counting again, and the route from the last one is no click.
    decisions = []
    table.ready(2)
    zero.send("duel view endnow")
    while not decisions or decisions[-1] != "duel complete 0":
        decisions.append(table.collect())
    assert not any(d.startswith("duel reopen") for d in decisions), decisions
    table.finished(True, False)
    # The other player goes on for a while, and End Turn stays.
    assert table.order(1) == table.collect()
    table.finished(True, False)
    table.ended(1, 2)
    table.opening(3)


def slow(table):
    """The same race with 50 ms each way to the server, up to clicks made while the next turn is on its way."""
    for cable in table.cables:
        cable.delay = .05
    race(table, range(40, -260, -20))


def race(table, offsets=(0, -20, 20, 0, -8, 8, 0, -3, 3, 0, 0, 0)):
    """The last End Turn meets a click which takes back the other one. Exactly one of them wins, in every copy."""
    won = lost = 0
    for turn, offset in enumerate(offsets, 1):
        table.ready(turn)
        table.ended(0, turn)
        table.games[0].send("duel view told")

        def press(seat):
            sleep(max(0, offset if seat else -offset) / 1000)
            return table.end(1, turn) if seat else table.order(0)

        with ThreadPoolExecutor(2) as pool:
            order, _ = pool.map(press, (0, 1))
        rows, refused, commands = [[], []], [], []
        for seat in (0, 1):
            while not rows[seat] or not ("opened" in rows[seat][-1] or len(rows[seat]) == 3):
                event = table.receipt(seat)
                (refused if "refused" in event else rows[seat]).append(event)
        commands = [[r.get("command", r.get("opened")) for r in row] for row in rows]
        assert commands[0] == commands[1], commands
        told = table.games[0].send("duel view told")
        if commands[0] == ["duel complete 1", turn + 1]:
            lost += 1
            # The click may not even have reached the helper.
            assert not refused or [r["refused"] for r in refused] == ["choice"], refused
            assert told == ["closed"], told
            # Nobody can act before the moment both games open the turn.
            wait_until(max(row[-1]["deadline"] for row in rows))
            table.report["decisions"].append(rows)
        else:
            won += 1
            assert commands[0] in (["duel reopen 0", order, "duel complete 1"], ["duel reopen 0", "duel complete 1", order]), commands
            assert not refused and told == [], (refused, told)
            table.report["decisions"].extend([rows] * 3)
            table.finished(False, True)
            table.ended(0, turn, 1)
            table.opening(turn + 1)
        print("Turn", turn, "offset", offset, commands[0], told, flush=True)
    print("The click won", won, "and the last End Turn won", lost, flush=True)
    assert won and lost


def crossing(table):
    """A click that crosses the server's answer to End Turn on its way into the game."""
    table.ready(1)
    for tries in range(8):
        expected = table.order(0, "endslow")
        assert [table.collect() for _ in range(3)] == ["duel complete 0", "duel reopen 0", expected]
    assert table.games[0].send("duel view told") == []
    table.finished(False, False)


def lost(table):
    """Clicks made without a connection, and a new copy of the game for a player who had finished."""
    zero = table.games[0]
    table.ready(1)
    table.ended(0, 1)
    table.cables[0].unplug()
    sleep(.5)
    expected = table.order(0)
    sleep(.5)
    assert table.games[1].send("duel view finished")["players"] == [True, False]
    table.cables[0].plugged = True
    assert [table.collect() for _ in range(2)] == ["duel reopen 0", expected]
    table.finished(False, False)

    # Both End Turn and the click after it wait for the connection, in that order.
    zero.send("duel view told")
    tries = 1
    table.cables[0].unplug()
    sleep(.5)
    expected = table.order(0, "endfocus")
    sleep(.5)
    table.cables[0].plugged = True
    assert [table.collect() for _ in range(3)] == ["duel complete 0", "duel reopen 0", expected]
    table.finished(False, False)
    tries += 1

    # The line breaks while they are being sent. End Turn may drop out, but never comes last.
    for _ in range(4):
        table.cables[0].unplug()
        expected = table.order(0, "endfocus")
        sleep(.2)
        table.cables[0].plugged = True
        event = table.receipt(0)
        if "refused" in event:
            assert event["refused"] == "complete", event
            assert table.collect() == expected
        else:
            other = table.receipt(1)
            assert event["command"] == other["command"] == "duel complete 0", (event, other)
            table.report["decisions"].append(dict(receipts=[event, other]))
            assert [table.collect() for _ in range(2)] == ["duel reopen 0", expected]
            tries += 1
        table.finished(False, False)
        print("The broken line", "dropped" if "refused" in event else "delivered", "End Turn", flush=True)
    told = zero.send("duel view told")
    assert told == [], told

    # Only End Turn was lost. It is sent again.
    table.cables[0].unplug()
    sleep(.5)
    table.end(0, 1, tries)
    table.cables[0].plugged = True
    assert table.collect() == "duel complete 0"

    # A new copy starts with the turn finished, and the next click still takes it back.
    table.scopes[0].close()
    info = table.join(0)
    assert info["completed"] == 1 and not info["held"], info
    assert table.receipt(0)["opened"] == 1
    table.finished(True, False)
    expected = table.order(0)
    assert [table.collect() for _ in range(2)] == ["duel reopen 0", expected]
    table.finished(False, False)

    # A new copy after that starts with an open turn.
    table.scopes[0].close()
    info = table.join(0)
    assert info["completed"] == 0, info
    assert table.receipt(0)["opened"] == 1
    table.finished(False, False)
    table.ended(0, 1)
    # The other player leaves and returns too. Both copies still agree.
    table.scopes[1].close()
    info = table.join(1)
    assert info["completed"] == 1, info
    assert table.receipt(1)["opened"] == 1
    table.finished(True, False)
    table.games[0].send("duel view button")
    assert table.collect() == "duel reopen 0"
    table.finished(False, False)
    table.ended(0, 1, 1)
    table.ready(1)
    table.ended(1, 1)
    table.opening(2)


def restart(table):
    """The server stops right after it wrote the order that gave the turn back."""
    table.ready(1)
    table.ended(0, 1)
    expected = table.order(0)
    assert [table.collect() for _ in range(2)] == ["duel reopen 0", expected]
    assert table.report["recoveries"][0], "The server never restarted"
    table.finished(False, False)
    table.ended(0, 1, 1)
    table.ended(1, 1)
    table.opening(2)


def main():
    args = arguments(__doc__)
    args.stage = args.stage.resolve()
    name = "restart" if os.getenv("CHM_TEST_OUTAGE") else os.environ["CHM_TEST_REOPEN"]
    run = Path(tempfile.mkdtemp(prefix=f"reopen-{name}-", dir=args.stage))
    print(run, flush=True)
    with ExitStack() as stack:
        table = Turns(args, stack, run)
        for seat in table.seats:
            table.join(seat)
        table.opening(0)
        table.play(0)
        table.opening(1)
        dict(orders=orders, race=race, slow=slow, crossing=crossing, lost=lost, restart=restart)[name](table)
        (run / "results.json").write_text(json.dumps(table.report, indent=2))
    print("Passed", name, flush=True)


if __name__ == "__main__":
    main()
