"""Exercise consecutive launcher decisions on the same two local SDK clients."""
import argparse
from contextlib import ExitStack
import json
from pathlib import Path
from select import select
import socket
from struct import Struct
import tempfile
from time import monotonic

from fields import confirm, warrior
from peer import Peer
from run import DLL
from selection import hold, unit_deltas


WIRE = Struct("<9i")


def wait_for_decision(game, sequence):
    deadline = monotonic() + 2
    while game.send("selection resolved") != sequence:
        if monotonic() >= deadline:
            raise AssertionError(f"No decision for window {sequence} in {game.run}")


def exercise(work, folder, save, scenario, winner):
    with ExitStack() as stack:
        launcher = stack.enter_context(socket.socket(socket.AF_INET, socket.SOCK_DGRAM))
        launcher.bind(("127.0.0.1", 0))
        launcher.settimeout(2)
        settings = dict(CHM_TEST_MP="1")
        authority = stack.enter_context(Peer(work, DLL, folder / "authority", save, settings, scenario))
        games = [stack.enter_context(Peer(work, DLL, folder / str(seat), save,
                   dict(settings, CHM_TEST_SEAT=str(seat), CHM_PROBE_GATE_PORT=str(launcher.getsockname()[1])),
                   "selection-" + scenario)) for seat in range(2)]
        initial = authority.send("contest setup")
        for game in games:
            assert game.send("contest setup") == initial
            game.send("clear")

        def collect(sequence):
            packets = []
            for seat, game in enumerate(games):
                local = hold(game, seat, scenario, sequence, initial)
                packet, endpoint = launcher.recvfrom(128)
                assert packet == WIRE.pack(sequence, *local)
                assert confirm(game, sequence, local) == dict(applied=False, state=initial)
                packets.append((packet, endpoint))
            return packets

        # No winner releases both clients without advancing the turn or spending a move.
        first = collect(1)
        for game, (_, endpoint) in zip(games, first):
            launcher.sendto(WIRE.pack(1, 0, -1, 0, 0, 0, 0, 0, 0), endpoint)
            wait_for_decision(game, 1)
            assert game.send("contest state") == initial
            assert not unit_deltas(game)

        second = collect(2)
        orders = [list(WIRE.unpack(packet)[1:]) for packet, _ in second]
        assert authority.send("gate queue 2 0") == dict(orders=orders, state=initial)
        decision = confirm(authority, 2, orders[winner])
        assert decision["applied"] and decision["state"]["winner"] == winner
        approved = second[winner][0]
        for seat, (game, (packet, endpoint)) in enumerate(zip(games, second)):
            # Reject stale, future-turn and retargeted replies, and a valid packet
            # from an unrelated socket. A second click cannot create another ticket.
            launcher.sendto(first[seat][0], endpoint)
            for field in (1, 5):
                altered = list(WIRE.unpack(packet))
                altered[field] += 1
                launcher.sendto(WIRE.pack(*altered), endpoint)
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as other:
                other.sendto(approved, endpoint)
            assert hold(game, seat, scenario, 0, initial) == orders[seat]
            assert game.send("selection resolved") == 0
            assert not select([launcher], [], [], 0)[0]
            assert not unit_deltas(game)
            launcher.sendto(approved, endpoint)
            launcher.sendto(approved, endpoint)
            wait_for_decision(game, 2)
            final = game.send("selection state")
            assert final["sent"] == 0 and final["state"] == decision["state"], final
            assert final["orders"][winner] == orders[winner]

        if scenario == "ruin":
            # A distinct unarmed input must go back through native sendPushMission.
            game = games[0]
            assert game.send("selection move 7 6")["sent"] == 1
            launcher.sendto(approved, second[0][1])
            unit = warrior(game.send("state"))
            assert (unit["x"], unit["y"], unit["moves"]) == (7, 6, 0), unit
            assert game.send("selection state")["sent"] == 1
        return dict(scenario=scenario, pids=[g.p.pid for g in games], orders=orders, result=decision,
                    native_sends=[g.send("selection state")["sent"] for g in games])


def main():
    if not __debug__:
        raise SystemExit("Run without -O so the probe assertions execute.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--save", type=Path, required=True)
    args = parser.parse_args()
    work, save = args.work.resolve(), args.save.resolve(strict=True)
    run = Path(tempfile.mkdtemp(prefix="gate-udp-", dir=work))
    print(run, flush=True)
    cases = []
    for scenario, winner in (("ruin", 0), ("ranged", 1)):
        case = exercise(work, run / scenario, save, scenario, winner)
        print("PASS", case, flush=True)
        cases.append(case)
    (run / "results.json").write_text(json.dumps(cases, indent=2))


if __name__ == "__main__":
    main()
