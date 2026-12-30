"""Selected-unit orders from two local human seats judged by a remote Linux worker."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import json
from pathlib import Path
from random import Random
from statistics import median
import tempfile
from time import sleep

import selection
from fields import confirm
from link import connect, ms, wait_until
from races import check_result
from windows import PROFILES, TARGET, delays


def arguments(description, *, turns=False, early_sync=False, route=False):
    if not __debug__:
        raise SystemExit("Run without -O so the test checks execute.")
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--stage", type=Path, required=True, help="Local directory printed by stage.py")
    parser.add_argument("--host", required=True, help="SSH host alias for the test machine")
    parser.add_argument("--unit", required=True, help="Isolated coordinator's runtime directory name")
    if turns:
        parser.add_argument("--turns", type=int, default=30, help="Number of turns in the scripted match")
    if early_sync:
        parser.add_argument("--early-sync", action="store_true",
                            help="Verify the SDK mismatch when sampling before repairs on turns 20 and 23")
    if route:
        parser.add_argument("--route", choices=("0", "1", "both"), help="Queue Standard warrior routes for these seats")
        parser.add_argument("--blocked", action="store_true", help="Occupy the route's goal before it resumes")
        parser.add_argument("--replace", action="store_true", help="Replace one local game at a time during the two routes")
    return parser.parse_args()


def play(link, replica, scenario, window, initial, up, down, copies, fault):
    center = window["center"]
    wait_until(center - link.offset)
    clicked = ms()
    # Only the local selection exists until the worker returns its decision.
    local = selection.hold(replica, link.number, scenario, window["sequence"], initial)
    if copies > 1:
        # A second click in the open window must also stay off the native network.
        assert selection.hold(replica, link.number, scenario, 0, initial) == local
    order = local.copy()
    if fault == "altered" and link.number == 1:
        order[4] += 1  # A different target cannot use the original admission.
    elif fault == "wrong-seat" and link.number == 1:
        order[1] = 0
    wait_until(clicked + up)
    for _ in range(copies):
        link.send("submit", sequence=window["sequence"], stamp=clicked + link.offset, order=order)
    result = link.read()
    assert result["sequence"] == window["sequence"], result
    sleep(down / 1000)
    received = ms()
    winner = result["winner"]
    if winner != -1:
        if winner == link.number:
            assert result["order"] == local
        else:
            selection.receive(replica, local, result["order"], initial)
        if fault:
            stale = confirm(replica, window["sequence"] - 1, result["order"])
            assert stale == dict(applied=False, state=initial)
            other = result["order"].copy()
            other[4] += 1
            assert confirm(replica, window["sequence"], other) == stale
    pending = replica.send("selection state")
    assert pending["sent"] == 0 and pending["state"] == initial, pending
    assert not selection.unit_deltas(replica), "Pending selection generated a unit sync message"
    ready = ms()
    wait_until(center + TARGET - link.offset)
    if winner != -1:
        first = confirm(replica, window["sequence"], result["order"])
        assert first == dict(applied=True, state=result["final"]), first
    released = ms()
    if winner != -1:
        for original in pending["orders"]:
            if original:
                duplicate = confirm(replica, window["sequence"], original)
                assert duplicate == dict(applied=False, state=result["final"])
    final = replica.send("selection state")
    assert final == dict(pending, state=result["final"]), final
    return result, dict(selection=local, native_sends=final["sent"],
                        click_error_ms=clicked + link.offset - center, added_ms=[up, down],
                        received_ms=received - clicked, ready_ms=ready - clicked,
                        deadline_slack_ms=center + TARGET - link.offset - ready,
                        released_ms=released - clicked)


def race(stage, folder, links, scenario, seed, profile, fault=None):
    baseline = json.loads((stage / "baseline.json").read_text())
    save = stage / "seed/saves/Probe.Civ5Save"
    start = ms()
    with ExitStack() as stack:
        clients = [stack.enter_context(selection.launch(stage.parent, folder / str(i), save, scenario, i))
                   for i in range(2)]
        assert clients[0].p.pid != clients[1].p.pid
        state = links[0].request("start", scenario=scenario)
        assert state["baseline"] == dict(baseline, net=True)
        assert clients[0].send("state") == state["baseline"]
        # The second seat sees its own units and private draft.
        other = clients[1].send("state")
        assert all(other[key] == state["baseline"][key] for key in ("net", "turn", "active", "build"))
        assert other["units"] and all(unit["owner"] == 1 for unit in other["units"])
        for client in clients:
            assert client.send("contest setup") == state["initial"]
            client.send("clear")
        load_ms = ms() - start
        samples = [link.calibrate() for link in links]
        # Subtract the measured route from each target. A real slow link cannot be sped up.
        if profile:
            up, down = delays(profile, Random(1750 + seed))
            up, down = [[max(0, delay - link.rtt / 2) for delay, link in zip(leg, links)]
                        for leg in (up, down)]
        else:
            up, down = [0, 0], [0, 0]
        copies = [1, 1]
        if fault == "late":
            up[1] = 130
        elif fault == "missing":
            copies[1] = 0
        elif fault == "repeated":
            copies[0] = 3
        window = links[0].request("arm", seed=seed)
        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs = [pool.submit(play, links[i], clients[i], scenario, window, state["initial"],
                                up[i], down[i], copies[i], fault)
                    for i in range(2)]
            (a, time_a), (b, time_b) = [job.result() for job in jobs]
        assert a == b
        if a["winner"] != -1:
            assert a["order"] == [time_a, time_b][a["winner"]]["selection"]
        if fault in ("late", "missing", "altered", "wrong-seat"):
            assert a["priority"] == [0] and a["winner"] == 0, a
            check_result(scenario, state["initial"], a["outcomes"][0], a["final"], 0)
        elif len(a["priority"]) == 2:
            check_result(scenario, state["initial"], *a["outcomes"], seed)
        if fault == "repeated":
            assert len(a["arrivals"]) == 4 and a["priority"] == [1, 0], a
        links[0].request("end")
        return dict(scenario=scenario, seed=seed, profile=profile, fault=fault, initial=state["initial"],
                    timing=[time_a, time_b], calibration=samples, window=window,
                    load_ms=load_ms, response=a)


def summary(records):
    times = [client for game in records for client in game["timing"]]
    latency = [rtt for game in records for link in game["calibration"] for rtt, _ in link]
    decisions = [game["response"]["done"] - game["response"]["began"] for game in records]
    return dict(cases=len(records), inputs_late=sum(2 - len(c["response"]["priority"]) for c in records),
                ready_late=sum(c["deadline_slack_ms"] < 0 for c in times),
                median_ping_ms=median(latency), max_ping_ms=max(latency),
                max_decision_ms=max(decisions), max_ready_ms=max(c["ready_ms"] for c in times))


def main():
    args = arguments(__doc__)
    stage = args.stage.resolve()
    run = Path(tempfile.mkdtemp(prefix="contests-", dir=stage))
    print(run, flush=True)
    records = []
    with connect(args.host, args.unit, 0) as a, connect(args.host, args.unit, 1) as b:
        for scenario in ("ruin", "ranged"):
            for seed in (0, 1):
                for profile in (None, *PROFILES):
                    game = race(stage, run / str(len(records)), [a, b], scenario, seed, profile)
                    records.append(game)
                    print(scenario, seed, profile, summary([game]), flush=True)
                    (run / "results.json").write_text(json.dumps(dict(summary=summary(records),
                                                                     cases=records), indent=2))
    print(summary(records))


if __name__ == "__main__":
    main()
