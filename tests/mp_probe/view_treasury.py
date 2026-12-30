# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Repair only the recipient's exact balance after a real CHM grant in the fresh Quick Duel."""
import argparse
from contextlib import ExitStack
from pathlib import Path
import tempfile
from types import SimpleNamespace

from bound_journal import read
from coordinator import Match
from draft_live import DraftClient
from peer import Peer
from run import DLL
from view_live import Client


def check(stage):
    run = Path(tempfile.mkdtemp(prefix="treasury-", dir=stage))
    save = stage / "seed/saves/Probe.Civ5Save"
    with ExitStack() as stack:
        mode = dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server")
        server = stack.enter_context(Peer(stage.parent, DLL, run / "server", save, mode, "duel"))
        match = SimpleNamespace(game=server, scenario="duel", sequence=0, turn=0, room="test", hosted=True)
        games = [Client(stack, stage, run, i, save, DraftClient) for i in (0, 1)]
        observer, recipient = games

        def compare(actual):
            return Match.compare(match, 1, dict(sequence=match.sequence, observed=actual))

        def command(owner, action, slot):
            game = games[owner]
            hand = game.game.send(f"duel view {owner}")["player"]["draft"]
            assert game.game.send(f"duel view hand {action} {slot}")["pending"]
            command = 1171 if action == "pick" else 1172
            match.sequence += 1
            packet = [match.sequence, 0, owner, -2, command, hand["round"], slot, hand["revision"], 0]
            assert read(game.gate) == (packet, game.address)
            server.duel_order(f"duel draft {owner} {action} {hand['round']} {slot} {hand['revision']}", 0, False)
            for g in games:
                g.send(packet)
                assert read(g.gate) == ([match.sequence+1, 0, g.seat, -1, -1, 0, 0, 0, 0], g.address)
            return packet

        for i in (1, 2, 3):
            command(1, "reroll", i)
        before = recipient.poll(1)
        assert before["player"]["draft"]["slots"][2] == [71, True]
        award = command(1, "pick", 3)
        good = recipient.poll(2)
        other = observer.poll(2)
        balance = good["gold100"]
        assert balance == before["gold100"] + 10000 and good["player"]["draft"]["locked"] == 71
        assert compare(before) == dict(unhandled=True)
        assert compare(good) == dict(matched=True)
        events = recipient.game.send("duel view hand")["events"]
        assert len(events) == 4

        # The whole-gold reading stays identical. Exercise the same guarded
        # local write to induce a 0.37 error without changing the referee.
        bad = dict(good, gold100=balance+37)
        assert recipient.poll(2, -23, [0, 0, 0, balance, balance+37]) == bad
        assert recipient.poll(3) == bad
        for mixed in [dict(bad, picks=before["picks"]),
                      dict(bad, player=dict(bad["player"], draft=before["player"]["draft"])),
                      dict(bad, player=dict(bad["player"], gold=bad["player"]["gold"]+1)),
                      dict(bad, culture=bad["culture"]+1), dict(bad, seat=0)]:
            assert compare(mixed) == dict(unhandled=True)
        response = compare(bad)
        target = [0, 0, 0, balance+37, balance]
        assert response == dict(room="test", sequence=4, treasury=[0, 1, *target]), response
        assert Match.compare(match, 1, dict(sequence=3, observed=bad)) == dict(stale=True)
        assert recipient.poll(2, -23, target) == bad
        assert recipient.poll(3, -23, [0, 0, 0, balance+1, balance]) == bad
        assert recipient.poll(3, -23, target) == bad
        assert recipient.poll(4) == bad
        assert recipient.poll(4, -23, target) == good
        assert recipient.poll(5) == good and compare(good) == dict(matched=True)
        assert observer.poll(5) == other and server.send("duel view 1") == good
        recipient.send(award)
        assert recipient.poll(6) == good
        assert recipient.game.send("duel view hand")["events"] == events
        next_draw = command(0, "reroll", 1)
        observer.send(next_draw)
        assert observer.poll(7) == server.send("duel view 0")
        assert len(observer.game.send("duel view hand")["events"]) == 1
        assert compare(recipient.poll(7)) == dict(matched=True)
        assert recipient.game.send("duel view hand")["events"] == events
        print("Card 71 granted once, repaired 0.37 on seat 1 only, next reroll matched", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", type=Path, required=True)
    check(parser.parse_args().stage.resolve())
