# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Capture the stock Found City and Skip actions on two running human clients."""
import argparse
from contextlib import ExitStack
import json
from pathlib import Path
import select
import socket
import struct
import tempfile

from fields import archives, clear_archives
from peer import Peer
from run import DLL


def play(stage, run, founder):
    save = stage / "seed/saves/Probe.Civ5Save"
    with ExitStack() as stack:
        def launch(seat, **opts):
            env = dict(CHM_TEST_MP="1", CHM_TEST_SEAT=str(seat), **opts)
            return stack.enter_context(Peer(stage.parent, DLL, run / str(seat), save, env, "duel"))

        server = launch("server")
        clients, links, addresses, events = [], [], [], []
        for seat in range(2):
            link = stack.enter_context(socket.socket(socket.AF_INET, socket.SOCK_DGRAM))
            link.bind(("127.0.0.1", 0))
            link.settimeout(4)
            links.append(link)
            clients.append(launch(seat, CHM_TEST_LIVE_FRAMES="1", CHM_LIVE_SEQUENCE="1",
                                  CHM_PROBE_GATE_PORT=str(link.getsockname()[1])))

        def read(i):
            data, address = links[i].recvfrom(128)
            if i == len(addresses):
                addresses.append(address)
            assert address == addresses[i]
            return list(struct.unpack("<9i", data))

        def acknowledge(sequence):
            for i in range(2):
                assert read(i) == [sequence, 0, i, -1, -1, 0, 0, 0, 0]

        def send(order, earlier=False):
            for i, link in enumerate(links):
                packet = order + ([order[0]+1] if earlier and i != order[2] else [])
                link.sendto(struct.pack(f"<{len(packet)}i", *packet), addresses[i])

        def views():
            own = [g.send(f"duel view {i}") for i, g in enumerate(clients)]
            assert own == [server.send(f"duel view {i}") for i in range(2)]
            return own

        def hold(i, sequence, mission, kind):
            before = views()
            unit = next(u for u in before[i]["player"]["units"] if u["type"] == kind)
            command = f"duel view action {unit['id']} {mission}"
            clicked = clients[i].send(command)
            packet = read(i)
            assert packet == [sequence, 0, i, unit["id"], mission, unit["x"], unit["y"], 0, 0]
            assert clicked == clients[i].send(command) == dict(sent=0, order=packet[1:])
            assert before == views()
            return packet

        def accept(order, earlier=False):
            seq, turn, owner, unit, mission, x, y, _, _ = order
            action = "found" if mission == 21 else "skip"
            for g in [server, *clients]:
                clear_archives(g)
            command = f"duel {action} {owner} {unit} {x} {y}"
            server.duel_order(command, turn, False)
            send(order, earlier)
            # Idle game updates must consume approval before any further input.
            acknowledge(seq+1)
            sizes = {}
            for i, g in enumerate(clients):
                timing = g.send("duel view timing")
                assert timing["dispatch"][owner][:6] == [turn, owner, unit, mission, -1, -1], timing
                assert not timing["dispatch"][1-owner]
                actual = archives(g, i, seq)
                expected = archives(server, i, seq, server=True)
                assert actual == expected, (seq, i, actual.keys(), expected.keys())
                kind = "city" if mission == 21 else "unit"
                assert bool(actual) == (i == owner)
                assert all(k.startswith(f"{kind}-{owner}-") and v for k, v in actual.items())
                sizes[i] = {k: len(v)//2 for k, v in actual.items()}
            after = views()
            send(order, earlier)
            assert not select.select(links, [], [], .08)[0]
            assert views() == after
            for g in clients:
                assert not g.send(f"duel valid skip {owner} {unit} {x} {y}")
                assert not g.send("duel movement")["sent"]
            events.append(dict(command=command, packet=order, sync=sizes, seed=after[owner]["seed"]))
            print(events[-1], flush=True)

        server.send("state")
        views()
        acknowledge(1)
        other = 1 - founder
        city = hold(founder, 1, 21, "UNIT_SETTLER")
        pending = hold(other, 1, 4, "UNIT_SETTLER")
        wrong = city.copy()
        wrong[5] += 1
        send(wrong, True)
        assert not select.select(links, [], [], .1)[0] and views()[founder]["city"] is None
        accept(city, True)
        assert views()[founder]["city"]["owner"] == founder
        pending[0] = 2
        accept(pending)
        # A refusal must leave the unit usable and the journal free of its mission.
        before = views()
        pending = hold(other, 3, 4, "UNIT_WARRIOR")
        send([3, 0, -1, 0, 0, 0, 0, 0, 0])
        acknowledge(4)
        assert views() == before
        retry = hold(other, 4, 4, "UNIT_WARRIOR")
        assert retry[1:] == pending[1:]
        accept(retry)
        accept(hold(founder, 5, 4, "UNIT_WARRIOR"))
        for g in [server, *clients]:
            assert g.send(f"duel view can end {other}")
            assert not g.send(f"duel view can end {founder}")
        return events


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", type=Path, required=True)
    stage = parser.parse_args().stage.resolve()
    run = Path(tempfile.mkdtemp(prefix="unit-live-", dir=stage))
    print(run, flush=True)
    records = [play(stage, run / str(seat), seat) for seat in range(2)]
    (run / "results.json").write_text(json.dumps(records, indent=2))


if __name__ == "__main__":
    main()
