# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Open a contest from seat 1's actual selection, with no prior arm request."""
from contextlib import ExitStack
import json
from pathlib import Path
import tempfile

from launcher import Launcher, check_dispatch, select_orders, next_pair
from online import arguments
from windows import TARGET, midpoint


def play(args, stage, folder, case):
    kind = "ruin" if case == "offline" else "ranged"
    with ExitStack() as stack:
        clients = [stack.enter_context(Launcher(args, stage, folder, i)) for i in range(2)]
        a, b = clients
        created = a.call("create")
        sequence = created["sequence"]
        seats = [created, b.call("join", room=created["room"], sequence=sequence)]
        assert seats[0]["client"] != seats[1]["client"] and seats[0]["build"] == seats[1]["build"]

        def act(client, op, advance=False, **fields):
            nonlocal sequence
            assert client.call(op, **fields) == dict(turn=0, sequence=sequence)
            sequence += 1
            assert next_pair(clients) == [dict(turn=int(advance), sequence=sequence)] * 2

        def check(turn=0):
            states = [c.call("check") for c in clients]
            for i, state in enumerate(states):
                assert state["client"] == seats[i]["client"] and state["sequence"] == sequence
                assert not state["repaired"] and state["reconnect"] is None
                assert state["view"]["seat"] == i and state["view"]["player"]["turn"] == turn
            return [s["view"] for s in states]

        def replay(receipt, seat):
            restored = receipt["restored"]
            assert restored["room"] == created["room"] and restored["client"] == seats[seat]["client"]
            assert restored["sequence"] == sequence and restored["turn"] == 0
            assert restored["replayed"] == 1 and not receipt["retried"]

        for client in clients:
            act(client, "pick")
        act(a, "encounter", kind=kind)
        before = check()
        canceled = None
        if case == "offline":
            # The sole click never reached the authority. Release its local
            # hold and leave the same ruin available for a fresh selection.
            b.call("disconnect")
            sequence += 1
            held = select_orders(clients, {1: dict(op="select", sequence=sequence)})[1]
            recovery = b.read("next")
            replay(recovery, 1)
            assert a.read("next") == dict(turn=0, sequence=sequence)
            decision = b.call("movement")
            assert decision["sequence"] == sequence and decision["command"] == "duel cancel"
            assert decision["phase"]["resolved"] == sequence and a.call("movement") is None
            check_dispatch(decision, held)
            assert b.call("selection_state") == held["held"] and check() == before
            canceled = dict(selection=held, recovery=recovery, decision=decision)

        if case != "late":
            a.call("disconnect")
        sequence += 1
        commands = {1: dict(op="select", sequence=sequence)}
        if case == "crossing":
            # Seat 0's lost input is being recovered while seat 1 opens the race.
            commands = {0: dict(op="select", sequence=sequence),
                        1: dict(op="select", sequence=sequence, pause_ms=40)}
        elif case == "late":
            commands[0] = dict(op="select", sequence=sequence, pause_ms=155)
        selected = select_orders(clients, commands, drop=0 if case == "offline" else None)
        expected = dict(turn=0, sequence=sequence)
        assert b.read("next") == expected
        receipt = a.call("next") if case == "offline" else a.read("next")
        if case == "late":
            assert receipt == expected
        else:
            replay(receipt, 0)

        timing = a.call("race_timing")
        center = midpoint(selected[1]["stamp"])
        assert (timing["sequence"], timing["center"], timing["winner"]) == (sequence, center, 1)
        assert [(seat, stamp) for _, seat, stamp in timing["arrivals"]] == [(1, selected[1]["stamp"])]
        decisions = [c.call("movement") for c in clients]
        command = ["duel", "race", kind, str(int(center)), *map(str, selected[1]["order"][1:6])]
        for i, decision in enumerate(decisions):
            if i in selected:
                assert selected[i]["held"]["sent"] == 0 and selected[i]["view"] == before[i]
                assert selected[i]["order"][:2] == [0, i]
            assert decision["sequence"] == sequence and decision.get("passive", False) == (i not in selected)
            assert decision["command"].split() == command
            assert decision["released_ms"] >= TARGET
            check_dispatch(decision, selected.get(i))
            assert clients[i].call("repeat") == expected
        if canceled:
            assert selected[1]["order"] == canceled["selection"]["order"]
        elif case == "crossing":
            assert selected[0]["stamp"] < selected[1]["stamp"]
        elif case == "late":
            # A blocking journal write can delay the server's read even if
            # the second archer fired earlier. Check the SDK's own clock too.
            late_click = center + decisions[0]["native"]["selection"][6]
            assert timing["committed"] < late_click, (timing, late_click)
            arrival, seat, stamp = timing["late"]
            assert seat == 0 and stamp == selected[0]["stamp"]
            first_dispatch = min(d["native"]["dispatch"][0][6] for d in decisions)
            assert late_click <= arrival < center + first_dispatch, (timing, late_click, first_dispatch)

        after = check()
        if kind == "ruin":
            assert [after[i]["culture"] - before[i]["culture"] for i in range(2)] == [0, 13]
        else:
            assert selected[1]["held"]["state"]["hp"] == [1, 1]
            assert [c.call("selection_state")["state"]["hp"] for c in clients] == [[0, 1]] * 2
        act(a, "prepare")
        check()
        act(a, "complete")
        check()
        act(b, "complete", advance=True)
        following = check(1)
        assert a.call("end") == {"closed": True}
        return dict(case=case, kind=kind, seats=seats, canceled=canceled, selected=selected,
                    receipt=receipt, decisions=decisions, timing=timing, after=after, following=following)


def main():
    args = arguments(__doc__)
    stage = args.stage.resolve()
    run = Path(tempfile.mkdtemp(prefix="launcher-opening-", dir=stage))
    print(run, flush=True)
    cases = []
    for case in ("offline", "crossing", "late"):
        result = play(args, stage, run / case, case)
        cases.append(result)
        (run / "results.json").write_text(json.dumps(cases, indent=2))
        print(case, result["kind"], "seat 1 won, turn 1 verified", flush=True)


if __name__ == "__main__":
    main()
