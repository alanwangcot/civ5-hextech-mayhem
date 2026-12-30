"""Check invalid steps, watchers and paired decisions on the turn-zero Duel map."""
import argparse
from contextlib import ExitStack
from pathlib import Path
from select import select
import socket
from struct import pack
import tempfile

from gate_udp import WIRE, wait_for_decision
from peer import Peer
from run import DLL


def decide(game, fields):
    return game.send("march decide " + " ".join(map(str, fields)))


def main():
    if not __debug__:
        raise SystemExit("Run without -O so the probe assertions execute.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--save", type=Path, required=True)
    args = parser.parse_args()
    work, save = args.work.resolve(), args.save.resolve(strict=True)
    run = Path(tempfile.mkdtemp(prefix="march-rules-", dir=work))
    print(run, flush=True)
    with ExitStack() as stack:
        launcher = stack.enter_context(socket.socket(socket.AF_INET, socket.SOCK_DGRAM))
        launcher.bind(("127.0.0.1", 0))
        launcher.settimeout(2)

        def seat(name, **extra):
            env = dict(CHM_TEST_MP="1", CHM_TEST_SEAT=name, **extra)
            return stack.enter_context(Peer(work, DLL, run / name, save, env, "selection-march"))

        port = str(launcher.getsockname()[1])
        server = seat("server")
        actor, watcher = (seat(str(i), CHM_PROBE_GATE_PORT=port) for i in range(2))
        initial = server.send("contest setup")
        assert actor.send("contest setup") == watcher.send("contest setup") == initial
        step = actor.send("selection step 2 7 7")
        order = [2, *step["orders"][0]]
        packet, actor_endpoint = launcher.recvfrom(128)
        assert packet == WIRE.pack(*order)
        rejected = dict(applied=False, state=initial)
        assert decide(actor, order) == rejected

        held = watcher.send("selection watch 2")
        registration, endpoint = launcher.recvfrom(128)
        assert registration == WIRE.pack(2, 0, 1, -1, -1, 0, 0, 0, 0)
        assert held == dict(seat=1, sent=0, orders=[[], []], state=initial)
        assert watcher.send("selection move 7 7") == held
        assert not select([launcher], [], [], 0)[0]
        forged = WIRE.pack(2, 0, 1, initial["units"][1]["id"], order[4], 7, 7, 0, 0)
        launcher.sendto(forged, endpoint)
        assert watcher.send("selection resolved") == 0 and watcher.send("selection state") == held

        # Rejecting every order leaves the next window usable.
        assert server.send("march begin 1") == initial
        assert decide(server, order) == rejected
        assert server.send("march begin 2") == initial
        # The SDK accepts a raw slot index in place of a full unit ID. The map
        # wraps x=47 to x=7. Neither alias is a canonical client submission.
        invalid = [(0, 1), (1, 1), (2, -1), (2, 2), (3, -1), (3, order[3] & 0x1fff),
                   (4, -1), (5, 47), (6, -1), (7, 1), (8, 1)]
        for index, value in invalid:
            altered = order.copy()
            altered[index] = value
            assert decide(server, altered) == rejected, altered
        # Current tile, occupied neighbor, sea and distant land.
        for x, y in ((7, 6), (6, 7), (8, 6), (7, 8)):
            assert decide(server, [*order[:5], x, y, 0, 0]) == rejected, (x, y)
        accepted = decide(server, order)
        assert accepted["applied"] and accepted["state"]["units"][0]["moves"] == 60
        for game, address in ((actor, actor_endpoint), (watcher, endpoint)):
            launcher.sendto(packet, address)
            wait_for_decision(game, 2)
            assert game.send("contest state") == accepted["state"]
        # A different step by the same seat is still a duplicate. The other
        # seat cannot enter the occupied destination, even in the same window.
        blocked = dict(accepted, applied=False)
        assert decide(server, order) == blocked
        assert decide(server, [*order[:5], 7, 6, 0, 0]) == blocked
        assert decide(server, [2, 0, 1, initial["units"][1]["id"], order[4], 7, 7, 0, 0]) == blocked

        assert server.send("march begin 3") == accepted["state"]
        # Seat 1 can enter that same plot after seat 0 vacates it. Both
        # selections were made before the referee processed either step.
        steps = []
        for i, game in enumerate((actor, watcher)):
            step = game.send(f"selection step 3 7 {6 + i}")
            packet, address = launcher.recvfrom(128)
            assert packet == WIRE.pack(3, *step["orders"][i])
            steps.append(list(WIRE.unpack(packet)))
        back = decide(server, steps[0])
        assert back["applied"] and back["state"]["units"][0]["moves"] == 0
        entered = decide(server, steps[1])
        assert entered["applied"] and entered["state"]["units"][1]["moves"] == 60
        pair = [*steps[0], 0, *steps[1], 60]
        for game, address in ((actor, actor_endpoint), (watcher, endpoint)):
            # A malformed second half must never execute the first half.
            for field, value in ((10, 2), (12, 0), (13, 1), (16, 6), (19, -1)):
                invalid = pair.copy()
                invalid[field] = value
                launcher.sendto(pack("<20i", *invalid), address)
            assert game.send("selection resolved") == 0
            assert game.send("contest state") == accepted["state"]
            launcher.sendto(pack("<20i", *pair), address)
            assert game.send("selection state")["state"] == entered["state"]
            assert game.send("selection resolved") == 3
            assert [r["owner"] for r in game.send("selection correction")] == [0, 1]
        assert server.send("march begin 4") == entered["state"]
        assert decide(server, [4, *order[1:5], 7, 5, 0, 0]) == dict(entered, applied=False)
        print("PASS invalid steps, watcher isolation, occupancy, paired decisions and exhausted unit")


if __name__ == "__main__":
    main()
