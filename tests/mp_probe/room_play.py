# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""The launcher follows a website room through ready, a match and its result.

CHM_TEST_ROOM_STEP adds "return", where a player leaves and comes back, "remake", "update",
where match_from_website.py updates the server while they play, "rescue", where a player's
copy of the game goes wrong five times, or "next", where the same games join a second room.

With CHM_TEST_WATCH=1 the administrator's launcher follows the same match without a seat.

Run through tests/match_from_website.py. RoomPlayTest.exe holds the launcher's real code.
This script plays the part of RoomScreen.lua and of Civ V's own buttons.
"""
from contextlib import ExitStack
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
from time import monotonic, sleep
from urllib.request import urlopen

from launcher_live_limit import develop
from launcher_live_rules import RulesPlayer
from launcher_retail import finish_turn
from online import arguments
from run import DLL, ROOT


class FaultyPlayer(RulesPlayer):
    """A copy of the game that a test can spoil."""

    def _launch(self, args, settings):
        with (self.run / "peer.lua").open("a", encoding="utf-8") as script:
            script.write("""
do
local previous = DuelRequest
function DuelRequest(text, state)
    local owner, id = text:match("^duel view lose (%d) (%d+)$")
    if owner then
        Players[tonumber(owner)]:GetUnitByID(tonumber(id)):Kill(false, -1)
    elseif text == "duel view crowd" then
        local city = Players[Game.GetActivePlayer()]:GetCapitalCity()
        city:SetPopulation(city:GetPopulation() + 1, true)
    else return previous(text, state) end
    return "true"
end
end
""")
        super()._launch(args, settings)


class Desk:
    """One player's PC: a launcher, a room screen and one game after another."""

    def __init__(self, args, stack, run, number, code):
        self.stage, self.stack, self.folder = args.stage, stack, run / f"pc{number}"
        self.folder.mkdir()
        self.save = self.folder / "CHM Match/Match.Civ5Save"
        self.game, self.games, self.presses, self.loads, self.said = None, 0, 0, set(), []
        self.out = False  # Whether the launcher ever sent the game to the main menu
        self.faults = {}  # By the number of the game that has one
        # This process stands for Civ V, which stays open the whole time.
        self.civ = subprocess.Popen([sys.executable, "-c", "input()"], stdin=subprocess.PIPE)
        stack.callback(self.close)
        build = DLL.with_name("build-id.txt").read_text().strip()
        with (self.folder / "launcher.log").open("wb") as log:
            self.launcher = subprocess.Popen([ROOT / "build/mp-session/RoomPlayTest.exe", "http://" + os.environ["CHM_TEST_SITE"],
                                              code, self.folder, build, str(self.civ.pid)], stdin=subprocess.PIPE, stdout=log, stderr=log)

    def close(self):
        self.leave()
        self.civ.communicate(b"\n", timeout=10)
        assert self.launcher.wait(30) == 0, (self.folder / "launcher.log").read_text()
        assert not self.save.parent.exists() and not self.file.exists(), "The launcher left files behind"

    @property
    def file(self):
        return self.folder / "ModUserData/CHM Room-1.db"

    def values(self, **new):
        if not self.file.exists():
            return {}
        db = sqlite3.connect(self.file, timeout=5)
        try:
            with db:
                db.executemany("INSERT OR REPLACE INTO SimpleValues VALUES (?,?)", new.items())
            return dict(db.execute("SELECT Name, Value FROM SimpleValues"))
        except sqlite3.OperationalError:
            return {}
        finally:
            db.close()

    def press(self):
        self.presses += 1
        self.values(ready=f"0|{self.presses}")

    def leave(self):
        if self.game:
            self.game.__exit__(None, None, None)
            self.game = None

    def step(self):
        """Do what the room screen does twice a second. Return the current text and button."""
        assert self.launcher.poll() is None, (self.folder / "launcher.log").read_text()
        lines = (self.values().get("state") or "").split("\n")
        if len(lines) < 8:
            return "", ""
        _, phase, ask, load, path, _, message, button = lines[:8]
        if ask:
            self.values(seen=ask + ("|game" if self.game else "|menu"))
        if phase == "menu" and self.game:
            self.leave()
            self.out = True
        if message and message not in self.said:
            self.said.append(message)
        if self.save.exists() and (self.games == 0 or self.save.stat().st_mtime_ns != self.stamp):
            # One process loads the next map in Civ V. The SDK needs a new one.
            self.leave()
            self.stamp, self.games = self.save.stat().st_mtime_ns, self.games + 1
            self.game = FaultyPlayer(self.stage.parent, DLL, self.folder / f"game{self.games}", self.save,
                                     dict(self.faults.get(self.games, {}), CHM_TEST_LIVE_FRAMES="1"), "duel")
            self.values(process=str(self.game.p.pid))
        if phase == "load" and load not in self.loads:
            assert Path(path) == self.save
            self.loads.add(load)
            self.values(loading=load)
            self.game.send("state")  # The SDK starts its own frames after a first command.
        return message, button

    def playing(self, number):
        return self.games == number and len(self.loads) == number and self.values().get("state", "").split("\n")[1] == "close"


