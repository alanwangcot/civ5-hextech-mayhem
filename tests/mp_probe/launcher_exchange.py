# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Two full-health archers use the same command windows as ordinary movement."""
from contextlib import ExitStack
import json
import os
from pathlib import Path
import tempfile

from fields import archives, clear_archives, visible_archer
from launcher import Launcher, check_dispatch, select_orders, next_pair
from launcher_mission import added_delays
from online import arguments
from windows import HALF, TARGET, midpoint


def play(args, stage, folder, case):
    with ExitStack() as stack:
        clients = [stack.enter_context(Launcher(args, stage, folder, i)) for i in range(2)]
        return fight(clients, case)


def fight(clients, case):
    a, b = clients
    turn = 0
    created = a.call("create")
    sequence = created["sequence"]
    seats = [created, b.call("join", room=created["room"], sequence=sequence)]
    assert seats[0]["client"] != seats[1]["client"] and seats[0]["build"] == seats[1]["build"]

    def act(client, op, advance=False, **extra):
        nonlocal sequence
        assert client.call(op, **extra) == dict(turn=turn, sequence=sequence)
        sequence += 1
        assert next_pair(clients) == [dict(turn=turn+advance, sequence=sequence)] * 2

    def archer(view):
        return next((u for u in view["player"]["units"] if u["type"] == "UNIT_ARCHER"), None)

    def check(turn=0):
        states = [c.call("check") for c in clients]
        for i, state in enumerate(states):
            assert state["client"] == seats[i]["client"] and state["sequence"] == sequence
            assert not state["repaired"] and state["reconnect"] is None
            assert state["view"]["seat"] == i and state["view"]["player"]["turn"] == turn
        views = [s["view"] for s in states]
        assert views[0]["seed"] == views[1]["seed"]
        for i, view in enumerate(views):
            own = archer(view)
            other = views[1-i]
            # The defeated seat can lose sight of the surviving archer.
            if visible_archer(other) or own and archer(other):
                assert own and visible_archer(other) == {k: own[k] for k in ("owner", "id", "x", "y", "hp")}
        return views

    for client in clients:
        act(client, "pick")
    act(a, "encounter", kind="exchange")
    before = check()
    sustained = case in ("sustained", "slow-first")
    rounds = []
    for turn in range(4 if sustained else 1):
        lethal = turn == 3
        archers = [archer(view) for view in before]
        if not turn:
            assert before[0]["seed"] == 3172741672
            assert all((u["hp"], u["xp"], u["moves"]) == (100, 0, 120) for u in archers)
        for c in clients:
            clear_archives(c)
        assert a.call("reset_deltas") == dict(sequence=sequence)

        nonce = sequence + 1
        commands = {i: dict(op="select", kind="shot", unit=u["id"], sequence=nonce,
                            target=[archers[1-i]["x"], archers[1-i]["y"]]) for i, u in enumerate(archers)}
        restart = case == "restart"
        paired = case == "pair" or restart or (lethal and case == "sustained")
        drop = 1 if case == "pair" else None
        if paired:
            window = a.call("arm")
            for cmd in commands.values():
                cmd.update(window)
        elif case in ("expired", "empty"):
            del commands[1]
            if case == "expired":
                commands[0]["up"] = 145
            else:
                commands[0]["target"] = [7, 5]
        else:
            if case in ("vacated", "wounded"):
                commands[1].update(kind="move", target=[7, 5])
            # Both clients click before either can see the other action.
            # Direct priority 0, 1, 1 in the first three rounds leaves both
            # archers at 24 HP. Either can deal the lethal hit in round four.
            later = int(turn == 0 or lethal) if sustained else int(case in ("first0", "wounded"))
            commands[later]["pause_ms"] = 30 if lethal else 55
        if lethal:
            profile = (50, 150, 0) if paired else (150, 50, 0)
            for i, delay in enumerate(added_delays(seats, profile, 0)):
                commands[i].update(delay)

        selected = select_orders(clients, commands, drop)
        for i, held in selected.items():
            assert held["view"] == before[i] and held["client"] == seats[i]["client"]
            mission = 19 if commands[i]["kind"] == "shot" else 0
            assert held["order"] == [turn, i, archers[i]["id"], mission, *commands[i]["target"], 0, 0]
            assert held["held"] == dict(sent=0, order=held["order"])
        centers = {i: midpoint(s["stamp"]) for i, s in selected.items()}
        timing = {i: (s["stamp"], s["ipc_ms"], s["submitted_ms"]) for i, s in selected.items()}
        if paired:
            assert centers == {0: window["center"], 1: window["center"]}, (case, window, timing)
        elif len(selected) == 2:
            assert centers[1-later] < centers[later], (case, timing)
        windows = sorted(set(centers.values()))
        replay, records, accepted = {}, [], []
        for index, center in enumerate(windows):
            sequence += 1
            expected = dict(turn=turn, sequence=sequence)
            for i, client in enumerate(clients):
                if i == drop:
                    client.call("disconnect")
                    client.write(dict(op="next"))
                receipt = client.read("next")
                if restart or i == drop:
                    replay[i] = receipt
                    restored = receipt["restored"]
                    assert not receipt["retried"] and restored["replayed"] == 1
                    assert restored["sequence"] == sequence and restored["turn"] == 0
                    assert restored["client"] == seats[i]["client"] and restored["room"] == created["room"]
                    for key in ("worker", "coordinator"):
                        assert (restored[key] != created[key]) == restart
                else:
                    assert receipt == expected
                assert client.call("repeat") == expected
            decisions = [c.call("movement") for c in clients]
            records.append(decisions)
            command = next(d["command"] for d in decisions if d)
            prefix, action, stamp, *fields = command.split()
            assert (prefix, action, int(stamp)) == ("duel", "steps", center) and len(fields) % 11 == 0
            accepted.extend(list(map(int, fields[j:j+11])) for j in range(0, len(fields), 11))
            for i, decision in enumerate(decisions):
                local = centers.get(i) == center
                if not fields and not local:
                    assert decision is None
                    continue
                assert decision["command"] == command and decision["sequence"] == sequence
                assert decision["phase"]["sent"] == 0 and decision["applied_ms"] >= decision["released_ms"] >= TARGET
                assert decision.get("passive", False) == (not local)
                if local:
                    assert decision["gate_sequence"] == decision["phase"]["resolved"] == nonce
                elif i in centers and centers[i] > center:
                    assert decision["phase"]["resolved"] == 0
                check_dispatch(decision, selected[i] if local else None)
            if index + 1 < len(windows):
                for c in clients:
                    c.write(dict(op="next"))

        owners = [step[0] for step in accepted]
        arrivals = None
        if lethal:
            # The lethal hit cancels an otherwise timely opponent shot.
            arrivals = a.call("step_timing")[-len(windows):]
            assert [r["center"] for r in arrivals] == windows
            received = {}
            for event in arrivals:
                for when, seat, stamp in event["arrivals"]:
                    assert selected[seat]["stamp"] == stamp <= when <= event["center"] + HALF, arrivals
                    received[seat] = when
            assert len(received) == 2 and len(owners) == 1
            if not paired:
                # The 150 ms player clicked first but arrived second.
                assert received[1] < received[0] and owners == [0], arrivals
        elif sustained:
            assert owners == [1-later, later]
        elif paired:
            assert sorted(owners) == [0, 1], (case, timing, accepted)
        else:
            expected = {"first0": [0, 1], "first1": [1, 0], "vacated": [1], "wounded": [0, 1]}
            assert owners == expected.get(case, []), (case, selected, accepted)
        shots = [step[0] for step in accepted if step[2] == 19]

        # Compare the first SDK messages byte for byte, then feed the same
        # sender's archive to both recipients and the authoritative unit.
        checks = {}
        for i, client in enumerate(clients):
            local = archives(client, i, sequence)
            # A rebuilt referee also has setup deltas. Compare its current
            # state against the original client packets in all cases.
            if not restart:
                assert local == client.call("audit"), (case, i, local)
            if not local:
                continue
            unit = archers[i]["id"]
            packet = local[f"unit-{i}-{unit}.bin"]
            checks[i] = [client.call("verify_unit", unit=unit, packet=packet)]
            for receiver in clients:
                (receiver.run / "incoming.bin").write_bytes(bytes.fromhex(packet))
                checks[i].append(receiver.call("receive_unit", owner=i, unit=unit))
            assert len(local) == 1 and packet
            assert checks[i] == [dict(bytes=len(packet)//2, mismatches=0)] * 3, checks

        assert sorted(checks) == ([0, 1] if shots and not lethal else owners)
        after = check(turn)
        # Exact damage and draw counts from the native Quick Duel control.
        if sustained:
            hp = ((74, 76), (49, 48), (24, 24), (24, 24))[turn]
            xp = (4, 8, 12, 14)[turn]
            assert after[0]["seed"] == (1743304934, 3688897349, 2871892511, 3551610023)[turn]
        else:
            assert after[0]["seed"] == (3172741672, 255441729, 1743304934)[len(shots)]
            hp, xp = [100, 100], 2*len(shots)
            for i, owner in enumerate(shots):
                hp[1-owner] -= (24, 26)[i]
        for step in accepted:
            own = step[0]
            unit = archer(after[own])
            origin = archers[own]
            assert step == [*selected[own]["order"][1:6], unit["x"], unit["y"], unit["moves"],
                            origin["x"], origin["y"], origin["moves"]]
        for i, view in enumerate(after):
            unit = archer(view)
            assert view["player"]["gold"] == before[i]["player"]["gold"] and view["culture"] == before[i]["culture"]
            if lethal and i not in owners:
                assert unit is None
                continue
            assert [unit["hp"], unit["xp"], unit["moves"]] == [hp[i], xp, 0 if i in owners else 120]
            assert [unit["x"], unit["y"]] == ([7, 5] if i == 1 and case in ("vacated", "wounded") else [6+i, 6])
        act(a, "prepare")
        check(turn)
        act(a, "complete")
        check(turn)
        act(b, "complete", advance=True)
        following = check(turn+1)
        if sustained:
            assert following[0]["seed"] == (706994095, 3651225721, 438045030, 1736086978)[turn]
        controls = [client.call("turn_controls") for client in clients]
        for i, c in enumerate(controls):
            assert c["began"]["blocker"] == -1 and c["pending"]["canEnd"]
            assert c["sent"]["sent"] == turn+1 and c["barrier"]["all"]
            own = archer(after[i])
            assert archer(following[i]) == (dict(own, moves=120) if own else None)
        rounds.append(dict(case=case, before=before, after=after, selected=selected, records=records, replay=replay,
                           accepted=accepted, checks=checks, controls=controls, following=following, arrivals=arrivals))
        before = following
    assert a.call("end") == {"closed": True}
    return rounds[0] if not sustained else dict(case=case, rounds=rounds)


def main():
    args = arguments(__doc__)
    stage = args.stage.resolve()
    run = Path(tempfile.mkdtemp(prefix="launcher-exchange-", dir=stage))
    print(run, flush=True)
    reports = []
    cases = ["pair", "first0", "first1", "vacated", "wounded", "expired", "empty", "sustained", "slow-first"]
    if os.getenv("CHM_TEST_OUTAGE") == "exchange":
        cases.insert(0, "restart")
    for case in cases:
        report = play(args, stage, run / case, case)
        reports.append(report)
        (run / "results.json").write_text(json.dumps(reports, indent=2))
        rounds = report.get("rounds", [report])
        sizes = [{i: values[0]["bytes"] for i, values in r["checks"].items()} for r in rounds]
        print(case, "first SDK bytes", sizes, "turn", len(rounds), "verified", flush=True)


if __name__ == "__main__":
    main()
