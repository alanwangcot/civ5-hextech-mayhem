"""Compare two local CHM simulations at the same move, follow-up order and next turn."""
import argparse
from copy import deepcopy
import json
import os
from pathlib import Path
import runpy
import socket
import tempfile
import time

from peer import Peer
from fields import delta, warrior


ROOT = Path(__file__).resolve().parents[2]
# CHM_TEST_MOD=bnw plays the scripted tests on plain Brave New World.
BUILD = ROOT / "build" / ("mp-bnw" if os.getenv("CHM_TEST_MOD") == "bnw" else "mp-probe")
DLL = BUILD / "CvGameCore_Expansion2.dll"


def events(path):
    rows = [line.split() for line in path.read_text().splitlines()]
    return [(int(row[0]), row[1], int(row[-1])) for row in rows]


def exercise(work, run, save, baseline, mode, delay=0):
    folder = run / (mode + "-" + str(delay))
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as reservation:
        reservation.bind(("127.0.0.1", 0))
        port = reservation.getsockname()[1]

    def start(seat, role):
        env = dict(CHM_TEST_MP="1", CHM_PROBE_ROLE=role, CHM_PROBE_PORT=str(port),
                   CHM_PROBE_DELAY_MS=str(delay), CHM_PROBE_LOG=str(folder / seat / "move.log"))
        return Peer(work, DLL, folder / seat, save, env)

    print(folder.name, flush=True)
    sender = "source" if mode in ("repair", "superseded", "early", "confirmed") else ""
    receiver = "repair" if sender else "fault" if mode == "fault" else ""
    record = dict(case=mode, delay_ms=delay)
    with start("a", sender) as a, start("b", receiver) as b:
        assert a.p.pid != b.p.pid
        record["pids"] = [a.p.pid, b.p.pid]
        assert a.send("state") == b.send("state") == dict(baseline, net=True)
        picked = a.send("pick 2")
        assert picked == b.send("pick 2")
        assert picked["draft"]["locked"] == baseline["draft"]["slots"][1][0]

        # The fixed Duel map has a one-cost land tile to the north.
        unit = warrior(picked)
        assert (unit["x"], unit["y"], unit["moves"]) == (7, 7, 120), unit
        move = f"move {unit['id']} 7 6"
        back = f"move {unit['id']} 7 7"
        a.send("clear")
        b.send("clear")
        if mode == "confirmed":
            # Hold the input in the harness. Keep processing player B's frames
            # until A's delayed outcome is available to the gameplay DLL.
            host = a.send(move)
            deadline = time.monotonic() + 2
            while not any(name == "available" for _, name, _ in events(b.run / "move.log")):
                assert b.send("state") == picked
                if time.monotonic() > deadline:
                    raise AssertionError(f"Source result did not arrive. See {b.run}")
                time.sleep(0.005)
            guest = b.send(move)
            assert guest == host
            # No update on either side between the order and this check.
            assert delta(a, unit, "immediate") == delta(b, unit, "immediate")
            record["first_sync_equal"] = True
        else:
            guest = b.send(move)
            host = a.send(move)
        observed = [warrior(s)["moves"] for s in (host, guest)]
        injected_only = receiver and mode != "confirmed"
        assert observed == [60, 59 if injected_only else 60], observed
        record["after_move"] = observed
        if injected_only:
            expected = deepcopy(host)
            warrior(expected)["moves"] -= 1
            assert guest == expected
        # An early sync can expose the problem before the repair arrives. It
        # also consumes tracked changes, so compare only one delta per move.
        if mode in ("fault", "early"):
            assert b.send("state") == guest and a.send("state") == host
            sent, seen = delta(a, unit, "fault"), delta(b, unit, "fault")
            assert len(sent) == len(seen)
            assert [(x, y) for x, y in zip(sent, seen) if x != y] == [(60, 59)]
            record["first_sync_equal"] = False
            if mode == "fault":
                return record

        if sender:
            assert any(name == "sent" and v == 60 for _, name, v in events(a.run / "move.log"))
        if mode == "superseded":
            # Spend movement while the first result is queued. BNW will subtract
            # the full terrain cost even if the unit has only 59 points left.
            guest = b.send(back)
            host = a.send(back)
            assert warrior(guest)["moves"] == -1 and warrior(host)["moves"] == 0
            record["second_move"] = [0, -1]
        deadline = time.monotonic() + 2
        while b.send("state") != host:
            if time.monotonic() > deadline:
                raise AssertionError(f"No correction on the same turn. See {b.run}")
            time.sleep(0.005)
        assert a.send("state") == host
        if "first_sync_equal" not in record:
            assert delta(a, unit, "settled") == delta(b, unit, "settled")
            record["first_sync_equal"] = True
        if sender:
            log = events(b.run / "move.log")
            corrected = warrior(host)["moves"]
            assert [v for _, name, v in log if name == "fault"] == [59], log
            assert [v for _, name, v in log if name == "corrected"] == [corrected], log
            if mode == "superseded":
                assert any(name == "superseded" for _, name, _ in log), log
            times = {name: tick for tick, name, _ in log}
            assert times["corrected"] - times["received"] >= delay, log
            record["observed_ms"] = times["corrected"] - min(times["fault"], times["received"])
            record["corrected"] = corrected
        if mode != "superseded":
            a.send("clear")
            b.send("clear")
            follow = b.send(back)
            assert follow == a.send(back)
            assert (warrior(follow)["y"], warrior(follow)["moves"]) == (7, 0)
            assert a.send("state") == b.send("state") == follow
            assert delta(a, unit, "return") == delta(b, unit, "return")
            record["return_sync_equal"] = True
        following = a.send("turn")
        assert following == b.send("turn")
        assert following["turn"] == 1 and warrior(following)["moves"] == 120
        record["next_turn"] = following["turn"]
    return record


def prepare(prefix, description):
    if not __debug__:
        raise SystemExit("Run without -O so the probe assertions execute.")
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--work", type=Path, required=True, help="Output directory of build_host.py")
    parser.add_argument("--game", type=Path, required=True, help="Installed BNW directory (read-only)")
    args = parser.parse_args()
    work = args.work.resolve()
    run = Path(tempfile.mkdtemp(prefix=prefix, dir=work))
    print(run, flush=True)
    version = (BUILD / "build-id.txt").read_text().strip()
    assert version.endswith("-mp-probe")
    package = runpy.run_path(str(ROOT / "tools/package.py"))
    package["make_gameplay_sql"](BUILD / "CHM_Gameplay.sql", args.game, version)

    with Peer(work, DLL, run / "seed") as seed:
        initial = seed.send("state")
        assert initial["turn"] == 0 and initial["build"] == version
        baseline = seed.send("reroll 1")
        assert baseline["draft"]["slots"][0][1]
        save = seed.send("save")
    return work, run, save, baseline


def main():
    work, run, save, baseline = prepare("movement-", __doc__)
    results = []
    for mode, delay in [("baseline", 0), ("fault", 0), ("repair", 0), ("repair", 50),
                        ("repair", 150), ("superseded", 150), ("early", 150), ("confirmed", 150)]:
        result = exercise(work, run, save, baseline, mode, delay)
        print("PASS", result, flush=True)
        results.append(result)
    (run / "results.json").write_text(json.dumps(dict(build=baseline["build"], cases=results), indent=2))


if __name__ == "__main__":
    main()
