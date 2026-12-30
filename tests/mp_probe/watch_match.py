# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""The administrator watches a real two-player match that was started from the website.

Run through tests/match_from_website.py with CHM_TEST_WATCH=1. The watcher joins in the
middle of a turn, follows an End Turn that is taken back, leaves, returns while a player is away, follows a remake and sees the
end. The players' orders are timed without a watcher, with one, and with one that is stuck.
"""
from contextlib import ExitStack
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import socket
import ssl
from statistics import median
import tempfile
from time import monotonic, perf_counter, sleep

from launcher_live import Network
from launcher_live_rules import RulesPlayer
from online import arguments
import peer
from run import DLL
from watch_copy import WATCHER, WORLD, differences
from website_match import SiteTable, finished, post


def code():
    """Press the button in the panel."""
    link = HTTPConnection(os.environ["CHM_TEST_WATCH"], timeout=15)
    link.request("GET", "/")
    answer = link.getresponse()
    assert answer.status == 200, answer.status
    return answer.read().decode()


class Watcher:
    def __init__(self, table):
        self.table, self.count, self.desk = table, 0, None
        made = code()
        self.token = post("launch", code=made)["token"]
        try:
            post("launch", code=made)
        except AssertionError:
            return
        raise AssertionError("A code for watching worked twice")

    def ticket(self, number):
        until = monotonic() + 60
        while True:
            row = post("follow", token=self.token, ready=False)
            if row["match"] and row["match"]["map"] == number and row["invitation"]:
                assert (row["you"], row["starts"], row["watching"]) == (0, 0, True), row
                return row["invitation"]
            assert monotonic() < until, row
            sleep(.3)

    def enter(self, number):
        self.count += 1
        started, table = monotonic(), self.table
        home = Path(tempfile.mkdtemp(prefix=f"watcher{self.count}-", dir=table.run))
        (home / "seat0.chmjoin").write_text(json.dumps(self.ticket(number)))
        self.desk = table.stack.enter_context(ExitStack())
        settings = dict(os.environ, CHM_INVITE_PORT="1", RUNTIME_DIRECTORY=str(home))
        self.link = self.desk.enter_context(Network(table.args, table.args.stage, home / "net", 0, True, env=settings))
        info = self.link.event()
        assert info["seat"] == WATCHER, info
        self.game = self.desk.enter_context(RulesPlayer(table.args.stage.parent, DLL, home / "game", home / "net/Match.Civ5Save",
                                                        dict(CHM_TEST_LIVE_FRAMES="1"), "duel"))
        self.link.bind(self.game)
        assert self.game.send("duel view setup")["player"] == 21
        while "joined" not in (event := self.link.event()):
            pass
        assert event["joined"] == table.sequence, (event, table.sequence)
        sight = self.game.send("duel view sight")
        assert sight["observer"] and sight["seen"] == sight["plots"], sight
        self.agree("after joining", info["next"])
        print("The watcher joined in", round(monotonic() - started, 1), "s", flush=True)

    def agree(self, when, sequence=None):
        """The watcher has every order and the same units, cities and map as the players."""
        while self.table.sequence > (sequence or 0) - 1 and sequence is None:
            event = self.link.event()
            assert "reload" not in event and "over" not in event, event
            if event.get("settled") == self.table.sequence:
                break
        until = monotonic() + 15
        while True:
            mine = self.game.send("duel view world")
            others = [self.table.games[i].send("duel view world") for i in self.table.report["players"]]
            if all(mine == other for other in others):
                break
            assert monotonic() < until, (when, [differences(other, mine) for other in others])
            sleep(.2)
        print("Same world", when, "at order", self.table.sequence, flush=True)

    def leave(self):
        self.desk.close()
        self.desk = None


class WatchedTable(SiteTable):
    @property
    def sequence(self):
        return len(self.report["decisions"])

    def pace(self, what, seat=0, count=24):
        """How long both players wait for one order, from the click to the last copy."""
        game = self.games[seat]
        unit = next(u for u in game.send(f"duel view {seat}")["player"]["units"] if u["type"] == "UNIT_WARRIOR")["id"]
        times = []
        if game.send(f"duel view posture {unit} COMMAND_WAKE")["order"]:
            self.collect()  # It rested through the last turn.
        for i in range(count):
            start = perf_counter()
            click = game.send(f"duel view posture {unit} {'COMMAND_WAKE' if i % 2 else 'MISSION_FORTIFY'}")
            assert click["order"], click
            self.collect()
            times.append((perf_counter() - start) * 1000)
        times.sort()
        if what:
            print(f"{count} orders {what}: median {median(times):.0f} ms, slowest {times[-1]:.0f} ms", flush=True)
        return times

    def compare(self, watcher, rounds=8):
        """Take turns with and without a stuck watcher, so that a busy machine slows both alike."""
        free, held = [], []
        for _ in range(rounds):
            free += self.pace("", count=12)
            channel = stuck(self, watcher.ticket(1))
            held += self.pace("", count=12)
            channel.close()
        for what, times in ("no watcher", free), ("a stuck watcher", held):
            times.sort()
            print(f"Alternating, {what}: {len(times)} orders, median {median(times):.0f} ms, "
                  f"9 of 10 within {times[len(times) * 9 // 10]:.0f} ms, slowest {times[-1]:.0f} ms", flush=True)

    def take_back(self, seat):
        """Give an order after End Turn while the other player is still busy."""
        game = self.games[seat]
        unit = next(u for u in game.send(f"duel view {seat}")["player"]["units"] if u["type"] == "UNIT_WARRIOR")["id"]
        assert game.send(f"duel view posture {unit} COMMAND_WAKE")["order"]
        assert [self.collect().split()[1] for _ in range(2)] == ["reopen", "wake"]

    def end_again(self, seat, times, turn=0):
        self.play(turn, end=False, seats=[seat])
        # Each End Turn after the first has a number of its own.
        ended = self.games[seat].send("duel view endnow")
        assert ended == [turn + 1 + (times << 16), turn, seat, 13], ended
        assert self.collect() == f"duel complete {seat}"


def stuck(table, invitation):
    """A watcher that asks for the match and then takes nothing more from the connection."""
    raw = socket.socket()
    table.stack.callback(raw.close)
    raw.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4096)
    raw.settimeout(20)
    raw.connect((invitation["host"], invitation["port"]))
    context = ssl.create_default_context()
    context.check_hostname, context.verify_mode = False, ssl.CERT_NONE
    channel = context.wrap_socket(raw)
    channel.sendall(json.dumps(dict(ticket=invitation["ticket"])).encode() + b"\n")
    answer = b""
    while not answer.endswith(b"\n"):
        answer += channel.recv(1)
    assert json.loads(answer) == {"seat": WATCHER}, answer
    channel.sendall(json.dumps(dict(op="enter", build=invitation["build"])).encode() + b"\n")
    return channel


def main():
    args = arguments(__doc__)
    args.stage = args.stage.resolve()
    run = Path(tempfile.mkdtemp(prefix="watched-", dir=args.stage))
    write = peer.write_script

    def script(folder, scenario):
        write(folder, scenario)
        with (folder / "peer.lua").open("ab") as lua:
            lua.write(WORLD.encode())
    peer.write_script = script

    with ExitStack() as stack:
        table = WatchedTable(args, stack, run)
        table.gather(1)
        table.opening(0)
        table.pace("without a watcher")
        watcher = Watcher(table)
        table.play(0, seats=[0])
        table.take_back(0)
        table.end_again(0, 1)
        watcher.enter(1)  # Its journal has the End Turn that was taken back.
        for seat in table.seats:
            table.heard(seat, "watching")
        table.pace("with a watcher", 1)
        watcher.agree("after more orders")
        table.take_back(0)
        watcher.agree("after an End Turn was taken back")
        table.end_again(0, 2)
        table.play(0, seats=[1])
        table.opening(1)
        watcher.agree("on the next turn")
        held = stuck(table, watcher.ticket(1))
        table.pace("with a watcher and a stuck one")
        watcher.leave()
        table.pace("with a stuck watcher")
        table.play(1)
        table.opening(2)
        held.close()
        table.pace("after both left")
        table.compare(watcher)

        table.quit(1)
        watcher.enter(1)
        assert table.timer(0)[0], "The match waits for the absent player, not for the watcher"
        table.back(1, 2)
        until = monotonic() + 10
        while any(table.timer(seat)[0] for seat in table.seats):
            assert monotonic() < until, "The match goes on once the player is back"
            sleep(.1)
        table.play(2)
        table.opening(3)
        watcher.agree("after a player came back")

        for voter in table.seats:
            table.say(voter, "/remake")
        table.ended("remake")
        while "over" not in (event := watcher.link.event()):
            pass
        assert event["over"]["reason"] == "remake", event
        watcher.leave()
        for desk in table.desks:
            desk.close()
        table.gather(2)
        table.opening(0)
        watcher.enter(2)
        table.play(0)
        table.opening(1)
        watcher.agree("on the new map")
        homes = [table.games[seat].send(f"duel view {seat}")["city"]["x"] for seat in table.seats]
        table.say(max(table.seats, key=lambda seat: (homes[seat], seat)), "/ff")
        table.ended("concede", 0)
        while "over" not in (event := watcher.link.event()):
            pass
        assert event["over"]["reason"] == "concede", event
        watcher.leave()
        print("The watcher saw the end", flush=True)

        player = table.games[0]
        before = player.send("duel view sight")
        assert player.send("duel view pretend") is True
        after = player.send("duel view sight")
        assert after == dict(before, observer=True) and after["seen"] < after["plots"], (before, after)
        print("A player who pretends to be an observer sees no more:", after, flush=True)
    finished(table)


if __name__ == "__main__":
    main()
