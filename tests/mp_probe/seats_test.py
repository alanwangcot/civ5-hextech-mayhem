# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Check one window with many claimants, partial eliminations and restarts. No game or network."""
import asyncio
from collections import Counter
import json
import os
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory

import coordinator
from coordinator import Match, ms
from windows import midpoint, order


class Game:
    """Answers like the game core. Every move succeeds, so only the order matters."""
    p = type("Process", (), dict(pid=1, poll=lambda self: None))()

    def __init__(self, seats, turn=0):
        self.alive, self.turn, self.orders = [True] * seats, turn, []

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass

    def state(self):
        return dict(turn=self.turn, active=list(self.alive))

    def send(self, text):
        words = text.split()
        if text == "state":
            return dict(turn=self.turn, build="build", net=True)
        if text == "duel state":
            return self.state()
        if text == "duel view alive":
            return list(self.alive)
        if text == "duel view units busy":
            return False
        if text.startswith("duel view can end "):
            return True
        if text.startswith("duel view "):
            return dict(player=dict(draft=None))
        if words[:2] == ["duel", "judge"]:
            orders = [list(map(int, words[i:i+8])) for i in range(3, len(words), 8)]
            assert len(orders) <= 1, "Another order can change what this one does"
            rows = [[*order[1:6], order[4], order[5], 60, order[4] + 1, order[5], 120] for order in orders]
            return dict(before=7, accepted=rows, targets=[[-1, 0, 0]] * len(rows))
        raise AssertionError(text)

    def duel_order(self, command, turn, advance):
        assert turn == self.turn
        self.orders.append(command)
        self.turn += advance


class Stream:
    def __init__(self):
        self.lines = []

    def write(self, data):
        self.lines.append(json.loads(data))


def match(folder, seats, turn=0):
    os.environ.update(RUNTIME_DIRECTORY=str(folder), CHM_TEST_ROOM="a" * 32)
    game = Game(seats, turn)
    (folder / "opening").write_bytes(b"save")
    value = Match(lambda *_: game, folder / "opening")
    value.recover()
    value.clients = {i: Stream() for i in range(seats)}
    value.joined = set(range(seats))
    return value, game


def click(value, seat, stamp, sequence=None):
    order = [value.turn, seat, 100 + seat, 0, 10 * seat, 5, 0, 0]
    value.submit(seat, dict(stamp=stamp, sequence=sequence or value.sequence + 1, order=order), ms())


def owners(entry):
    return [int(n) for n in entry["command"].split()[3::11]]


async def again(folder):
    """A distant player's move that was overtaken is sent again. It counts once, and before a click made after it."""
    value, _ = match(folder, 2)

    async def settled(count):
        await asyncio.sleep(.25)
        assert len(value.history(0)) == count, value.history(0)

    while ms() % 20 > 5:
        await asyncio.sleep(.001)
    stamp = ms()
    click(value, 0, stamp)
    await settled(1)
    click(value, 1, stamp, 1)  # Its window is over. The game of this player knows that and sends the click again.
    await settled(1)
    click(value, 1, ms(), 2)
    await settled(2)
    for late in (stamp, ms()):
        click(value, 1, late, 2)  # Still on its way when the move was decided
    order = [value.turn, 1, 109, 0, 7, 5, 0, 0]  # the click that waited behind it
    value.submit(1, dict(stamp=ms(), sequence=3, order=order), ms())
    click(value, 1, ms(), 2)
    await settled(3)
    units = [entry["command"].split()[4::11] for entry in value.history(0)]
    assert units == [["100"], ["101"], ["109"]], units


async def crowded(folder):
    """Five clicks in one window settle at once, one by one. A later one keeps its own window."""
    value, _ = match(folder, 8)
    # Stay clear of a window edge while the clicks arrive.
    while ms() % 20 > 5:
        await asyncio.sleep(.001)
    stamp = ms()
    for seat in (6, 1, 4, 0, 3):
        click(value, seat, stamp)
    await asyncio.sleep(.03)
    click(value, 7, ms())
    began = midpoint(stamp)
    while len(value.history(0)) < 6:
        await asyncio.sleep(.001)
        assert ms() < began + 400
    rows = value.history(0)
    assert [len(owners(row)) for row in rows] == [1] * 6, rows
    assert sorted(sum(map(owners, rows[:5]), [])) == [0, 1, 3, 4, 6] and owners(rows[5]) == [7]
    for n in range(5):
        assert rows[n]["waiting"] == sorted(sum(map(owners, rows[n+1:]), [])), rows
    assert "waiting" not in rows[5]
    centers = [int(row["command"].split()[2]) for row in rows]
    assert len(set(centers[:5])) == 1 and centers[5] > centers[0]
    live = value.clients[2].lines
    assert [line["applyAt"] - center for line, center in zip(live, centers)] == [200] * 6, live
    assert [line.get("waiting") for line in live] == [row.get("waiting") for row in rows]
    assert value.log.execute("SELECT COUNT(*) FROM pending_window").fetchone() == (0,)


