"""Compare the authority's actual SDK deltas to two live replicas after targeted repair."""
from contextlib import ExitStack
import json
from pathlib import Path
import socket
import tempfile

import fields
from link import connect, ms
from online import arguments
from peer import Peer
from run import DLL, events


def exercise(stage, run, links, scenario, broken, repair):
    baseline = json.loads((stage / "baseline.json").read_text())
    save = stage / "seed/saves/Probe.Civ5Save"
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as port:
        port.bind(("127.0.0.1", 0))
        endpoint = port.getsockname()
    with ExitStack() as stack:
        games = []
        for seat in range(2):
            folder = run / str(seat)
            settings = {"CHM_TEST_MP": "1"}
            if scenario == "move" and broken == seat:
                settings.update(CHM_PROBE_ROLE="repair", CHM_PROBE_PORT=str(endpoint[1]),
                                CHM_PROBE_LOG=str(folder / "move.log"))
            if scenario == "damage":
                settings["CHM_TEST_SEAT"] = "0"
            script = scenario if scenario in ("city", "damage") else None
            games.append(stack.enter_context(Peer(stage.parent, DLL, folder, save, settings, script)))
        assert games[0].p.pid != games[1].p.pid
        state = links[0].request("start", scenario=scenario)
        assert state["baseline"] == dict(baseline, net=True)
        for game in games:
            assert game.send("state") == state["baseline"]
            assert fields.setup(game, scenario) == state["initial"]

        started = ms()
        links[0].send("advance")
        command = links[0].read()
        assert command == links[1].read() and command["action"] == scenario
        observed = [fields.apply_order(game, state["initial"]) for game in games]
        bad = games[broken]
        if scenario in ("city", "damage"):
            observed[broken] = bad.send(f"{scenario} fault")
        actual, target = observed[broken], observed[1 - broken]
        field, difference = {"move": ("moves", -1), "city": ("production100", 100),
                             "damage": ("damage", 1)}[scenario]
        assert actual[field] - target[field] == difference, observed

        for seat, link in enumerate(links):
            link.send("report", sequence=command["sequence"], observed=observed[seat])
        replies = [c.read() for c in links]
        assert replies[1 - broken] == {"matched": True}
        packet = replies[broken]
        # The control deliberately withholds the reply from the divergent game.
        if repair:
            if scenario == "move":
                with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as relay:
                    relay.sendto(bytes.fromhex(packet["movement"]), endpoint)
                assert fields.snapshot(bad, scenario) == target
                trace = events(bad.run / "move.log")
                assert [(k, v) for _, k, v in trace if k in ("fault", "corrected")] == [
                    ("fault", 59), ("corrected", 60)]
            else:
                fix = f"{scenario} repair " + " ".join(map(str, packet[scenario]))
                assert bad.send(fix) == target
                assert bad.send(fix) == target  # duplicates have no effect
            assert links[broken].request("report", sequence=command["sequence"],
                                         observed=fields.snapshot(bad, scenario)) == {"matched": True}
        elapsed = ms() - started
        deltas = [fields.delta(game, target, "observed") for game in games]
        reference = links[0].request("audit")
        assert reference["reference"] == target
        expected = bytes.fromhex(reference["delta"])
        (run / "reference.bin").write_bytes(expected)
        assert deltas[1 - broken] == expected
        assert (deltas[broken] == expected) == repair
        record = dict(scenario=scenario, broken=broken, applied=repair, observed=observed,
                      replies=replies, through_check_ms=elapsed, sync_bytes=len(expected),
                      matched=[data == expected for data in deltas])
        if repair:
            following = links[0].request("follow")
            assert all(fields.follow_up(game, scenario, state["initial"]) == following for game in games)
            record["next"] = following["object"]
            if scenario in ("city", "damage"):
                assert bad.send(fix) == record["next"]  # stale reply after the turn change
            if scenario == "damage":
                record["reply"] = following["reply"]
            assert links[broken].request("report", sequence=command["sequence"],
                                         observed=actual) == {"stale": True}
        links[0].request("end")
        return record


def main():
    args = arguments(__doc__)
    stage = args.stage.resolve()
    run = Path(tempfile.mkdtemp(prefix="repair-", dir=stage))
    print(run, flush=True)
    records = []
    with connect(args.host, args.unit, 0) as a, connect(args.host, args.unit, 1) as b:
        for scenario in ("move", "city", "damage"):
            for broken, repair in ((1, False), (1, True), (0, True)):
                label = f"{scenario}-{broken}-" + ("repair" if repair else "control")
                r = exercise(stage, run / label, [a, b], scenario, broken, repair)
                records.append(r)
                print(label, r["matched"], r.get("next"), r["through_check_ms"], flush=True)
                (run / "results.json").write_text(json.dumps(records, indent=2))


if __name__ == "__main__":
    main()
