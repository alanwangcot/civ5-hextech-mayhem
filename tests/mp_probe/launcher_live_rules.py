# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""The server's turn clock, pause, votes and absent players, through two running games.

CHM_TEST_RULES selects one scenario: clock, away, lag or concede for two players, kick or admin for four.
"""
from collections import deque
from contextlib import ExitStack
import json
import os
from pathlib import Path
import select
import socket
import tempfile
from threading import Thread
from time import monotonic, sleep

import full_state
from launcher_live import Network, shared_opening
from launcher_live_limit import Player, prepare_turn
from launcher_live_opening import collect
from launcher_retail import finish_turn
from online import arguments
from run import DLL

HERE = Path(__file__).resolve().parent
SECONDS = 8


class RulesPlayer(Player):
    def _launch(self, args, settings):
        source = "".join((HERE / name).read_text(encoding="utf-8") + "\n" for name in ("ServerName.lua", "ServerChat.lua"))
        with (self.run / "peer.lua").open("a", encoding="utf-8") as script:
            script.write("""
do
local Network = {SendChat = function() error("Chat escaped to the native lobby") end}
local Locale = {GetCurrentLanguage = function() return { Type = "en_US" } end}
local Modding = {OpenUserData = function() return {GetValue = function() end} end}
local alerts, lines, notices = 0, {}, {}
GameEvents.ChmProbeOrderNotice.Add(function(reason) notices[#notices+1] = '"' .. reason .. '"' end)
local Events = {GameplayAlertMessage = function() alerts = alerts + 1 end}
local pings = {}
local LuaEvents = setmetatable({}, {__index = function(_, name)
    return function(text) if name == "CHMPings" then pings[#pings+1] = '"' .. text .. '"' end end
end})
local function OnChat(from, to, text) lines[#lines+1] = string.format("[%d,%q]", from, text) end
""" + source + """
local previous = DuelRequest
function DuelRequest(text, state)
    local say = text:match("^duel view say (%x+)$")
    if say then
        return tostring(chmSendChat((say:gsub("%x%x", function(byte) return string.char(tonumber(byte, 16)) end))))
    end
    if text == "duel view seat" then return tostring(Game.GetActivePlayer()) end
    if text == "duel view pings" then return "[" .. table.concat(pings, ",") .. "]" end
    if text == "duel view heard" then return "[" .. table.concat(lines, ",") .. "]" end
    local control = text:match("^duel view control ([%u_]+)$")
    local leader = text:match("^duel view leader (%d+)$")
    if control or leader then
        -- What a hotkey or a click on another player's portrait tells the player and does to this game.
        notices = {}
        if control then Game.DoControl(ControlTypes["CONTROL_" .. control]) else Players[tonumber(leader)]:DoBeginDiploWithHuman() end
        return string.format('{"notices":[%s],"over":%s}', table.concat(notices, ","),
            tostring(Game.GetGameState() == GameplayGameStateTypes.GAMESTATE_OVER))
    end
    if text == "duel view timer" then
        local paused, left, length = Game.ChmProbeTurnClock()
        return string.format("[%s,%d,%d]", tostring(paused), left or -1, length or -1)
    end
    if text == "duel view foes" then
        -- This player's units beside an enemy unit, with its tile and owner.
        local player, rows = Players[Game.GetActivePlayer()], {}
        for unit in player:Units() do
            for direction = 0, 5 do
                local p = Map.PlotDirection(unit:GetX(), unit:GetY(), direction)
                local foe = p and p:IsVisible(player:GetTeam(), false) and p:GetNumUnits() > 0 and p:GetUnit(0)
                if foe and Teams[player:GetTeam()]:IsAtWar(foe:GetTeam()) then
                    rows[#rows+1] = string.format("[%d,%d,%d,%d]", unit:GetID(), p:GetX(), p:GetY(), foe:GetOwner())
                end
            end
        end
        return "[" .. table.concat(rows, ",") .. "]"
    end
    local near = text:match("^duel view near (%d+)$")
    if near then
        -- An open tile beside this unit
        local unit = Players[Game.GetActivePlayer()]:GetUnitByID(tonumber(near))
        for direction = 0, 5 do
            local p = Map.PlotDirection(unit:GetX(), unit:GetY(), direction)
            if p and p:GetNumUnits() == 0 and not p:IsCity() and not p:IsGoody(-1) and unit:CanMoveThrough(p) then
                return string.format("[%d,%d]", p:GetX(), p:GetY())
            end
        end
    end
    local far = text:match("^duel view far (%d+)$")
    if far then
        -- Known land a few tiles away that this unit may enter.
        local unit, rows = Players[Game.GetActivePlayer()]:GetUnitByID(tonumber(far)), {}
        for i = 0, Map.GetNumPlots() - 1 do
            local p = Map.GetPlotByIndex(i)
            local d = Map.PlotDistance(unit:GetX(), unit:GetY(), p:GetX(), p:GetY())
            if d >= 3 and d <= 5 and p:IsRevealed(unit:GetTeam(), false) and not p:IsWater() and unit:CanMoveThrough(p) then
                rows[#rows+1] = string.format("[%d,%d]", p:GetX(), p:GetY())
            end
        end
        return "[" .. table.concat(rows, ",") .. "]"
    end
    return previous(text, state)
end
end
""")
        super()._launch(args, settings)


class Cable:
    """A player's connection to the server, which a test can unplug or slow down."""

    def __init__(self, port, delay=0):
        self.port, self.plugged, self.wires = port, True, []
        self.delay = delay  # Seconds each way
        self.listener = socket.create_server(("127.0.0.1", 0))
        Thread(target=self.accept, daemon=True).start()

    def accept(self):
        while True:
            try:
                near, _ = self.listener.accept()
            except OSError:
                return
            if not self.plugged:
                near.close()
                continue
            try:
                far = socket.create_connection(("127.0.0.1", self.port))
            except OSError:
                # The server is restarting.
                near.close()
                continue
            for end in (near, far):
                end.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            self.wires.append((near, far))
            Thread(target=self.carry, args=(near, far), daemon=True).start()

    def carry(self, near, far):
        late = deque()
        try:
            while True:
                wait = max(0, late[0][0] - monotonic()) if late else None
                for source in select.select((near, far), (), (), wait)[0]:
                    data = source.recv(65536)
                    if not data:
                        return
                    late.append((monotonic() + self.delay, far if source is near else near, data))
                while late and late[0][0] <= monotonic():
                    _, end, data = late.popleft()
                    end.sendall(data)
        except (OSError, ValueError):
            pass
        finally:
            near.close()
            far.close()

    def unplug(self):
        self.plugged = False
        for pair in self.wires:
            for end in pair:
                try:
                    end.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
        self.wires.clear()

    def close(self):
        self.listener.close()
        self.unplug()


class Table:
    def __init__(self, args, stack, run):
        self.args, self.stack, self.run = args, stack, run
        count = sum(f"CHM_TEST_LOCAL_PORT_{i}" in os.environ for i in range(8))
        self.games, self.links, self.count = [None] * count, [None] * count, 0
        full_state.GAMES = self.games
        self.report = dict(decisions=[], openings=[], players=tuple(range(count)),
                           checks=[[] for _ in range(count)], recoveries=[[] for _ in range(count)])
        self.cables = []
        for seat in range(count):
            key = f"CHM_TEST_LOCAL_PORT_{seat}"
            cable = Cable(int(os.environ[key]))
            stack.callback(cable.close)
            os.environ[key] = str(cable.listener.getsockname()[1])
            self.cables.append(cable)

    @property
    def seats(self):
        return range(len(self.games))

    def join(self, seat):
        folder = self.run / f"seat{seat}-{self.count}"
        self.count += 1
        link = self.stack.enter_context(Network(self.args, self.args.stage, folder, seat, True))
        info = link.event()
        game = self.stack.enter_context(RulesPlayer(self.args.stage.parent, DLL, folder / "client", folder / "Match.Civ5Save",
                                                    dict(CHM_TEST_LIVE_FRAMES="1"), "duel"))
        link.bind(game)
        assert game.send(f"duel view {seat}")["seat"] == seat
        self.games[seat], self.links[seat] = game, link
        return info

    def receipt(self, seat, timeout=55):
        while True:
            event = self.links[seat].event(timeout)
            if "verified" in event:
                assert not event["correction"], event
                self.report["checks"][seat].append(event)
            elif "joined" in event:
                self.report["recoveries"][seat].append(event)
            else:
                return event

    def collect(self):
        return collect(self.receipt, self.report)

    def opening(self, turn):
        shared_opening(turn, self.receipt, self.report)

    def play(self, turn, end=True, seats=None):
        for seat in self.seats if seats is None else seats:
            game = self.games[seat]
            prepare_turn(game, seat, turn, self.receipt, self.report)
            if end:
                for expected in finish_turn(game, seat, turn):
                    actual = self.collect()
                    assert actual == expected, (actual, expected)

    def say(self, seat, text):
        assert self.games[seat].send("duel view say " + text.encode().hex())

    def heard(self, seat, words, sender=-2, seconds=5):
        until = monotonic() + seconds
        while True:
            lines = self.games[seat].send("duel view heard")
            if any(who == sender and words in text for who, text in lines):
                return lines
            assert monotonic() < until, (seat, words, lines)
            sleep(.05)

    def pings(self, seat):
        """The latest round trip of every player, as shown in this player's game."""
        lines = self.games[seat].send("duel view pings")
        return [int(ping) for ping in lines[-1].split("|")[1:]] if lines else []

    def pinged(self, seat, expected, seconds=10):
        until = monotonic() + seconds
        while True:
            pings = self.pings(seat)
            if pings and expected(*pings):
                return pings
            assert monotonic() < until, (seat, pings)
            sleep(.05)

    def timer(self, seat):
        return self.games[seat].send("duel view timer")

    def ended(self, reason, winner=None):
        for seat in self.report.get("players", self.seats):
            event = self.receipt(seat)
            over = event.get("over", {})
            assert over.get("reason") == reason and over.get("winner") == winner, (seat, event)


def clock(table):
    """Time runs out with choices still open, a pause stops it, and both players vote for a new map."""
    table.opening(0)
    assert table.timer(0)[1:] == [-1, -1], "The first turn has no limit"
    table.play(0)
    table.opening(1)
    warrior = next(u for u in table.games[0].send("duel view 0")["player"]["units"] if u["type"] == "UNIT_WARRIOR")
    for seat in (0, 1):
        paused, left, length = table.timer(seat)
        assert not paused and 0 < left <= length == SECONDS * 1000, (paused, left, length)
    # Nobody clicks. Both games close their own turns.
    began = monotonic()
    assert sorted(table.collect() for _ in (0, 1)) == ["duel complete 0", "duel complete 1"]
    spent = monotonic() - began
    table.opening(2)
    print("Turn 1 closed itself after", round(spent, 1), "seconds", flush=True)
    assert spent < SECONDS + 3

    # The full-width slash comes from a Chinese keyboard.
    table.say(1, "／pause")
    for seat in (0, 1):
        table.heard(seat, "paused the match")
        sleep(.1)
        assert table.timer(seat)[0]
    before = [table.timer(seat) for seat in (0, 1)]
    table.say(0, "hello")
    table.heard(1, "hello", sender=0)
    table.games[0].send(f"duel view action {warrior['id']} 4")
    table.games[1].send("turngate click")
    sleep(SECONDS + 1)
    assert [table.timer(seat) for seat in (0, 1)] == before
    assert all(link.events.empty() for link in table.links), "Nothing is accepted during a pause"
    table.say(0, "/unpause")
    table.heard(1, "resumed the match")
    print("Paused with", round(before[0][1] / 1000, 1), "seconds left", flush=True)

    # A warrior sent further than it can walk must continue its route.
    for x, y in table.games[0].send(f"duel view far {warrior['id']}"):
        assert table.games[0].send(f"duel click {warrior['id']} {x} {y}")["order"]
        if len(table.collect().split()) > 3:  # An empty list means the tile cannot be reached.
            break
    else:
        raise AssertionError("No reachable tile")
    assert sorted(table.collect() for _ in (0, 1)) == ["duel complete 0", "duel complete 1"]
    table.opening(3)
    decisions = [table.collect() for _ in range(3)]
    print("Turn 3 closed with", decisions, flush=True)
    assert decisions[-1].startswith("duel complete") and any(d.startswith(f"duel resume 3 0 {warrior['id']} ") for d in decisions)
    table.opening(4)

    # The votes below take longer than a turn of the test clock.
    table.say(0, "/time")
    table.heard(1, "added 60 seconds")
    paused, left, length = table.timer(1)
    assert not paused and length == (SECONDS + 60) * 1000 and left > 55000, (paused, left, length)
    table.say(0, "/hello")
    table.heard(0, "Unknown command")
    table.say(0, "/who")
    table.heard(0, "playing")
    table.say(0, "/remake")
    for seat in (0, 1):
        table.heard(seat, "Vote to remake: 1/2")
    assert not any("Unknown" in text or "playing" in text for _, text in table.games[1].send("duel view heard"))
    table.say(1, "/no")
    table.heard(0, "did not pass")
    # A running vote stops nobody. The player who asked can still move and end the turn.
    table.say(0, "/remake")
    table.heard(1, "Vote to remake: 1/2", seconds=5)
    turn = table.games[0].send("duel view 0")["player"]["turn"]
    assert not table.timer(0)[0]
    table.play(turn)
    table.opening(turn + 1)
    # It started within the last 30 seconds, unless this computer is very slow.
    table.say(1, "/remake")
    table.ended("remake")


def away(table):
    """A short outage changes nothing. A long one pauses the match, and nobody has to wait it out."""
    table.opening(0)
    table.play(0)
    table.opening(1)
    table.cables[1].unplug()
    sleep(1)
    table.cables[1].plugged = True
    event = table.links[1].event(10)
    assert "joined" in event, event
    assert sorted(table.collect() for _ in (0, 1)) == ["duel complete 0", "duel complete 1"]
    table.opening(2)

    def units():
        return sorted((u["type"], u["x"], u["y"]) for u in table.games[1].send("duel view 1")["player"]["units"])

    before = units()
    table.cables[1].unplug()
    table.say(0, "anyone there")  # Chat still works alone.
    table.heard(0, "anyone there", sender=0)
    table.heard(0, "The match waits up to", seconds=10)
    sleep(.3)
    held = table.timer(0)
    sleep(3)
    assert held[0] and held == table.timer(0), "The clock stands still while the match waits"
    table.say(0, "/unpause")
    began, rows = monotonic(), []
    while not rows or "opened" not in rows[-1]:
        rows.append(table.receipt(0, 30))
    print("Alone, turn 3 opened after", round(monotonic() - began, 1), "seconds", flush=True)
    # From the next turn on, Civ V plays for the missing player. Either turn can close first.
    commands = [r["command"] for r in rows[:-1]]
    assert commands[0] == "duel regent 1 1 0" and rows[-1]["opened"] == 3, rows
    assert sorted(commands[1:]) == ["duel complete 0", "duel complete 1"], rows
    table.heard(0, "a Deity AI plays for them")

    assert table.receipt(0)["command"] == "duel complete 1", "The AI's turn needs no clock"
    left = table.timer(0)[1]
    assert left > SECONDS * 500, left
    assert table.games[0].send("duel view regents") == [0, 1]
    # With the computer in the only other seat, nothing here may act as in a single-player game.
    for click, notice in (("control RETIRE", None), ("leader 1", "computer"), ("control SAVE_NORMAL", "save")):
        result = table.games[0].send(f"duel view {click}")
        print("Alone:", click, result, flush=True)
        assert result == dict(notices=[notice] if notice else [], over=False), (click, result)
    assert table.receipt(0)["command"] == "duel complete 0"
    assert table.receipt(0)["opened"] == 4
    assert table.receipt(0)["command"] == "duel complete 1"
    table.cables[1].plugged = True
    until = monotonic() + 15
    while "reload" not in (event := table.links[1].event(15)):
        assert monotonic() < until, event
    print("The running game was told to load a new copy", event, flush=True)

    # The clock waits for the returning player's game to load.
    info = table.join(1)
    print("Returned on turn", info["turn"], "at order", info["next"], flush=True)
    turn = info["turn"]
    opened = {}
    until = monotonic() + 60
    while not all(opened.get(seat, 0) >= turn + 2 for seat in (0, 1)):
        for seat in (0, 1):
            if opened.get(seat, 0) < turn + 2:
                event = table.receipt(seat, 45)
                assert "reload" not in event, event
                opened[seat] = max(opened.get(seat, 0), event.get("opened", 0))
        assert monotonic() < until, opened
    assert table.report["checks"][1], "The new copy matches the server"
    print("Their units went from", before, "to", units(), flush=True)
    assert units() != before, "Civ V moved their units"
    table.heard(0, "is back and plays again")
    assert [game.send("duel view regents") for game in table.games] == [[0, 0]] * 2
    assert table.games[1].send("duel view 1")["player"]["active"], "The player has their seat back"
    views = [table.games[seat].send(f"duel view {seat}")["player"]["turn"] for seat in (0, 1)]
    print("Both players are on turn", views, flush=True)
    assert views[0] == views[1] == turn + 2


def lag(table):
    """A slow connection, or one that stalls, holds up only its own player. Everyone sees its ping."""
    def move(seat):
        """Seconds until a click shows in the game of the player who made it."""
        game = table.games[seat]
        unit = next(u for u in game.send(f"duel view {seat}")["player"]["units"] if u["type"] == "UNIT_WARRIOR")
        x, y = game.send(f"duel view near {unit['id']}")
        began = monotonic()
        assert game.send(f"duel click {unit['id']} {x} {y}")["order"]
        row = table.receipt(seat)
        spent = monotonic() - began
        assert row["command"].startswith("duel steps ") and f" {seat} {unit['id']} " in row["command"], row
        rows.append((seat, row))
        return round(spent, 2)

    def follow():
        """The other game gets the same move, sooner or later."""
        seat, row = rows.pop()
        rest = table.receipt(1 - seat)
        assert (rest["command"], rest["settled"]) == (row["command"], row["settled"]), (row, rest)
        table.report["decisions"].append(dict(receipts=[row, rest]))
        full_state.check(label=row["command"])

    rows, times = [], {}
    table.opening(0)
    table.play(0)
    table.opening(1)
    print("Usual pings", [table.pinged(seat, lambda a, b: 0 <= a < 150 and 0 <= b < 150) for seat in (0, 1)], flush=True)
    times["usual"] = move(0)
    follow()
    table.play(1)
    table.opening(2)

    table.cables[1].delay = .2
    print("Slow pings", [table.pinged(seat, lambda a, b: 0 <= a < 150 and 400 <= b < 700) for seat in (0, 1)], flush=True)
    times["beside a slow player"] = move(0)
    follow()
    times["the slow player"] = move(1)
    follow()
    table.play(2)
    began = monotonic()
    table.opening(3)
    print("Turn 3 opened after", round(monotonic() - began, 2), "s", flush=True)

    # Nothing gets through for some seconds. The ping rises before the first answer.
    table.cables[1].delay = 6
    print("Stalled pings", table.pinged(0, lambda a, b: 0 <= a < 150 and b > 2500), flush=True)
    times["beside a stalled player"] = move(0)
    assert table.links[1].events.empty()
    table.cables[1].delay = 0
    follow()
    print("Pings afterwards", [table.pinged(seat, lambda a, b: 0 <= a < 150 and 0 <= b < 150, 20) for seat in (0, 1)], flush=True)
    print("Seconds from click to move", times, flush=True)
    assert max(times["beside a slow player"], times["beside a stalled player"]) < times["usual"] + .15, times
    table.play(3)
    table.opening(4)
    # The server's own work between two turns is nobody's lag.
    ordinary = [int(line.split("|")[1]) for line in table.games[0].send("duel view pings")]
    print("The steady player's pings", ordinary, flush=True)
    assert max(ordinary) < 150, ordinary
    table.cables[1].unplug()
    table.pinged(0, lambda a, b: a >= 0 and b == -1)


def concede(table):
    """Conceding opens with both capitals and ends a two-player match at once."""
    table.opening(0)
    table.say(0, "/ff")
    table.heard(0, "once every player has founded")
    table.play(0, end=False)
    for seat in (0, 1):
        lines = table.heard(seat, "West: ")
    west = next(text for who, text in lines if "West: " in text)
    homes = [table.games[seat].send(f"duel view {seat}")["city"]["x"] for seat in (0, 1)]
    assert west.startswith(f"West: Player {1 + (homes[1] < homes[0])}"), (west, homes)
    table.say(0, "/draw")
    table.heard(1, "Vote for a draw: ")
    table.say(1, "/no")
    table.heard(0, "The vote to end in a draw did not pass.")
    table.say(0, "/ff")
    table.heard(1, "wins.")
    table.ended("concede", int(homes[0] < homes[1]))


def kick(table):
    """Two of four players vote out a third. Civ V takes over the seat and the match goes on."""
    table.opening(0)
    table.play(0)
    table.opening(1)
    table.say(0, "/kick 2")
    table.heard(2, "Vote to remove Player 2: 1/2")
    table.say(1, "/no")
    table.heard(1, "There is no vote for you")
    table.say(3, "/yes")
    while "over" not in (event := table.receipt(1)):
        assert event["command"].startswith("duel regent 1 2 "), event
    assert event["over"]["reason"] == "kicked", event
    table.report["players"] = (0, 2, 3)
    assert table.collect().startswith("duel regent 1 2 ")
    table.heard(2, "was voted out")
    # The three clocks and the empty seat close the turn. After that Civ V plays the seat at once.
    assert sorted(table.collect() for _ in range(4)) == [f"duel complete {seat}" for seat in range(4)]
    for turn in (2, 3):
        table.opening(turn)
        assert table.collect() == "duel complete 1"
        assert table.timer(0)[1] > SECONDS * 500
        assert table.games[2].send("duel view regents") == [0, 2, 0, 0]
        assert sorted(table.collect() for _ in range(3)) == [f"duel complete {seat}" for seat in (0, 2, 3)]
    table.opening(4)
    try:
        with Network(table.args, table.args.stage, table.run / "again", 1, True) as link:
            link.event()
    except RuntimeError as error:
        assert "GameFinished" in str(error), error
    else:
        raise AssertionError("A removed player came back")
    table.say(0, "/who")
    table.heard(0, "Player 2: played by AI")


def admin(table):
    """The administrator's orders, in the file the match service writes: each one with four running games."""
    orders, path = [], Path(os.environ["RUNTIME_DIRECTORY"]) / "controls.json"

    def order(kind, **data):
        orders.append(dict(id=len(orders) + 1, kind=kind, data=data))
        partial = path.with_suffix(".partial")
        partial.write_text(json.dumps(orders), encoding="utf-8")
        partial.replace(path)

    def until(seat, what, check):
        end = monotonic() + 60
        while not check(event := table.receipt(seat)):
            assert monotonic() < end, (seat, what, event)
        return event

    def refused(seat, label):
        try:
            with Network(table.args, table.args.stage, table.run / label, seat, True) as link:
                link.event()
        except RuntimeError as error:
            assert "GameFinished" in str(error), error
        else:
            raise AssertionError("A barred player came back")

    table.opening(0)
    table.play(0)
    table.opening(1)
    order("pause")
    for seat in table.seats:
        table.heard(seat, "The organizer paused the match")
    sleep(.3)
    before = table.timer(0)
    assert before[0] and before[1] > 0, before
    order("timer", seconds=0)
    table.heard(3, "turned the turn timer off")
    order("unpause")
    table.heard(3, "The organizer resumed the match")
    sleep(SECONDS + 2)
    assert table.timer(0) == [False, -1, -1], table.timer(0)
    assert all(link.events.empty() for link in table.links), "Without a timer the turn stays open"
    order("timer", seconds=SECONDS)
    table.heard(0, f"set the turn timer to {SECONDS} seconds")
    paused, left, length = table.timer(0)
    assert not paused and SECONDS * 500 < left <= length == SECONDS * 1000, (paused, left, length)
    began = monotonic()
    assert sorted(table.collect() for _ in table.seats) == [f"duel complete {seat}" for seat in table.seats]
    print("Turn 1 closed", round(monotonic() - began, 1), "seconds after the timer came back", flush=True)
    table.opening(2)

    order("computer", seat=1)
    assert until(1, "over", lambda e: "over" in e)["over"]["reason"] == "replaced"
    table.report["players"] = (0, 2, 3)
    table.heard(0, "handed Player 2's civilization to a Deity AI")
    assert table.collect() == "duel regent 1 1 0"
    assert sorted(table.collect() for _ in table.seats) == [f"duel complete {seat}" for seat in table.seats]
    table.opening(3)
    assert table.collect() == "duel complete 1", "The AI's turn needs no clock"
    assert table.games[0].send("duel view regents") == [0, 1, 0, 0]
    refused(1, "barred")
    order("restore", seat=1)
    table.heard(0, "gave Player 2 their seat back")
    table.join(1)
    table.heard(0, "Player 2 is back", seconds=60)
    print("Restored player came back", flush=True)

    # A vote removes someone for good, unless the administrator undoes it.
    table.say(0, "/kick 3")
    table.heard(3, "Vote to remove Player 3: 1/2")
    table.say(3, "/yes")
    until(2, "over", lambda e: "over" in e)
    until(0, "removed", lambda e: e.get("command", "").startswith("duel regent 2 2 "))
    refused(2, "removed")
    order("restore", seat=2)
    until(0, "restored", lambda e: e.get("command") == "duel regent 2 1 0")
    table.join(2)
    table.heard(0, "Player 3 is back", seconds=60)
    until(0, "returned", lambda e: e.get("command") == "duel regent 2 0 0")
    for _ in range(2):
        until(0, "a turn", lambda e: "opened" in e)
    assert [game.send("duel view regents") for game in table.games] == [[0] * 4] * 4
    assert all(table.games[seat].send(f"duel view {seat}")["player"]["active"] for seat in table.seats)
    order("end", winner=0)
    for seat in table.seats:
        over = until(seat, "over", lambda e: "over" in e)["over"]
        assert over["reason"] == "decided" and 0 in over["sides"][over["winner"]], over
    assert not any(check["correction"] for checks in table.report["checks"] for check in checks)


def main():
    args = arguments(__doc__)
    args.stage = args.stage.resolve()
    name = os.environ["CHM_TEST_RULES"]
    run = Path(tempfile.mkdtemp(prefix=f"rules-{name}-", dir=args.stage))
    print(run, flush=True)
    with ExitStack() as stack:
        table = Table(args, stack, run)
        for seat in table.seats:
            table.join(seat)
        dict(clock=clock, away=away, lag=lag, concede=concede, kick=kick, admin=admin)[name](table)
        (run / "results.json").write_text(json.dumps(table.report, indent=2))
    print("Passed", name, flush=True)


if __name__ == "__main__":
    main()