async def distant(folder):
    """A click that needs longer than its window joins the earliest open one. An old one is refused."""
    value, _ = match(folder, 2)
    for turn, late in enumerate((170, 400, 900)):
        now = ms()
        click(value, turn % 2, now - late)
        while len(value.history(0)) <= turn:
            await asyncio.sleep(.001)
            assert ms() < now + 100, late
        row = value.history(0)[turn]
        center = int(row["command"].split()[2])
        assert owners(row) == [turn % 2] and now <= center + 100 <= now + 25, (row, now)
    # One from a window that is just closing moves to the next. Its game has to hear that it still counts.
    while ms() % 20 > 5:
        await asyncio.sleep(.001)
    now = ms()
    click(value, 0, now)
    while ms() <= midpoint(now) + 100:
        pass
    click(value, 1, now)
    while len(value.history(0)) <= 4:
        await asyncio.sleep(.001)
    first, second = value.history(0)[3:]
    assert owners(first) == [0] and first["waiting"] == [1] and owners(second) == [1], (first, second)
    click(value, 0, ms() - 1500)
    while len(value.history(0)) <= 5:
        await asyncio.sleep(.001)
    assert not owners(value.history(0)[5]), value.history(0)

    # A card pick follows the same rule. Both arrive in one window and share its draw.
    played = []
    value.duel = lambda seat, req, apply_at: played.append((seat, req["stamp"], apply_at))
    pick = dict(action="pick", turn=0, round=0, slot=1, revision=1)
    while ms() % 20 > 5:
        await asyncio.sleep(.001)
    now = ms()
    await asyncio.gather(value.contested_choice(0, dict(pick, stamp=now - 170), now),
                         value.contested_choice(1, dict(pick, stamp=now - 90), now))
    assert sorted(seat for seat, *_ in played) == [0, 1] and len({at for *_, at in played}) == 1, played
    assert now + 100 <= played[0][2] <= now + 121 and ms() < now + 60, (now, played)
    for stamp in (ms() - 1500, ms() + 50):
        await value.contested_choice(0, dict(pick, stamp=stamp), ms())
        assert value.clients[0].lines[-1]["rejected"]
    assert len(played) == 2

    # One of them leaves before the window closes. The other still gets an answer.
    while ms() % 20 > 5:
        await asyncio.sleep(.001)
    now = ms()
    both = asyncio.gather(value.contested_choice(0, dict(pick, stamp=now), now),
                          value.contested_choice(1, dict(pick, stamp=now), now))
    await asyncio.sleep(0)
    del value.clients[0]
    await both
    assert [seat for seat, *_ in played[2:]] == [1], played

    # A click that meets the hand-over of a seat to Civ V keeps its place behind it.
    value, _ = match(folder / "second", 2)
    value.regent(1, 1)
    assert value.follows_steps(0, 1, ms()) and not value.follows_steps(0, 2, ms())


async def interrupted(folder):
    """A restart between two decisions of one window releases the clicks still waiting."""
    value, _ = match(folder, 4)
    while ms() % 20 > 5:
        await asyncio.sleep(.001)
    stamp = ms()
    for seat in range(4):
        click(value, seat, stamp)
    while not value.history(0):
        await asyncio.sleep(0)
    value.timer.cancel()
    value.log.close()
    value, _ = match(folder, 4)
    first, second = value.history(0)
    assert len(first["waiting"]) == 3 and second["command"] == "duel cancel" and value.sequence == 2, (first, second)


