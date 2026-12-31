# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Read a fresh view from the game thread and apply a single referee correction."""
import argparse
from contextlib import ExitStack
import json
from pathlib import Path
import select
import socket
import struct
import tempfile
from time import perf_counter
from types import SimpleNamespace

from coordinator import Match
from fields import archives, clear_archives
from peer import Peer
from run import DLL


def seed(stage, run):
    save = stage / "seed/saves/Probe.Civ5Save"
    mode = dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server")
    with Peer(stage.parent, DLL, run / "opening", save, mode, "duel") as opening:
        for i in range(2):
            player = opening.send(f"duel view {i}")["player"]
            hand = player["draft"]
            opening.duel_order(f"duel draft {i} pick {hand['round']} {2-i} {hand['revision']}", 0, False)
            settler = next(u for u in player["units"] if u["type"] == "UNIT_SETTLER")
            opening.duel_order(f"duel found {i} {settler['id']} {settler['x']} {settler['y']}", 0, False)
            job = "train 82" if i == 0 else "construct 28"
            opening.duel_order(f"duel produce {i} 8192 {job}", 0, False)
        return opening.send("save")


class Client:
    def __init__(self, stack, stage, run, seat, save, peer=Peer):
        self.seat = seat
        self.gate = stack.enter_context(socket.socket(socket.AF_INET, socket.SOCK_DGRAM))
        self.gate.bind(("127.0.0.1", 0))
        self.gate.settimeout(5)
        env = dict(CHM_TEST_MP="1", CHM_TEST_SEAT=str(seat), CHM_TEST_LIVE_FRAMES="1", CHM_LIVE_SEQUENCE="1",
                   CHM_PROBE_GATE_PORT=str(self.gate.getsockname()[1]))
        self.game = stack.enter_context(peer(stage.parent, DLL, run / str(seat), save, env, "duel"))
        self.game.send(f"duel view {seat}")
        raw, self.address = self.gate.recvfrom(128)
        assert list(struct.unpack("<9i", raw)) == [1, 0, seat, -1, -1, 0, 0, 0, 0]
        self.timing = []

    def send(self, packet):
        self.gate.sendto(struct.pack("<9i", *packet), self.address)

    def poll(self, nonce, kind=-6, fields=(0, 0, 0, 0, 0)):
        start = perf_counter()
        self.send([nonce, 0, 1 - self.seat if kind == -10 else self.seat, kind, *fields])
        # Do not pump a frame through stdin. The SDK answers from CvGame::update.
        data, endpoint = self.gate.recvfrom(65535)
        self.timing.append(round(1000 * (perf_counter() - start), 3))
        assert endpoint == self.address
        reply = json.loads(data)
        assert reply == dict(nonce=nonce, view=self.game.send(f"duel view {self.seat}")), reply
        return reply["view"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", type=Path, required=True)
    stage = parser.parse_args().stage.resolve()
    run = Path(tempfile.mkdtemp(prefix="live-view-", dir=DLL.parent.parent))
    print(run, flush=True)
    save = seed(stage, run)
    report = []
    with ExitStack() as stack:
        mode = dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server")
        server = stack.enter_context(Peer(stage.parent, DLL, run / "server", save, mode, "duel"))
        match = SimpleNamespace(game=server, scenario="duel", sequence=0, turn=0, room="test", watching=None, note_gaps=lambda *a: None)
        games = [Client(stack, stage, run, i, save) for i in range(2)]
        views = [server.send(f"duel view {i}") for i in range(2)]
        pids = [g.game.p.pid for g in games]
        for i, client in enumerate(games):
            assert client.poll(1) == client.poll(1) == views[i]
            assert views[i]["player"]["net"]
            for n, turn, seat, unused in [(0, 0, i, 0), (2, 1, i, 0), (3, 0, 1-i, 0), (4, 0, i, 1)]:
                client.send([n, turn, seat, -6, unused, 0, 0, 0, 0])
            assert not select.select([client.gate], [], [], .12)[0]
        for n, (i, kind, name) in enumerate([(0, -7, "moves"), (1, -8, "city"),
                                              (1, -7, "moves"), (0, -8, "city"),
                                              (0, -9, "hp"), (1, -9, "hp")], 1):
            client, expected = games[i], views[i]
            observer = games[1-i]
            for g in games:
                clear_archives(g.game)
            if kind in (-7, -9):
                unit = next(u for u in expected["player"]["units"] if u["type"] == "UNIT_WARRIOR")
                fault = f"unit drift {i} {unit['id']} -37" if kind == -7 else f"unit health {unit['id']} 31"
            else:
                fault = "city fault"
            client.game.send(fault)
            nonce = 10*n
            bad = client.poll(nonce)
            reply = Match.compare(match, i, dict(sequence=0, observed=dict(bad)))
            assert reply["room"] == match.room and reply["sequence"] == match.sequence
            assert reply[name][:2] == [0, i]
            fields = reply[name][2:]
            if kind in (-7, -9):
                assert abs(fields[-1] - fields[-2]) > 1
                assert Match.compare(match, i, dict(sequence=-1, observed=dict(bad))) == dict(stale=True)
                for extra in (dict(owner=1-i), dict(id=0), dict(type="UNIT_SCOUT"), dict(y=unit["y"]+1),
                              dict(xp=unit["xp"]+1), dict(hp=0), dict(hp=unit["maxHp"]+1),
                              dict(moves=-1), dict(moves=unit["maxMoves"]+1),
                              dict(moves=0, hp=5, xp=unit["xp"]+1)):
                    units = [dict(u, **extra) if u["id"] == fields[0] else u for u in bad["player"]["units"]]
                    mixed = dict(bad, player=dict(bad["player"], units=units))
                    assert Match.compare(match, i, dict(sequence=0, observed=dict(mixed))) == dict(unhandled=True)
                units = [dict(u, moves=0, hp=5) if u["id"] == fields[0] else u for u in bad["player"]["units"]]
                same_unit = dict(bad, player=dict(bad["player"], units=units))
                first = Match.compare(match, i, dict(sequence=0, observed=dict(same_unit)))
                assert first["remaining"] == 1 and first["moves"][-2:] == [0, unit["moves"]]
                assert Match.compare(match, i, dict(sequence=0, observed=dict(same_unit, culture=bad["culture"]+1))) == dict(unhandled=True)
            assert observer.poll(nonce) == views[1-i]
            observer.send([nonce, 0, i, kind, *fields])
            client.send([nonce, 1, i, kind, *fields])
            assert not select.select([g.gate for g in games], [], [], .10)[0]
            assert client.poll(nonce-1, kind, fields) == bad
            wrong = fields.copy()
            wrong[1] += 1
            assert client.poll(nonce, kind, wrong) == bad
            assert client.poll(nonce, kind, fields) == bad
            assert client.poll(nonce+1) == bad
            good = client.poll(nonce+1, kind, fields)
            assert good == expected
            assert Match.compare(match, i, dict(sequence=0, observed=dict(good))) == dict(matched=True)
            assert observer.poll(nonce+1) == views[1-i]
            assert not archives(observer.game, 1-i, n)
            checks = archives(client.game, i, n)
            # Building production lives in CvCityBuildings, outside the city
            # archive. Compare the queue and exact production in the fresh view.
            if kind in (-7, -9):
                assert list(checks) == [f"unit-{i}-{fields[0]}.bin"]
            elif fields[2] >= 0:
                assert not checks
            else:
                assert list(checks) == [f"city-{i}-{fields[0]}.bin"]
            # A repeat after the target has the same bad value must stay read-only.
            client.game.send(fault)
            assert client.poll(nonce+1, kind, fields) == bad
            assert client.poll(nonce+2) == bad
            assert client.poll(nonce+2, kind, fields) == expected
            print("Corrected", i, name, fields, {k: len(bytes.fromhex(v)) for k, v in checks.items()}, flush=True)
            report.append(dict(seat=i, repair=reply, checks=checks))
        assert all(g.game.p.poll() is None and g.game.p.pid == pids[i] for i, g in enumerate(games))
        data = dict(pids=pids, repairs=report, timing_ms=[g.timing for g in games], views=views)
        (run / "results.json").write_text(json.dumps(data, indent=2))


if __name__ == "__main__":
    main()
