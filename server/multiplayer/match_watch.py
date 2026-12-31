# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Let the administrator watch a running match in Civ V.

A watcher has no seat. Their game loads the server's last saved copy of the match,
replays the orders since and then gets each order when the players do. The match
never waits for a watcher and asks the game core nothing for one. A watcher gives no
order of a player's. They can write in the chat and, in a tournament match, ask for a
change to a player's augments, which the match rules make as the server's own order.
"""
import asyncio
from base64 import b64encode
from collections import deque
from itertools import chain
import json
import os
import re
from time import perf_counter

WATCHER = 8  # The number after the last possible seat
MOST = 2  # A lost connection can still be open when its player returns.
LOADING, SILENT, SLOW = 180, 15, 15  # Seconds to load Civ V, between two answers and to take what was sent
NOTICE = 600000  # Someone who only reloads or reconnects is not announced again.
AGAIN = 120000
PIECE = 48 << 10  # Without a remainder in base64
HEADER = 64 << 10


def ms():
    return perf_counter() * 1000


def pack(message):
    return json.dumps(message, separators=(",", ":")).encode()


def pieces(parts):
    """The same bytes, never much at a time. Encrypting a long message would hold up the match."""
    piece = bytearray()
    for part in parts:
        piece += part
        while len(piece) >= PIECE:
            yield bytes(piece[:PIECE])
            del piece[:PIECE]
    if piece:
        yield bytes(piece)


def watch_save(data, room, tools=False):
    """The server's own save in the form a watching copy accepts, in parts. The state in it is the same."""
    mark = b"CHT-" if tools else b"CHW-"  # The game shows the developer panel for the first.
    data, rest = data[:HEADER], memoryview(data)[HEADER:]
    at = 8
    for _ in range(2):  # The game's version and build
        at += 4 + int.from_bytes(data[at:at + 4], "little")
    turn, kind = data[at:at + 4], at + 4
    # Civ V saves a local game's type and name here. The mark names its reader.
    found = list(re.finditer(rb"(?s)(?:\x07\0\0\0My Game|\x24\0\0\0CHM-" + room.encode() + rb")(.{4}\x01" +
                             re.escape(turn) + rb")[\0\x01]\0\0\0", data))
    if data[:4] != b"CIV5" or len(found) != 1 or data[kind] > 1:
        raise ValueError("Unexpected header in the server's save")
    name = found[0]
    return [data[:kind], b"\0", data[kind + 1:name.start()], b"\x24\0\0\0" + mark, room.encode(), name[1], bytes(4),
            data[name.end():], *(rest[i:i + PIECE] for i in range(0, len(rest), PIECE))]


def differences(expected, actual, path=""):
    """Names of the fields that differ, for the log."""
    if isinstance(expected, dict) and isinstance(actual, dict):
        return [d for key in sorted({*expected, *actual}, key=str)
                for d in differences(expected.get(key), actual.get(key), f"{path}.{key}")]
    return [] if expected == actual else [path[1:]]


class Viewer:
    def __init__(self, stream):
        self.stream = stream
        self.place = None  # Next line of the journal to send, once the game has loaded
        self.notes, self.news = deque(maxlen=200), asyncio.Event()
        self.views = deque(maxlen=2 * WATCHER)  # Reports from before the server knew the answer
        self.stale = False


