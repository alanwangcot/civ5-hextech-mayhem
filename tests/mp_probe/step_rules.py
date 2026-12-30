# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""A refused two-order receipt must leave both SDK units and their sync records untouched."""
import argparse
from contextlib import ExitStack
from pathlib import Path
import socket
from struct import pack, unpack
import tempfile

from fields import archives, clear_archives
from peer import Peer
from run import DLL
from scale import compare, orders_for_turn


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", type=Path, required=True)
    stage = parser.parse_args().stage.resolve()
    run = Path(tempfile.mkdtemp(prefix="step-rules-", dir=stage))
    print(run, flush=True)
    with ExitStack() as stack:
        games, sockets = [], []
        for role in ("server", "0", "1"):
            env = dict(CHM_TEST_MP="1", CHM_TEST_SEAT=role)
            if role != "server":
                udp = stack.enter_context(socket.socket(socket.AF_INET, socket.SOCK_DGRAM))
                udp.bind(("127.0.0.1", 0))
                udp.settimeout(2)
                sockets.append(udp)
                env["CHM_PROBE_GATE_PORT"] = str(udp.getsockname()[1])
            if role == "0":
                env["CHM_PROBE_STEP_FAULT"] = "1"
            game = stack.enter_context(Peer(stage.parent, DLL, run / role, stage / "seed/saves/Probe.Civ5Save",
                                            env, "duel"))
            game.send("state")
            games.append(game)
        for pick in orders_for_turn(compare(games, 0), 0)[:2]:
            for game in games:
                game.duel_order(pick, 0, False)
        server, *clients = games
        orders, peers = [], []
        for actor, udp in zip(clients, sockets):
            m = actor.send("duel choices")[0]
            held = actor.send(f"duel select 3 {m['unit']} {m['toX']} {m['toY']}")
            data, peer = udp.recvfrom(128)
            assert list(unpack("<9i", data)) == [3, *held["order"]] and not held["sent"]
            orders.append(held["order"])
            peers.append(peer)
        clear_archives(server)
        fields = " ".join(str(n) for order in orders for n in order)
        approved = server.send("duel judge 3 " + fields)["accepted"]
        server.send("duel state")
        assert len(approved) == 2
        reply = []
        for order, step in zip(orders, approved):
            assert step[:5] == order[1:6] and step[-1] == 120
            reply.extend([3, *order, *step[5:]])
        for seat, (actor, udp, peer) in enumerate(zip(clients, sockets, peers)):
            for step in approved:
                assert actor.send(f"unit drift {step[0]} {step[1]} -1") == [120, 119]
            clear_archives(actor)
            before = actor.send("state")
            for index, value in ((12, -1), (14, 0), (15+11, -1), (15+12, -1), (15+14, 121), (15+14, 119)):
                bad = reply.copy()
                bad[index] = value
                udp.sendto(pack("<30i", *bad), peer)
                assert actor.send("duel movement")["resolved"] == 0
            assert actor.send("state") == before and not actor.send("duel view corrections")
            assert actor.send("duel view timing")["dispatch"] == [[], []]
            assert not archives(actor, seat, "refused")

            udp.sendto(pack("<30i", *reply), peer)
            assert actor.send("duel movement")["resolved"] == 3
            local = archives(actor, seat, 3)
            assert local and local == archives(server, seat, 3, server=True)
            samples = actor.send("duel view corrections")
            assert samples == [dict(owner=i, before=119, budget=120, observed=s[7]-int(i == seat == 0),
                                    expected=s[7], after=s[7]) for i, s in enumerate(approved)]
        compare(games, 0)
        print("PASS rejected pair left no mutation or SDK payload, accepted pair repaired both balances")


if __name__ == "__main__":
    main()