def until(desks, check, seconds=None):
    # Every player on this machine runs a whole game.
    end = monotonic() + (seconds or 25 + 5 * len(desks))
    while True:
        rows = [desk.step() for desk in desks]
        if check(rows):
            return rows
        assert monotonic() < end, (rows, [desk.said for desk in desks])
        sleep(.2)


def rescue(desks):
    """The last player's copy goes wrong. It loads the server's state four times by itself, then only when they ask."""
    first, last = desks[0], desks[-1]
    seats = [desk.game.send("duel view seat") for desk in (first, last)]

    def act(orders):
        for _ in orders:
            sleep(.5)

    def move(desk):
        end = monotonic() + 20
        while True:
            choices = desk.game.send("duel choices")
            if choices and desk.game.send("duel push {unit} {toX} {toY}".format(**choices[0]))["order"]:
                return
            assert monotonic() < end, "The turn did not open"
            sleep(.5)

    def moved(number):
        began = monotonic()
        until(desks, lambda rows: last.playing(number), 50)
        assert first.playing(1), "The other player's game had to load again"
        print(f"Copy {number} plays after", round(monotonic() - began, 1), "seconds", flush=True)

    # The first copy ends up elsewhere, as after a confirmed order that the SDK plays differently.
    move(first)
    moved(2)
    # The second lacks a unit and refuses that unit's order. The other player goes on meanwhile.
    settler = next(u for u in first.game.send(f"duel view {seats[0]}")["player"]["units"] if u["type"] == "UNIT_SETTLER")
    assert last.game.send(f"duel view lose {seats[0]} {settler['id']}")
    act(develop(first.game, seats[0], 0))
    moved(3)
    # The third differs in a way that nothing corrects, so the turn can't close until it is replaced.
    act(develop(last.game, seats[1], 0))
    assert last.game.send("duel view crowd")
    for desk, seat in zip((first, last), seats):
        act(finish_turn(desk.game, seat, 0))
    moved(4)
    until(desks, lambda rows: all(desk.game.send("state")["turn"] == 1 for desk in desks), 20)
    move(first)
    moved(5)
    # The fifth goes wrong with its own player's move. That is no accident any more.
    # The player and everyone else are told.
    move(last)
    until(desks, lambda rows: rows[-1][0].startswith("Your game could not go on"), 40)
    assert last.games == 5, last.games
    heard = [text for _, text in first.game.send("duel view heard")]
    assert [sum(word in text for text in heard) for word in ("loading the match again", "Please tell the organizer")] == [4, 1], heard
    last.leave()
    until(desks, lambda rows: rows[-1][1] == "Return to the match", 15)
    last.press()
    moved(6)


def finish(desks, turn=0):
    """Everyone plays a little. A side concedes once more than half of it agrees, so ask until one has."""
    for desk in desks:
        seat = desk.game.send("duel view seat")
        for expected in develop(desk.game, seat, turn):
            sleep(1)
    for desk in desks:
        say(desk, "/ff")
        end = monotonic() + 3
        while monotonic() < end and not any(d.step()[0].startswith("Match over") for d in desks):
            sleep(.2)
        if monotonic() < end:
            break
    until(desks, lambda rows: all(row == ("Match over. The result is on the website.", "Main menu") for row in rows) and all(d.out for d in desks))
    assert all(any("The result is on the website. Back to the main menu in " in text for text in d.said) for d in desks), [d.said for d in desks]


def move_on(desks):
    """The next room opens in the same running games, which are back at the main menu."""
    # One player also closes the finished room's screen.
    desks[0].press()
    until(desks, lambda rows: rows[0] == ("", ""), 5)
    with urlopen("http://" + os.environ["CHM_TEST_NEXT"]) as answer:
        codes = answer.read().decode().split(",")
    for desk, code in zip(desks, codes):
        desk.launcher.stdin.write(code.encode() + b"\n")
        desk.launcher.stdin.flush()
    until(desks, lambda rows: all(row == ("Starts when everyone is ready", "Ready") for row in rows), 90)
    for desk in desks:
        desk.press()
    until(desks, lambda rows: all(d.playing(2) for d in desks), 60)
    print("The same games play in the next room", flush=True)
    finish(desks)


def say(desk, text):
    assert desk.game.send("duel view say " + text.encode().hex())


