# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Follow one match in a copy of the game that has no seat of its own.

The referee plays a recorded journal, or lets Civ V play every seat. With --augments the
administrator also adds and removes random augments every turn. The watching copy
loads a save from the start of a turn and gets the same orders through the real helper.
Every player's view and every unit, city and tile must stay equal to the referee's.
"""
import argparse
from base64 import b64encode
from contextlib import ExitStack
import json
import os
from pathlib import Path
from queue import Empty
from random import Random
import socket
import sqlite3
import sys
import tempfile
from threading import Lock, Thread
from time import monotonic, perf_counter, sleep
from uuid import uuid4

import peer
from coordinator import SETTLE_ACTIONS, changes_augments, hands_over_city
from launcher_live import Network
from peer import Peer
from run import DLL, ROOT

sys.path.insert(0, str(ROOT / "server/multiplayer"))
from match_watch import watch_save

WATCHER = 8
WORLD = r"""
do
local previous = DuelRequest
-- Sample before LoadScreenClose and before the helper's first live frame.
-- Later visibility alone misses an ocean-only minimap on a loaded observer.
local initialLand, team = 0, Game.GetActiveTeam()
for i = 0, Map.GetNumPlots()-1 do
    local plot = Map.GetPlotByIndex(i)
    if not plot:IsWater() and plot:IsRevealed(team, false) and plot:IsVisible(team, false) then
        initialLand = initialLand + 1
    end
