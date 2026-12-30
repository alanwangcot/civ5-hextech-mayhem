# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Time a Standard Continents match on three independent local CHM game cores."""
import argparse
from contextlib import contextmanager, ExitStack
import json
from pathlib import Path
from statistics import median
import subprocess
import tempfile
from time import perf_counter

from peer import Peer
from run import BUILD, DLL


ROLES = ["server", "0", "1"]
NATIONS = "CARTHAGE ROME AMERICA ARABIA GERMANY INDIA CHINA EGYPT".split()
MINORS = ("BRATISLAVA BUDAPEST GENEVA RIGA GENOA FLORENCE RAGUSA SYDNEY "
          "QUEBEC_CITY BUCHAREST BELGRADE BRUSSELS MONACO KATHMANDU HANOI LHASA").split()
SPEC = dict(map=dict(script="Assets/Maps/Continents.lua", size="WORLDSIZE_STANDARD"),
            speed="GAMESPEED_QUICK", difficulty="HANDICAP_PRINCE",
            slots=[dict(slot=i, civ="CIVILIZATION_" + name) for i, name in enumerate(NATIONS)],
            minorCivs=["MINOR_CIV_" + name for name in MINORS], seeds=dict(map=1750, sync=11750))


def seed_game(work, run):
    with Peer(work, DLL, run / "seed", spec=SPEC) as seed:
        initial = seed.send("state")
        assert initial["turn"] == 0 and initial["build"] == (BUILD / "build-id.txt").read_text().strip()
        baseline = seed.send("reroll 1")
        assert baseline["draft"]["slots"][0][1]
        save = seed.send("save")
    (run / "baseline.json").write_text(json.dumps(baseline, indent=2))
    world = json.loads((run / "seed/t000-map.json").read_text(encoding="utf-8"))
    majors = [p for p in world["players"] if not p["minor"] and not p["barbarian"]]
    assert [p["civilization"] for p in majors] == [s["civ"] for s in SPEC["slots"]]
    assert world["cityStates"] == SPEC["minorCivs"]
    assert (world["width"], world["height"]) == (80, 52)
    return save, baseline


@contextmanager
def match(work, folder, save, inspect_world):
    with ExitStack() as stack:
        cores = [stack.enter_context(Peer(work, DLL, folder / role, save,
                                         {"CHM_TEST_MP": "1", "CHM_TEST_SEAT": role},
                                         "scale" if inspect_world and role == "server" else "duel"))
                 for role in ROLES]
        assert len({core.p.pid for core in cores}) == len(ROLES)
        for core in cores:
            core.send("state")
        yield cores
        assert all(c.p.poll() is None for c in cores)
    for role in ROLES:
        report = json.loads((folder / role / "newgame-report.json").read_text(encoding="utf-8"))
        assert report["status"] == "passed" and not report["newgame"]["lua_errors"]


def check_same(label, expected, actual):
    """Report the first changed field instead of dumping both entire worlds."""
    if expected == actual:
        return
    if isinstance(expected, dict) and isinstance(actual, dict):
        for key, value in expected.items():
            if key not in actual:
                raise AssertionError(f"{label}.{key} missing")
            check_same(f"{label}.{key}", value, actual[key])
        extra = next(key for key in actual if key not in expected)
        raise AssertionError(f"{label}.{extra} unexpected")
    if isinstance(expected, list) and isinstance(actual, list):
        check_same(f"{label}.length", len(expected), len(actual))
        for i, (a, b) in enumerate(zip(expected, actual)):
            check_same(f"{label}[{i}]", a, b)
    raise AssertionError(f"{label} expected {expected!r}, got {actual!r}")


def compare(cores, turn):
    views = []
    for seat, client in enumerate(cores[1:]):
        command = f"duel view {seat}"
        expected, actual = cores[0].send(command), client.send(command)
        check_same(f"turn {turn} client {seat}", expected, actual)
        assert actual["seat"] == seat and actual["player"]["turn"] == turn
        assert actual["player"]["net"] and actual["player"]["active"]
        views.append(actual)
    assert views[0]["picks"] == views[1]["picks"]
    return views


def orders_for_turn(views, turn):
    commands = []
    for seat, view in enumerate(views):
        hand = view["player"]["draft"]
        if hand and not hand["locked"]:
            commands.append(f"duel draft {seat} pick {hand['round']} {2-seat} {hand['revision']}")
    return commands + ["duel prepare", f"duel complete {turn % 2}", f"duel complete {1 - turn % 2}"]


