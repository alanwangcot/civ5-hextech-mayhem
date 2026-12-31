# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""The administrator's watching connection, without a game core.

    python3 tests/test_match_watch.py
"""
import asyncio
from base64 import b64decode
import json
import os
from pathlib import Path
import socket
import ssl
import sys
from tempfile import TemporaryDirectory
from time import perf_counter, thread_time
from types import SimpleNamespace
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server/multiplayer"))
import match_watch
import seat_access
from match_watch import HEADER, Watching, watch_save

ROOM, BUILD = "0123456789abcdef" * 2, "0.1.0-test-mp-probe"


def text(value):
    return len(value).to_bytes(4, "little") + value


def save(turn, body, *, kind=1, name=b"My Game"):
    """The header fields the server's save has around its compressed body."""
    turn = turn.to_bytes(4, "little")
    return (b"CIV5\x08\0\0\0" + text(b"1.0.3.279 (403694)") + text(b"403694") + turn + bytes([kind]) + bytes(5000) + text(name) +
            b"\3\0\0\0\1" + turn + bytes([kind]) + bytes(4000) + body)


class Rules:
    over, tools = None, False

    def __init__(self):
        self.notices, self.typed = [], []

    def notice(self, *words, seats=None):
        self.notices.append((words, seats))

    def host_says(self, text):
        self.typed.append(text)


class Match:
    """What a watcher may see of the real one."""
    spoken = staticmethod(lambda text: text.strip() or None if isinstance(text, str) else None)

    @staticmethod
    def send(lines, message):
        lines.append(message)

    def __init__(self, folder, body=b"x" * 1000):
        self.game = SimpleNamespace(p=SimpleNamespace(pid=7), run=folder, send=self.ask)
        (folder / "saves").mkdir()
        self.body, self.asked = body, []
        self.hosted = self.room = ROOM
        self.build, self.seats, self.sequence, self.turn, self.result = BUILD, 2, 0, 0, None
        self.clients, self.joined, self.watchers, self.rules = {}, {0, 1}, {0, 1}, Rules()
        self.watching = Watching(self)
        self.watching.opened()

    def ask(self, command):
        self.asked.append(command)
        (self.game.run / "saves/Client.Civ5Save").write_bytes(save(self.turn, self.body, kind=0, name=b"CHM-" + ROOM.encode()))

    async def connect(self, seat, reader, writer):
        raise AssertionError("A watcher never becomes a player")

    def record(self, command="duel stance 0 1", advance=False, **more):
        self.sequence += 1
        self.watching.order(dict(sequence=self.sequence, command=command, turn=self.turn, advance=advance, room=ROOM, **more))
        if advance:
            self.turn += 1


class Client:
    def __init__(self, folder):
        self.invite = json.loads((folder / "watch.chmjoin").read_text())
        self.old = []

    async def open(self, ticket=None, limit=1 << 26):
        # A small limit also keeps the system from taking everything for a client that never reads.
        channel = socket.socket()
        if limit < 1 << 16:
            channel.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, limit)
        channel.setblocking(False)
        await asyncio.get_running_loop().sock_connect(channel, ("127.0.0.1", self.invite["port"]))
        context = ssl.create_default_context(cafile=str(Path(os.environ["RUNTIME_DIRECTORY"]) / "game.crt"))
        self.reader, self.writer = await asyncio.open_connection(sock=channel, ssl=context, server_hostname="localhost",
                                                                 limit=limit)
        self.old.append(self.writer)
        return await self.ask(dict(ticket=ticket or self.invite["ticket"]))

    def send(self, message):
        self.writer.write(json.dumps(message).encode() + b"\n")

    async def read(self, *skip):
        while True:
            line = await asyncio.wait_for(self.reader.readline(), 10)
            message = json.loads(line) if line else None
            if message is None or not message.keys() & set(skip):
                return message

    async def ask(self, message, *skip):
        self.send(message)
        return await self.read(*skip)

    async def watch(self):
        """Load and join. Returns the save and the orders since."""
        opening = await self.ask(dict(op="enter", local_load=True, build=BUILD))
        welcome = await self.ask(dict(op="catchup", room=ROOM, build=BUILD, sequence=opening["sequence"]))
        return opening, welcome


