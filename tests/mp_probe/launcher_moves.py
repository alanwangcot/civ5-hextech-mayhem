"""Exercise consecutive moves, idle players and contested steps in private launcher sessions."""
from contextlib import ExitStack
from copy import deepcopy
import json
from pathlib import Path
import tempfile

from launcher_mission import MissionLauncher, added_delays
from online import arguments
from windows import HALF, TARGET


CENTER = (7, 7)
ORIGINS = ((7, 6), (6, 7))
COSTLY = (8, 7)


def audit_move(clients, sequence, unit, withhold=False):
    # Both clients have sampled their SDK archives. Only the moving human
    # sends this unit's archive, even when another replica needed a repair.
    actor = unit["owner"]
    name = f"{sequence}-unit-{actor}-{unit['id']}.bin"
    local = (clients[actor].run / name).read_bytes()
    assert not (clients[1 - actor].run / name).exists()
    reply = clients[0].call("audit_move", sequence=sequence, owner=actor)
    reference = bytes.fromhex(reply["delta"])
    (clients[actor].run.parent / f"server-{name}").write_bytes(reference)
    assert any(local) and any(reference)
    assert (local == reference) == (not withhold), (actor, sequence, local.hex(), reply)
    return dict(actor=actor, bytes=len(local), matched=local == reference)


def play(clients, seats, before, targets, seed, faulty=None, withhold=False, profile=None, drop=None):
    extra = added_delays(seats, profile, seed)
    room = seats[0]["authority"]["room"]
    window = clients[0].call("arm", seed=seed, drop=drop)
    for i, (client, target) in enumerate(zip(clients, targets)):
        client.write(dict(op="play", room=room, target=target, withhold=withhold and i == faulty, **window, **extra[i]))
    plays = [client.read("play") for client in clients]
    for client in clients:
        for path in client.run.glob("unit-*.bin"):
            path.rename(client.run / f"{window['sequence']}-{path.name}")
    result = plays[0]["response"]
    assert result == plays[1]["response"] and result["sequence"] == window["sequence"]
    assert result["began"] >= window["center"] + HALF, (window, result["began"])
    active = [i for i, target in enumerate(targets) if target is not None]
    assert sorted(entry[1] for entry in result["arrivals"]) == active, (
        window, result["arrivals"], [p["timing"] for p in plays])
    priority = [seed, 1 - seed] if len(active) == 2 else active
    assert result["priority"] == priority, result
    # A shared destination can be entered only once. The other recipes
    # choose a free tile or one vacated by the first move in this window.
    accepted = priority[:1] if targets[0] == targets[1] else priority
    assert result["accepted"] == [plays[i]["timing"]["selection"] for i in accepted], result
    expected = deepcopy(before)
    assert len(result["outcomes"]) == len(priority)
    for actor, outcome in zip(priority, result["outcomes"]):
        if actor in accepted:
            unit = expected["units"][actor]
            unit["x"], unit["y"] = targets[actor]
            unit["moves"] -= 120 if targets[actor] == COSTLY else 60
        assert outcome == dict(expected, accepted=actor in accepted), result
    final = result["final"]
    assert final == expected

    for i, (seat, target, reply) in enumerate(zip(seats, targets, plays)):
        assert reply["client"] == seat["client"]
        timing = reply["timing"]
        assert (timing["recovery_ms"] is not None) == (i == drop), timing
        assert timing["applied_ms"] >= timing["released_ms"] >= TARGET - timing["click_error_ms"]
        packet = timing["selection"]
        orders = [[], []]
        if target is None:
            assert packet == [before["turn"], i, -1, -1, 0, 0, 0, 0]
        else:
            assert packet[:3] == [before["turn"], i, before["units"][i]["id"]]
            assert packet[4:] == [*target, 0, 0]
            orders[i] = packet
        held = dict(seat=i, sent=0, orders=orders, state=before)
        assert reply["held"] == reply["pending"] == held, reply
        confirmed = orders.copy()
        expected = final
        correction = [] if len(accepted) == 2 else None
        for actor, order in zip(accepted, result["accepted"]):
            confirmed[actor] = order
            moves = final["units"][actor]["moves"]
            drift = i == faulty and moves > 0 and actor == accepted[0]
            if withhold and i == faulty:
                expected = deepcopy(final)
                expected["units"][actor]["moves"] -= int(drift)
            else:
                sample = dict(sequence=window["sequence"], observed=moves - int(drift),
                              expected=moves, after=moves, corrected=drift)
                if len(accepted) == 2:
                    correction.append(dict(sample, owner=actor))
                else:
                    correction = sample
        assert reply["correction"] == correction, reply
        assert reply["final"] == dict(held, state=expected, orders=confirmed), reply

    print("Sequence", window["sequence"], "targets", targets, "priority", priority, "profile", profile,
          "ready margin ms", [round(p["timing"]["deadline_slack_ms"], 2) for p in plays],
          "trigger to applied ms", [round(p["timing"]["ipc_ms"] + p["timing"]["applied_ms"], 2)
                                    for p in plays], flush=True)
    return dict(window=window, targets=targets, plays=plays, profile=profile, seed=seed)


