# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""An order which the game core fails on is undone and refused, and never ends the match. No game or network."""
import asyncio
from pathlib import Path
from subprocess import PIPE, Popen
from tempfile import TemporaryDirectory
from threading import Thread

import coordinator
import take_back_test


class Stopped(BaseException):
    pass


stops = []


def stop(code):
    stops.append(code)
    raise Stopped


class Game(take_back_test.Game):
    broken = "?"  # The game core fails halfway through orders with this text.

    def send(self, text):
        if self.broken in text and not text.startswith("duel valid "):
            raise RuntimeError("ERROR test")
        return super().send(text)

    def duel_order(self, command, turn, advance):
        if self.broken in command:
            raise RuntimeError("ERROR test")
        super().duel_order(command, turn, advance)


async def failed(folder, broken, order):
    """The order never enters the journal. After the restart it is refused and others go on."""
    table = await take_back_test.Table(folder).ready()
    await table.skip(1)
    asyncio.get_running_loop().set_exception_handler(lambda *_: None)
    table.game.broken = broken
    stops.clear()
    await order(table)
    while not stops:
        await asyncio.sleep(.005)
    assert stops == [70]
    match = table.match
    assert match.log.execute("SELECT COUNT(*) FROM failed_order").fetchone() == (1,)
    assert table.commands == ["skip 1"]
    # The process is gone here. Its clients connect to the next one.
    match.log.close()
    for task in table.tasks:
        task.cancel()
    await asyncio.gather(*table.tasks, return_exceptions=True)

    table = await take_back_test.Table(folder).ready()
    match, journal = table.match, table.commands
    assert journal[0] == "skip 1" and len(match.refused) == 1
    table.game.broken = broken
    await order(table)
    await table.settled()
    reply = table.streams[0].lines[-1]
    # A move is answered with the window's decision, which leaves it out.
    assert reply.get("rejected") or reply["command"].split()[1:2] in (["steps"], ["cancel"]) and len(reply["command"].split()) <= 3, reply
    table.game.broken = "?"
    await table.ask(0, op="submit", sequence=match.sequence + 1, stamp=coordinator.ms(), order=[0, 0, 100, 0, 1, 5, 0, 0])
    await table.settled()
    assert table.commands[-1].startswith("steps "), table.commands
    # Another turn, another try.
    for seat in (0, 1):
        await table.end(seat)
        match.verified = {0, 1}
    if match.turn == 0:
        await table.end(1)
    assert match.turn == 1 and not match.refused, (match.turn, match.refused)
    await table.close()


async def move(folder):
    await failed(folder, "duel judge", lambda table: table.move(0, table.match.sequence + 1))


async def choice(folder):
    await failed(folder, "duel skip 0", lambda table: table.skip(0))


async def restarted(folder):
    """A restart goes on without a confirmed order that cannot be repeated."""
    table = await take_back_test.Table(folder).ready()
    await table.skip(1)
    await table.skip(0)
    await table.close()
    take_back_test.Game.broken = "duel skip 1"
    try:
        table = await take_back_test.Table(folder).ready()
    finally:
        take_back_test.Game.broken = "?"
    assert table.game.orders == ["duel skip 0 5 1 1"] and table.match.sequence == 2, table.game.orders
    await table.skip(0)
    assert table.match.sequence == 3
    await table.close()


async def rescued(folder):
    """A player's game that can't go on loads the match twice within minutes. The third time it is left out."""
    table = await take_back_test.Table(folder).ready()
    match, lines = table.match, []
    coordinator.print = lambda text, **_: lines.append(text)
    await table.skip(0)
    try:
        ask = lambda: table.ask(1, op="rescue", sequence=0, cause="refused")
        assert await ask() == dict(reload=True) and await ask() == dict(reload=True)
        assert await ask() == dict(over=dict(reason="stuck"))
        assert "duel skip 0 5 1 1" in lines[0] and "left out" in lines[2], lines
        # The player may try again, and an old rescue no longer counts.
        assert await ask() == dict(reload=True) and await ask() == dict(reload=True)
        match.rescues[1][0] -= coordinator.RESCUE_TIME
        assert await ask() == dict(reload=True)
        view = dict(player=dict(gold=5, units=[dict(id=1, x=3)]))
        assert coordinator.gaps(view, dict(player=dict(gold=5, units=[dict(id=1, x=4)]))) == [("player.units.0.x", 3, 4)]
    finally:
        coordinator.print = lambda *_, **__: None
    await table.close()


async def hanging(folder):
    """A game core that never answers is stopped, so the match can restart."""
    game = coordinator.WineGame.__new__(coordinator.WineGame)
    game.p = Popen(["sleep", "60"], stdin=PIPE, stdout=PIPE)
    game.log = (folder / "session.txt").open("wb")
    coordinator.HANGS = 1
    Thread(target=game.watch, daemon=True).start()
    began = coordinator.ms()
    try:
        game._request("state")
        raise AssertionError("There was an answer")
    except RuntimeError:
        assert game.p.poll() is not None and coordinator.ms() - began < 12000
    finally:
        game.log.close()


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O so the checks execute.")
    coordinator.print = lambda *_, **__: None
    coordinator.os._exit = stop
    take_back_test.Game = Game
    for case in (move, choice, restarted, rescued, hanging):
        with TemporaryDirectory(prefix="chm-undo-") as directory:
            asyncio.run(asyncio.wait_for(case(Path(directory)), 20))
        print("Passed", case.__name__, flush=True)
