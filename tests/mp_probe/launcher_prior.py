# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Duel turn zero. Change one copy of a unit after selection, before mission dispatch."""
from contextlib import ExitStack
import json
import tempfile
from pathlib import Path

from fields import archives, clear_archives, warrior
from launcher import Launcher, check_dispatch
from online import arguments


def play(args, folder, faulty, steps):
    with ExitStack() as stack:
        clients = [stack.enter_context(Launcher(args, args.stage, folder, i)) for i in range(2)]
        actor, observer = clients
        created = actor.call("create")
        sequence = created["sequence"]
        joined = observer.call("join", room=created["room"], sequence=sequence)
        for c in clients:
            assert c.call("pick") == dict(sequence=sequence, turn=0)
            sequence += 1
            assert [p.call("next") for p in clients] == [dict(sequence=sequence, turn=0)] * 2

        start = warrior(actor.call("check")["view"]["player"])
        assert [start["x"], start["y"], start["moves"]] == [7, 7, 120]
        unit, origin = start["id"], [7, 7, 120]
        receipts = []
        for y, delta, x2, y2, expected in steps:
            for c in clients:
                clear_archives(c)
            assert actor.call("reset_deltas") == dict(sequence=sequence)
            sequence += 1
            held = actor.call("select", sequence=sequence, unit=unit, target=[7, y])
            assert held["held"]["sent"] == 0
            before = origin[-1]
            assert clients[faulty].call("unit_drift", owner=0, unit=unit, delta=delta) == [before, before + delta]
            for c in clients:
                c.write(dict(op="next"))
            assert [c.read("next") for c in clients] == [dict(sequence=sequence, turn=0)] * 2
            receipt = []
            for i, c in enumerate(clients):
                decision = c.call("movement")
                assert list(map(int, decision["command"].split()[3:])) == [0, unit, 0, 7, y, x2, y2, expected, *origin]
                check_dispatch(decision, None if i else held)
                local = archives(c, i, sequence)
                assert local == c.call("audit")
                if i == 0:
                    assert local[f"unit-0-{unit}.bin"]
                correction, = c.call("corrections")
                reported = dict(owner=0, observed=expected, expected=expected, after=expected)
                if faulty == i:
                    reported.update(before=before+delta, budget=before)
                assert correction == reported, correction
                status = c.call("check")
                assert not status["repaired"] and not status["reconnect"]
                assert status["client"] == (joined if i else created)["client"]
                receipt.append(dict(decision=decision, correction=correction, first=local))
            origin = [x2, y2, expected]
            receipts.append(receipt)
        assert actor.call("end") == {"closed": True}
        return receipts


def main():
    args = arguments(__doc__)
    run = Path(tempfile.mkdtemp(prefix="launcher-prior-", dir=args.stage))
    print(run, flush=True)
    results = []
    for faulty in (0, 1):
        # A one-point excess on the last route changes which tile ends this turn.
        delta = 1 if faulty == 0 else -1
        first = (6, -1, 7, 6, 60)
        for steps in ([first, (7, delta, 7, 7, 0)], [first, (5, delta, 7, 5, -60)],
                      [(5, -15, 7, 5, -60)], [first, (8, 1, 6, 7, 0)]):
            receipts = play(args, run / str(len(results)), faulty, steps)
            results.append(dict(faulty=faulty, steps=steps, receipts=receipts))
            (run / "results.json").write_text(json.dumps(results, indent=2))
            print("pass", faulty, [row[faulty]["correction"] for row in receipts], flush=True)


if __name__ == "__main__":
    main()