def advance(cores, commands, turn):
    for command in commands[:-1]:
        for core in cores:
            core.duel_order(command, turn, False)
    waiting = compare(cores, turn)
    assert all(v["player"]["draft"]["locked"] for v in waiting)
    # Time cores sequentially, separating AI processing from launch, UI and network costs.
    elapsed = []
    for core in cores:
        started = perf_counter()
        core.duel_order(commands[-1], turn, True)
        elapsed.append(round((perf_counter() - started) * 1000, 3))
    return elapsed


def timings(samples):
    return dict(median=round(median(samples), 3), p95=sorted(samples)[(len(samples) * 95 - 1) // 100],
                maximum=max(samples))


def checkpoint_world(folder, turn):
    # The host writes a map dump on initial load, including AI cities and units.
    world = json.loads((folder / "server/t000-map.json").read_text(encoding="utf-8"))
    assert world["turn"] == turn
    for seat in ROLES[1:]:
        assert json.loads((folder / seat / "t000-map.json").read_text(encoding="utf-8")) == world, seat
    return dict(cities=sum(p["cities"] for p in world["players"]), units=sum(p["units"] for p in world["players"]))


def check_replay(cores, row):
    turn = row["turn"]
    if "world" in row:
        check_same(f"turn {turn} replay", row["world"], cores[0].send("duel view world"))
    check_same(f"turn {turn} replay views", row["views"], compare(cores, turn))


def replay(work, run, checkpoint, turn, records):
    # New processes must reproduce the earlier match, even if they all agree with each other.
    started = perf_counter()
    with match(work, run / "replay", checkpoint, "world" in records[turn - 1]) as cores:
        check_replay(cores, records[turn - 1])
        load_time = perf_counter() - started
        for row in records[turn:]:
            advance(cores, row["orders"], row["turn"] - 1)
            check_replay(cores, row)
    return dict(turn=turn, bytes=checkpoint.stat().st_size, world=checkpoint_world(run / "replay", turn),
                cores_ready_s=round(load_time, 3),
                turns=len(records) - turn, orders=sum(len(row["orders"]) for row in records[turn:]))


def main():
    if not __debug__:
        raise SystemExit("Run without -O so the test checks execute.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, required=True, help="Existing private probe host directory")
    parser.add_argument("--turns", type=int, default=100)
    parser.add_argument("--checkpoint", type=int, help="Reload all three cores from this server turn and replay")
    parser.add_argument("--inspect-world", action="store_true",
                        help="Check hidden spies, economies, cities and units on the local server during replay")
    args = parser.parse_args()
    if args.turns < 1:
        parser.error("Supply a positive turn count")
    if args.checkpoint is not None and not 0 < args.checkpoint < args.turns:
        parser.error("Checkpoint must be between the opening and final turns")
    if args.inspect_world and args.checkpoint is None:
        parser.error("--inspect-world requires --checkpoint")
    work = args.work.resolve()
    run = Path(tempfile.mkdtemp(prefix="scale-", dir=work))
    print(run, flush=True)
    save, baseline = seed_game(work, run)
    with match(work, run, save, args.inspect_world) as cores:
        ids = [core.p.pid for core in cores]
        views = compare(cores, 0)
        assert views[0]["player"] == dict(baseline, net=True)
        records = []
        for turn in range(args.turns):
            commands = orders_for_turn(views, turn)
            elapsed = advance(cores, commands, turn)
            views = compare(cores, turn + 1)
            records.append(dict(turn=turn + 1, orders=commands, advance_ms=elapsed, views=views))
            if args.inspect_world and turn + 1 >= args.checkpoint:
                records[-1]["world"] = cores[0].send("duel view world")
            if turn + 1 == args.checkpoint:
                checkpoint = cores[0].send("save")
                assert compare(cores, turn + 1) == views
            if (turn + 1) % 10 == 0:
                print("Turn", turn + 1, "last ten server advances (ms)",
                      timings([v["advance_ms"][0] for v in records[-10:]]), flush=True)
        peaks = subprocess.check_output(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                                         f"foreach ($id in @({','.join(map(str, ids))})) "
                                         "{ (Get-Process -Id $id).PeakWorkingSet64 }"])
    summary = dict(roles=ROLES, pids=ids, turns=args.turns, build=baseline["build"],
                   peak_working_set_bytes=list(map(int, peaks.split())),
                   advance_ms=[timings([r["advance_ms"][i] for r in records]) for i in range(3)],
                   human_picks=sum(p[3] == "pick" and p[0] < 2 for p in views[0]["picks"]),
                   ai_picks=sum(p[3] == "auto" and p[0] >= 2 for p in views[0]["picks"]))
    if args.checkpoint:
        print("Replaying from turn", args.checkpoint, flush=True)
        summary["checkpoint"] = replay(work, run, checkpoint, args.checkpoint, records)
    (run / "results.json").write_text(json.dumps(dict(summary=summary, turns=records)))
    print(summary)


if __name__ == "__main__":
    main()
