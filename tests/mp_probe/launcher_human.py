# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Play both sides of a dedicated opening without a scripted preparation."""
from contextlib import ExitStack
import json
import os
from pathlib import Path
import tempfile
from time import sleep

from launcher import Launcher, check_dispatch, next_pair
from online import arguments


def main():
    args = arguments(__doc__)
    stage = args.stage.resolve()
    run = Path(tempfile.mkdtemp(prefix="human-turn-", dir=stage))
    print(run, flush=True)
    with ExitStack() as stack:
        clients = [stack.enter_context(Launcher(args, stage, run, i, restore=True)) for i in (0, 1)]
        a, b = clients
        entries = [client.call("enter")["restored"] for client in clients]
        assert entries[0]["room"] == entries[1]["room"]
        turn = sequence = 0
        cold = []

        def status():
            return dict(turn=turn, sequence=sequence)

        def view(client):
            report = client.call("check")
            assert not report["repaired"] and report["sequence"] == sequence
            return report["view"]

        def act(client, op, advance=False, **payload):
            nonlocal turn, sequence
            assert client.call(op, **payload) == status()
            sequence += 1
            turn += int(advance)
            acknowledgements = next_pair(clients)
            if op == "produce" and os.getenv("CHM_TEST_OUTAGE") == "production" and not cold:
                for i, row in enumerate(acknowledgements):
                    after = row["restored"]
                    assert not row["retried"] and after["client"] == entries[i]["client"]
                    assert after["room"] == entries[i]["room"] and after["worker"] != entries[i]["worker"]
                    assert after["sequence"] == sequence and after["turn"] == turn and after["replayed"] == 1
                cold.extend(acknowledgements)
            else:
                assert acknowledgements == [status()] * 2, acknowledgements

        def stale(client, op="early_complete", **payload):
            assert client.call(op, **payload) == status()
            assert client.call("next") == dict(stale=True, **status())

        def unit(client, kind):
            return next(u for u in view(client)["player"]["units"] if u["type"] == kind)

        def found(client):
            settler = unit(client, "UNIT_SETTLER")
            act(client, "found", unit=settler["id"], target=[settler["x"], settler["y"]])
            assert view(client)["city"]["queue"] == 0

        def produce(client, name):
            row = next(r for r in client.call("production") if r["name"] == name)
            act(client, "produce", **{k: row[k] for k in ("city", "kind", "item")})
            assert view(client)["city"]["queue"] == 1
            return row

        # The second seat skips both units and leaves its settler alive.
        assert not b.call("research_options")
        stale(b, "research", item=1)
        original = view(b)["player"]["units"]
        settler = next(u for u in original if u["type"] == "UNIT_SETTLER")
        assert b.call("skip", unit=settler["id"], target=[settler["x"]+1, settler["y"]]) == status()
        assert b.call("next") == dict(rejected=True, **status())
        for u in original:
            act(b, "skip", unit=u["id"], target=[u["x"], u["y"]])
        assert b.call("skip", unit=original[0]["id"]) == status()
        assert b.call("next") == dict(rejected=True, **status())
        assert b.call("turn_status")["canEnd"]
        stale(b)  # The base game is ready, but CHM still needs a pick.
        act(b, "pick")
        act(a, "pick")
        stale(a)  # Still has ordinary unit orders.

        # A first completion can arrive while the moving player is unaware
        # of it. Replay that receipt and the later decision on the same game.
        option = a.call("choices")[0]
        assert b.call("complete") == status()
        nonce = sequence + 1
        assert b.call("next") == dict(turn=0, sequence=nonce)
        target = [option["toX"], option["toY"]]
        selection = a.call("select", unit=option["unit"], target=target, sequence=nonce)
        a.call("disconnect")
        recovery = a.call("next")
        sequence += 2
        restored = recovery["restored"]
        assert not recovery["retried"] and restored["replayed"] == 2
        assert restored["sequence"] == sequence and restored["client"] == entries[0]["client"]
        assert b.call("next") == status()
        decisions = [client.call("movement") for client in clients]
        for i, decision in enumerate(decisions):
            assert decision["sequence"] == sequence
            check_dispatch(decision, selection if i == 0 else None)
        assert decisions[0]["gate_sequence"] == nonce
        moved = unit(a, "UNIT_WARRIOR")
        assert [moved["x"], moved["y"]] == target
        if moved["moves"] > 0:
            act(a, "skip", unit=moved["id"])
        assert b.call("turn_status")["ready"] == [False, True]
        assert view(b)["city"] is None
        found(a)
        tech = min(a.call("research_options"))
        act(a, "research", item=tech)
        assert not a.call("research_options")
        stale(a, "research", item=tech)
        stale(a)  # Still needs a production choice.
        scout = produce(a, "UNIT_SCOUT")
        act(a, "complete", advance=True)
        opening = [view(client) for client in clients]
        assert opening[0]["city"]["unit"] == scout["item"]
        assert opening[0]["tech"] == tech and opening[0]["progress"] > 0
        assert opening[1]["city"] is None and opening[1]["tech"] < 0
        print("Turn 1", sequence, flush=True)

        # Reverse the two seats. Seat 1 makes the city decisions after
        # seat 0 has already ended the turn.
        act(a, "skip", unit=unit(a, "UNIT_WARRIOR")["id"])
        option = b.call("choices")[0]
        target = [option["toX"], option["toY"]]
        choice = b.call("select", unit=option["unit"], target=target, sequence=sequence+1)
        # Aim for End Turn during the movement window. The two SSH streams
        # can still deliver this independent completion ahead of the move.
        sleep(.04)
        assert a.call("complete") == status()
        sequence += 1
        assert next_pair(clients) == [status()] * 2
        first = [c.call("turn_status")["ready"] for c in clients]
        assert first[0] == first[1] and not first[0][1]
        completed_first = first[0][0]
        expected_move = sequence + int(completed_first)
        sequence += 1
        assert next_pair(clients) == [status()] * 2
        for i, client in enumerate(clients):
            assert client.call("turn_status")["ready"] == [True, False]
            actual = client.call("movement")
            assert actual["sequence"] == expected_move
            check_dispatch(actual, choice if i else None)
        assert actual["gate_sequence"] == sequence - 1
        print("First receipt", "completion" if completed_first else "movement", flush=True)
        found(b)
        monument = produce(b, "BUILDING_MONUMENT")
        moved = unit(b, "UNIT_WARRIOR")
        assert [moved["x"], moved["y"]] == target
        if moved["moves"] > 0:
            act(b, "skip", unit=moved["id"])
        stale(b)  # Still needs research.
        other = max(b.call("research_options"))
        act(b, "research", item=other)
        act(b, "complete", advance=True)
        after = [view(client) for client in clients]
        assert after[1]["city"]["building"] == monument["item"]
        assert after[1]["tech"] == other != tech == after[0]["tech"]
        assert all(v["player"]["turn"] == 2 for v in after)
        for client in clients:
            assert client.call("turn_status")["sent"] == 2
        print("Turn 2", sequence, flush=True)
        (run / "results.json").write_text(json.dumps(dict(entries=entries, recovery=recovery,
            decisions=decisions, reverse=actual, opening=opening, after=after, cold=cold), indent=2))


if __name__ == "__main__":
    main()