class Slowest:
    """The longest time any other connection had to wait for the event loop.

    work counts only this process, so a busy test machine does not change it.
    """

    async def __aenter__(self):
        self.gap = self.work = 0
        self.task = asyncio.create_task(self.run())
        await asyncio.sleep(.05)
        self.gap = self.work = 0
        return self

    async def run(self):
        last, spent = perf_counter(), thread_time()
        while True:
            await asyncio.sleep(.001)
            now, used = perf_counter(), thread_time()
            self.gap, last = max(self.gap, (now - last) * 1000 - 1), now
            self.work, spent = max(self.work, (used - spent) * 1000), used

    def __str__(self):
        return f"at most {self.work:.1f} ms of work at a time, {self.gap:.1f} ms with everything else on this PC"

    async def __aexit__(self, *_):
        self.task.cancel()


class WatchTest(unittest.IsolatedAsyncioTestCase):
    body = b"x" * 1000

    async def asyncSetUp(self):
        asyncio.get_running_loop().set_debug(False)
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)
        with socket.create_server(("127.0.0.1", 0)) as free:
            port = free.getsockname()[1]
        os.environ.update(RUNTIME_DIRECTORY=self.temp.name, CHM_INVITE_PORT=str(port), CHM_INVITE_HOST="localhost")
        os.environ.pop("CHM_MATCH_DATA", None)
        self.match = Match(self.folder, self.body)
        self.server = await seat_access.listen(self.match, local=True)
        self.client = Client(self.folder)

    async def asyncTearDown(self):
        self.server.close()
        for viewer in list(self.match.watching.viewers):
            viewer.stream.transport.abort()
        for writer in self.client.old:
            writer.transport.abort()
        await asyncio.sleep(.02)

    async def test_joins_from_the_last_save_and_follows_live(self):
        for _ in range(3):
            self.match.record()
        self.match.record("duel complete 1", True)
        self.match.watching.keep(save(1, b"later"))
        self.match.record("duel stance 1 1")
        self.assertEqual(await self.client.open(), {"seat": 8})
        self.assertEqual((await self.client.ask(dict(op="time")))["seat"], 8)
        opening, welcome = await self.client.watch()
        self.assertEqual((opening["sequence"], opening["turn"], opening["completed"], opening["held"]), (4, 1, 0, False))
        data = b64decode(opening["save"])
        self.assertTrue(data.endswith(b"later"))
        self.assertEqual(data, save(1, b"later", kind=0, name=b"CHW-" + ROOM.encode()))
        self.assertEqual([o["sequence"] for o in welcome["orders"]], [5])
        self.assertEqual((welcome["sequence"], welcome["turn"]), (5, 1))
        self.match.record("duel complete 0")
        self.assertEqual((await self.client.read("roster"))["command"], "duel complete 0")
        self.match.watching.tell(dict(sender=0, chat="hi", to=-1))
        self.assertEqual((await self.client.read("roster"))["chat"], "hi")
        self.assertEqual(self.match.asked, ["seat save"], "Watching asks the game core for nothing")
        self.assertEqual(self.match.clients, {})
        self.assertEqual(self.match.rules.notices, [(("watching",), [0, 1])])

    async def test_writes_in_the_chat(self):
        self.match.clients, self.match.watchers = {0: [], 1: []}, {0, 1}
        await self.client.open()
        self.client.send(dict(op="enter", local_load=True, build=BUILD))
        opening = await self.client.read()
        self.assertIn(b"CHW-", b64decode(opening["save"])[:HEADER])
        self.client.send(dict(op="chat", text="too early", to=-1))
        self.assertFalse(self.match.watching.here)
        await self.client.ask(dict(op="catchup", room=ROOM, build=BUILD, sequence=0))
        self.assertTrue(self.match.watching.here)

        async def say(text, to):
            return await self.client.ask(dict(op="chat", text=text, to=to), "roster")
        line = dict(sender=8, chat="hi", to=-1)
        self.assertEqual((await say("hi", -1), self.match.clients), (line, {0: [line], 1: [line]}))
        private = dict(sender=8, chat="psst", to=1)
        self.assertEqual((await say("psst", 1), self.match.clients), (private, {0: [line], 1: [line, private]}))
        self.match.watchers.discard(1)
        self.assertEqual(await say("psst", 1), dict(sender=-2, chat="gone|1"))
        for text, to in ((" ", -1), (5, -1), ("side", -2), ("self", 8), ("none", 2), ("true", True), ("text", "0")):
            self.assertEqual(await say(text, to), dict(sender=-1, chat=""), (text, to))
        self.client.send(dict(op="chat", text="/pause", to=-1))
        self.client.send(dict(op="chat", text="/grant 1 56 2", to=0))
        self.assertEqual((await say("hi", 0))["to"], 0)
        self.assertEqual((self.match.rules.typed, len(self.match.clients[0]), len(self.match.clients[1])), (["/pause", "/grant 1 56 2"], 2, 2))
        self.assertEqual((self.match.sequence, self.match.asked), (0, ["seat save"]))

    async def test_a_tournament_match_marks_the_copy(self):
        self.match.rules.tools = True
        await self.client.open()
        opening, _ = await self.client.watch()
        self.assertEqual(b64decode(opening["save"]), save(0, self.body, kind=0, name=b"CHT-" + ROOM.encode()))

    async def test_returns_after_a_lost_connection_without_a_second_notice(self):
        await self.client.open()
        await self.client.watch()
        self.client.writer.transport.abort()
        self.match.record()
        self.match.record()
        await self.client.open()
        welcome = await self.client.ask(dict(op="catchup", room=ROOM, build=BUILD, sequence=0))
        self.assertEqual([o["sequence"] for o in welcome["orders"]], [1, 2])
        self.assertEqual(len(self.match.rules.notices), 1)

    async def test_copy_from_before_the_oldest_order_loads_again(self):
        self.match.sequence = 9
        self.match.watching.opened()
        await self.client.open()
        self.assertEqual(await self.client.ask(dict(op="catchup", room=ROOM, build=BUILD, sequence=4)), {"reload": True})

    async def test_never_gives_an_order(self):
        for request in (dict(op="duel", action="complete", turn=0), dict(op="submit"), dict(op="ready", turn=0),
                        dict(op="end"), dict(op="restart"), dict(op="checkpoint"), []):
            await self.client.open()
            await self.client.watch()
            self.client.send(request)
            self.assertIsNone(await self.client.read("roster"))
        self.assertEqual((self.match.sequence, self.match.asked), (0, ["seat save"]))

    async def test_only_the_watchers_ticket_opens_it(self):
        self.assertEqual(await self.client.open("0" * 64), {"denied": True})
        seat = json.loads((self.folder / "seat0.chmjoin").read_text())["ticket"]
        self.assertNotEqual(seat, self.client.invite["ticket"])
        for _ in range(match_watch.MOST):
            self.assertEqual(await self.client.open(), {"seat": 8})
        self.assertEqual(await self.client.open(), {"busy": True})

    async def test_finished_match_is_not_loaded(self):
        self.match.result = dict(team=1, victory=0)
        await self.client.open()
        answer = await self.client.ask(dict(op="enter", local_load=True, build=BUILD))
        self.assertEqual(answer, dict(incompatible=True, result=dict(team=1, victory=0)))

    async def test_different_copy_loads_again_once(self):
        await self.client.open()
        await self.client.watch()
        view = lambda value: dict(seat=1, seed=5, player=dict(gold=value))
        self.match.record()
        self.client.send(dict(op="report", sequence=1, observed=view(3)))
        await asyncio.sleep(.05)
        self.match.watching.view(1, 1, view(3))  # The player's own check comes later.
        self.match.record()
        self.match.watching.view(1, 2, view(4))
        self.client.send(dict(op="report", sequence=2, observed=view(5)))
        self.assertEqual((await self.client.read("roster", "command")), {"reload": True})
        await self.client.open()
        await self.client.watch()
        self.client.send(dict(op="report", sequence=2, observed=view(5)))
        self.match.record()
        self.assertEqual((await self.client.read("roster"))["sequence"], 3, "A copy that still differs keeps watching")

    async def test_unknown_header_is_refused(self):
        for data in (b"", save(1, b"")[4:], save(1, b"", name=b"Other name"), save(1, b"", kind=2)):
            with self.assertRaises(ValueError):
                watch_save(data, ROOM)


