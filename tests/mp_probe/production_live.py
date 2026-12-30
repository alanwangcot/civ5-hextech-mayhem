# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Exercise stock BNW production clicks on two independent game threads."""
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
from production_popup import attach_popup
from run import DLL


class CityClient(Peer):
    def _launch(self, args, settings):
        attach_popup(self.run, args, getattr(self, "eui", None))
        super()._launch(args, settings)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", type=Path, required=True)
    stage = parser.parse_args().stage.resolve()
    run = Path(tempfile.mkdtemp(prefix="live-city-", dir=stage))
    print(run, flush=True)
    fixture = stage / "seed/saves/Probe.Civ5Save"
    authority = dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server")
    with Peer(stage.parent, DLL, run / "opening", fixture, authority, "duel") as opening:
        for i in range(2):
            hand = opening.send(f"duel view {i}")["player"]["draft"]
            opening.duel_order(f"duel draft {i} pick {hand['round']} {2-i} {hand['revision']}", 0, False)
        opening.duel_order("duel prepare manual", 0, False)
        save = opening.send("save")

    with ExitStack() as stack:
        server = stack.enter_context(Peer(stage.parent, DLL, run / "server", save, authority, "duel"))
        clients, gates, peers = [], [], []
        report = dict(clicks=[], decisions=[], checks=[])
        for i in range(2):
            gate = stack.enter_context(socket.socket(socket.AF_INET, socket.SOCK_DGRAM))
            gate.bind(("127.0.0.1", 0))
            gate.settimeout(5)
            env = dict(CHM_TEST_MP="1", CHM_TEST_SEAT=str(i), CHM_LIVE_SEQUENCE="1",
                       CHM_PROBE_GATE_PORT=str(gate.getsockname()[1]), CHM_TEST_LIVE_FRAMES="1")
            game = stack.enter_context(CityClient(stage.parent, DLL, run / str(i), save, env, "duel"))
            city = game.send(f"duel view {i}")["city"]
            assert city["id"] == 8192 and city["queue"] == 0, city
            registration, address = gate.recvfrom(128)
            assert list(struct.unpack("<9i", registration)) == [1, 0, i, -1, -1, 0, 0, 0, 0]
            clients.append(game)
            gates.append(gate)
            peers.append(address)
        for game in (server, *clients):
            clear_archives(game)

        def views():
            current = [client.send(f"duel view {i}") for i, client in enumerate(clients)]
            assert current == [server.send(f"duel view {i}") for i in range(2)], current
            return current

        def send(i, packet):
            gates[i].sendto(struct.pack(f"<{len(packet)}i", *packet), peers[i])

        def read(i):
            raw, address = gates[i].recvfrom(128)
            assert address == peers[i]
            return list(struct.unpack("<9i", raw))

        def quiet():
            assert not select.select(gates, [], [], .05)[0]

        def choose(i, name):
            return next(row for row in clients[i].send("duel view production") if row["name"] == name)

        def press(i, row):
            return clients[i].send("duel view livepopup {city} {kind} {item}".format(**row))

        def click(i, n, row):
            before = views()
            kind = 0 if row["kind"] == "train" else 1
            fields = press(i, row)
            assert fields == [0, i, -3, kind, row["city"], row["item"], 0, 0], fields
            packet = read(i)
            assert packet == [n, *fields]
            assert press(i, row) == fields
            quiet()
            assert views() == before
            report["clicks"].append(dict(packet=packet, name=row["name"]))
            return packet

        def settle(packet, prior=False, accepted=True):
            n, turn, owner, marker, kind, city, item, _, _ = packet
            if accepted:
                action = "train" if kind == 0 else "construct"
                command = f"produce {owner} {city} {action} {item}"
                assert server.send("duel view " + command)
                server.duel_order("duel " + command, turn, False)
            receipt = packet if accepted else [n, turn, -1, 0, 0, 0, 0, 0, 0]
            timing = []
            for i, game in enumerate(clients):
                result = receipt + ([n + 1] if prior and i != owner else [])
                send(i, result)
                assert read(i) == [n + 1, turn, i, -1, -1, 0, 0, 0, 0]
                sample = game.send("duel view timing")["dispatch"]
                if accepted:
                    assert sample[owner][:6] == packet[1:7] and not sample[1-owner], sample
                else:
                    assert sample == [[], []], sample
                timing.append(sample)
                send(i, result)
            quiet()
            state = views()
            for i, game in enumerate(clients):
                assert game.send("duel view timing")["dispatch"] == timing[i]
                assert game.send("duel view popup counts") == dict(sent=0, applied=0)
            expected = state[owner]["city"]
            assert expected["queue"] == int(accepted)
            if accepted:
                assert expected["unit" if kind == 0 else "building"] == item
            report["decisions"].append(dict(receipt=receipt, prior=prior, views=state, dispatch=timing))
            print("settled", n, owner, kind, city, item, accepted, flush=True)

        unit = choose(0, "UNIT_SCOUT")
        building = choose(1, "BUILDING_MONUMENT")
        refused = click(0, 1, unit)
        for field, invalid in ((0, 2), (1, 1), (3, -2), (4, 3), (5, 16385), (6, -1), (7, 1), (8, 1)):
            wrong = refused.copy()
            wrong[field] = invalid
            send(0, wrong)
        quiet()
        settle(refused, accepted=False)
        first = click(0, 2, unit)
        other = click(1, 2, building)
        settle(first, prior=True)
        other[0] += 1
        settle(other)
        saved = views()
        assert not press(0, unit) and not press(1, building)
        quiet()
        assert views() == saved
        # A queue change alone creates no SDK city delta. Verify actual accumulated
        # production after the first turn on the server and both clients.
        for game in (server, *clients):
            game.duel_order("duel complete 0", 0, False)
            game.duel_order("duel complete 1", 0, True)
        report["next"] = views()
        assert all(view["city"]["production100"] > 0 for view in report["next"])
        for owner, client in enumerate(clients):
            local = archives(client, owner, 3)
            reference = archives(server, owner, 3, server=True)
            key = f"city-{owner}-8192.bin"
            assert local[key] == reference[key]
            for receiver in (server, *clients):
                (receiver.run / "incoming.bin").write_bytes(bytes.fromhex(local[key]))
                actual = receiver.send(f"duel view archive city {owner} 8192")
                assert actual == dict(bytes=len(local[key]) // 2, mismatches=0)
                report["checks"].append(dict(owner=owner, **actual))
        (run / "results.json").write_text(json.dumps(report, indent=2))
        print("PASS native popup interception, crossed production, duplicate, passive and declined receipts")


if __name__ == "__main__":
    main()
