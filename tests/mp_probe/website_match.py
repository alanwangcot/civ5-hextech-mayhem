# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Players go from their website codes to a match, a remake and a saved result.

tests/match_from_website.py starts the website and the match service, then runs this
with CHM_TEST_SITE and CHM_TEST_CODES. With four or more players the second map also
has simultaneous moves, a short outage, and a player who quits and returns.
With CHM_TEST_ADMIN, the administrator pauses, remakes and ends the match from the panel.
"""
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import tempfile
from time import monotonic, sleep

from launcher_live import Network
from launcher_live_rules import Cable, RulesPlayer, Table
from online import arguments
from run import DLL


def post(path, **body):
    host = os.environ["CHM_TEST_SITE"]
    link = HTTPConnection(host, timeout=15)
    try:
        link.request("POST", "/api/" + path, json.dumps(body),
                     {"Content-Type": "application/json", "Origin": "http://" + host})
        answer = link.getresponse()
        value = json.loads(answer.read())
        assert answer.status == 200, (path, answer.status, value)
        return value
    finally:
        link.close()


class Party(Table):
    """One launcher and one game for each invitation. A cable runs from each to the server."""

    def __init__(self, args, stack, run):
        self.args, self.stack, self.run, self.count = args, stack, run, 0

    def enter(self, invitations, name="match"):
        count = len(invitations)
        self.games, self.links, self.cables, self.desks, self.folders = ([None] * count for _ in range(5))
        self.report = dict(decisions=[], openings=[], players=list(range(count)),
                           checks=[[] for _ in invitations], recoveries=[[] for _ in invitations])
        folder = Path(tempfile.mkdtemp(prefix=name + "-", dir=self.run))
        for i, invitation in enumerate(invitations):
            cable = Cable(invitation["port"])
            self.stack.callback(cable.close)
            home = folder / f"player{i}"
            home.mkdir()
            (home / "seat0.chmjoin").write_text(json.dumps(dict(invitation, port=cable.listener.getsockname()[1])))
            info = self.sit(home, cable)
            later = "era" in json.loads(os.getenv("CHM_TEST_CUSTOM") or "{}")
            assert (info["turn"] == 0 or later) and info["seats"] == count, info
            self.start = info["turn"]
            print(name, "player", i, "seat", info["seat"], flush=True)
        return [g.send(f"duel view {seat}")["player"]["units"] for seat, g in enumerate(self.games)]

    def sit(self, home, cable):
        """Open the game this invitation belongs to."""
        self.count += 1
        desk = self.stack.enter_context(ExitStack())
        settings = dict(os.environ, CHM_INVITE_PORT="1", RUNTIME_DIRECTORY=str(home))
        link = desk.enter_context(Network(self.args, self.args.stage, home / f"net{self.count}", 0, True, env=settings))
        info = link.event()
        seat = info["seat"]
        assert self.games[seat] is None, info
        game = desk.enter_context(RulesPlayer(self.args.stage.parent, DLL, home / f"game{self.count}",
                                              link.folder / "Match.Civ5Save", dict(CHM_TEST_LIVE_FRAMES="1"), "duel"))
        link.bind(game)
        assert game.send(f"duel view {seat}")["seat"] == seat
        self.games[seat], self.links[seat], self.cables[seat], self.desks[seat], self.folders[seat] = game, link, cable, desk, home
        return info

    # Count from the first turn. A later starting era begins on a later one.
    def opening(self, turn):
        super().opening(self.start + turn)

    def play(self, turn, **how):
        super().play(self.start + turn, **how)

    def quit(self, seat):
        """Close one player's game and launcher. The others play on."""
        self.desks[seat].close()
        self.games[seat] = self.links[seat] = None
        self.report["players"].remove(seat)

    def back(self, seat, turn):
        """Open the game again with the same invitation."""
        info = self.sit(self.folders[seat], self.cables[seat])
        turn += self.start
        assert (info["seat"], info["turn"], info["next"]) == (seat, turn, len(self.report["decisions"]) + 1), info
        event = self.receipt(seat)
        assert event["opened"] == turn, event
        self.report["players"] = sorted([*self.report["players"], seat])
        return info

    def outage(self, seat, turn, actor):
        """One player's connection fails while another finishes their turn."""
        self.report["players"].remove(seat)
        self.cables[seat].unplug()
        missed = len(self.report["decisions"])
        self.play(turn, seats=[actor])
        self.cables[seat].plugged = True
        for decision in self.report["decisions"][missed:]:
            event, expected = self.receipt(seat), decision["receipts"][0]
            assert (event["command"], event["settled"]) == (expected["command"], expected["settled"]), (event, expected)
        assert self.report["recoveries"][seat], "The helper reconnected"
        self.report["players"] = sorted([*self.report["players"], seat])

    def rush(self):
        """Everyone with room beside their warrior moves it at the same moment."""
        orders = []
        for game in self.games:
            for choice in game.send("duel choices")[:1]:
                orders.append((game, f"duel click {choice['unit']} {choice['toX']} {choice['toY']}"))
        assert len(orders) > 2, "Not enough warriors can move"
        with ThreadPoolExecutor(len(orders)) as pool:
            clicks = list(pool.map(lambda order: order[0].send(order[1]), orders))
        moved = []
        while len(moved) < len(clicks):
            words = self.collect().split()
            assert words[:2] == ["duel", "steps"], words
            moved.extend([int(n) for n in words[i:i+2]] for i in range(3, len(words), 11))
        assert sorted(moved) == sorted(click["order"][1:3] for click in clicks), (moved, clicks)
        print("Moves settled in", [owner for owner, _ in moved], flush=True)


