# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""An order after End Turn takes it back on the server: races, refusals and restarts. No game or network."""
import asyncio
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

import coordinator
from coordinator import Match, ms
import seats_test


class Game(seats_test.Game):
    def send(self, text):
        return True if text.startswith("duel valid ") else super().send(text)

    def duel_order(self, command, turn, advance):
        if command.startswith("duel reopen "):
            # The real host refuses this for a seat which has not finished.
            done = [c for c in self.orders if c.split()[1] in ("complete", "reopen") and c.endswith(command[-2:])]
            assert done and done[-1].startswith("duel complete "), (command, self.orders)
        super().duel_order(command, turn, advance)


class Stream(seats_test.Stream):
    async def drain(self):
        pass

    def close(self):
        pass


class Table:
    """Every seat talks to the server through its own connection, as the helper does."""

    def __init__(self, folder, seats=2):
        os.environ.update(RUNTIME_DIRECTORY=str(folder), CHM_TEST_ROOM="a" * 32)
        (folder / "opening").write_bytes(b"save")
        self.game = Game(seats)
        self.match = Match(lambda *_: self.game, folder / "opening")
        self.match.recover()
        self.readers, self.streams, self.tasks = [], [], []
        for seat in range(seats):
            reader, stream = asyncio.StreamReader(), Stream()
            self.tasks.append(asyncio.ensure_future(self.match.connect(seat, reader, stream)))
            self.readers.append(reader)
            self.streams.append(stream)

    async def ready(self):
        await asyncio.sleep(0)
        self.match.joined = set(range(len(self.streams)))
        return self

    async def ask(self, seat, wait=.02, **request):
        self.readers[seat].feed_data(json.dumps(request).encode() + b"\n")
        if wait:
            await asyncio.sleep(wait)
        return self.streams[seat].lines[-1] if self.streams[seat].lines else None

    def end(self, seat):
        return self.ask(seat, op="duel", turn=self.match.turn, action="complete")

    def skip(self, seat, **more):
        return self.ask(seat, op="duel", turn=0, action="skip", unit=5, target=[1, 1], **more)

    def move(self, seat, sequence, stamp=None, wait=.02):
        return self.ask(seat, wait, op="submit", sequence=sequence, stamp=stamp or ms(),
                        order=[0, seat, 100 + seat, 0, 10 * seat, 5, 0, 0])

    @property
    def commands(self):
        return [" ".join(row["command"].split()[1:3]) for row in self.match.history(0)]

    async def settled(self):
        while self.match.window is not None:
            await asyncio.sleep(.005)

    async def close(self):
        for reader in self.readers:
            reader.feed_eof()
        await asyncio.gather(*self.tasks)
        self.match.log.close()


async def orders(folder):
    """A choice, a move and the button each take back End Turn. Civ V's own steps do not."""
    table = await Table(folder).ready()
    match = table.match
    await table.end(0)
    assert match.completed == {0}
    assert (await table.ask(0, op="duel", turn=0, action="resume", order=[0, 0, 5, 1, 1, 0, 0]))["stale"]
    assert (await table.ask(0, op="duel", turn=1, action="reopen"))["stale"], "Another turn's click"
    assert match.completed == {0} and table.commands == ["complete 0"]
    await table.skip(0)
    assert table.commands == ["complete 0", "reopen 0", "skip 0"] and not match.completed
    assert [line["command"].split()[1] for line in table.streams[1].lines if "command" in line] == ["complete", "reopen", "skip"]
    await table.end(0)
    # The click was made before this game had seen its own End Turn or the reopening.
    await table.move(0, 4)
    await table.settled()
    assert table.commands[3:6] == ["complete 0", "reopen 0"] + [table.commands[5]] and table.commands[5].startswith("steps ")
    assert seats_test.owners(match.history(0)[5]) == [0]
    await table.end(0)
    assert (await table.ask(0, op="duel", turn=0, action="reopen"))["command"] == "duel reopen 0"
    again = await table.ask(0, op="duel", turn=0, action="reopen")
    assert again["stale"] and "ending" not in again and table.commands[-1] == "reopen 0"
    assert not match.completed and match.held is None
    await table.close()


