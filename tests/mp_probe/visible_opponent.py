# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""A visible archer can be repaired. A late reply cannot cross the fog of war."""
import argparse
from contextlib import ExitStack
from pathlib import Path
import shutil
import tempfile

from fields import archives, confirm, visible_archer
from peer import Peer
from run import DLL


def play(work, save, folder, winner):
    seat = 1 - winner
    view = f"duel view {seat}"
    with ExitStack() as stack:
        def open_game(name):
            env = dict(CHM_TEST_MP="1", CHM_TEST_SEAT=name)
            return stack.enter_context(Peer(work, DLL, folder / name, save, env, "duel"))

        server, observer = open_game("server"), open_game(str(seat))
        for owner in (0, 1):
            hand = server.send(f"duel view {owner}")["player"]["draft"]
            pick = f"duel draft {owner} pick {hand['round']} {2-owner} {hand['revision']}"
            for game in (server, observer):
                game.duel_order(pick, 0, False)
        for game in (server, observer):
            assert not visible_archer(game.send(view))
            game.duel_order("duel encounter ranged", 0, False)
            # Send setup checks first. The winning archer takes no new damage in the shot.
            if game is server:
                archives(server, winner, "setup", server=True)
            archives(game, seat, "setup", server=game is server)
            order = game.send("gate queue 4 0")["orders"][winner]
            assert confirm(game, 4, order)["applied"]
            game.send("duel state")
        reference = server.send(view)
        assert observer.send(view) == reference
        if winner == 0:
            # Seat 1 lost its only source of sight when the archer died.
            assert not visible_archer(reference) and not observer.send("duel opponent fault")
            print("PASS no opposing unit reported under fog", flush=True)
            return

        target = visible_archer(reference)
        assert target["owner"] == winner and target["hp"] == 1
        assert observer.send("duel opponent fault")
        assert visible_archer(observer.send(view)) == dict(target, hp=2)
        assert not archives(observer, seat, "shot")
        archives(server, winner, "shot", server=True)
        packet = server.run / f"shot-{winner}-unit-{winner}-{target['id']}.bin"
        shutil.copyfile(packet, observer.run / "incoming.bin")
        # The real shot packet has no damage field. The visible HP is checked separately.
        result = observer.send(f"duel view archive unit {winner} {target['id']}")
        assert result == dict(bytes=44, mismatches=0)
        repair = "duel opponent repair 0 {owner} {id} {x} {y} 2 1".format(**target)
        assert observer.send(repair) and not observer.send(repair)
        assert observer.send(view) == reference
        assert not archives(observer, seat, "corrected")

        # Same target, same turn. Move both friendly sources of sight away.
        assert observer.send("duel opponent fault")
        for unit, x, y in ((8192, 8, 9), (16385, 7, 8), (16385, 7, 9)):
            for game in (server, observer):
                state = game.send(f"move {unit} {x} {y}")
                moved = next(u for u in state["units"] if u["id"] == unit)
                assert (moved["x"], moved["y"]) == (x, y)
                game.send("duel state")
        hidden = server.send(view)
        assert hidden["player"]["turn"] == 0 and not visible_archer(hidden)
        assert observer.send(view) == hidden
        assert not observer.send(repair) and not observer.send("duel opponent fault")
        assert observer.send(view) == hidden
        print("PASS visible HP correction and same-turn loss of sight", flush=True)


def main():
    if not __debug__:
        raise SystemExit("Run without -O so the probe assertions execute.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--save", type=Path, required=True)
    args = parser.parse_args()
    work, save = args.work.resolve(), args.save.resolve(strict=True)
    run = Path(tempfile.mkdtemp(prefix="visible-opponent-", dir=work))
    print(run, flush=True)
    for winner in (0, 1):
        play(work, save, run / str(winner), winner)


if __name__ == "__main__":
    main()
