# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Check visible archer HP and a wrong position in the random numbers in a ranged fight."""
import argparse
from contextlib import ExitStack
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace

from archive_compare import compare
from coordinator import Match
from fields import archives, clear_archives, confirm, visible_archer
from peer import Peer
from run import DLL
from view_live import Client


def seed(stage, run, winner):
    original = stage / "seed/saves/Probe.Civ5Save"
    env = dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server")
    with Peer(stage.parent, DLL, run / "opening", original, env, "duel") as server:
        for i in (0, 1):
            hand = server.send(f"duel view {i}")["player"]["draft"]
            server.duel_order(f"duel draft {i} pick {hand['round']} {2-i} {hand['revision']}", 0, False)
        server.duel_order("duel encounter ranged", 0, False)
        order = server.send("gate queue 4 0")["orders"][winner]
        assert confirm(server, 4, order)["applied"]
        server.send("duel state")
        return server.send("save")


def word(n):
    return n if n < (1 << 31) else n - (1 << 32)


def play(stage, run, winner):
    save = seed(stage, run, winner)
    with ExitStack() as stack:
        env = dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server")
        server = stack.enter_context(Peer(stage.parent, DLL, run / "server", save, env, "duel"))
        match = SimpleNamespace(game=server, scenario="duel", turn=0, sequence=0, room="test", watching=None, note_gaps=lambda *a: None)
        clients = [Client(stack, stage, run, i, save) for i in range(2)]
        expected = [server.send(f"duel view {i}") for i in range(2)]
        assert [g.poll(1) for g in clients] == expected
        repairs = []
        archer = next(u for u in expected[winner]["player"]["units"] if u["type"] == "UNIT_ARCHER")
        assert archer["hp"] == 1 and archer["xp"] > 0
        for i, client in enumerate(clients):
            game = client.game
            clear_archives(game)
            if i == winner:
                field, kind, fault = "hp", -9, "duel archer fault"
            elif visible_archer(expected[i]):
                field, kind, fault = "opponent", -10, "duel opponent fault"
            else:
                # The last source of sight died. A stale grant cannot reveal a hidden enemy.
                assert not game.send("duel opponent fault")
                packet = [archer["id"], archer["x"], archer["y"], 2, 1]
                assert client.poll(1, -10, packet) == expected[i]
                print("Hidden", i, "no opponent fields or mutation", flush=True)
                continue
            assert game.send(fault)
            bad = client.poll(2)
            repair = Match.compare(match, i, dict(sequence=0, observed=dict(bad)))
            assert repair[field][:2] == [0, winner]
            fields = repair[field][2:]
            assert fields == [archer["id"], archer["x"], archer["y"], 2, 1]
            assert client.poll(2, -10 if i == winner else -9, fields) == bad
            assert client.poll(3) == bad
            assert client.poll(3, kind, fields) == expected[i]
            assert client.poll(3, kind, fields) == expected[i]
            checks = archives(game, i, "hp")
            if i == winner:
                assert compare(server, game, "hp", "unit", i, archer["id"], 0) == 12
            else:
                assert not checks
            repairs.append(repair)
            print("Recovered", field, i, fields, flush=True)

        # Advance the fixture together to test both signed and unsigned
        # transport values. The second winner starts above INT32_MAX.
        if winner == 1:
            draw = 0
            while draw < 1 << 31:
                draw = server.send("rng fault")
                assert all(client.game.send("rng fault") == draw for client in clients)
            expected = [server.send(f"duel view {i}") for i in range(2)]
        for i, client in enumerate(clients):
            game = client.game
            mark = game.send("rng mark")
            assert mark["seed"] == expected[i]["seed"]
            assert game.send("rng fault") == mark["next"]
            bad = client.poll(5)
            assert bad == dict(expected[i], seed=mark["next"])
            repair = Match.compare(match, i, dict(sequence=0, observed=dict(bad)))
            assert repair["random"] == [0, mark["next"], mark["seed"]]
            fields = [0, 0, 0, word(mark["next"]), word(mark["seed"])]
            wrong = [*fields[:3], fields[3] ^ 1, fields[4]]  # A reply to some other report.
            assert client.poll(5, -11, wrong) == bad
            assert client.poll(6) == bad
            assert client.poll(6, -11, fields) == expected[i]
            assert game.send("rng check")
            # Several draws are corrected only while the whole game is the same.
            assert game.send("rng fault") == mark["next"]
            extra = game.send("rng fault")
            twice = client.poll(7)
            for part in range(4):
                whole = [value + (k == part) for k, value in enumerate(twice["whole"])]
                assert Match.compare(match, i, dict(sequence=0, observed=dict(twice, whole=whole))) == dict(unhandled=True)
            several = Match.compare(match, i, dict(sequence=0, observed=dict(twice)))
            assert several["random"] == [0, extra, mark["seed"]]
            assert client.poll(7, -11, [0, 0, 0, word(extra ^ 1), word(mark["seed"])]) == twice
            assert client.poll(8) == twice
            assert client.poll(8, -11, [0, 0, 0, word(extra), word(mark["seed"])]) == expected[i]
            repairs += [repair, several]
            print("Recovered draw", i, repair["random"], "and two", several["random"], flush=True)
        (run / "results.json").write_text(json.dumps(dict(views=expected, repairs=repairs), indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", type=Path, required=True)
    fixture = parser.parse_args().stage.resolve()
    folder = Path(tempfile.mkdtemp(prefix="view-ranged-", dir=DLL.parent.parent))
    print(folder, flush=True)
    for actor in (0, 1):
        play(fixture, folder / str(actor), actor)