async def shared(folder):
    """A move which takes back End Turn keeps its place in a window that another player opened."""
    table = await Table(folder, 3).ready()
    match = table.match
    await table.end(0)
    while ms() % 20 > 5:
        await asyncio.sleep(.001)
    stamp = ms()
    await table.move(1, 2, stamp, wait=0)
    await table.move(0, 2, stamp, wait=0)
    await asyncio.sleep(.01)
    assert table.commands == ["complete 0", "reopen 0"] and match.window["sequence"] == 3
    assert match.log.execute("SELECT sequence FROM pending_window").fetchall() == [(3,)]
    await table.move(2, 2, stamp, wait=0)
    await table.settled()
    rows = match.history(2)
    assert sorted(sum(map(seats_test.owners, rows), [])) == [0, 1, 2] and len(rows) == 3, rows
    assert rows[0]["command"].split()[2] == rows[1]["command"].split()[2], "One window for all three"
    assert match.log.execute("SELECT COUNT(*) FROM pending_window").fetchone() == (0,)

    # The button works during a window too, and a restart then releases the move behind it.
    await table.end(0)
    await table.move(1, match.sequence + 1, wait=0)
    await asyncio.sleep(.01)
    await table.ask(0, 0, op="duel", turn=0, action="reopen")
    await asyncio.sleep(.01)
    before = match.sequence
    assert match.window is not None and table.commands[-1] == "reopen 0"
    match.timer.cancel()
    match.log.close()
    again = Table(folder, 3).match
    assert again.sequence == before + 1 and again.history(before)[0]["command"] == "duel cancel"
    assert again.completed == set(), again.completed


async def closing(folder):
    """The last End Turn wins or loses against a click, never both. A late click gets an answer."""
    table = await Table(folder).ready()
    match = table.match
    await table.end(0)
    table.match.verified = {0, 1}
    # Both messages are on the wire. The server takes them one after the other.
    await table.ask(1, 0, op="duel", turn=0, action="complete")
    await table.ask(0, op="duel", turn=0, action="skip", unit=5, target=[1, 1])
    assert match.held == 1 and table.commands == ["complete 0"], table.commands
    for seat in (0, 1):
        reply = await table.skip(seat)
        assert reply["stale"] and reply["room"] and "ending" not in reply, reply
        reply = await table.move(seat, match.sequence + 1)
        assert reply["rejected"] and reply["sequence"] == match.sequence and match.window is None, reply
    count = match.sequence
    match.verified = {0, 1}
    match.release_held()
    assert match.turn == 1 and match.sequence == count + 1 and not match.completed
    reply = await table.ask(0, op="duel", turn=0, action="reopen")
    assert reply["stale"] and match.sequence == count + 1, "The next turn has begun"
    await table.close()

    # The other order: the click arrives first, so the turn stays open.
    table = await Table(folder / "second").ready()
    await table.end(0)
    await table.ask(0, 0, op="duel", turn=0, action="skip", unit=5, target=[1, 1])
    await table.ask(1, op="duel", turn=0, action="complete")
    assert table.commands == ["complete 0", "reopen 0", "skip 0", "complete 1"] and table.match.completed == {1}
    await table.close()


class Rules:
    """Only what the match asks before it gives a turn back."""
    first, removed = 0, set()

    def __init__(self, **state):
        self.halted = self.over = self.expired = False
        self.regents, self.closed = [0, 0], set()
        vars(self).update(state)

    def stands_in(self, seat):
        return seat in self.closed

    def disconnected(self, *_):
        pass


async def refused(folder):
    """No clock, pause, computer player or turn closed by the server can be undone by a click."""
    table = await Table(folder).ready()
    match = table.match
    await table.end(0)
    for state in (dict(expired=True), dict(halted=True), dict(over=True), dict(closed={0}), dict(regents=[1, 0])):
        match.rules = Rules(**state)
        assert (await table.skip(0))["stale"], state
        assert (await table.move(0, match.sequence + 1))["rejected"], state
        assert table.commands == ["complete 0"] and match.completed == {0} and match.window is None, state
    match.rules = Rules(regents=[0, 1])
    await table.skip(0)
    assert table.commands == ["complete 0", "reopen 0", "skip 0"]
    match.rules = None
    await table.close()


async def restarted(folder):
    """A restart and a returning game both read the reopened turn from the journal."""
    table = await Table(folder).ready()
    await table.end(0)
    await table.ask(0, op="duel", turn=0, action="reopen")
    await table.end(1)
    await table.close()
    table = await Table(folder).ready()
    match = table.match
    assert table.game.orders == ["duel complete 0", "duel reopen 0", "duel complete 1"] and match.completed == {1}
    match.joined.discard(0)
    welcome = await table.ask(0, op="catchup", room=match.room, build=match.build, sequence=1, opened=0)
    sent = [line for line in table.streams[0].lines if "orders" in line][-1]
    assert [o["command"] for o in sent["orders"]] == ["duel reopen 0", "duel complete 1"], welcome
    # The other player returns with a new copy. Their turn has ended but can still be taken back.
    match.joined.discard(1)
    match.open_at = ms()
    opening = await table.ask(1, op="catchup", room=match.room, build=match.build, sequence=3, opened=-1)
    assert opening["opens"] == match.open_at and opening["sequence"] == 3, opening
    await table.skip(1)
    assert table.commands[-2:] == ["reopen 1", "skip 1"]
    await table.close()


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O so the checks execute.")
    coordinator.print = lambda *_, **__: None
    for case in (orders, shared, closing, refused, restarted):
        with TemporaryDirectory(prefix="chm-reopen-") as directory:
            (Path(directory) / "second").mkdir()
            asyncio.run(case(Path(directory)))
        print("Passed", case.__name__, flush=True)
