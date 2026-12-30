# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Compare the first native messages from an acting launcher and a passive opponent."""
from contextlib import ExitStack
import json
from pathlib import Path
import tempfile

from fields import archives, clear_archives
from launcher import Launcher, check_dispatch, select_orders, next_pair
from online import arguments
from windows import TARGET, midpoint


def play(args, stage, folder, kind, actor, drop):
    with ExitStack() as stack:
        # Seat 0 acts in one game and watches in the other. Repeat with
        # a lost receipt to test the same repair on replay.
        faulty = 0 if kind == "steps" else None
        clients = [stack.enter_context(Launcher(args, stage, folder, i, step_fault=i == faulty)) for i in range(2)]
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

        def check(expected_turn):
            states = [c.call("check") for c in clients]
            for i, state in enumerate(states):
                assert state["client"] == seats[i]["client"] and state["sequence"] == sequence
                assert not state["repaired"] and state["reconnect"] is None
                assert state["view"]["seat"] == i and state["view"]["player"]["turn"] == expected_turn
            return [state["view"] for state in states]

        def clear():
            for client in clients:
                clear_archives(client)
            assert a.call("reset_deltas") == dict(sequence=sequence)

        def sync():
            sizes = []
            for i, client in enumerate(clients):
                local = archives(client, i, sequence)
                reference = client.call("audit")
                assert local == reference, (sequence, i, {k for k in local.keys() | reference.keys()
                                                         if local.get(k) != reference.get(k)})
                sizes.append({k: len(v)//2 for k, v in local.items()})
            return sizes

        for client in clients:
            act(client, "pick")
        actors = [0, 1] if kind == "pair" else [actor]
        choices = {}
        if kind in ("ruin", "ranged"):
            act(a, "encounter", kind=kind)
        else:
            for i in actors:
                move = clients[i].call("choices")[0]
                choices[i] = dict(unit=move["unit"], target=[move["toX"], move["toY"]])
        before = check(0)
        clear()
        window = a.call("arm") if kind == "pair" else dict(sequence=sequence+1)
        sequence += 1
        assert window["sequence"] == sequence
        # The observer never calls select, never registers a socket and
        # learns the release deadline solely from the committed decision.
        selected = select_orders(clients, {i: dict(op="select", **window, **choices.get(i, {})) for i in actors}, drop)
        for i, selection in selected.items():
            assert selection["view"] == before[i] and selection["held"]["sent"] == 0
            assert selection["order"][:2] == [0, i]

        expected = dict(sequence=sequence, turn=0)
        recovery = None
        if drop is None:
            assert [c.read("next") for c in clients] == [expected] * 2
        else:
            assert clients[1-drop].read("next") == expected
            clients[drop].call("disconnect")
            recovery = clients[drop].call("next")
            restored = recovery["restored"]
            assert restored["replayed"] == 1 and not recovery["retried"]
            assert restored["sequence"] == sequence and restored["room"] == created["room"]
            assert restored["client"] == seats[drop]["client"]
        decisions = [c.call("movement") for c in clients]
        command = decisions[0]["command"]
        for i, decision in enumerate(decisions):
            assert decision["command"] == command and decision["sequence"] == sequence
            assert decision["phase"] == dict(turn=0, active=[True, True], sent=0,
                                              resolved=sequence if i in actors else 0)
            assert decision.get("passive", False) == (i not in actors)
            check_dispatch(decision, selected.get(i))
            assert decision["applied_ms"] >= decision["released_ms"] >= TARGET
            assert clients[i].call("repeat") == expected
        first = sync()
        corrections = [c.call("corrections") for c in clients] if choices else None
        if choices:
            fields = list(map(int, command.split()[3:]))
            for i, samples in enumerate(corrections):
                assert len(fields) == len(samples) * 11 == len(actors) * 11
                for j, sample in enumerate(samples):
                    owner, unit = fields[11*j:11*j+2]
                    origin = next(u for u in before[owner]["player"]["units"] if u["id"] == unit)
                    assert fields[11*j+8:11*j+11] == [origin["x"], origin["y"], origin["moves"]]
                    moves = fields[11*j + 7]
                    assert sample == dict(owner=owner, observed=moves-int(i == faulty),
                                          expected=moves, after=moves)
        after = check(0)
        for i, selection in selected.items():
            order = selection["order"]
            assert first[i].get(f"unit-{i}-{order[2]}.bin")
            if choices:
                assert int(command.split()[2]) == window.get("center", midpoint(selection["stamp"]))
                unit = next(u for u in after[i]["player"]["units"] if u["id"] == order[2])
                assert [unit["x"], unit["y"]] == order[4:6]
        if not choices:
            final = [c.call("selection_state") for c in clients]
            assert final[0]["state"] == final[1]["state"] and final[0]["state"]["winner"] == actor
            assert final[1-actor]["orders"] == [[], []] and final[1-actor]["sent"] == 0
            if kind == "ruin":
                for i in range(2):
                    assert after[i]["culture"] - before[i]["culture"] == (13 if i == actor else 0)
            else:
                assert final[0]["state"]["hp"][actor] == 1 and final[0]["state"]["hp"][1-actor] == 0
                assert not any(u["type"] == "UNIT_ARCHER" for u in after[1-actor]["player"]["units"])

        turns = []
        for turn in range(2):
            clear()
            act(a, "prepare")
            check(turn)
            prepared = sync()
            clear()
            act(a, "complete")
            check(turn)
            act(b, "complete", advance=True)
            following = check(turn+1)
            turns.append(dict(turn=turn+1, view=following, prepared=prepared, advanced=sync()))
        assert a.call("end") == {"closed": True}
        return dict(kind=kind, actors=actors, drop=drop, seats=seats, recovery=recovery, selected=selected,
                    faulty=faulty, corrections=corrections,
                    window=window, decisions=decisions, before=before, after=after, first=first, turns=turns)


def main():
    args = arguments(__doc__)
    stage = args.stage.resolve()
    run = Path(tempfile.mkdtemp(prefix="launcher-observer-", dir=stage))
    print(run, flush=True)
    cases = []
    for kind in ("steps", "ruin", "ranged", "pair"):
        for actor, drop in ([(None, None)] if kind == "pair" else [(0, None), (1, None), (1, 0), (0, 0)]):
            result = play(args, stage, run / str(len(cases)), kind, actor, drop)
            cases.append(result)
            (run / "results.json").write_text(json.dumps(cases, indent=2))
            print(kind, "actors", result["actors"], "drop", drop, "first SDK", result["first"],
                  "applied ms", [round(d["applied_ms"], 2) for d in result["decisions"]], flush=True)


if __name__ == "__main__":
    main()
