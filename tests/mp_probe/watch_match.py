# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""The administrator watches a real two-player match that was started from the website.

Run through tests/match_from_website.py with CHM_TEST_WATCH=1. The watcher joins in the
middle of a turn, talks with the players, changes their augments, follows an End Turn that is taken back, leaves, returns
while a player is away, follows a remake and sees the end. The players' orders are timed without a watcher, with one, and with one that is stuck.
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


FOOT = "UNIT_WARRIOR", "UNIT_AZTEC_JAGUAR", "UNIT_POLYNESIAN_MAORI_WARRIOR"
# These act at once: a Settler, a Spearman, a Hun Horse Archer, gold, population, a Market and a new tile improvement.
AUGMENTS = [61, 75, 671, 13, 85, 692, 82, 467]
BOOTS = 4
TOOLS = """
ChatTargetTypes = ChatTargetTypes or {CHATTARGET_PLAYER = 1, CHATTARGET_TEAM = 2}
g_iLocalPlayer = Game.GetActivePlayer()
do
local previous, changes = DuelRequest, {}
GameEvents.ChmTestChange.Add(function(tester, seat, card, round, removed)
    changes[#changes+1] = string.format("[%d,%d,%d,%d,%s]", tester, seat, card, round, tostring(removed))
end)
function DuelRequest(text, state)
    if text == "duel view changes" then return "[" .. table.concat(changes, ",") .. "]" end
    local reader, words = text:match("^duel view whisper (%d+) (%a+)$")
    if reader then return tostring(Game.ChmProbeSendChat(words, tonumber(reader))) end
    if text == "duel view tools" then return tostring(Game.ChmIsDeveloper()) end
    local seat, card, round = text:match("^duel view grant (%d) (%d+) (%d)$")
    if seat then return tostring(Game.ChmDevGrant(tonumber(card), tonumber(round), tonumber(seat))) end
    seat, card = text:match("^duel view revoke (%d) (%d+)$")
    if seat then return tostring(Game.ChmDevRevoke(tonumber(card), tonumber(seat))) end
    return previous(text, state)
end
end
"""


def code(path="/"):
    """Press the button in the panel, or let the server's game crash."""
    link = HTTPConnection(os.environ["CHM_TEST_WATCH"], timeout=15)
    link.request("GET", path)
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
        assert sight["initialLand"] == sight["land"] > 0, sight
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

    def heard(self, words, sender=-2):
        until = monotonic() + 5
        while not any(who == sender and words in text for who, text in self.game.send("duel view heard")):
            assert monotonic() < until, (words, self.game.send("duel view heard"))
            sleep(.05)

    def say(self, text):
        assert self.game.send("duel view say " + text.encode().hex()) is True

    def talk(self):
        """Everyone reads a public line. Only one player and the administrator read a private one."""
        table = self.table
        self.say("hello players")
        self.heard("hello players", WATCHER)
        for seat in table.seats:
            table.heard(seat, "hello players", sender=WATCHER)
        table.say(1, "hello admin")
        self.heard("hello admin", 1)
        assert table.games[1].send(f"duel view whisper {WATCHER} secret") is True
        self.heard("secret", 1)
        table.heard(1, "secret", sender=1)
        assert self.game.send("duel view whisper 0 warning") is True
        table.heard(0, "warning", sender=WATCHER)
        self.say("/who")
        self.heard("Player 2: playing")
        self.say("/remake")
        self.heard("admin panel")
        for seat, words in (0, "secret"), (1, "warning"):
            assert not any(words in text for _, text in table.games[seat].send("duel view heard")), seat
        print("The watcher and the players talked", flush=True)

    @staticmethod
    def panel():
        """The panel's last order, and the augments it shows for each player."""
        return json.loads(code("/augments"))

    def change(self):
        """Give and take augments, also while the match is paused and after a player ended the turn."""
        table = self.table
        assert self.game.send("duel view tools") is True
        for seat in table.seats:
            assert table.games[seat].send("duel view tools") is False
            assert table.games[seat].send("duel view grant 0 61 1") is False
            table.say(seat, "/grant 0 61 1")
            table.heard(seat, "Unknown command")
        made = []

        def click(seat, card, power=None):
            text = f"revoke {seat} {card}" if power is None else f"grant {seat} {card} {power}"
            assert self.game.send("duel view " + text) is True, text
            command = f"duel regent {seat} {4 if power is None else 3} {card * 10 + (power or 0)}"
            assert (done := table.collect()) == command, (done, command)
            made.append([21, seat, card, power, power is None])

        for i, card in enumerate(AUGMENTS):
            click(i % 2, card, 1 + i % 5)
        self.agree("after new augments")
        self.say("/pause")
        table.heard(0, "paused the match")
        click(1, BOOTS, 2)
        click(1, AUGMENTS[1])
        self.agree("after changes during a pause")
        # What the game refuses never becomes an order.
        self.say(f"/grant 1 {BOOTS} 2")
        self.heard("was not changed")
        # The panel outside the game gives the same orders, without a word in the watching copy.
        for seat, card, power in (0, BOOTS, 3), (0, BOOTS, 0), (0, BOOTS, 5):
            code(f"/augment/{seat}/{card}/{power}")
            command = f"duel regent {seat} {3 if power else 4} {card * 10 + power}"
            assert (done := table.collect()) == command, (done, command)
            made.append([21, seat, card, power or None, not power])
        self.agree("after changes from the panel")
        assert not self.panel()["refused"]
        code(f"/augment/1/{BOOTS}/2")
        until = monotonic() + 20
        while not (order := self.panel())["refused"]:
            assert monotonic() < until, order
            sleep(.2)
        self.say("/unpause")
        table.heard(0, "resumed the match")
        for seat in table.seats:
            held = [card for i, card in enumerate(AUGMENTS) if i % 2 == seat and [21, seat, card, None, True] not in made] + [BOOTS]
            for game in (self.game, *table.games):
                assert sorted(game.send(f"duel view granted {seat}")) == sorted(held), (seat, held)
                assert [row[1:3] + row[4:] for row in game.send("duel view changes")] == [row[1:3] + row[4:] for row in made]
            until = monotonic() + 30  # The live map reports every few seconds.
            while not set(held) <= set((rows := self.panel()["seats"] or [[], []])[seat]) or seat and AUGMENTS[1] in rows[seat]:
                assert monotonic() < until, (seat, held, rows)
                sleep(.5)
        print("Changed augments:", len(made), flush=True)

    def restart(self):
        """The server's game crashes. The new one repeats every order, with the changed augments, and everyone goes on."""
        began = monotonic()
        code("/crash")
        for link in (*self.table.links, self.link):
            while "joined" not in (event := link.event()):
                assert "reload" not in event and "over" not in event, event
        print("The server came back after", round(monotonic() - began, 1), "s", flush=True)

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
        unit = next(u for u in game.send(f"duel view {seat}")["player"]["units"] if u["type"] in FOOT)["id"]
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
        unit = next(u for u in game.send(f"duel view {seat}")["player"]["units"] if u["type"] in FOOT)["id"]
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
            lua.write((WORLD + TOOLS).encode())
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
        watcher.talk()
        watcher.change()
        watcher.restart()
        table.pace("after the server restarted", 1)
        watcher.agree("after the server restarted")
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
        assert before["initialLand"] < before["land"], before
        assert player.send("duel view pretend") is True
        after = player.send("duel view sight")
        assert after == dict(before, observer=True) and after["seen"] < after["plots"], (before, after)
        print("A player who pretends to be an observer sees no more:", after, flush=True)
    finished(table)


if __name__ == "__main__":
    main()
