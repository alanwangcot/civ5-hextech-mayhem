"""Exercise two distinct human seats and their SDK sync messages on a private worker."""
from contextlib import ExitStack
import json
import os
from pathlib import Path
import tempfile
from time import monotonic, sleep

from fields import archives, clear_archives
from link import connect
from online import arguments
from peer import Peer
from run import DLL


def check(links, cores, sequence, faulty=None, barrier=False):
    views = [core.send(f"duel view {seat}") for seat, core in enumerate(cores)]
    assert views[0]["picks"] == views[1]["picks"]
    for seat, (core, link, view) in enumerate(zip(cores, links, views)):
        assert view["seat"] == seat and view["player"]["net"] and view["player"]["active"]
        if seat == faulty:
            assert view["city"]["queue"] == 1
            core.send("city fault")
        observed = core.send(f"duel view {seat}")
        reply = link.request("report", sequence=sequence, observed=observed, barrier=barrier)
        if seat == faulty:
            actual = observed["city"]
            assert actual["production100"] == view["city"]["production100"] + 100
            assert reply["sequence"] == sequence
            assert reply["city"] == [actual[k] for k in ("turn", "owner", "id", "unit", "building", "production100")] + [
                view["city"]["production100"]], reply
            repair = "city repair " + " ".join(map(str, reply["city"]))
            core.send(repair)
            repaired = core.send(f"duel view {seat}")
            assert repaired == view
            reply = link.request("report", sequence=sequence, observed=repaired, barrier=barrier)
        assert reply == {"matched": True}, (sequence, seat, reply, view)
    return views


def check_draw(link, core, view, room, sequence, control):
    """One extra discarded draw before either side has used its result."""
    seat, turn = view["seat"], view["player"]["turn"]
    mark = core.send("rng mark")
    assert mark["seed"] == view["seed"]
    assert core.send("rng fault") == mark["next"]
    if control:
        # A premature call to the unmodified SDK check really detects this fault.
        assert core.send("rng check") is False
    actual = core.send(f"duel view {seat}")
    assert actual == dict(view, seed=mark["next"])
    combined = dict(actual, culture=actual["culture"]+1)
    assert link.request("report", sequence=sequence, observed=combined) == dict(unhandled=True)
    reply = link.request("report", sequence=sequence, observed=actual)
    assert reply == dict(room=room, sequence=sequence, random=[turn, mark["next"], mark["seed"]])
    repair = "rng repair " + " ".join(map(str, reply["random"]))
    assert core.send(repair) is True
    assert core.send(repair) is False
    assert core.send("rng check") is True
    repaired = core.send(f"duel view {seat}")
    assert repaired == view
    assert link.request("report", sequence=sequence, observed=repaired) == dict(matched=True)
    return dict(seat=seat, turn=turn, sequence=sequence, early_mismatch=control, matched=True)


