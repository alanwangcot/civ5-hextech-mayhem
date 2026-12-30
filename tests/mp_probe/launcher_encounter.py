# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Play an unscheduled ruin or archer contest inside a durable two-launcher match."""
from contextlib import ExitStack
import json
import os
from pathlib import Path
import tempfile

from fields import archives, clear_archives
from launcher import Launcher, check_dispatch, select_orders, next_pair
from launcher_mission import added_delays
from launcher_timing import check_timing
from online import arguments
from windows import HALF, PROFILES, TARGET, midpoint


def play(args, stage, folder, kind, profile, index, outage, expired, archer_check=None, disconnect=False,
         opening=None):
    with ExitStack() as stack:
        clients = [stack.enter_context(Launcher(args, stage, folder, i)) for i in range(2)]
        a, b = clients
        created = a.call("create")
        sequence = created["sequence"]
        seats = [created, b.call("join", room=created["room"], sequence=sequence)]
        assert seats[0]["client"] != seats[1]["client"] and seats[0]["build"] == seats[1]["build"]

        turn = 0

        def act(client, op, advance=False, **fields):
            nonlocal sequence
            assert client.call(op, **fields) == dict(turn=turn, sequence=sequence)
            sequence += 1
            assert next_pair(clients) == [dict(turn=turn+advance, sequence=sequence)] * 2

        def check(turn=0):
            states = [c.call("check") for c in clients]
            for i, state in enumerate(states):
                assert state["client"] == seats[i]["client"] and state["sequence"] == sequence
                assert not state["repaired"] and state["reconnect"] is None
                assert state["view"]["seat"] == i and state["view"]["player"]["turn"] == turn
            return [state["view"] for state in states]

        def receive(restart, drop=None, arm_recovery=None, queued=False):
            # Discard one unread decision after the other player has received it.
            # On a coordinator crash both connections replay the same order.
            live = [1] if arm_recovery else [i for i in range(2) if i != drop]
            if not queued:
                for i in live:
                    clients[i].write(dict(op="next"))
            receipts = {i: clients[i].read("next") for i in live}
            if arm_recovery:
                receipts[0] = arm_recovery
            if drop is not None:
                clients[drop].call("disconnect")
                receipts[drop] = clients[drop].call("next")
            expected = dict(turn=0, sequence=sequence)
            for i, receipt in receipts.items():
                if restart or i == drop:
                    restored = receipt["restored"]
                    assert restored["replayed"] == 1 and not receipt["retried"]
                    assert restored["sequence"] == sequence and restored["turn"] == 0
                    assert restored["room"] == created["room"] and restored["client"] == seats[i]["client"]
                    assert (restored["worker"] != seats[i]["worker"]) == restart
                    assert (restored["coordinator"] != seats[i]["coordinator"]) == restart
                else:
                    assert receipt == expected
                assert clients[i].call("repeat") == expected
            return receipts

        for client in clients:
            act(client, "pick")
        act(a, "encounter", kind=kind)
        before = check()
        crash = outage == "race"
        cancellation = None
        if outage in ("uncommitted", "arm"):
            # The worker can die before anyone hears about the window, or
            # after seat 0 clicked. Only the latter has a local hold to release.
            interrupted = a.call("arm")
            sequence += 1
            held = None
            if outage == "arm":
                assert interrupted["sequence"] == sequence and interrupted["closed"]
                assert interrupted["command"] == "duel cancel"
            else:
                assert interrupted == dict(sequence=sequence)
                held = a.call("select", **interrupted)
                assert held["view"] == before[0] and held["held"]["sent"] == 0
            restored = receive(True, arm_recovery=interrupted.get("reconnect"))
            canceled = a.call("movement")
            if held:
                assert canceled["command"] == "duel cancel" and canceled["sequence"] == sequence
                assert canceled["phase"] == dict(turn=0, active=[True, True], resolved=sequence, sent=0)
                assert a.call("selection_state") == held["held"]
            else:
                assert canceled is None
            assert b.call("movement") is None and check() == before
            cancellation = dict(arm=interrupted, selected=held, receipts=restored, decision=canceled)
        if not crash:
            for client in clients:
                clear_archives(client)
            assert a.call("reset_deltas") == dict(sequence=sequence)

        # The launchers use the actual DLL selection times. Only the added
        # network delay and the fast player's optional hesitation are scripted.
        sequence += 1
        window = dict(sequence=sequence)
        clocks = [restored[i]["restored"] for i in range(2)] if cancellation else seats
        delays = added_delays(clocks, profile, index)
        starts = added_delays(clocks, profile, index + 80)
        for i in range(2):
            if expired:
                delays[i]["up"] += 120  # Neither client can reach its original cutoff.
            elif opening == "arrival":
                # Negative control. Start on receipt of the new turn, with
                # the same player reaction time and no shared start signal.
                delays[i]["pause_ms"] = starts[i]["down"]
            elif opening == "together":
                starts[i]["pause_ms"] = 230 if profile[2] and profile[i] == 50 else 0
            elif profile[2] and profile[i] == 50:
                delays[i]["pause_ms"] = 25
        drop = int(kind == "ranged") if disconnect and not crash else None
        commands = {i: dict(op="select", **window, **delays[i]) for i in range(2)}
        selected = list(select_orders(clients, commands, drop, starts if opening == "together" else None).values())
        initial = selected[0]["held"]["state"]
        assert initial["winner"] == -1
        for i, selection in enumerate(selected):
            assert selection["client"] == seats[i]["client"] and selection["view"] == before[i]
            assert selection["submitted_ms"] >= selection["dispatch_ms"] >= delays[i]["up"]
            orders = [[], []]
            orders[i] = selection["order"]
            assert orders[i][:2] == [0, i] and orders[i][6:] == [0, 0]
            assert selection["held"] == dict(seat=i, sent=0, orders=orders, state=initial)

        receipts = receive(crash, drop, queued=True)
        decisions = [c.call("movement") for c in clients]
        command = decisions[0]["command"]
        prefix, action, scenario, center, *fields = command.split()
        assert (prefix, action, scenario) == ("duel", "race", kind)
        center = int(center)
        winner = int(fields[0]) if fields else -1
        if expired:
            assert winner == -1
        else:
            assert winner in (0, 1) and list(map(int, fields)) == selected[winner]["order"][1:6]
        for i, decision in enumerate(decisions):
            assert decision["command"] == command and decision["sequence"] == sequence
            assert decision["phase"] == dict(turn=0, active=[True, True], resolved=sequence, sent=0)
            assert decision["applied_ms"] >= decision["released_ms"] >= TARGET
            check_dispatch(decision, selected[i])
            assert abs(decision["click_error_ms"] - (selected[i]["stamp"] - center)) < .01

        timing = None
        sizes, health = [], None
        if not crash:
            # The replaying core also emitted setup changes. Compare first
            # native deltas only when both sides cleared them after setup.
            for i, client in enumerate(clients):
                if archer_check and i == winner:
                    health = archer_check(clients, sequence, winner, int(fields[1]))
                    sizes.append(health["sync_bytes"])
                    continue
                local = archives(client, i, sequence)
                reference = client.call("audit")
                assert local == reference, (kind, i, local.keys(), reference.keys())
                sizes.append({k: len(v)//2 for k, v in local.items()})
            if expired:
                assert not any(sizes)
            else:
                assert sizes[winner].get(f"unit-{winner}-{fields[1]}.bin")
            timing = a.call("race_timing")
            assert (timing["sequence"], timing["center"], timing["winner"]) == (sequence, center, winner)
            plays = [dict(response=timing, timing=dict(stamp=s["stamp"], click_error_ms=d["click_error_ms"],
                          deadline_slack_ms=TARGET-d["ready_ms"])) for s, d in zip(selected, decisions)]
            timing["check"] = check_timing(dict(profile=profile, plays=plays))
            timing["check"]["send_slack_ms"] = [
                midpoint(s["stamp"]) + HALF - s["stamp"] - s["submitted_ms"] for s in selected]
        final = [c.call("selection_state") for c in clients]
        outcome = final[0]["state"]
        for state, selection in zip(final, selected):
            orders = selection["held"]["orders"].copy()
            if not expired:
                orders[winner] = selected[winner]["order"]
            assert state == dict(selection["held"], orders=orders, state=outcome)
        assert outcome["winner"] == winner
        after = check()
        if expired:
            assert outcome == initial and after == before
        elif kind == "ruin":
            assert initial["legal"] == [True, True] and initial["ruin"]
            assert not outcome["ruin"] and outcome["occupant"] == winner and outcome["legal"] == [False, False]
            # This Duel seed awards culture. A duplicate receipt must not pay it twice.
            for i in range(2):
                assert after[i]["culture"] - before[i]["culture"] == (13 if i == winner else 0)
        else:
            assert initial["hp"] == [1, 1] and outcome["hp"][winner] == 1 and outcome["hp"][1-winner] == 0
            for i, view in enumerate(after):
                archers = [u for u in view["player"]["units"] if u["type"] == "UNIT_ARCHER"]
                assert len(archers) == int(i == winner)
                if archers:
                    assert archers[0]["hp"] == 1 and archers[0]["xp"] > 0

        turns = []
        for turn in range(2):
            act(a, "prepare")
            check(turn)
            act(clients[turn], "complete")
            check(turn)
            act(clients[1-turn], "complete", advance=True)
            following = check(turn+1)
            controls = [c.call("turn_controls") for c in clients]
            for i, control in enumerate(controls):
                assert control["pending"]["held"] == [turn+1, turn, i, (13, 15)[i]]
                assert control["pending"]["sent"] == turn
                assert control["sent"]["applied"] and control["sent"]["sent"] == turn+1
                assert control["barrier"]["all"] and control["barrier"]["sent"] == turn+1
            turns.append(dict(views=following, controls=controls, sequence=sequence))
            if opening == "together":
                for i, client in enumerate(clients):
                    client.write(dict(op="ready", **added_delays(clocks, profile, index + turn + 90)[i]))
                turns[-1]["opening"] = [c.read("ready") for c in clients]
        assert a.call("end") == {"closed": True}
        return dict(kind=kind, profile=profile, delays=delays, seats=seats, before=before, selected=selected,
                    crash=crash, cancellation=cancellation, drop=drop, expired=expired,
                    receipts=receipts, decisions=decisions, timing=timing,
                    sync_bytes=sizes, health=health, outcome=outcome, after=after, turns=turns)


def main():
    args = arguments(__doc__)
    stage = args.stage.resolve()
    run = Path(tempfile.mkdtemp(prefix="launcher-encounter-", dir=stage))
    print(run, flush=True)
    cases = []
    for kind in ("ruin", "ranged"):
        for profile, drop in [(p, False) for p in PROFILES] + [(p, True) for p in PROFILES[2:]] + [(None, False)]:
            index = len(cases)
            outage = os.getenv("CHM_TEST_OUTAGE") if index == 0 else None
            case = play(args, stage, run / str(index), kind, profile or PROFILES[0], index, outage,
                        expired=profile is None, disconnect=drop)
            cases.append(case)
            (run / "results.json").write_text(json.dumps(cases, indent=2))
            centers = [midpoint(s["stamp"]) for s in case["selected"]]
            print(kind, profile or "expired", "centers", centers, "winner", case["outcome"]["winner"],
                  "restart" if case["crash"] else case["timing"]["check"]["arrival_order"], "drop", case["drop"],
                  "submitted ms", [round(s["submitted_ms"], 2) for s in case["selected"]],
                  "applied ms", [round(d["applied_ms"], 2) for d in case["decisions"]], flush=True)


if __name__ == "__main__":
    main()