def main():
    args = arguments(__doc__)
    args.stage = args.stage.resolve()
    run = Path(tempfile.mkdtemp(prefix="room-", dir=args.stage))
    with ExitStack() as stack:
        desks = [Desk(args, stack, run, i, code) for i, code in enumerate(os.environ["CHM_TEST_CODES"].split(","))]
        if os.environ["CHM_TEST_ROOM_STEP"] == "rescue":
            desks[-1].faults = {number: dict(CHM_PROBE_STEP_FAULT="2") for number in (1, 4, 5)}
        until(desks, lambda rows: all(button == "Ready" for _, button in rows))
        # Everyone's room shows the settings and what anyone types.
        for i, desk in enumerate(desks):
            assert desk.values()["settings"].startswith("Map: "), desk.values()
            desk.values(said=1, say1=f">[COLOR_RED] {i}")
        talk = [f"Tester{i}\t[COLOR_RED] {i}\t" for i in range(len(desks))]
        until(desks, lambda rows: all(sorted(line.removesuffix("y") for line in d.values()["chat"].split("\n")[1:]) == talk for d in desks), 10)
        for desk in desks[:-1]:
            desk.press()
        # The others' rooms name who they are waiting for.
        waiting = (f"Waiting for Tester{len(desks) - 1}", "Not ready")
        until(desks, lambda rows: all(row == waiting for row in rows[:-1]) and rows[-1][1] == "Ready")
        desks[-1].press()
        until(desks, lambda rows: all(text.startswith("Starting in ") for text, _ in rows), 10)
        until(desks, lambda rows: all(d.playing(1) for d in desks))
        for desk in desks:
            names = dict(row.split("\t") for row in desk.values()["names"].split("\n"))
            assert sorted(names.values()) == [f"Tester{i}" for i in range(len(desks))], names
        print("Every player is in the match", flush=True)

        watcher = None
        if os.getenv("CHM_TEST_WATCH"):
            from watch_match import code
            watcher = Desk(args, stack, run, "watcher", code())
            until([*desks, watcher], lambda rows: watcher.playing(1))
            assert watcher.game.send("duel view seat") == 21, "The watcher has a player's seat"
            print("The administrator's launcher opened the match", flush=True)

        turn = 0
        if os.environ["CHM_TEST_ROOM_STEP"] == "return":
            # Leaving to the menu keeps the seat. The room's button returns to it.
            desks[-1].leave()
            until(desks, lambda rows: rows[-1][1] == "Return to the match", 15)
            desks[-1].press()
            until(desks, lambda rows: desks[-1].playing(2))
            print("The last player left and returned", flush=True)
        elif os.environ["CHM_TEST_ROOM_STEP"] == "rescue":
            rescue(desks)
            turn = 1
            print("The match goes on after five faults", flush=True)
        elif os.environ["CHM_TEST_ROOM_STEP"] == "update":
            before = [d.game.send("state")["units"] for d in desks]
            until(desks, lambda rows: Path(os.environ["CHM_TEST_UPDATED"]).exists(), 150)
            # The same games go on. Nobody loads the match again or sees the room.
            until(desks, lambda rows: all(d.playing(1) and d.game.send("duel view timer")[0] is False for d in desks), 15)
            heard = [text for _, text in desks[0].game.send("duel view heard")]
            assert any("about to update" in text for text in heard) and "resumed" in heard[-1], heard
            assert [d.game.send("state")["units"] for d in desks] == before
            print("Every game went on after the update", flush=True)
        elif os.environ["CHM_TEST_ROOM_STEP"] != "next":
            first = [d.game.send("state")["units"] for d in desks]
            for desk in desks[:len(desks) // 2 + 1]:
                say(desk, "/remake")
            until(desks, lambda rows: all(d.playing(2) for d in desks), 30 + 15 * len(desks))
            assert all(any("Remake" in text for text in d.said) for d in desks), [d.said for d in desks]
            assert not any("Match over" in text for d in desks for text in d.said), [d.said for d in desks]
            assert [d.game.send("state")["units"] for d in desks] != first, "The remake used the same map"
            print("Every player moved to the new map", flush=True)
            if watcher:
                until([*desks, watcher], lambda rows: watcher.playing(2))
                assert watcher.game.send("duel view seat") == 21
                print("The administrator's launcher moved with them", flush=True)

        finish(desks, turn)
        if os.environ["CHM_TEST_ROOM_STEP"] == "next":
            move_on(desks)
        if watcher:
            until([*desks, watcher], lambda rows: rows[-1][0].startswith("Match over"))
            print("The watcher's room said", watcher.said, flush=True)
        assert os.environ["CHM_TEST_ROOM_STEP"] == "remake" or not any("Remake" in text for text in desks[0].said)
        print("Finished. The room said", desks[0].said, flush=True)


if __name__ == "__main__":
    main()
