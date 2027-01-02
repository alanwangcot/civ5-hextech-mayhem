# Copyright (c) 2027 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Exercise a real SDK game, offline reconstruction and unbound multiplayer reload.

    python tests/mp_probe/export_roundtrip.py --stage build/race-host/fresh-...

Use a tournament map with at least 16 turns and the matching game DLL.
"""
import argparse
from contextlib import ExitStack
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from coordinator import Match
from peer import Peer
from run import DLL, ROOT

sys.path.insert(0, str(ROOT / "server/multiplayer"))
from save_replay import FINAL, recreate, turn_of


def views(game, seats):
    return [game.send(f"duel view {i}") for i in range(seats)]


def main(stage, dll, tmp):
    seed = stage / "seed/saves/Probe.Civ5Save"
    storage = tmp / "match"
    storage.mkdir()
    os.environ.update(RUNTIME_DIRECTORY=str(tmp), CHM_MATCH_DATA=str(storage))

    def launch(run, scenario, save, settings):
        return Peer(stage.parent, dll, run / "server", save, dict(CHM_TEST_MP="1", **settings), scenario)

    game = Match(launch, seed)
    try:
        game.recover()
        build, seats = game.build, game.seats
        assert game.game.send("state")["net"]
        expected = {}

        def order(command, advance=False):
            turn = game.turn
            result = game.game.duel_order(command, turn, advance)
            assert result is None, (command, turn, result)
            game.sequence += 1
            game.log.execute("INSERT INTO orders VALUES(?,?,?,?,?,NULL,NULL,NULL)",
                             (game.sequence, turn, command, int(advance), game.room))
            if advance:
                game.turn += 1

        for i, view in enumerate(views(game.game, seats)):
            if hand := view["player"]["draft"]:
                order(f"duel draft {i} pick {hand['round']} 1 {hand['revision']}")
                game.game.send("duel state")
        for i, view in enumerate(views(game.game, seats)):
            player = view["player"]
            settler = next(u for u in player["units"] if u["type"] == "UNIT_SETTLER")
            order(f"duel found {i} {settler['id']} {settler['x']} {settler['y']}")
        for _ in range(12):
            for i in reversed(range(seats)):
                order(f"duel complete {i}", i == 0)
            if game.turn == 10:
                data = game.game.send("save").read_bytes()
                assert turn_of(data) == 10
                game.log.execute("INSERT INTO checkpoint VALUES (?,?,?,?)", (game.sequence, 10, build, data))
            if game.turn in (3, 11, 12):
                expected[game.turn] = views(game.game, seats)
        assert all(v["picks"] for v in expected[3]) or build.endswith("-bnw-mp-probe")
        game.log.commit()
    finally:
        game.resources.close()
        game.log.close()

    for n in (3, 11, FINAL):
        turn = 12 if n == FINAL else n
        output = tmp / f"export{turn}.Civ5Save"
        data = recreate(storage, n, 12, build, launch)
        assert turn_of(data) == turn and b"CHM-" + game.room.encode() not in data
        output.write_bytes(data)
        # Permit a network header but require the game to load it without forcing the type.
        # Verify the native slots before enabling test controls for reading all hands.
        env = dict(CHM_TEST_MP="saved")
        with Peer(stage.parent, dll, tmp / f"unbound-{turn}", output, env, "duel") as plain:
            setup = plain.send("duel view setup")
            assert len(setup) == seats and all(p["human"] and p["active"] for p in setup), setup
        env["CHM_TEST_SEAT"] = "server"
        with ExitStack() as stack:
            copies = [stack.enter_context(Peer(stage.parent, dll, tmp / f"native-{turn}-{p}", output, env, "duel"))
                      for p in range(2)]
            for copy in copies:
                state = copy.send("state")
                assert state["net"] and state["turn"] == turn, state
                for after, before in zip(views(copy, seats), expected[turn]):
                    changed = [key for key in before if before[key] != after[key]]
                    assert not changed, (turn, changed)
            for offset in range(3):
                for i in reversed(range(seats)):
                    for copy in copies:
                        assert copy.duel_order(f"duel complete {i}", turn + offset, i == 0) is None
                assert views(copies[0], seats) == views(copies[1], seats)
            later = copies[0].send("save")
            assert turn_of(later.read_bytes()) == turn + 3
            with Peer(stage.parent, dll, tmp / f"reload-{turn}", later, env, "duel") as check:
                assert check.send("state")["net"] and views(check, seats) == views(copies[0], seats)
        print(f"Turn {turn} restored, {seats} human slots, two SDK copies agreed through turn {turn + 3} and reload.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", required=True, type=Path)
    parser.add_argument("--dll", type=Path, default=DLL)
    args = parser.parse_args()
    with TemporaryDirectory() as temp:
        main(args.stage.resolve(), args.dll.resolve(), Path(temp))
