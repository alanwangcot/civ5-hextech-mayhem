# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Select the opening scout and monument from the two capitals' own production menus."""
import json
import os
from pathlib import Path
import tempfile

from fields import clear_archives
from launcher import Launcher, next_pair
from launcher_building import sample_city
from online import arguments


def play(args, stage, run, fault, builder):
    with Launcher(args, stage, run, 0) as a, Launcher(args, stage, run, 1) as b:
        clients = (a, b)
        created = a.call("create")
        turn, sequence = 0, created["sequence"]
        joined = b.call("join", room=created["room"], sequence=sequence)
        ids = [created["client"], joined["client"]]
        report = dict(fault=fault, builder=builder, clients=ids, cities=[], checks=[])

        def receive(advance=False):
            nonlocal turn, sequence
            turn += advance
            sequence += 1
            assert next_pair(clients) == [dict(turn=turn, sequence=sequence)] * 2

        def act(c, action, advance=False, **fields):
            assert c.call(action, **fields) == dict(turn=turn, sequence=sequence)
            receive(advance)

        def views(repaired=None):
            states = [c.call("check") for c in clients]
            for i, state in enumerate(states):
                assert state["client"] == ids[i] and state["sequence"] == sequence
                assert state["repaired"] == (i == repaired) and state["reconnect"] is None
            return [s["view"] for s in states]

        def reject(c, order):
            assert c.call("produce", **order) == dict(turn=turn, sequence=sequence)
            assert c.call("next") == dict(rejected=True, turn=turn, sequence=sequence)

        def choose(seat, name):
            row = next(r for r in clients[seat].call("production") if r["name"] == name)
            return {k: row[k] for k in ("city", "kind", "item")}

        act(a, "pick")
        act(b, "pick")
        act(a, "prepare", kind="manual")
        opening = views()
        city = opening[0]["city"]["id"]
        for i, c in enumerate(clients):
            capital = opening[i]["city"]
            assert capital["id"] == city and capital["owner"] == i and capital["queue"] == 0
            assert not c.call("turn_status")["canEnd"]
        orders = [choose(i, "BUILDING_MONUMENT" if i == builder else "UNIT_SCOUT") for i in range(2)]
        report["orders"] = orders
        # A granary and archer require technologies that neither player knows.
        reject(a, dict(city=city, kind="construct", item=40))
        reject(b, dict(city=city, kind="train", item=81))
        reject(a, dict(orders[0], city=city+1))
        assert views() == opening
        if fault == "production":
            # Kill the referee after saving the choice but before broadcasting.
            clients[builder].call("produce", **orders[builder])
            for c in clients:
                c.write(dict(op="next"))
            recovery = [c.read("next") for c in clients]
            sequence += 1
            for r in recovery:
                status = r["restored"]
                assert not r["retried"] and status["sequence"] == sequence and status["replayed"] == 1
                assert status["coordinator"] != created["coordinator"] and status["worker"] != created["worker"]
            act(clients[1-builder], "produce", **orders[1-builder])
        else:
            if fault == "request":
                b.call("disconnect")
            # Both players choose while the other's order is still unread.
            for c, order in zip(clients, orders):
                c.write(dict(op="produce", **order))
            for c in clients:
                assert c.read("produce") == dict(turn=turn, sequence=sequence)
                assert c.call("city_state")["queue"] == 0
            accepted = 1 if fault == "request" else 2
            for _ in range(accepted):
                sequence += 1
                assert a.call("next") == dict(turn=turn, sequence=sequence)
            if fault == "reply":
                b.call("disconnect")
            recovery = b.call("next")
            assert recovery["restored"]["sequence"] == sequence and recovery["restored"]["replayed"] == accepted
            assert recovery["retried"] == (fault == "request")
            if recovery["retried"]:
                receive()
        report["recovery"] = recovery
        assert sequence == created["sequence"] + 5
        for i, c in enumerate(clients):
            assert c.call("repeat") == dict(turn=turn, sequence=sequence)
            reject(c, orders[i])
            assert c.call("production") == [] and c.call("turn_status")["canEnd"]
        chosen = views()
        for i, order in enumerate(orders):
            state = chosen[i]["city"]
            assert state["queue"] == 1 and state["production100"] == 0
            assert state["building" if i == builder else "unit"] == order["item"]
        # Keep the same queues until completion and test both corrections.
        done = set()
        while len(done) < 2:
            assert turn < 9
            if turn:
                act(a, "prepare", kind="manual")
                for i in sorted(done):
                    if not clients[i].call("city_state")["queue"]:
                        act(clients[i], "produce", **choose(i, "UNIT_WORKER"))
            act(a, "complete")
            views()
            for c in clients:
                clear_archives(c)
            assert a.call("reset_deltas") == dict(sequence=sequence)
            act(b, "complete", advance=True)
            opened = views()
            for i, c in enumerate(clients):
                state = opened[i]["city"]
                if turn == 1:
                    drift = c.call("fault")
                    assert drift["production100"] == state["production100"] + 100
                    assert views(repaired=i) == opened
                sample = sample_city(clients, sequence, i, city)
                assert sample["equal"] and not any(r["mismatches"] for r in sample["checks"])
                report["checks"].append(sample)
                if i not in done:
                    if state["queue"] == 0:
                        done.add(i)
                    else:
                        assert state["queue"] == 1 and state["building" if i == builder else "unit"] == orders[i]["item"]
            report["cities"].append([v["city"] for v in opened])
        units = opened[1-builder]["player"]["units"]
        assert sum(u["type"] == "UNIT_SCOUT" for u in units) == 1
        assert not any(r["name"] == "BUILDING_MONUMENT" for r in clients[builder].call("production"))
        assert a.call("end") == {"closed": True}
        print(fault, "through", turn, "orders", sequence-created["sequence"], "checks", len(report["checks"])*3, flush=True)
        return report


def main():
    args = arguments(__doc__)
    stage = args.stage.resolve()
    run = Path(tempfile.mkdtemp(prefix="launcher-production-", dir=stage))
    print(run, flush=True)
    cases = [("reply", 1), ("request", 0)]
    if os.getenv("CHM_TEST_OUTAGE") == "production":
        cases.insert(0, ("production", 1))
    results = []
    for fault, builder in cases:
        results.append(play(args, stage, run / fault, fault, builder))
        (run / "results.json").write_text(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
