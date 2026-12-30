# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Keep two independent SDK selections when their clicks land in different windows."""
from contextlib import ExitStack
import json
import os
from pathlib import Path
import tempfile

from fields import archives, clear_archives
from launcher import Launcher, check_dispatch, select_orders, next_pair
from launcher_mission import added_delays
from online import arguments
from windows import HALF, TARGET, midpoint


def play(args, stage, folder, case):
    with ExitStack() as stack:
        clients = [stack.enter_context(Launcher(args, stage, folder, i)) for i in range(2)]
        a, b = clients
        created = a.call("create")
        sequence = created["sequence"]
        seats = [created, b.call("join", room=created["room"], sequence=sequence)]
        assert seats[0]["client"] != seats[1]["client"] and seats[0]["build"] == seats[1]["build"]
        resolved = [0, 0]
        remaining = {}

        def act(client, op, advance=False):
            nonlocal sequence
            assert client.call(op) == dict(turn=0, sequence=sequence)
            sequence += 1
            assert next_pair(clients) == [dict(turn=int(advance), sequence=sequence)] * 2

        def check(turn=0):
            results = [c.call("check") for c in clients]
            for i, result in enumerate(results):
                assert result["client"] == seats[i]["client"] and result["sequence"] == sequence
                assert not result["repaired"] and result["reconnect"] is None
                assert result["view"]["seat"] == i and result["view"]["player"]["turn"] == turn
            return [r["view"] for r in results]

        def clear():
            for c in clients:
                clear_archives(c)
            assert a.call("reset_deltas") == dict(sequence=sequence)

        def receive(inputs):
            nonlocal sequence
            sequence += 1
            expected = dict(turn=0, sequence=sequence)
            assert [c.read("next") for c in clients] == [expected] * 2
            decisions = [c.read("movement") for c in clients]
            assert [c.read("repeat") for c in clients] == [expected] * 2
            command = decisions[0]["command"]
            head, action, center, *fields = command.split()
            assert (head, action) == ("duel", "steps") and len(fields) == 11 * len(inputs)
            assert sorted(map(int, fields[::11])) == sorted(inputs)
            for start in range(0, len(fields), 11):
                step = list(map(int, fields[start:start+11]))
                owner = step[0]
                held, nonce = inputs[owner]
                assert int(center) == midpoint(held["stamp"])
                order = held["order"]
                assert step[:7] == [*order[1:6], *order[4:6]]
                source = next(u for u in held["view"]["player"]["units"] if u["id"] == order[2])
                assert step[8:] == [source["x"], source["y"], source["moves"]]
                remaining[owner] = step[7]
                resolved[owner] = nonce
                assert decisions[owner]["gate_sequence"] == nonce
            for i, d in enumerate(decisions):
                assert d["sequence"] == sequence and d["command"] == command
                assert d.get("passive", False) == (i not in inputs)
                assert d["phase"] == dict(turn=0, active=[True, True], sent=0, resolved=resolved[i])
                assert d["applied_ms"] >= d["released_ms"] >= TARGET
                check_dispatch(d, inputs[i][0] if i in inputs else None)
            return decisions

        for client in clients:
            act(client, "pick")
        options = [c.call("choices") for c in clients]
        moves = [choices[0] for choices in options]

        def position(views, i):
            unit = next(u for u in views[i]["player"]["units"] if u["id"] == moves[i]["unit"])
            assert [unit["x"], unit["y"]] == [moves[i]["toX"], moves[i]["toY"]]
            return unit["moves"]

        before = check()
        clear()
        first = int(case == "late")
        later = 1 - first
        delays = added_delays(seats, (150, 50, 0) if case == "inverted" else None, 0)
        pause = {"late": 155, "inverted": 28}.get(case, 35)
        nonce = sequence + 1
        commands = {i: dict(op="select", sequence=nonce, unit=m["unit"], target=[m["toX"], m["toY"]],
                            pause_ms=pause if i == later else 0, up=delays[i]["up"])
                    for i, m in enumerate(moves)}
        earlier = []
        if case in ("pair", "backlog", "rejoin"):
            # B's downlink stalls. A walks out and back, either sharing
            # the return window with B or finishing before B's first click.
            for target in ([[7, 6]] if case == "pair" else [[7, 6], [7, 7]]):
                m = next(m for m in options[0] if [m["toX"], m["toY"]] == target)
                held = a.call("select", unit=m["unit"], target=target, sequence=sequence+1)
                assert held["order"] == [0, 0, m["unit"], 0, *target, 0, 0]
                assert held["held"] == dict(sent=0, order=held["order"])
                sequence += 1
                expected = dict(turn=0, sequence=sequence)
                assert a.call("next") == a.call("repeat") == expected
                d = a.call("movement")
                assert d["sequence"] == d["gate_sequence"] == sequence
                assert d["phase"]["resolved"] == sequence and not d["phase"]["sent"]
                assert d["applied_ms"] >= d["released_ms"] >= TARGET
                check_dispatch(d, held)
                resolved[0] = sequence
                earlier.append(dict(selected=held, decision=d))
                if len(earlier) == 1:
                    options[0] = a.call("choices")
                    moves[0] = next(m for m in options[0] if [m["toX"], m["toY"]] == [7, 7])
            current = a.call("check")
            assert not current["repaired"] and current["sequence"] == sequence
            before[0] = current["view"]
            commands[1]["pause_ms"] = 0
            if case == "pair":
                commands[0].update(target=[7, 7], sequence=sequence+1)
                for cmd in commands.values():
                    cmd["click_at"] = midpoint(earlier[0]["selected"]["stamp"]) + 500
            else:
                remaining[0] = 0
                assert position(before, 0) == 0
                del commands[0]
            if case == "rejoin":
                b.call("disconnect")  # Discard the two unread replies and lose B's outbound click.
        selected = select_orders(clients, commands)
        for i, held in selected.items():
            assert held["client"] == seats[i]["client"] and held["view"] == before[i]
            assert held["order"] == [0, i, moves[i]["unit"], 0, *commands[i]["target"], 0, 0]
            assert held["held"] == dict(sent=0, order=held["order"])
        centers = {i: midpoint(s["stamp"]) for i, s in selected.items()}
        if not earlier:
            assert centers[first] < centers[later], centers
        result = dict(case=case, seats=seats, selected=selected, decisions=[], sync_bytes={}, earlier=earlier)
        if earlier and case != "rejoin":
            for prior in earlier:
                expected = dict(turn=0, sequence=prior["decision"]["sequence"])
                assert b.read("next") == b.call("repeat") == expected
                d = prior["observer"] = b.call("movement")
                assert d["passive"] and d["command"] == prior["decision"]["command"]
                assert d["phase"] == dict(turn=0, active=[True, True], sent=0, resolved=0)
                check_dispatch(d)
                b.write(dict(op="next"))
            if case == "pair":
                assert centers[0] == centers[1] == commands[0]["click_at"], centers
            for c in clients:
                c.write(dict(op="movement"))
                c.write(dict(op="repeat"))
            inputs = {i: (held, commands[i]["sequence"]) for i, held in selected.items()}
            result["decisions"].append(receive(inputs))
            result["timing"] = a.call("step_timing")
        elif case in ("between", "rejoin"):
            # Only seat 0's steps were journaled. Cancel B's lost click once
            # after replaying all of A's moves, then allow an explicit retry.
            sequence += 2 if case == "between" else 1
            receipts = [c.read("next") for c in clients]
            if case == "between" and os.getenv("CHM_TEST_STALL") == "1":
                assert receipts[0]["elapsed_ms"] >= 12000
            expected = dict(sequence=sequence, turn=0)
            for i, receipt in enumerate(receipts):
                assert clients[i].call("repeat") == expected
                if case == "rejoin" and i == 0:
                    assert receipt == expected
                    continue
                welcome = receipt["restored"]
                assert welcome["replayed"] == sequence - nonce + 1 and not receipt["retried"]
                assert welcome["sequence"] == sequence and welcome["room"] == created["room"]
                assert welcome["client"] == seats[i]["client"]
                for process in ("coordinator", "worker"):
                    assert (welcome[process] != created[process]) == (case == "between")
            cancel = b.call("movement")
            assert a.call("movement") is None and cancel["command"] == "duel cancel"
            assert cancel["sequence"] == sequence and cancel["gate_sequence"] == nonce
            assert cancel["phase"] == dict(turn=0, active=[True, True], sent=0, resolved=nonce)
            check_dispatch(cancel, selected[1])
            resolved[:] = [sequence - 1, nonce]
            restored = check()
            remaining[0] = position(restored, 0)
            assert restored[1] == before[1] and not archives(b, 1, sequence)
            name = f"unit-0-{moves[0]['unit']}.bin"
            packet = archives(a, 0, sequence)[name]
            source = a.call("audit")[name]
            assert packet == source
            result["sync_bytes"][0] = len(packet)//2
            checks = [a.call("verify_unit", unit=moves[0]["unit"], packet=packet)]
            for c in clients:
                (c.run / "incoming.bin").write_bytes(bytes.fromhex(source))
                checks.append(c.call("receive_unit", owner=0, unit=moves[0]["unit"]))
            assert all(c["bytes"] and not c["mismatches"] for c in checks)
            clear()
            retry = select_orders(clients, {1: dict(commands[1], sequence=sequence+1, pause_ms=0)})[1]
            assert retry["order"] == selected[1]["order"] and retry["view"] == before[1]
            for c in clients:
                c.write(dict(op="movement"))
                c.write(dict(op="repeat"))
            result.update(receipts=receipts, canceled=cancel, restored=restored, retry=retry, checks=checks)
            result["decisions"].append(receive({1: (retry, sequence+1)}))
        else:
            # Read both broadcasts on the launchers without a driver round trip
            # between them. Never report state against an intermediate sequence.
            for c in clients:
                for op in ("movement", "repeat", "next", "movement", "repeat"):
                    c.write(dict(op=op))
            for actor in (first, later):
                result["decisions"].append(receive({actor: (selected[actor], nonce)}))
            timing = result["timing"] = a.call("step_timing")
            assert len(timing) == 2
            for index, actor in enumerate((first, later)):
                t = timing[index]
                assert t["sequence"] == nonce + index and t["center"] == centers[actor]
                (arrival, seat, stamp), = t["arrivals"]
                assert seat == actor and stamp == selected[actor]["stamp"]
                assert stamp <= arrival <= centers[actor] + HALF <= t["began"] <= t["committed"]
            if case == "inverted":
                assert timing[0]["arrivals"][0][0] > timing[1]["arrivals"][0][0], timing
            elif case == "late":
                click = centers[later] + result["decisions"][1][later]["native"]["selection"][6]
                shown = centers[first] + min(d["native"]["dispatch"][0][6] for d in result["decisions"][0])
                assert timing[0]["committed"] < click < shown
            else:
                assert timing[1]["arrivals"][0][0] < timing[0]["began"]

        for i, c in enumerate(clients):
            local = archives(c, i, sequence)
            assert local == c.call("audit")
            if i not in result["sync_bytes"]:
                result["sync_bytes"][i] = len(local[f"unit-{i}-{moves[i]['unit']}.bin"])//2
                assert result["sync_bytes"][i] > 0
        after = result["after"] = check()
        assert [position(after, i) for i in range(2)] == [remaining[0], remaining[1]]
        act(a, "prepare")
        check()
        act(a, "complete")
        check()
        act(b, "complete", advance=True)
        result["following"] = check(1)
        assert a.call("end") == {"closed": True}
        return result


def main():
    args = arguments(__doc__)
    stage = args.stage.resolve()
    run = Path(tempfile.mkdtemp(prefix="launcher-stagger-", dir=stage))
    print(run, flush=True)
    cases = ["early", "late", "inverted", "pair", "backlog", "rejoin"]
    if os.getenv("CHM_TEST_OUTAGE") == "between":
        cases.insert(0, "between")
    reports = []
    for case in cases:
        report = play(args, stage, run / case, case)
        reports.append(report)
        (run / "results.json").write_text(json.dumps(reports, indent=2))
        print(case, "first SDK bytes", report["sync_bytes"], "turn 1 verified", flush=True)


if __name__ == "__main__":
    main()