async def eliminations(folder):
    """Two players fall while the others have ended their turn. Everyone left checks before the next turn."""
    value, game = match(folder, 6)
    for seat in (0, 1, 2, 5):
        value.duel(seat, dict(turn=0, action="complete"))
    assert value.completed == {0, 1, 2, 5} and value.held is None
    while ms() % 20 > 5:
        await asyncio.sleep(.001)
    click(value, 3, ms())
    game.alive[1] = game.alive[3] = game.alive[4] = False
    while value.sequence < 5:
        await asyncio.sleep(.001)
    assert value.living == {0, 2, 5} and value.held == 0
    last = value.history(4)
    assert [row["eliminated"] for row in last] == [[1, 3, 4]], last
    for seat, stream in value.clients.items():
        # The survivors get the hold after the order. The others get their defeat.
        assert ("held" in stream.lines[-1]) == (seat in value.living), (seat, stream.lines[-2:])
    value.verified = {0, 2}
    value.release_held()
    assert value.turn == 0
    value.verified.add(5)
    value.release_held()
    assert value.turn == 1 and game.orders[-1] == "duel advance" and value.held is None

    # A later loss joins the first ones, and a restart reads every loss again.
    game.alive[5] = False
    value.settle_movement()
    value.record("duel steps 10", False, ms(), "steps")
    assert value.living == {0, 2} and [r.get("eliminated") for r in value.history(4)] == [[1, 3, 4], None, [5]]
    with value.log:
        value.log.execute("INSERT INTO checkpoint VALUES (?, 1, 'build', ?)", (value.sequence, b"save"))
    value.log.close()
    os.environ["RUNTIME_DIRECTORY"] = str(folder)
    game = Game(6, 1)
    game.alive = [True, False, True, False, False, False]
    value = Match(lambda *_: game, folder / "opening")
    value.recover()
    assert value.living == {0, 2} and value.lost == {1: 5, 3: 5, 4: 5, 5: 7}, value.lost
    assert [r.get("eliminated") for r in value.history(4)] == [[1, 3, 4], None, [5]]


async def replaced(folder):
    """Civ V takes over or gives back one seat while another player's click is on its way. The click still counts."""
    value, _ = match(folder, 4)
    for orders in ["duel regent 3 1 0"], ["duel regent 3 0 0", "duel regent 2 2 3"]:
        first = value.sequence + 1
        for command in orders:
            value.record(command, False, ms(), "regent")
        click(value, 1, ms(), first)
        until = ms() + 300
        while not value.history(first - 1 + len(orders)):
            await asyncio.sleep(.001)
            assert ms() < until, f"No decision for a click made before {orders}"
        assert [owners(row) for row in value.history(first - 1 + len(orders))] == [[1]]


async def vanished(folder):
    """Someone who drops out with a refused choice in the window does not cost the others theirs."""
    value, _ = match(folder, 4)
    played = []

    def duel(seat, req, apply_at):
        if seat == 2:
            coordinator.send(value.clients[seat], dict(rejected=True))
        played.append(seat)
    value.duel = duel
    while ms() % 20 > 5:
        await asyncio.sleep(.001)
    now = ms()
    pick = dict(action="pick", turn=0, round=0, slot=1, revision=1, stamp=now)
    choices = [asyncio.ensure_future(value.contested_choice(seat, pick, now)) for seat in (0, 1, 2, 3)]
    await asyncio.sleep(.01)
    value.joined.discard(2)
    value.clients.pop(2)
    problems = [r for r in await asyncio.gather(*choices, return_exceptions=True) if r]
    assert not problems and sorted(played) == [0, 1, 3], (problems, played)


def fair(_):
    """Every order of three claimants is equally likely, whoever arrives first."""
    draw, seen = Random(1), Counter()
    for _ in range(6000):
        seen[tuple(seat for seat, _ in order([(150, 5, 112), (130, 2, 118), (190, 7, 110)], draw))] += 1
    assert len(seen) == 6 and min(seen.values()) > 850, seen


def rivals(folder):
    """An order aimed at a player names another one."""
    value, _ = match(folder, 4)
    value.living.discard(2)
    assert [value.valid_rival(0, dict(action="steal", target=i)) for i in range(5)] == [False, True, True, True, False]
    assert [value.valid_rival(0, dict(action="workswap", partner=i)) for i in range(5)] == [False, True, False, True, False]


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O so the checks execute.")
    coordinator.print = lambda *_, **__: None
    for case in (crowded, distant, again, interrupted, eliminations, replaced, vanished, fair, rivals):
        with TemporaryDirectory(prefix="chm-seats-") as directory:
            (Path(directory) / "second").mkdir()
            result = case(Path(directory))
            if result:
                asyncio.run(result)
        print("Passed", case.__name__, flush=True)