class DelayTest(WatchTest):
    """How long a watcher can keep the server from serving a player: never one 20 ms window."""
    body = os.urandom(6 << 20)

    async def test_large_match(self):
        for _ in range(12000):
            self.match.record(targets=[[1, 2, 3]] * 4)
        await self.quick(self.large_match)

    async def quick(self, attempt):
        """Other programs can only add to the time. One quick run shows what the server itself needs."""
        times = [await attempt() for _ in range(3)]
        self.assertLess(min(times), 20, times)

    async def large_match(self):
        def client():
            # In its own thread. Reading and parsing all this is the watcher's work, not the server's.
            context = ssl.create_default_context(cafile=str(self.folder / "game.crt"))
            with socket.create_connection(("127.0.0.1", self.client.invite["port"])) as channel, \
                    context.wrap_socket(channel, server_hostname="localhost") as secure, secure.makefile("rwb") as io:
                for message in (dict(ticket=self.client.invite["ticket"]), dict(op="enter", local_load=True, build=BUILD),
                                dict(op="catchup", room=ROOM, build=BUILD, sequence=0)):
                    io.write(json.dumps(message).encode() + b"\n")
                    io.flush()
                    yield json.loads(io.readline())
        async with Slowest() as slowest:
            _, opening, welcome = await asyncio.to_thread(list, client())
        self.assertEqual((len(welcome["orders"]), len(b64decode(opening["save"])) > 6 << 20), (12000, True))
        print(f"6 MB save and 12000 orders: {slowest}")
        return slowest.work

    async def test_stuck_and_dropped(self):
        match_watch.SLOW, before = 1, match_watch.SLOW
        self.addCleanup(setattr, match_watch, "SLOW", before)
        await self.quick(self.stuck_and_dropped)

    async def stuck_and_dropped(self):
        await self.client.open(limit=1024)
        self.client.send(dict(op="enter", local_load=True, build=BUILD))
        async with Slowest() as slowest:
            # The client never reads. The server gives up on it alone.
            for _ in range(200):
                self.match.record()
                await asyncio.sleep(.01)
        self.assertFalse(self.match.watching.viewers)
        print(f"Stuck while loading, then dropped: {slowest}")
        return slowest.work

    async def test_stuck_after_joining(self):
        match_watch.SLOW, before = 1, match_watch.SLOW
        self.addCleanup(setattr, match_watch, "SLOW", before)
        await self.quick(self.stuck_after_joining)

    async def stuck_after_joining(self):
        await self.client.open(limit=1024)
        self.client.send(dict(op="catchup", room=ROOM, build=BUILD, sequence=self.match.sequence))
        async with Slowest() as slowest:
            for _ in range(300):
                self.match.record(targets=[[1, 2, 3]] * 4000)
                await asyncio.sleep(.01)
        self.assertFalse(self.match.watching.viewers)
        print(f"Stuck during play, then dropped: {slowest}")
        return slowest.work

    async def test_nobody_watches(self):
        async with Slowest() as slowest:
            for _ in range(200):
                self.match.record(targets=[[1, 2, 3]] * 4)
                await asyncio.sleep(.01)
        print(f"Nobody watches: {slowest}")
        self.assertLess(slowest.work, 20)


for name in [n for n in vars(WatchTest) if n.startswith("test_")]:
    setattr(DelayTest, name, None)  # Only its own tests

if __name__ == "__main__":
    unittest.main()
