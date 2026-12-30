# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Compare building progress and the real SDK city checks across a Standard match."""
import json
from pathlib import Path
import tempfile

from fields import archives, clear_archives
from launcher import Launcher, next_pair
from online import arguments


def sample_city(clients, sequence, owner, city):
    actor = clients[owner]
    name = f"city-{owner}-{city}.bin"
    local = archives(actor, owner, sequence)[name]
    ref = actor.call("audit")[name]
    checks = [actor.call("verify_city", city=city, packet=local)]
    for i, c in enumerate(clients):
        packet = ref if i == owner else local
        (c.run / "incoming.bin").write_bytes(bytes.fromhex(packet))
        checks.append(c.call("receive_city", owner=owner, city=city))
    assert [r["bytes"] for r in checks] == [len(p)//2 for p in (local, ref, local)]
    return dict(equal=local == ref, checks=checks)


def play(args, stage, run, control):
    with Launcher(args, stage, run, 0) as a, Launcher(args, stage, run, 1) as b:
        clients = (a, b)
        created = a.call("create")
        sequence = created["sequence"]
        joined = b.call("join", room=created["room"], sequence=sequence)
        ids = [created["client"], joined["client"]]
        report = dict(control=control, clients=ids, steps=[])

        def act(client, action, expected, fault_after_check=None):
            nonlocal sequence
            assert client.call(action)["sequence"] == sequence
            sequence += 1
            assert next_pair(clients, fault_after_check) == [dict(turn=expected, sequence=sequence)] * 2

        def check(repaired=None):
            states = [c.call("check") for c in clients]
            for i, state in enumerate(states):
                assert state["client"] == ids[i] and state["sequence"] == sequence
                assert state["repaired"] == (i == repaired) and state["reconnect"] is None
            return [s["view"] for s in states]

        views = check()
        for turn in range(40):
            for i, client in enumerate(clients):
                if not views[i]["player"]["draft"]["locked"]:
                    act(client, "pick", turn)
            act(a, "prepare", turn)
            seat = 1 if turn == 27 else 0
            act(clients[1-seat], "complete", turn)
            before = check()
            if turn in (26, 37):
                for c in clients:
                    clear_archives(c)
                assert a.call("reset_deltas") == dict(sequence=sequence)
            if turn in (27, 38):
                # Even the two capitals can share the same city ID.
                city = before[seat]["city"]
                assert city["id"] == before[1-seat]["city"]["id"]
                assert city["queue"] == 1 and city["unit"] == -1
                assert (city["building"], city["production100"]) == ((28, 1600) if seat else (122, 1800))
                drift = clients[seat].call("fault")
                assert all(drift[k] == city[k] for k in drift if k != "production100")
                assert drift["production100"] == city["production100"] + 100
                early = sample_city(clients, sequence, seat, city["id"])
                assert early["equal"] and not any(r["mismatches"] for r in early["checks"])
                # Both cases require automatic repair. The negative control
                # then reintroduces the fault after both players have clicked.
                fix = not control or turn != 38
                record = dict(seat=seat, turn=turn, before=city, drift=drift, early=early, repaired=fix)
                report["steps"].append(record)
            act(clients[seat], "complete", turn+1, seat if control and turn == 38 else None)
            if turn in (27, 38):
                record["automatic"] = clients[seat].call("turn_check")
                assert record["automatic"] == dict(turn=turn, sequence=sequence-1, repaired=True)
                after = clients[seat].call("city_state")
                next_sync = sample_city(clients, sequence, seat, city["id"])
                record.update(after=after, next_sync=next_sync)
                print(turn, "repaired", fix, "next city", after, "SDK", next_sync, flush=True)
                if not fix:
                    assert after["turn"] == 39 and after["queue"] == 0 and after["building"] == -1
                    # Only the early finisher emitted the two changed fields.
                    # Reading the referee's shorter delta does not expose them.
                    assert not next_sync["equal"]
                    assert [r["mismatches"] for r in next_sync["checks"]] == [2, 0, 2]
                    break
                assert next_sync["equal"] and not any(r["mismatches"] for r in next_sync["checks"])
                if seat == 0:
                    assert after["building"] == 122 and after["production100"] == 2500
            views = check()
        if not control:
            assert views[0]["city"]["queue"] == 0 and views[0]["city"]["turn"] == 40
            report["settled"] = views[0]["city"]
        assert a.call("end") == {"closed": True}
        return report


def main():
    args = arguments(__doc__)
    stage = args.stage.resolve()
    run = Path(tempfile.mkdtemp(prefix="launcher-building-", dir=stage))
    print(run, flush=True)
    cases = []
    for control in (True, False):
        cases.append(play(args, stage, run / ("control" if control else "repair"), control))
        (run / "results.json").write_text(json.dumps(cases, indent=2))


if __name__ == "__main__":
    main()