class Watching:
    def __init__(self, match):
        self.match = match
        self.saved = None
        self.first, self.lines = 0, []  # Every order since this process loaded the match
        self.expected = {}
        self.viewers = set()
        self.seen = self.reloaded = -NOTICE

    # From the match. None of these may wait.

    def opened(self):
        """The match was loaded and nobody is connected yet."""
        m = self.match
        m.game.send("seat save")
        self.first, self.lines = m.sequence, []
        self.keep((m.game.run / "saves/Client.Civ5Save").read_bytes())

    def keep(self, data):
        """Reuse the save the server makes for its own recovery."""
        self.saved = data, self.match.sequence, self.match.turn

    def order(self, update):
        self.lines.append(pack(update))
        self.wake()

    def tell(self, message):
        for viewer in self.viewers:
            viewer.notes.append(pack(message))
        self.wake()

    @property
    def here(self):
        """Someone's game has loaded and follows the match."""
        return any(viewer.place is not None for viewer in self.viewers)

    def wake(self):
        for viewer in self.viewers:
            viewer.news.set()

    def view(self, seat, sequence, expected):
        """The server's answer to a player's state check also checks the watchers."""
        self.expected[seat] = sequence, expected
        for viewer in self.viewers:
            for observed in [v for v in viewer.views if v[:2] == (seat, sequence)]:
                viewer.views.remove(observed)
                self.check(viewer, *observed)

    # Connections

    async def connect(self, reader, stream):
        viewer, task = Viewer(stream), None
        self.viewers.add(viewer)
        try:
            while line := await asyncio.wait_for(reader.readline(), LOADING if task is None else SILENT):
                now, req = ms(), json.loads(line)
                op = req["op"]
                if op == "time":
                    stream.write(pack(dict(time=now, seat=WATCHER)) + b"\n")
                elif op == "pulse" and task:
                    # Only follow() writes from here on, so that no line is cut in two.
                    viewer.notes.append(pack(dict(clock=now, sent=req["sent"])))
                    viewer.news.set()
                elif op == "report" and task:
                    seat, sequence = req["observed"]["seat"], req["sequence"]
                    req["observed"].pop("whole", None)  # compare() took it out of the server's view too
                    self.check(viewer, seat, sequence, req["observed"])
                elif op == "enter" and not task:
                    await self.enter(viewer, req)
                elif op == "catchup" and not task:
                    if await self.catch_up(viewer, req):
                        task = asyncio.get_running_loop().create_task(self.follow(viewer))
                        self.announce()
                elif op == "chat":
                    if task:
                        self.say(req.get("text"), req.get("to"))
                else:
                    print("A watcher sent", str(op)[:20], flush=True)
                    break
        except (asyncio.TimeoutError, ConnectionError):
            pass
        except Exception as error:
            # The match goes on whatever goes wrong here.
            print(f"A watcher's connection ended: {error!r}", flush=True)
        finally:
            self.viewers.discard(viewer)
            if task:
                task.cancel()
                self.seen = ms()
            # Do not wait for a stuck connection to take what is left.
            stream.transport.abort() if stream.transport.get_write_buffer_size() else stream.close()

    def say(self, text, to):
        """The administrator writes to every player or to one, or types a command."""
        m = self.match
        text, everyone = m.spoken(text), to == -1
        if text and text[0] in "/／" and m.rules:
            m.rules.host_says(text)
        elif text and type(to) is int and (everyone or to in m.watchers):
            line = dict(sender=WATCHER, chat=text, to=to)
            for seat in m.watchers if everyone else [to]:
                m.send(m.clients[seat], line)
            self.tell(line)
        elif text and type(to) is int and 0 <= to < m.seats:
            self.tell(dict(sender=-2, chat=f"gone|{to}"))
        else:
            self.tell(dict(sender=-1, chat=""))

    async def send(self, viewer, parts):
        """A long message in short steps, so that every other connection keeps its turn."""
        for piece in pieces(parts):
            viewer.stream.write(piece)
            await asyncio.wait_for(viewer.stream.drain(), SLOW)
            await asyncio.sleep(0)

    async def enter(self, viewer, req):
        m = self.match
        if m.result or m.rules and m.rules.over:
            answer = dict(incompatible=True, result=m.result or dict(team=-1, victory=-1))
        elif req.get("build") != m.build:
            answer = dict(incompatible=True)
        else:
            data, sequence, turn = self.saved
            head = dict(room=m.room, build=m.build, sequence=sequence, turn=turn, seats=m.seats, completed=0, held=False, seed=0)
            await self.send(viewer, chain([pack(head)[:-1] + b',"save":"'],
                                          map(b64encode, pieces(watch_save(data, m.room, bool(m.rules and m.rules.tools)))), [b'"}\n']))
            return
        viewer.stream.write(pack(answer) + b"\n")

    async def catch_up(self, viewer, req):
        m, start = self.match, req["sequence"] - self.first
        if req["room"] != m.room or req["build"] != m.build:
            viewer.stream.write(b'{"incompatible":true}\n')
            return False
        if not 0 <= start <= len(self.lines):
            viewer.stream.write(b'{"reload":true}\n')
            return False
        lines = self.lines[start:]
        viewer.place = len(self.lines)
        head = dict(coordinator=os.getpid(), worker=m.game.p.pid, turn=m.turn, room=m.room, build=m.build,
                    sequence=m.sequence, held=False, barrier=False)
        await self.send(viewer, chain([pack(head)[:-1] + b',"orders":['],
                                      (b"," + line if i else line for i, line in enumerate(lines)), [b"]}\n"]))
        return True

    async def follow(self, viewer):
        """Send each order as it is made. Only this task waits for a slow connection."""
        m, due = self.match, 0
        try:
            while True:
                viewer.news.clear()
                if ms() >= due:
                    due = ms() + 3000
                    here = [sum(1 << i for i in seats) | 1 << WATCHER for seats in (m.clients, m.joined)]
                    viewer.notes.append(pack(dict(roster=here)))
                while viewer.place < len(self.lines):
                    lines = self.lines[viewer.place:]
                    viewer.place += len(lines)
                    await self.send(viewer, (line + b"\n" for line in lines))
                while viewer.notes:
                    await self.send(viewer, [viewer.notes.popleft() + b"\n"])
                try:
                    await asyncio.wait_for(viewer.news.wait(), max(.01, (due - ms()) / 1000))
                except asyncio.TimeoutError:
                    pass
        except (asyncio.TimeoutError, ConnectionError):
            viewer.stream.transport.abort()

    def announce(self):
        if self.match.rules and ms() - self.seen >= NOTICE:
            self.match.rules.notice("watching", seats=list(self.match.watchers))
        self.seen = ms()

    def check(self, viewer, seat, sequence, observed):
        known, expected = self.expected.get(seat, (-1, None))
        if sequence > known:
            viewer.views.append((seat, sequence, observed))
        elif sequence == known and observed != expected and not viewer.stale:
            viewer.stale = True
            print(f"A watcher differs from the server on turn {self.match.turn}, order {sequence}, seat {seat}:",
                  differences(expected, observed)[:12], flush=True)
            # Load the match again, but not over and over for something a new copy cannot fix.
            if ms() - self.reloaded >= AGAIN:
                self.reloaded = ms()
                viewer.notes.append(b'{"reload":true}')
                viewer.news.set()
