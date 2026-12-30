# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""After a restart, a game already in its turn must release a returning opponent. No SDK needed."""
import asyncio
import json
import os
from tempfile import TemporaryDirectory
from types import SimpleNamespace

VIEW = dict(turn=1)


class Game:
    """Only the reads used by registration, comparison and an empty window."""
    p = SimpleNamespace(pid=1, returncode=None, poll=lambda: None)

    def __init__(self, *_):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass

    def send(self, command):
        if command == "state":
            return dict(turn=1, build="probe", net=True)
        if command == "duel view alive":
            return [True, True]
        assert command in ("duel view 0", "duel view 1"), command
        return VIEW


class Seat:
    def __init__(self, reader, writer):
        self.reader, self.writer = reader, writer

    def write(self, op, **fields):
        self.writer.write(json.dumps(dict(op=op, **fields)).encode() + b"\n")

    async def read(self):
        return json.loads(await asyncio.wait_for(self.reader.readline(), 5))

    async def call(self, op, **fields):
        self.write(op, **fields)
        return await self.read()

    async def ready(self, sequence):
        assert await self.call("report", sequence=sequence, observed=VIEW) == dict(matched=True)
        self.write("ready", sequence=sequence, turn=1)


async def check(match, ms):
    seats, listeners = [], []
    try:
        for i in (0, 1):
            listener = await asyncio.start_server(
                lambda reader, writer, seat=i: match.connect(seat, reader, writer), "127.0.0.1", 0)
            listeners.append(listener)
            seats.append(Seat(*await asyncio.open_connection(*listener.sockets[0].getsockname())))
        playing, returning = seats
        join = dict(room=match.room, build=match.build, sequence=0)

        # An opening from an earlier turn says nothing about this one.
        assert (await returning.call("catchup", **join, opened=0))["turn"] == 1
        await returning.ready(0)
        assert (await returning.call("time"))["seat"] == 1
        assert match.ready_at.keys() == {1} and match.open_at is None

        # The other game kept playing. Its lost click is released first, so
        # the cancellation and the opening reach the waiting seat together.
        welcome = await playing.call("catchup", **join, opened=1, selection=1, stamp=ms())
        assert [row["command"] for row in welcome["orders"]] == ["duel cancel"], welcome
        assert (await returning.read())["command"] == "duel cancel"
        opening = await returning.read()
        assert (opening["turn"], opening["sequence"]) == (1, 1) and 0 < opening["opens"] <= ms(), opening
        # The game in play already has its start and must not receive another.
        assert (await playing.call("time"))["seat"] == 0

        # A repeated request keeps the same start.
        await returning.ready(1)
        assert (await returning.read())["opens"] == opening["opens"]

        # A joined helper follows the server's clock from its presence replies.
        welcome = await playing.call("catchup", **dict(join, sequence=1), opened=1, watch=True)
        assert not welcome["orders"] and "roster" in await playing.read(), welcome
        before = ms()
        reply = await playing.call("pulse", sent=12.5)
        assert reply["sent"] == 12.5 and before <= reply["clock"] <= ms(), reply
    finally:
        for seat in seats:
            seat.writer.close()
        while match.clients:
            await asyncio.sleep(.01)
        for listener in listeners:
            listener.close()


def main():
    for name in ("CHM_MATCH_DATA", "CHM_TEST_OUTAGE", "CHM_TEST_STALL"):
        os.environ.pop(name, None)
    with TemporaryDirectory(prefix="reopen-") as runtime:
        os.environ.update(RUNTIME_DIRECTORY=runtime, CHM_TEST_ROOM="reopen")
        from coordinator import Match, ms
        match = Match(Game)
        try:
            match.start("duel")
            asyncio.run(check(match, ms))
        finally:
            match.resources.close()
            match.log.close()
    print("PASS a returning seat opens beside a game that kept playing through a restart")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O so the checks execute.")
    main()
