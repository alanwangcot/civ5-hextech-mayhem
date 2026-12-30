"""Drive two private launchers. Only the launcher and its own DLL exchange mission packets."""
from contextlib import ExitStack
import json
from pathlib import Path
from random import Random
import tempfile

from launcher import Launcher
from online import arguments
from peer import Peer
from races import check_result
from run import DLL
from windows import PROFILES, TARGET, delays


class MissionLauncher(Launcher):
    def __init__(self, args, stage, run, seat, scenario, step_fault=False):
        self.config = dict(host=args.host, unit=args.unit, seat=seat, scenario=scenario, step_fault=step_fault)
        Peer.__init__(self, stage.parent, DLL, run / str(seat), stage / "seed/saves/Probe.Civ5Save",
                      scenario="selection-" + scenario)


def added_delays(seats, profile, seed):
    # Add only the delay beyond the measured route.
    up, down = delays(profile, Random(1750 + seed)) if profile else ([0, 0], [0, 0])
    return [dict(up=max(0, up[i] - seat["ping"] / 2), down=max(0, down[i] - seat["ping"] / 2))
            for i, seat in enumerate(seats)]


def race(args, stage, folder, scenario, seed, profile, *, pause_ms=(0, 0), jitter_seed=0):
    with ExitStack() as stack:
        clients = [stack.enter_context(MissionLauncher(args, stage, folder, i, scenario)) for i in range(2)]
        assert clients[0].p.pid != clients[1].p.pid
        for client in clients:
            client.write(dict(op="setup"))
        seats = [client.read("setup") for client in clients]
        assert [s["seat"] for s in seats] == [0, 1] and seats[0]["client"] != seats[1]["client"]
        authority = seats[0]["authority"]
        initial = authority["initial"]
        assert authority["baseline"] == seats[0]["baseline"]
        for i, seat in enumerate(seats):
            assert seat["initial"] == initial and seat["baseline"]["net"]
            assert seat["baseline"]["build"] == authority["baseline"]["build"]
            assert seat["baseline"]["units"] and all(u["owner"] == i for u in seat["baseline"]["units"])

        if seed is None:
            # Only the artificial network delay has a seed. Each launcher clocks its
            # own selection and the first eligible input sets the server deadline.
            extra = added_delays(seats, profile, jitter_seed)
            window = clients[0].call("arm")
            assert set(window) == {"sequence"}
            for delay, pause in zip(extra, pause_ms):
                delay["pause_ms"] = pause
        else:
            extra = added_delays(seats, profile, seed)
            window = clients[0].call("arm", seed=seed)
        for client, delay in zip(clients, extra):
            client.write(dict(op="play", **window, **delay))
        plays = [client.read("play") for client in clients]
        result = plays[0]["response"]
        assert result == plays[1]["response"] and result["sequence"] == window["sequence"]
        winner = result["winner"]
        for i, (client, seat, play) in enumerate(zip(clients, seats, plays)):
            assert play["client"] == seat["client"]
            timing = play["timing"]
            assert timing["released_ms"] + timing["click_error_ms"] >= TARGET
            assert timing["applied_ms"] >= timing["released_ms"]
            local = timing["selection"]
            assert local[1] == i
            orders = [[], []]
            orders[i] = local
            held = dict(seat=i, sent=0, orders=orders, state=initial)
            assert play["held"] == play["pending"] == held
            assert not list(client.run.glob("unit-*.bin")), "Unconfirmed order produced a unit delta"
            confirmed = orders.copy()
            if winner != -1:
                confirmed[winner] = result["order"]
            assert play["final"] == dict(held, orders=confirmed, state=result["final"]), play
        if winner == -1:
            assert result["order"] is None and not result["priority"] and result["final"] == initial
        else:
            assert result["order"] == plays[winner]["timing"]["selection"]
            assert winner == result["priority"][0] and result["outcomes"][0]["accepted"]
            if len(result["priority"]) == 2:
                check_result(scenario, initial, *result["outcomes"], winner if seed is None else seed)
            else:
                check_result(scenario, initial, result["outcomes"][0], result["final"], winner)
        assert clients[0].call("end") == {"closed": True}
        return dict(scenario=scenario, seed=seed, profile=profile, window=window, seats=seats,
                    launchers=[c.p.pid for c in clients], plays=plays)


def main():
    args = arguments(__doc__)
    stage = args.stage.resolve()
    run = Path(tempfile.mkdtemp(prefix="launcher-missions-", dir=stage))
    print(run, flush=True)
    records = []
    for scenario in ("ruin", "ranged"):
        for profile in (None, *PROFILES):
            # Use the same random draw when swapping the pings.
            seed = int(bool(profile and profile[2]))
            case = race(args, stage, run / str(len(records)), scenario, seed, profile)
            records.append(case)
            (run / "results.json").write_text(json.dumps(records, indent=2))
            result = case["plays"][0]["response"]
            times = [p["timing"] for p in case["plays"]]
            print(scenario, profile, "priority", result["priority"],
                  "ready margin ms", [round(t["deadline_slack_ms"], 2) for t in times],
                  "trigger to applied ms", [round(t["ipc_ms"] + t["applied_ms"], 2) for t in times], flush=True)
    missed = sum(2 - len(c["plays"][0]["response"]["priority"]) for c in records)
    late = sum(p["timing"]["deadline_slack_ms"] < 0 for c in records for p in c["plays"])
    print(len(records), "cases,", missed, "inputs missed,", late, "decisions ready late", flush=True)


if __name__ == "__main__":
    main()