def play(links, cores, run, reconnect, turns):
    initial = links[0].request("start", scenario="duel")
    sequence = initial["sequence"]
    for link in links:
        join = link.request("catchup", room=initial["room"], build=initial["build"], sequence=sequence)
        assert join["orders"] == []
    pids = [core.p.pid for core in cores]
    assert len(set(pids)) == 2
    for core in cores:
        core.send("state")
    views = check(links, cores, sequence)
    assert initial["turn"] == 0
    assert all(v["city"] is None for v in views)
    assert views[0]["player"]["draft"]["slots"] != views[1]["player"]["draft"]["slots"]
    report = dict(pids=pids, initial=views, turns=[], orders=[], audits=[], draws=[])
    audit_turns = {1, 3, 13, turns-1}
    outage = os.getenv("CHM_TEST_OUTAGE")
    if outage == "late":
        audit_turns.add(85)
    manual_picks = 0

    def apply(order, turn, advance=False):
        nonlocal sequence
        assert order["turn"] == turn and order["advance"] == advance, order
        sequence += 1
        assert order["sequence"] == sequence
        for core in cores:
            core.duel_order(order["command"], turn, advance)
        report["orders"].append(order)

    def receive(turn, advance=False):
        a, b = [link.read() for link in links]
        assert a == b, (a, b)
        apply(a, turn, advance)

    def recover(turn):
        nonlocal links
        started = monotonic()
        links = reconnect()
        a, b = [link.request("catchup", sequence=sequence, room=initial["room"],
                             build=initial["build"]) for link in links]
        assert a == b and a["turn"] == turn and len(a["orders"]) == 1
        assert a["coordinator"] != initial["coordinator"] and a["worker"] != initial["worker"]
        checkpoint = next(o for o in reversed(report["orders"]) if "checkpoint_bytes" in o)
        info = a["recovery"]
        assert info["sequence"] == checkpoint["sequence"] and info["turn"] == checkpoint["turn"]+1
        assert info["replayed"] == a["sequence"] - info["sequence"]
        apply(a["orders"][0], turn)
        assert sequence == a["sequence"]
        recovered = check(links, cores, sequence)
        report["outage"] = dict(reply=a, elapsed_ms=(monotonic() - started) * 1000, previous=initial)
        print("Reconnected", report["outage"], flush=True)
        return recovered

    for turn in range(turns):
        inputs = []
        for seat, (link, view) in enumerate(zip(links, views)):
            d = view["player"]["draft"]
            if d and not d["locked"]:
                pick = dict(turn=turn, action="pick", round=d["round"], slot=2-seat,
                            revision=d["revision"])
                inputs.append((seat, pick))
                link.send("duel", **pick)
        manual_picks += len(inputs)
        try:
            for _ in inputs:
                receive(turn)
        except ConnectionError:
            assert outage == "1" and turn == 10 and len(inputs) == 2
            recovered = recover(turn)
            waiting = [i for i in range(2) if not recovered[i]["player"]["draft"]["locked"]]
            assert len(waiting) == 1
            report["outage"]["pending"] = waiting[0]
            # One pick survived without an acknowledgment. Only the other needs resubmission.
            links[waiting[0]].send("duel", **dict(inputs)[waiting[0]])
            receive(turn)
        for seat, pick in inputs:
            assert links[seat].request("duel", **pick) == dict(
                stale=True, room=initial["room"], turn=turn, sequence=sequence)
        links[0].send("duel", turn=turn, action="prepare")
        receive(turn)
        faulty = {3: 0, 13: 1}.get(turn)
        prepared = check(links, cores, sequence, faulty)
        assert all(v["player"]["draft"]["locked"] for v in prepared)
        if turn in (5, 11):
            seat = int(turn == 11)
            report["draws"].append(check_draw(links[seat], cores[seat], prepared[seat],
                                              initial["room"], sequence, control=turn == 5))
        if turn in audit_turns:
            for seat, (link, core) in enumerate(zip(links, cores)):
                local = archives(core, seat, sequence)
                reference = link.request("audit", sequence=sequence)
                assert set(local) == set(reference), (turn, seat, local.keys(), reference.keys())
                for name in local:
                    assert local[name] and local[name] == reference[name], (turn, seat, name)
                assert {k.split("-")[0] for k in local} == {"city", "unit"}
                report["audits"].append(dict(turn=turn, seat=seat, sequence=sequence,
                                             bytes={k: len(v)//2 for k, v in local.items()}))
        first = turn % 2
        links[first].send("duel", turn=turn, action="complete")
        try:
            receive(turn)
        except ConnectionError:
            assert outage == "late" and turn == 84
            recover(turn)
            assert report["orders"][-1]["command"] == f"duel complete {first}"
        # One ready player or a repeat from that seat cannot advance both players.
        assert links[first].request("duel", turn=turn, action="complete") == dict(
            stale=True, room=initial["room"], turn=turn, sequence=sequence)
        # The founding settler disappears on the next frame. Compare each
        # replica to the authority at this step, then check the turn gate.
        if turn + 1 in audit_turns:
            for core in cores:
                clear_archives(core)
            assert links[0].request("reset_deltas") == dict(sequence=sequence)
        pending = dict(turn=turn, action="complete")
        acknowledgment = dict(held=True, sequence=sequence, turn=turn)
        links[1-first].send("duel", **pending)
        assert [link.read() for link in links] == [acknowledgment] * 2
        held = turn in (4, 14)
        if held:
            sleep(0.25)
            assert links[1-first].request("duel", **pending) == acknowledgment
            faulty = int(turn == 14)
        waiting = check(links, cores, sequence, faulty if held else None, barrier=True)
        assert all(v["player"]["turn"] == turn for v in waiting)
        receive(turn, advance=True)
        assert links[1-first].request("duel", turn=turn, action="complete") == dict(
            stale=True, room=initial["room"], turn=turn+1, sequence=sequence)
        views = check(links, cores, sequence)
        assert all(v["player"]["turn"] == turn + 1 for v in views)
        assert [core.p.pid for core in cores] == pids and all(core.p.poll() is None for core in cores)
        report["turns"].append(dict(turn=turn+1, repaired_seat=faulty, held=held, views=views))
        print("Turn", turn+1, "repaired", faulty, "population", [v["city"]["population"] for v in views],
              "unit counts", [len(v["player"]["units"]) for v in views], flush=True)
        (run / "results.json").write_text(json.dumps(report, indent=2))
    assert all(v["city"]["population"] > 1 and len(v["player"]["units"]) > 1 for v in views)
    human = [p for p in views[0]["picks"] if p[0] in (0, 1)]
    assert len(human) == manual_picks and all(p[3] == "pick" for p in human)
    if turns == 30:
        assert manual_picks == 6
    assert ("outage" in report) == (outage in ("1", "late"))
    assert sum("checkpoint_bytes" in o for o in report["orders"]) == turns // 10
    assert links[0].request("end") == {"closed": True}
    print("Duel passed", views[0]["picks"], flush=True)


def main():
    args = arguments(__doc__, turns=True)
    if args.turns < 15:
        raise SystemExit("Play at least 15 turns to cover both repairs and the following turn.")
    stage = args.stage.resolve()
    run = Path(tempfile.mkdtemp(prefix="duel-", dir=stage))
    print(run, flush=True)
    save = stage / "seed/saves/Probe.Civ5Save"
    with ExitStack() as stack, ExitStack() as channels:
        cores = [stack.enter_context(Peer(stage.parent, DLL, run / str(seat), save,
                                        {"CHM_TEST_MP": "1", "CHM_TEST_SEAT": str(seat)}, "duel"))
                 for seat in range(2)]
        def attach():
            return [channels.enter_context(connect(args.host, args.unit, i)) for i in range(2)]

        def reconnect():
            # A replacement unit also has to initialize a fresh Wine prefix.
            deadline = monotonic() + 90
            while True:
                channels.close()
                try:
                    return attach()
                except ConnectionError:
                    if monotonic() >= deadline:
                        raise
                    sleep(0.5)

        play(attach(), cores, run, reconnect, args.turns)


if __name__ == "__main__":
    main()
