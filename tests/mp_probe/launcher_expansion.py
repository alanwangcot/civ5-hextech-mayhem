# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Train settlers, found two additional cities and repair just one owner's production."""
import json
from pathlib import Path
import tempfile

from fields import archives, clear_archives
from launcher import Launcher, check_dispatch, select_orders
from online import arguments
from production_popup import attach_popup


class ProductionClient(Launcher):
    def _launch(self, args, settings):
        attach_popup(self.run, args)
        super()._launch(args, settings)


def main():
    args = arguments(__doc__)
    stage = args.stage.resolve()
    run = Path(tempfile.mkdtemp(prefix="launcher-expansion-", dir=stage))
    print(run, flush=True)
    with ProductionClient(args, stage, run, 0) as a, ProductionClient(args, stage, run, 1) as b:
        clients = (a, b)
        created = a.call("create")
        turn, sequence = 0, created["sequence"]
        joined = b.call("join", room=created["room"], sequence=sequence)
        ids = [created["client"], joined["client"]]
        report = dict(clients=ids, settled=[], checks=[], repairs=[], steps=[], clicks=[], receipts=[])

        def receipts(missed=(0, 0)):
            # An accepted order is applied once to each replica, including after replay.
            counts = [c.call("popup_counts") for c in clients]
            for i, count in enumerate(counts):
                assert count["sent"] == sum(row["seat"] == i for row in report["clicks"])
                assert count["applied"] == len(report["clicks"]) - missed[i]
            report["receipts"].append(dict(turn=turn, sequence=sequence, counts=counts))

        def receive(advance=False):
            nonlocal turn, sequence
            turn += advance
            sequence += 1
            for c in clients:
                c.write(dict(op="next"))
            for c in clients:
                assert c.read("next") == dict(turn=turn, sequence=sequence)

        def act(c, action, advance=False, **fields):
            assert c.call(action, **fields) == dict(turn=turn, sequence=sequence)
            receive(advance)
            if action == "popup":
                receipts()

        def views(repaired=None):
            states = [c.call("check") for c in clients]
            for i, state in enumerate(states):
                assert state["client"] == ids[i] and state["sequence"] == sequence
                assert state["repaired"] == (i == repaired) and state["reconnect"] is None
            return [s["view"] for s in states]

        def choose(i, city, name):
            row = next(r for r in clients[i].call("production") if r["name"] == name and r["city"] == city)
            report["clicks"].append(dict(turn=turn, sequence=sequence, seat=i, **row))
            return {k: row[k] for k in ("city", "kind", "item")}

        def reject_found(i, target):
            assert clients[i].call("found", unit=24576, target=target) == dict(turn=turn, sequence=sequence)
            assert clients[i].call("next") == dict(turn=turn, sequence=sequence, stale=True)

        def walk(i, target):
            nonlocal sequence
            sequence += 1
            command = dict(op="select", sequence=sequence, unit=24576, target=target)
            held = select_orders(clients, {i: command})[i]
            assert held["order"] == [turn, i, 24576, 0, *target, 0, 0]
            for seat, c in enumerate(clients):
                assert c.read("next") == dict(turn=turn, sequence=sequence)
                check_dispatch(c.call("movement"), held if i == seat else None)
            unit = next(u for u in views()[i]["player"]["units"] if u["id"] == 24576)
            assert unit["type"] == "UNIT_SETTLER" and [unit["x"], unit["y"]] == target
            report["steps"].append(dict(turn=turn, unit=unit))

        # These visible Standard paths avoid the barbarians near both starts.
        routes = ([[42, 43], [42, 44], [41, 44], [40, 45], [40, 46]],
                  [[57, 23], [57, 22], [57, 21], [57, 20]])
        opening = views()
        assert all(not v["otherCities"] and not v["city"] for v in opening)
        while turn < 23:
            if not opening[0]["player"]["draft"]["locked"]:
                for c in clients:
                    act(c, "pick")
            if turn == 15:
                reject_found(0, [42, 42])  # Cannot found a city on the existing capital.
            for i, path in enumerate(routes):
                leg = turn - 15
                if 0 <= leg < len(path):
                    walk(i, path[leg])
                if leg == len(path):
                    act(clients[i], "found", unit=24576, target=path[-1])
                    reject_found(i, path[-1])  # Receipt retried after consuming the settler.
            act(a, "prepare", kind="manual")
            prepared = views()
            for i, c in enumerate(clients):
                capital = prepared[i]["city"]
                secondary = prepared[i]["otherCities"]
                assert capital["id"] == 8192 and len(secondary) == int(turn >= 20-i)
                if turn == 20-i:
                    assert secondary[0]["id"] == 16385 and not secondary[0]["queue"]
                    assert not any(u["type"] == "UNIT_SETTLER" for u in prepared[i]["player"]["units"])
                    report["settled"].append(dict(turn=turn, seat=i, city=secondary[0]))
                if not capital["queue"]:
                    name = ("BUILDING_MONUMENT" if turn == 0 else "UNIT_SETTLER" if turn < 10 else
                            "BUILDING_GRANARY" if turn < 16 else "BUILDING_SHRINE" if turn == 20 else "UNIT_WORKER")
                    capital_order = choose(i, 8192, name)
                    if turn == 20:
                        # Two cities await production at once. Seat 0 misses its capital
                        # receipt, then loses the other city's request while offline.
                        assert i == 0 and secondary[0]["queue"] == 0
                        a.call("popup", **capital_order)
                        sequence += 1
                        assert b.call("next") == dict(turn=turn, sequence=sequence)
                        receipts((1, 0))
                        a.call("disconnect")
                        a.call("popup", **choose(0, 16385, "BUILDING_SHRINE"))
                        receipts((2, 1))
                        recovery = a.call("next")
                        restored = recovery["restored"]
                        assert restored["client"] == ids[0] and restored["room"] == created["room"]
                        assert restored["sequence"] == sequence and restored["replayed"] == 1 and recovery["retried"]
                        receipts((1, 1))
                        report["recovery"] = recovery
                        receive()
                        receipts()
                        for replica in clients:
                            assert replica.call("repeat") == dict(turn=turn, sequence=sequence)
                        receipts()
                    else:
                        act(c, "popup", **capital_order)
                if turn == 19 and i == 1:
                    # The capital already has orders. The new city alone must
                    # block the native control and the server's turn completion.
                    assert capital["queue"] == 1
                    c.call("turn_begin")
                    status = c.call("turn_status")
                    assert not status["canEnd"] and status["blocker"] == 2 and not status["held"]
                    c.call("early_complete")
                    assert c.call("next") == dict(stale=True, turn=turn, sequence=sequence)
                    assert c.call("turn_status") == status
                    report["blocked"] = status
                    act(c, "popup", **choose(i, 16385, "BUILDING_SHRINE"))
                    assert c.call("turn_status")["canEnd"]
                assert not c.call("production")
            act(a, "complete")
            views()
            if turn >= 20:
                for c in clients:
                    clear_archives(c)
                assert a.call("reset_deltas") == dict(sequence=sequence)
            act(b, "complete", advance=True)
            opening = views()
            if turn in (21, 22):
                seat = turn-21
                target = opening[seat]["otherCities"][0]
                assert target["owner"] == seat and target["id"] == 16385
                assert target["building"] == 122 and target["queue"] == 1
                drift = clients[seat].call("fault", city=target["id"])
                assert drift["id"] == 16385 and drift["owner"] == seat
                assert drift["production100"] == target["production100"] + 100
                assert views(repaired=seat) == opening
                report["repairs"].append(dict(turn=turn, seat=seat, drift=drift, views=opening))
                print("Repaired", seat, "city", target["id"], drift["production100"], "to", target["production100"], flush=True)
            if turn >= 21:
                for i, c in enumerate(clients):
                    local = archives(c, i, sequence)
                    assert local == c.call("audit")
                    for city in (8192, 16385):
                        packet = local[f"city-{i}-{city}.bin"]
                        checks = [c.call("verify_city", city=city, packet=packet)]
                        for receiver in clients:
                            (receiver.run / "incoming.bin").write_bytes(bytes.fromhex(packet))
                            checks.append(receiver.call("receive_city", owner=i, city=city))
                        assert checks == [dict(bytes=len(packet)//2, mismatches=0)]*3
                        report["checks"].append(dict(turn=turn, seat=i, city=city, checks=checks))
            (run / "results.json").write_text(json.dumps(report, indent=2))
        assert a.call("end") == {"closed": True}
        print("Turn", turn, "orders", sequence-created["sequence"], "city reads", len(report["checks"])*3, flush=True)


if __name__ == "__main__":
    main()