class SiteTable(Party):
    def __init__(self, *args):
        super().__init__(*args)
        self.tokens = [post("launch", code=code)["token"] for code in os.environ["CHM_TEST_CODES"].split(",")]

    def gather(self, number):
        """Wait for this map as the launchers would, then join it."""
        until = monotonic() + 90
        while True:
            rows = [post("follow", token=token, ready=True) for token in self.tokens]
            if all(r["match"] and r["match"]["map"] == number and r["starts"] == 0 for r in rows):
                return self.enter([row["invitation"] for row in rows], f"map{number}")
            assert monotonic() < until, rows
            sleep(.5)


def larger(table):
    """Three turns with simultaneous moves, an outage, and a player who leaves and comes back."""
    last = len(table.games) - 1
    # The first turn has no time limit.
    table.opening(0)
    table.rush()
    table.outage(1, 0, 0)
    table.quit(last)
    table.play(0, seats=range(1, last))
    info = table.back(last, 0)
    assert info["completed"] == (1 << last) - 1 and not info["held"], info
    print("Seat", last, "returned after", bin(info["completed"]).count("1"), "players had finished", flush=True)
    table.play(0, seats=[last])
    table.opening(1)
    table.play(1)
    table.opening(2)
    table.play(2)
    table.opening(3)


def finished(table):
    """Wait until the website has the result."""
    until = monotonic() + 20
    while (row := post("follow", token=table.tokens[0], ready=False))["state"] != "over":
        assert monotonic() < until, row
        sleep(.5)
    print("Result", json.dumps(row["match"]), flush=True)


def organized(table):
    """The administrator acts from the panel. Room chat tells match_from_website.py when to go on."""
    ready = lambda number: post("say", token=table.tokens[0], text=f"map {number}")
    table.gather(1)
    table.opening(0)
    ready(1)
    for seat in table.seats:
        table.heard(seat, "The organizer paused the match", seconds=30)
        table.heard(seat, "The organizer resumed the match", seconds=30)
    table.ended("remake")
    for desk in table.desks:
        desk.close()
    table.gather(2)
    table.opening(0)
    table.play(0)
    table.opening(1)
    ready(2)
    table.heard(0, "set the turn timer to 90 seconds", seconds=30)
    _, left, length = table.timer(0)
    assert 60000 < left <= length == 90000, (left, length)
    table.ended("stopped")


def main():
    args = arguments(__doc__)
    args.stage = args.stage.resolve()
    run = Path(tempfile.mkdtemp(prefix="website-", dir=args.stage))
    with ExitStack() as stack:
        table = SiteTable(args, stack, run)
        if os.getenv("CHM_TEST_ADMIN"):
            organized(table)
            return finished(table)
        first = table.gather(1)
        count = len(first)
        need = max(2, count // 2 + 1)
        table.opening(0)
        for voter in range(need):
            table.say(voter, "/remake")
            if voter < need - 1:
                table.heard(count - 1, f"Vote to remake: {voter + 1}/{need}")
        table.ended("remake")
        for desk in table.desks:
            desk.close()
        second = table.gather(2)
        assert first != second, "The remake used the same map"
        if count == 2:
            table.opening(0)
            table.play(0)
            table.opening(1)
        else:
            larger(table)
        homes = [table.games[seat].send(f"duel view {seat}")["city"]["x"] for seat in table.seats]
        west = sorted(sorted(table.seats, key=lambda seat: (homes[seat], seat))[:count // 2])
        losers = sorted(set(table.seats) - set(west))
        for voter in losers[:len(losers) // 2 + 1]:
            table.say(voter, "/ff")
        table.ended("concede", 0)
    finished(table)


if __name__ == "__main__":
    main()
