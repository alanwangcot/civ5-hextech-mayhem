# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Both launchers must detect late drift before either crosses the final turn barrier."""
from contextlib import ExitStack
import json
from pathlib import Path
import tempfile
from time import sleep

from fields import clear_archives
from launcher import Launcher, next_pair
from online import arguments


def main():
    args = arguments(__doc__)
    stage = args.stage.resolve()
    run = Path(tempfile.mkdtemp(prefix="launcher-barrier-", dir=stage))
    print(run, flush=True)
    with ExitStack() as stack:
        clients = [stack.enter_context(Launcher(args, stage, run, i)) for i in range(2)]
        a, b = clients
        initial = a.call("create")
        sequence = initial["sequence"]
        joined = b.call("join", room=initial["room"], sequence=sequence)
        ids = [initial["client"], joined["client"]]
        cases = []

        def act(client, op):
            nonlocal sequence
            assert client.call(op) == dict(turn=turn, sequence=sequence)
            sequence += 1
            assert next_pair(clients) == [dict(turn=turn, sequence=sequence)] * 2

        for turn, case in enumerate(("last", "first", "simultaneous", "rejoin")):
            faulty = int(case != "first")
            actor = clients[faulty]
            if not turn:
                for c in clients:
                    act(c, "pick")
                    clear_archives(c)
                a.call("reset_deltas")
            if case == "simultaneous":
                choice = actor.call("choices")[0]
                sequence += 1
                actor.call("select", sequence=sequence, unit=choice["unit"], target=[choice["toX"], choice["toY"]])
                assert next_pair(clients) == [dict(turn=turn, sequence=sequence)] * 2
            act(a, "prepare")
            if case == "simultaneous":
                before = next(u for u in actor.call("check")["view"]["player"]["units"] if u["id"] == choice["unit"])
                assert before["moves"] == 0
                reference = actor.call("audit")
                for c in clients:
                    c.write(dict(op="complete"))
                for c in clients:
                    assert c.read("complete") == dict(turn=turn, sequence=sequence)
                sequence += 1
                assert next_pair(clients) == [dict(turn=turn, sequence=sequence)] * 2
            else:
                act(a, "complete")
                # These reports would once have admitted a later, altered view.
                states = [c.call("check") for c in clients]
                assert all(s["sequence"] == sequence and not s["repaired"] for s in states)
                before = states[faulty]["view"]["city"]
                reference = actor.call("audit")

            if case == "simultaneous":
                changed = actor.call("unit_fault", unit=before["id"])
                drift = next(u for u in changed["units"] if u["id"] == before["id"])
                assert drift == dict(before, moves=1)
                kind = "unit"
            else:
                drift = actor.call("fault")
                assert drift["production100"] == before["production100"] + 100
                kind = "city"
                assert b.call("complete") == dict(turn=turn, sequence=sequence)
            if case == "rejoin":
                # Drop the final click receipt before the launcher sees the hold.
                b.call("disconnect")
            other = clients[1-faulty]
            other.write(dict(op="next"))
            if case == "first":
                sleep(.3)
                assert not actor.call("turn_status")["all"]
            if case == "rejoin":
                recovery = actor.call("next", audit=True)
                info = recovery["restored"]
                assert info["held"] and info["sequence"] == sequence and info["client"] == ids[faulty]
                assert not recovery["retried"] and not info["replayed"]
            actor.write(dict(op="next", audit=case != "rejoin"))
            expected = dict(turn=turn+1, sequence=sequence+1)
            assert [c.read("next") for c in clients] == [expected] * 2
            checks = [c.call("turn_check") for c in clients]
            for i, c in enumerate(clients):
                assert checks[i] == dict(turn=turn, sequence=sequence, repaired=i == faulty)
                assert c.call("repeat") == expected
                barrier = c.call("turn_controls")["barrier"]
                assert barrier["all"] and barrier["sent"] == turn+1
            name = f"{kind}-{faulty}-{before['id']}.bin"
            data = (actor.run / name).rename(actor.run / f"{sequence}-{name}").read_bytes()
            assert data and data.hex() == reference[name]
            sequence += 1
            results = [c.call("check") for c in clients]
            assert [s["client"] for s in results] == ids
            assert all(not s["repaired"] and s["sequence"] == sequence for s in results)
            cases.append(dict(case=case, drift=drift, checks=checks, archive=name, first_bytes=len(data), after=results))
            print(case, "repaired by launcher", faulty, name, len(data), "bytes", flush=True)

        assert a.call("end") == {"closed": True}
        (run / "results.json").write_text(json.dumps(cases, indent=2))


if __name__ == "__main__":
    main()