def setup(stack, args, stage, folder, faulty=None):
    clients = [stack.enter_context(MissionLauncher(args, stage, folder, i, "march", step_fault=i == faulty))
               for i in range(2)]
    for client in clients:
        client.write(dict(op="setup"))
    seats = [client.read("setup") for client in clients]
    assert seats[0]["client"] != seats[1]["client"] and clients[0].p.pid != clients[1].p.pid
    authority = seats[0]["authority"]
    state = authority["initial"]
    assert seats[0]["baseline"] == authority["baseline"] and state["turn"] == 0
    assert [(u["x"], u["y"], u["moves"]) for u in state["units"]] == [(7, 6, 120), (6, 7, 120)]
    for i, seat in enumerate(seats):
        assert seat["seat"] == i and seat["initial"] == state and state["units"][i]["owner"] == i
        assert seat["baseline"]["net"] and seat["baseline"]["build"] == authority["baseline"]["build"]
    return clients, seats, state


def match(args, stage, folder, steps, faulty):
    with ExitStack() as stack:
        clients, seats, state = setup(stack, args, stage, folder, faulty)
        records = []
        for targets, seed, profile in steps:
            record = play(clients, seats, state, targets, seed, faulty=faulty, profile=profile)
            if records:
                assert record["window"]["sequence"] == records[-1]["window"]["sequence"] + 1
            records.append(record)
            state = record["plays"][0]["response"]["final"]
            if len(record["plays"][0]["response"]["accepted"]) == 2:
                record["audits"] = [audit_move(clients, record["window"]["sequence"], unit)
                                    for unit in state["units"]]
        assert clients[0].call("end") == {"closed": True}
        return dict(launchers=[c.p.pid for c in clients], seats=seats, windows=records, faulty=faulty)


def main():
    args = arguments(__doc__)
    stage = args.stage.resolve()
    run = Path(tempfile.mkdtemp(prefix="launcher-moves-", dir=stage))
    print(run, flush=True)
    a, b = ORIGINS
    solo = [(targets, 0, None) for targets in [(CENTER, None), (a, None), (None, None), (None, CENTER), (None, b)]]
    contests = [[((CENTER, CENTER), seed, None)] for seed in (0, 1)]
    pairs = [[((CENTER, (7, 8)), seed, (50, 150, 10)), (ORIGINS, seed, (150, 50, 10))]
             for seed in (0, 1)]
    # Seat 1 follows seat 0 into its starting tile. Reverse the order on the way back.
    follow = [((CENTER, a), 0, None), (ORIGINS, 1, None)]
    # A legal 120-point step with only 60 left finishes at -60 in the SDK.
    signed = [((CENTER, (7, 8)), 0, None), ((COSTLY, b), 1, None)]
    tests = [(steps, None) for steps in (solo, *contests, *pairs, follow, signed)]
    # The second mover sees the first move short by one point.
    tests.append((pairs[0], 1))
    cases = []
    for steps, faulty in tests:
        cases.append(match(args, stage, run / str(len(cases)), steps, faulty))
        (run / "results.json").write_text(json.dumps(cases, indent=2))


if __name__ == "__main__":
    main()
