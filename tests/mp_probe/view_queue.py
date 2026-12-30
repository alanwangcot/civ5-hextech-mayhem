# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Correct the current order in a secondary city. Reject stale tails and completion."""
import argparse
from contextlib import ExitStack
from pathlib import Path
import tempfile
from types import SimpleNamespace

from bound_journal import read
from coordinator import Match
from launcher_live_capture import CityScene
from peer import Peer
from production_live import CityClient
from run import DLL
from view_live import Client


def check(stage):
    run = Path(tempfile.mkdtemp(prefix="queue-view-", dir=stage))
    save = stage / "seed/saves/Probe.Civ5Save"
    mode = dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server")
    with CityScene(stage.parent, DLL, run / "scene", save, mode, "duel") as scene:
        assert scene.send("duel city fixture")
        uid = scene.send("duel view 0")["otherCities"][0]["id"]
        rows = {r["name"]: r for r in scene.send("duel view production") if r["city"] == uid}
        scout, monument = rows["UNIT_SCOUT"]["item"], rows["BUILDING_MONUMENT"]["item"]
        scene.duel_order(f"duel produce 0 {uid} train {scout}", 0, False)
        scene.duel_order(f"duel produce 0 {uid} construct {monument} append", 0, False)
        original = scene.send("save")

    with ExitStack() as stack:
        server = stack.enter_context(Peer(stage.parent, DLL, run / "server", original, mode, "duel"))
        match = SimpleNamespace(game=server, scenario="duel", sequence=0, turn=0, room="test", hosted=True)
        client = Client(stack, stage, run, 0, original, CityClient)
        game = client.game

        def compare(actual):
            return Match.compare(match, 0, dict(sequence=match.sequence, observed=actual))

        good = client.poll(1)
        assert compare(good) == dict(matched=True)
        job, = good["otherCities"]
        assert job["id"] == uid and job["production100"] == 0 and job["tail"] == [[1, monument]]
        fault = f"city repair 0 0 {uid} {scout} -1 0 237"
        assert server.send(fault)["production100"] == 0
        assert game.send(fault)["production100"] == 237
        bad = client.poll(2)
        grant = compare(bad)
        fields = [uid, scout, -1, 237, 0]
        assert grant["city"] == [0, 0, *fields], grant

        # Accept another order with the same city, head and observed amount.
        # The new tail must retire the earlier grant even before another read.
        packet = [1, 0, 0, -3, 0, uid, scout, 2, 0]
        assert game.send(f"duel view append {uid} train {scout}") == packet[1:]
        assert read(client.gate) == (packet, client.address)
        server.duel_order(f"duel produce 0 {uid} train {scout} append", 0, False)
        client.send(packet)
        assert read(client.gate) == ([2, 0, 0, -1, -1, 0, 0, 0, 0], client.address)
        match.sequence = 1
        updated = client.poll(2, -8, fields)
        assert updated["otherCities"][0]["production100"] == 237
        assert Match.compare(match, 0, dict(sequence=0, observed=bad)) == dict(stale=True)
        assert compare(bad) == dict(unhandled=True)
        job, = updated["otherCities"]
        assert job["tail"] == [[1, monument], [0, scout]]
        limit = job["needed"] * 100
        for change in (dict(tail=job["tail"][::-1]), dict(unit=4), dict(production100=-1),
                       dict(production100=limit), dict(capture=True), dict(owner=1), dict(hp=0),
                       dict(hp=job["maxHp"]+1), dict(food100=-1), dict(food100=job["growth"]*100),
                       dict(food100=job["food100"]+1, population=job["population"]+1)):
            assert compare(dict(updated, otherCities=[dict(job, **change)])) == dict(unhandled=True)
        # A second supported difference is repaired first and requires a
        # fresh view. Neither correction can cover an unknown queue change.
        balance = updated["gold100"]
        mixed = dict(updated, gold100=balance+1)
        first = compare(mixed)
        assert first["treasury"][-2:] == [balance+1, balance] and first["remaining"] == 1
        assert compare(dict(mixed, otherCities=[dict(job, tail=[])])) == dict(unhandled=True)
        assert compare(updated)["city"] == [0, 0, *fields]

        for nonce, wrong in enumerate(([*fields[:4], limit], [uid, scout, -1, 236, 0]), 3):
            assert client.poll(nonce) == client.poll(nonce, -8, wrong) == updated
            assert client.poll(nonce, -8, fields) == updated
        assert client.poll(5) == updated
        expected = server.send("duel view 0")
        assert client.poll(5, -8, fields) == client.poll(6) == expected
        assert expected["city"] == good["city"] and expected["player"] == good["player"]
        assert expected["otherCities"] == [dict(job, production100=0)]
        print("Secondary city restored, three entries intact. Refused stale tail, duplicate and finish.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", type=Path, required=True)
    check(parser.parse_args().stage.resolve())