end
local function add(hash, value) return (hash * 31 + (value or -7) + 1000) % 2147483629 end
function DuelRequest(text, state)
    if text == "duel view pretend" then
        -- What someone could try in their own copy.
        PreGame.SetSlotStatus(Game.GetActivePlayer(), SlotStatus.SS_OBSERVER)
        return tostring(Players[Game.GetActivePlayer()]:IsObserver())
    end
    local seat = text:match("^duel view granted (%d)$")
    if seat then
        local cards = {}
        for _, grant in ipairs(Game.ChmGetDevGrants(tonumber(seat))) do cards[#cards+1] = grant.card end
        return "[" .. table.concat(cards, ",") .. "]"
    end
    if text == "duel view sight" then
        local team, seen, known = Game.GetActiveTeam(), 0, 0
        for i = 0, Map.GetNumPlots()-1 do
            local plot = Map.GetPlotByIndex(i)
            if plot:IsVisible(team, false) and plot:IsRevealed(team, false) then seen = seen + 1 end
            for _, what in ipairs({plot:GetRevealedOwner(team, false), plot:GetRevealedImprovementType(team, false),
                                   plot:GetRevealedRouteType(team, false), plot:GetResourceType(team)}) do
                if what ~= -1 then known = known + 1 end
            end
        end
        return string.format('{"player":%d,"team":%d,"observer":%s,"civ":%d,"seen":%d,"known":%d,"plots":%d,"initialLand":%d,"land":%d}', Game.GetActivePlayer(), team,
            tostring(Players[Game.GetActivePlayer()]:IsObserver()), Players[Game.GetActivePlayer()]:GetCivilizationType(), seen, known, Map.GetNumPlots(), initialLand, Map.GetLandPlots())
    end
    if text == "duel view setup" then
        local rows = {}
        for i = 0, GameDefines.MAX_MAJOR_CIVS-1 do
            local p = Players[i]
            rows[#rows+1] = string.format('"%d %d team %d alive %s human %s active %s"', i, PreGame.GetSlotStatus(i), p:GetTeam(),
                tostring(p:IsAlive()), tostring(p:IsHuman()), tostring(p:IsTurnActive()))
        end
        return string.format('{"player":%d,"turn":%d,"multi":%s,"paused":%s,"automating":%s,"slots":[%s]}', Game.GetActivePlayer(), Game.GetGameTurn(),
            tostring(Game.IsGameMultiPlayer()), tostring(Game.IsPaused()), tostring(Game.ChmProbeAutomating()), table.concat(rows, ","))
    end
    if text ~= "duel view world" then return previous(text, state) end
    local rows = {}
    for id = 0, GameDefines.MAX_PLAYERS-1 do
        local p = Players[id]
        if p and p:IsAlive() then
            local parts, units, cities = {}, {}, {}
            for u in p:Units() do units[#units+1] = u end
            table.sort(units, function(a, b) return a:GetID() < b:GetID() end)
            for _, u in ipairs(units) do
                parts[#parts+1] = table.concat({"u", u:GetID(), u:GetUnitType(), u:GetX(), u:GetY(), u:GetDamage(), u:GetMoves(), u:GetExperience()}, ",")
            end
            for c in p:Cities() do cities[#cities+1] = c end
            table.sort(cities, function(a, b) return a:GetID() < b:GetID() end)
            for _, c in ipairs(cities) do
                parts[#parts+1] = table.concat({"c", c:GetID(), c:GetPopulation(), c:GetDamage(), c:GetFood(), c:GetProduction(), c:GetNumBuildings()}, ",")
            end
            parts[#parts+1] = table.concat({"p", p:GetGold(), p:GetFaith(), p:GetJONSCulture(), p:GetScore(),
                Teams[p:GetTeam()]:GetTeamTechs():GetNumTechsKnown(), p:GetNumPolicies()}, ",")
            rows[#rows+1] = string.format('"%d":"%s"', id, table.concat(parts, ";"))
        end
    end
    local map = 7
    for i = 0, Map.GetNumPlots()-1 do
        local plot = Map.GetPlotByIndex(i)
        map = add(add(add(add(map, plot:GetOwner()), plot:GetImprovementType()), plot:GetRouteType()), plot:GetFeatureType())
    end
    rows[#rows+1] = string.format('"map":%d', map)
    return "{" .. table.concat(rows, ",") .. "}"
end
end
"""


def ms():
    return perf_counter() * 1000


class Feed:
    """The server's half of a watching connection."""

    def __init__(self, room, build, seats):
        self.room, self.build, self.seats = room, build, seats
        self.orders, self.expected, self.lock = [], {}, Lock()
        self.stream, self.opening, self.log = None, None, []
        self.matched, self.wrong, self.unknown = 0, [], 0
        self.sequence = self.turn = 0
        self.socket = socket.create_server(("127.0.0.1", 0))
        self.port = self.socket.getsockname()[1]
        Thread(target=self.serve, daemon=True).start()

    def send(self, data):
        try:
            self.stream.write(json.dumps(data, separators=(",", ":")).encode() + b"\n")
            self.stream.flush()
        except (OSError, ValueError, AttributeError):
            self.stream = None

    def push(self, order):
        with self.lock:
            self.orders.append(order)
            self.sequence = order["sequence"]
            self.turn = order["turn"] + order["advance"]
            if self.stream and self.joined:
                self.send(order)

    def serve(self):
        while True:
            channel, _ = self.socket.accept()
            channel.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            Thread(target=self.follow, args=(channel.makefile("rwb"),), daemon=True).start()

    def follow(self, stream):
        self.stream, self.joined = stream, False
        try:
            for line in stream:
                now, req = ms(), json.loads(line)
                op = req["op"]
                self.log.append(op)
                with self.lock:
                    if op == "time":
                        self.send(dict(time=now, seat=WATCHER))
                    elif op == "enter":
                        self.send(self.opening)
                    elif op == "catchup":
                        self.joined = True
                        self.send(dict(coordinator=1, worker=1, turn=self.turn, room=self.room, build=self.build, held=False,
                                       barrier=False, sequence=self.sequence,
                                       orders=[o for o in self.orders if o["sequence"] > req["sequence"]]))
                        Thread(target=self.pulse, args=(stream,), daemon=True).start()
                    elif op == "report":
                        self.check(req["sequence"], req["observed"])
                    elif op == "pulse":
                        self.send(dict(clock=now, sent=req["sent"]))
                    else:
                        raise AssertionError(f"A watching copy sent {req}")
        except (OSError, ValueError) as error:
            print("Watching connection closed", repr(error), flush=True)

    def pulse(self, stream):
        while self.stream is stream:
            with self.lock:
                self.send(dict(roster=[1 << WATCHER | (1 << self.seats) - 1] * 2))
            sleep(3)

    def check(self, sequence, view):
        expected = self.expected.get((sequence, view["seat"]))
        if expected is None:
            self.unknown += 1
        elif expected == view:
            self.matched += 1
        else:
            self.wrong.append((sequence, view["seat"], differences(expected, view)))
            print("DIFFERENT", self.wrong[-1], flush=True)


def differences(a, b, path=""):
    if isinstance(a, dict) and isinstance(b, dict):
        return [d for key in sorted({*a, *b}, key=str) for d in differences(a.get(key), b.get(key), f"{path}.{key}")][:12]
    if isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        return [d for i, (x, y) in enumerate(zip(a, b)) for d in differences(x, y, f"{path}[{i}]")][:12]
    return [] if a == b else [f"{path}: server {str(a)[:160]} copy {str(b)[:160]}"]


class Referee:
    def __init__(self, game, feed):
        self.game, self.feed, self.sequence, self.result = game, feed, 0, None
        self.turn = game.send("state")["turn"]

    def order(self, command, advance=False, before=None, targets=None):
        if command != "duel cancel":
            self.result = self.game.duel_order(command, self.turn, advance)
            words = command.split()
            if words[1] in ("steps", "resume", "disband", "unitmission", "automate", "routeto", "sametype") or hands_over_city(command):
                for _ in range(2000):
                    state = self.game.send("duel state")
                    if state.get("result") or not self.game.send("duel view units busy"):
                        break
                self.result = state.get("result")
            elif words[1] in SETTLE_ACTIONS or changes_augments(command):
                self.result = self.game.send("duel state").get("result")
        self.sequence += 1
        update = dict(sequence=self.sequence, command=command, turn=self.turn, advance=advance, room=self.feed.room)
        if before is not None:
            update["before"] = before
        if targets is not None:
            update["targets"] = targets
        if self.result:
            update["result"] = self.result
        self.turn += advance
        if advance:
            for seat in range(self.feed.seats):
                self.feed.expected[self.sequence, seat] = self.game.send(f"duel view {seat}")
        self.feed.push(update)


choice = Random()
CARDS = range(1, 760)


def journal(path):
    log = sqlite3.connect(f"file:{Path(path).as_posix()}?mode=ro", uri=True)
    opening = log.execute("SELECT seed FROM saved_match").fetchone()[0]
    rows = log.execute("SELECT turn, command, advance, pre_seed, targets FROM orders ORDER BY sequence").fetchall()
    return opening, [(t, c, bool(a), s, json.loads(g) if g else None) for t, c, a, s, g in rows]


def computer(referee, seats, turns, augments):
    """Civ V plays every seat but the first, which founds a city and then only ends its turns."""
    game = referee.game
    for u in game.send("duel view 0")["player"]["units"]:
        if u["type"] == "UNIT_SETTLER":
            yield f"duel found 0 {u['id']} {u['x']} {u['y']}", False
            break
    for seat in range(1, seats):
        yield f"duel regent {seat} {'2 1' if seat == 1 else '1 0'}", False
    for _ in range(turns):
        alive = game.send("duel view alive")
        living = [i for i in range(seats - 1, -1, -1) if alive[i]]
        for i in range(augments):
            seat = choice.choice(living)
            held = game.send(f"duel view granted {seat}")
            if held and i % 4 == 3:
                yield f"duel regent {seat} 4 {choice.choice(held) * 10}", False
            else:
                yield f"duel regent {seat} 3 {choice.choice(CARDS) * 10 + choice.randint(1, 8)}", False
        for seat in living:
            yield f"duel complete {seat}", seat == living[-1]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--stage", type=Path, required=True)
    parser.add_argument("--opening", type=Path)
    parser.add_argument("--journal", type=Path)
    parser.add_argument("--turns", type=int, default=30)
    parser.add_argument("--join", type=int, default=2, help="turn changes before the copy is started")
    parser.add_argument("--augments", type=int, default=0, help="changes by the administrator each turn")
    parser.add_argument("--seed", type=int, default=2026, help="of the random augments")
    parser.add_argument("--limit", type=float, default=600)
    args = parser.parse_args()
    began = monotonic()
    choice.seed(args.seed)
    stage = args.stage.resolve()
    run = Path(tempfile.mkdtemp(prefix="watch-", dir=stage))
    print(run, flush=True)
    write = peer.write_script

    def script(folder, scenario):
        write(folder, scenario)
        with (folder / "peer.lua").open("ab") as lua:
            lua.write(WORLD.encode())
    peer.write_script = script

    if args.journal:
        opening, recorded = journal(args.journal)
        (run / "opening.Civ5Save").write_bytes(opening)
        save = run / "opening.Civ5Save"
    else:
        save = args.opening.resolve()
    room = uuid4().hex
    with ExitStack() as stack:
        env = dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server", CHM_TEST_ROOM=room)
        game = stack.enter_context(Peer(stage.parent, DLL, run / "server", save, env, "duel"))
        state = game.send("state")
        seats = len(game.send("duel view alive"))
        feed = Feed(room, state["build"], seats)
        referee = Referee(game, feed)
        os.environ[f"CHM_TEST_LOCAL_PORT_{WATCHER}"] = str(feed.port)
        args.host, args.unit = "127.0.0.1", "local"
        copy = link = None
        changes, worlds, slow, given, refused = 0, 0, 0, 0, 0

        def agree():
            nonlocal worlds
            deadline = monotonic() + 90
            while True:
                event = link.event(90)
                if event.get("settled") == referee.sequence and ("watched" in event or "finished" in event):
                    break
                assert monotonic() < deadline and "reload" not in event, event
            mine, theirs = game.send("duel view world"), copy.send("duel view world")
            assert mine == theirs, differences(mine, theirs)
            worlds += 1

        if args.journal:
            source = recorded
        else:
            source = ((None, command, advance, None, None) for command, advance in computer(referee, seats, args.turns, args.augments))
        for turn, command, advance, before, targets in source:
            if turn is not None and turn != referee.turn:
                raise AssertionError(f"The journal has turn {turn}, the game {referee.turn}")
            try:
                referee.order(command, advance, before, targets)
            except RuntimeError as error:
                if not args.augments or not changes_augments(command) or not str(error).startswith("Refused"):
                    raise
                refused += 1  # The player already has it or can't.
                continue
            given += changes_augments(command)
            if not advance:
                continue
            changes += 1
            if copy:
                start = monotonic()
                agree()
                slow = max(slow, monotonic() - start)
                if referee.result:
                    break
                assert not feed.wrong, feed.wrong[:2]
            elif changes >= args.join and not referee.result:
                start = monotonic()
                # The save the match server makes for itself every ten turns.
                data = b"".join(watch_save(game.send("save").read_bytes(), room))
                spent = monotonic() - start
                feed.opening = dict(room=room, build=state["build"], sequence=referee.sequence, turn=referee.turn, seats=seats,
                                    completed=0, held=False, seed=0, save=b64encode(data).decode())
                (run / "net").mkdir()
                link = stack.enter_context(Network(args, stage, run / "net", WATCHER, True))
                info = link.event()
                assert info["seat"] == WATCHER and info["next"] == referee.sequence + 1, info
                copy = stack.enter_context(Peer(stage.parent, DLL, run / "copy", run / "net/Match.Civ5Save",
                                                dict(CHM_TEST_LIVE_FRAMES="1"), "duel"))
                link.bind(copy)
                # The test host runs frames of its own from its first command on.
                assert copy.send("duel view setup")["player"] == 21
                try:
                    event = link.event(25)
                except Empty:
                    print(copy.send("duel view setup"), copy.send("duel view sight"), feed.log, flush=True)
                    raise
                assert event.get("joined") == referee.sequence, event
                sight = copy.send("duel view sight")
                assert sight["observer"] and sight["civ"] >= 0 and sight["seen"] == sight["plots"], sight
                assert sight["initialLand"] == sight["land"] > 0, sight
                print("Turn", referee.turn, "the copy joined after", round(monotonic() - start, 1), "s. The save took",
                      round(spent * 1000), "ms,", len(data) // 1024, "KiB.", sight, flush=True)
                agree()
            if monotonic() - began > args.limit:
                print("Time limit", flush=True)
                break
        strength = {k: v.count("u,") for k, v in game.send("duel view world").items() if k != "map"}
        print(f"Turn {referee.turn}, {referee.sequence} orders, {changes} turn changes. {worlds} worlds and {feed.matched} views equal, "
              f"{len(feed.wrong)} different, {feed.unknown} not compared. Slowest turn {slow:.1f} s. "
              f"Result {referee.result}. Units {strength}", flush=True)
        if args.augments:
            print("Augments changed:", given, "refused:", refused, flush=True)
        assert copy and not feed.wrong and worlds and feed.matched >= worlds * 2


if __name__ == "__main__":
    sys.exit(main())
