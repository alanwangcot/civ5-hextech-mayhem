"""One private match. Every player has their own assigned seat."""
import asyncio
from base64 import b64encode
from contextlib import ExitStack
import json
import os
from pathlib import Path
from random import Random
import shutil
import socket
import sqlite3
import tempfile
from threading import Thread
from time import perf_counter, sleep
from uuid import uuid4

import fields
from peer import Peer, write_script
from windows import HALF, TARGET, WINDOW, admit, midpoint, order

STAGE = Path(__file__).resolve().parent

# Each line names a DLL tag, a journal action, its Lua handler and the
# integer arguments in SDK order. The connection always supplies the seat.
CHOICE_FIELDS = {action: names for _, action, _, *names in
                 (line.split() for line in (STAGE / "choice_fields.txt").read_text(encoding="ascii").splitlines())}
# Card targets/options are signed. -1 also means changing a trade route's
# home or expending a person without selecting a technology or trade target.
MINIMUM = {("use", "card"): 1, ("use", "target"): -2147483648, ("use", "option"): -2147483648,
           ("workmove", "left"): -1, ("workmove", "right"): -1,  # Empty Great Work slot
           ("workoffer", "work"): -1, ("workoffer", "previous"): -1,
           ("traderoute", "kind"): -1, ("expend", "item"): -1,
           ("unitmission", "target"): -1,  # An action on the unit's own tile
           ("queuemove", "count"): -1}  # Replaces the queue

# Only these requests take part in a shared time window before validation.
CONTEST_FIELDS = {
    # A pick can award a unique wonder. Activated cards can claim the
    # same tile or belief as a stock action. Only the SDK needs to know which.
    "pick": ("round", "slot", "revision"), "use": CHOICE_FIELDS["use"],
    "pantheon": ("item",), "reformation": ("item",), "ideology": ("item",),
    "plot": ("city", "x", "y", "cost"), "proposal": ("league", "repeal", "item"),
    "religion": ("religion", "tile", "first", "last"), "enhance": ("religion", "tile", "first", "last"),
    "spread": ("unit", "origin", "target"), "purge": ("unit", "origin", "target"),
    "spaceship": ("unit", "tile", "project", "previous"),
}
# Apply these through the SDK before recording them. Other player orders
# have a separate validation, turn barrier or draft step.
DIRECT_ACTIONS = CHOICE_FIELDS.keys() | (CONTEST_FIELDS.keys() - {"pick"}) | {
    "queue", "citizen", "purchase", "capture", "rename", "spy", "policy", "greatperson", "ballot", "prophet",
    "deal", "build", "pillage", "stance", "wake",
}
DEAL_KINDS = ("offer", "accept", "decline", "withdraw", "counter")
CITY = 4  # In the SDK's list of things to trade
SEAT_ACTIONS = DIRECT_ACTIONS | {"produce", "found", "research", "skip", "complete", "resume"}
PLAYER_ACTIONS = SEAT_ACTIONS | {"pick", "reroll", "reopen"}
# Civ V sends these itself. They never take back a player's End Turn.
OWN_STEPS = {"complete", "resume"}
NAME_LIMITS = {"city": 15, "unit": 15, "congress": 48}  # Characters, as in both skins
RELIGION_NAME = 16
# These orders name another player.
RIVALS = {"steal": "target", "workswap": "partner", "denounce": "other"}
# Delayed deaths and movement must settle on the same frame after a restart.
SETTLE_ACTIONS = {"race", "build", "pillage", "goody", "returncivilian", "archaeology", "upgrade", "traderoute", "rebase", "draft",
                  "expend", "spaceship", "prophet", "spread", "purge", "buyout", "deal", "unitpresent", "use"}
# Chat for no single player. A seat number is a private message, and the number after
# the last possible seat is the administrator who watches (WATCHER in match_watch.py).
EVERYONE, OWN_SIDE, ADMINISTRATOR = -1, -2, 8
# From this kind on, the server's own order for a seat changes its augments (Regency.h).
GRANT = 3
# A player's game loads the server's state this often within this time. Then it is left out.
RESCUES, RESCUE_TIME = 4, 600_000


def valid_choice_fields(req, names):
    return all(type(req.get(k)) is int and MINIMUM.get((req["action"], k), 0) <= req[k] <= 2147483647
               for k in names)


def hands_over_city(command):
    # A liberated or traded city can complete domination or cost a player
    # their only city.
    words = command.split()
    return words[-1] == "liberate" or (words[1:4:2] == ["deal", "accept"] and any(int(n) >> 2 == CITY for n in words[5::4]))


def changes_augments(command):
    words = command.split()
    return words[1] == "regent" and int(words[3]) >= GRANT


def spoken(text):
    """A chat line as every game shows it, or None. As in the room before the match."""
    if isinstance(text, str):
        # A Chinese keyboard types wide spaces.
        text = "".join(c for c in " ".join(text.split()) if c.isprintable())
        return text if 0 < len(text) <= 255 else None


def ms():
    # Python 3.12's Windows monotonic clock can tick only every 15.625 ms.
    return perf_counter() * 1000


def send(stream, data):
    stream.write(json.dumps(data, separators=(",", ":")).encode() + b"\n")


def gaps(expected, actual, path=""):
    """Every value that differs: where, on the server, in the player's game."""
    if isinstance(expected, dict) and isinstance(actual, dict):
        pairs = [(key, expected.get(key), actual.get(key)) for key in sorted({*expected, *actual})]
    elif isinstance(expected, list) and isinstance(actual, list) and len(expected) == len(actual):
        pairs = [(i, *pair) for i, pair in enumerate(zip(expected, actual))]
    else:
        return [] if expected == actual else [(path[1:], expected, actual)]
    return [gap for key, a, b in pairs for gap in gaps(a, b, f"{path}.{key}")]


def city_progress(actual, expected):
    # Advancing an order would change the object being repaired. Require
    # the complete queue and every other city value to match first.
    field = "production100"
    if not actual or not expected or dict(actual, production100=expected[field]) != expected:
        return None
    # A unit or building always leaves the other ID at -1. For a project
    # both slots are free, so bind the grant to its ID and the queue length.
    order = ([expected["project"], expected["queue"]] if "project" in expected
             else [expected["unit"], expected["building"]])
    limit = expected["needed"] * 100
    if (expected["queue"] < 1 or max(order) < 0
            or type(actual.get(field)) is not int or not 0 <= actual[field] < limit
            or not 0 <= expected[field] < limit or expected.get("capture") or expected.get("puppet")
            or expected.get("razing")):
        return None
    return [expected["turn"], expected["owner"], expected["id"], *order, actual[field], expected[field]]


def exhausted_step(log, turn, unit, arrivals=None):
    # Only the most recent accepted step for this unit can establish a
    # terrain charge. Check its endpoint against the current SDK view.
    if log is None:
        return False
    rows = log.execute("SELECT sequence, command FROM orders WHERE turn=? AND "
                       "(command LIKE 'duel steps %' OR command LIKE 'duel resume %') ORDER BY sequence DESC", (turn,))
    for sequence, command in rows:
        fields = list(map(int, command.split()[3:]))
        if command.startswith("duel resume "):
            if fields[:2] == [unit["owner"], unit["id"]]:
                return arrivals is not None and arrivals.get(sequence) == (
                    unit["type"], unit["x"], unit["y"], unit["moves"])
            continue
        for i in range(0, len(fields), 11):
            owner, uid, mission, _, _, x, y, left, start_x, start_y, budget = fields[i:i+11]
            if owner == unit["owner"] and uid == unit["id"]:
                # A unit can have more than its maximum left, as when a golden age has just ended.
                return (mission == 0 and budget > 0 and (start_x, start_y) != (x, y)
                        and (x, y, left) == (unit["x"], unit["y"], unit["moves"]))
    return False


def whole_game(match, seat, seen, own):
    """Log it when a player's copy leaves the server's game, even where that player's view looks the same."""
    if seen is None or own is None:
        return
    apart = match.__dict__.setdefault("apart", {})
    parts = [name for name, a, b in zip(("map", "units", "cities", "players"), seen, own) if a != b]
    if parts != apart.get(seat, []):
        apart[seat] = parts
        found = "differs from the server in: " + ", ".join(parts) if parts else "agrees with the server again"
        print(f"Seat {seat}'s whole game {found} (turn {match.turn}, order {match.sequence})", flush=True)


def local_differences(seat, turn, actual, expected, hosted, log=None, arrivals=None):
    # Validate the entire report before granting even the first write.
    # A different unit, tile, reward, research choice or queue stops the repair.
    changes = []
    player = actual["player"]
    if actual.get("gold100") != expected["gold100"]:
        observed, balance = actual.get("gold100"), expected["gold100"]
        if (not hosted or type(observed) is not int or not 0 <= observed <= 2147483647
                or balance < 0 or player.get("gold") != observed // 100):
            return None
        changes.append(("treasury", [turn, seat, 0, 0, 0, observed, balance]))
        player = dict(player, gold=balance // 100)

    # Correct only a lost balance or the same missing/duplicate income in
    # both counters. Validate policy IDs, branches, free choices and religious
    # state with the rest of the report before releasing even the first grant.
    for field, threshold in (("culture", "policyCost"), ("faith", "faithThreshold")):
        observed, wanted = actual.get(field), expected.get(field)
        if observed == wanted:
            continue
        key = field + "Earned"
        if not hosted or key not in expected or threshold not in expected:
            return None
        seen, total, limit = actual.get(key), expected[key], expected[threshold]
        if (type(observed) is not int or type(seen) is not int
                or not 0 <= observed <= seen <= 2147483647 or not 0 <= wanted <= total
                or limit < 0 or (observed >= limit) != (wanted >= limit)
                or field == "culture" and min(seen, total) < expected["previousCulture"]):
            return None
        lost = observed < wanted and seen == total
        if not lost and seen - observed != total - wanted:
            return None
        changes.append((field, [turn, seat, seen, total, limit, observed, wanted]))
        actual = dict(actual, **{field: wanted, key: total})

    # The server builds this list using this seat's sight. A missing unit,
    # changed owner, new position, type, camp or HP limit rules out a grant.
    hostiles = expected["player"]["hostiles"]
    visible = player.get("hostiles")
    if not isinstance(visible, dict) or visible.keys() != hostiles.keys():
        return None
    for key, enemy in hostiles.items():
        seen = visible[key]
        if seen == enemy:
            continue
        if (not isinstance(seen, list) or len(seen) != len(enemy) or seen[:3] != enemy[:3]
                or seen[4:] != enemy[4:] or type(seen[3]) is not int
                or not 0 < seen[3] <= enemy[5] or not 0 < enemy[3] <= enemy[5]):
            return None
        owner, uid = map(int, key.split("-"))
        changes.append(("opponent", [turn, owner, uid, enemy[1], enemy[2], seen[3], enemy[3]]))
    player = dict(player, hostiles=hostiles)
    units = expected["player"]["units"]
    if len(player["units"]) != len(units) or dict(player, units=units) != expected["player"]:
        return None
    for seen, unit in zip(player["units"], units):
        if seen == unit:
            continue
        if seen.get("xp") != unit.get("xp"):
            # Require the same promotion IDs, attack availability and General /
            # Admiral progress in the report. Never grant or consume a level.
            training = expected.get("training", {}).get(str(unit["id"]))
            observed, wanted = seen.get("xp"), unit["xp"]
            if (not hosted or not training or training["ready"] or training["level"] < 1
                    or type(observed) is not int or not 0 <= observed < training["needed"]
                    or not 0 <= wanted < training["needed"]):
                return None
            changes.append(("experience", [turn, seat, unit["id"], training["level"], training["needed"],
                                           observed, wanted]))
            seen = dict(seen, xp=wanted)
        if (unit["owner"] != seat or unit.get("busy") or not 0 < unit["hp"] <= unit["maxHp"]
                or dict(seen, moves=unit["moves"], hp=unit["hp"]) != unit):
            return None
        target = [turn, seat, unit["id"], unit["x"], unit["y"]]
        for field, low, high in (("moves", 0, max(unit["maxMoves"], unit["moves"])), ("hp", 1, unit["maxHp"])):
            observed, wanted = seen.get(field), unit[field]
            if observed != wanted:
                if type(observed) is not int:
                    return None
                if field == "moves" and min(observed, wanted) < 0:
                    if (not hosted or not player["active"] or max(observed, wanted) > 0
                            or not exhausted_step(log, turn, unit, arrivals)):
                        return None
                elif not low <= observed <= high or not low <= wanted <= high:
                    return None
                changes.append((field, target + [observed, wanted]))

    if actual.get("enemyCities") != expected.get("enemyCities"):
        visible = actual.get("enemyCities")
        targets = expected.get("enemyCities")
        if not targets or not isinstance(visible, dict) or visible.keys() != targets.keys():
            return None
        for key, city in targets.items():
            seen = visible[key]
            if seen == city:
                continue
            x, y, hp, maximum = city
            if (not isinstance(seen, list) or len(seen) != 4 or seen[:2] != [x, y] or seen[3] != maximum
                    or type(seen[2]) is not int or not 0 < seen[2] <= maximum or not 0 < hp <= maximum):
                return None
            owner, city_id = map(int, key.split("-"))
            changes.append(("cityHp", [turn, owner, city_id, x, y, seen[2], hp]))
        actual = dict(actual, enemyCities=targets)

    queued = expected["researchQueue"]
    if actual.get("researchQueue") != queued:
        seen = actual.get("researchQueue")
        if (not queued or not isinstance(seen, list) or not seen or seen[1:] != queued[1:]
                or not isinstance(seen[0], list) or len(seen[0]) != 2 or expected["freeTechs"]):
            return None
        tech, wanted = queued[0]
        observed, cost, overflow = seen[0][1], expected["cost100"], expected["overflow100"]
        # The player display adds whole overflow beakers. Only the stored
        # hundredths of the same unfinished technology may change.
        if (seen[0][0] != tech or type(observed) is not int or not 0 <= observed < cost
                or not 0 <= wanted < cost or actual.get("progress") != observed // 100 + overflow // 100):
            return None
        changes.append(("research", [turn, seat, tech, cost, overflow, observed, wanted]))
        actual = dict(actual, researchQueue=queued, progress=expected["progress"])

    local = [actual["city"], *actual["otherCities"]]
    cities = [expected["city"], *expected["otherCities"]]
    if (len(local) != len(cities) or dict(actual, player=expected["player"], gold100=expected["gold100"],
                                         city=expected["city"], otherCities=expected["otherCities"]) != expected):
        return None
    for seen, city in zip(local, cities):
        if seen == city:
            continue
        if (not city or not seen or city["owner"] != seat or city["capture"] or city["razing"]):
            return None
        if seen.get("hp") != city["hp"]:
            hp = seen.get("hp")
            if type(hp) is not int or not 0 < hp <= city["maxHp"] or not 0 < city["hp"] <= city["maxHp"]:
                return None
            changes.append(("cityHp", [turn, seat, city["id"], city["x"], city["y"], hp, city["hp"]]))
            seen = dict(seen, hp=city["hp"])
        if seen.get("food100") != city["food100"]:
            food, limit = seen.get("food100"), city["growth"] * 100
            if (type(food) is not int or not 0 <= food < limit or not 0 <= city["food100"] < limit
                    or city["resistance"]):
                return None
            changes.append(("food", [turn, seat, city["id"], city["population"], city["growth"], food, city["food100"]]))
            seen = dict(seen, food100=city["food100"])
        if seen != city:
            progress = city_progress(seen, city)
            if progress is None:
                return None
            changes.append(("city", progress))
    return changes


HANGS = 120  # Seconds. A whole turn of the computer players takes a few.


class WineGame(Peer):
    asked = None  # Since when it has been working on a request
    busy = 0  # Milliseconds spent on all requests, also by a copy that this one replaced

    def _request(self, text):
        self.asked = perf_counter()
        try:
            return super()._request(text)
        finally:
            WineGame.busy += 1000 * (perf_counter() - self.asked)
            self.asked = None

    def watch(self):
        """A game core that hangs would stop everyone for good. Without it, the match restarts from the journal."""
        while self.p.poll() is None:
            sleep(5)
            asked = self.asked
            if asked is not None and perf_counter() - asked > HANGS:
                print(f"Dedicated worker {self.p.pid} hangs, stopping it", flush=True)
                self.p.kill()

    def __init__(self, run, scenario, save, settings):
        from wine_worker import command

        self.run = run
        write_script(run, scenario)
        env = dict(os.environ, CHM_TEST_PEER="1", CHM_TEST_MP="1", **settings)
        if view := os.getenv("CHM_MATCH_VIEW"):
            import live_view
            with (run / "peer.lua").open("a", encoding="utf-8") as lua:
                lua.write(live_view.script())
            env["CHM_SPECTATOR_FEED"] = f"Z:{view}"
        if scenario == "sp_roundtrip":
            env.pop("CHM_TEST_MP")
            env.pop("CHM_TEST_SEAT", None)
        self._launch(command(STAGE, run, save), env)
        Thread(target=self.watch, daemon=True).start()


class Match:
    watching = None  # The administrator's games without a seat, see match_watch.py
    # What the game core is working on, until the journal has it. Orders it failed on.
    deciding, refused = None, frozenset()

    def __init__(self, launch_game=WineGame, seed=Path(os.getenv("CHM_MATCH_OPENING") or STAGE / "Probe.Civ5Save")):
        self.launch_game = launch_game
        # By seat: the last differences that nothing corrects, the recent rescues
        self.strange, self.rescues = {}, {}
        self.seed = seed
        # A dedicated match is provisioned once by its supervisor. Every
        # seat carries the same player privileges, even before anyone joins.
        self.hosted = os.getenv("CHM_TEST_ROOM") or None
        self.seats = 2  # Until a game is loaded
        self.clients = {}
        self.watchers = set()
        self.pulse = None
        # By seat: presence updates still without an answer, and the last round trip in ms
        self.asked, self.pings = {}, {}
        self.joined = set()
        self.resources = ExitStack()
        self.result = None
        self.window = None
        self.contested = {}
        self.game = None
        self.scenario = None
        self.stall_handshake = False
        self.sequence = 0
        runtime = Path(os.environ["RUNTIME_DIRECTORY"])
        self.storage = Path(os.getenv("CHM_MATCH_DATA") or runtime)
        self.retained = self.storage != runtime
        self.saved_build = None
        self.log = sqlite3.connect(self.storage / "duel.sqlite")
        if self.retained:
            self.log.execute("CREATE TABLE IF NOT EXISTS saved_match (room TEXT, build TEXT, seed BLOB)")
            saved = self.log.execute("SELECT room, build, seed FROM saved_match").fetchone()
            if saved:
                room, self.saved_build, opening = saved
                if self.hosted and self.hosted != room:
                    raise RuntimeError("A different match already owns this saved game")
                self.hosted = room
                # Keep the original map even if the operator stages a new opening.
                self.seed = runtime / "opening.Civ5Save"
                self.seed.write_bytes(opening)
            elif not self.hosted:
                self.hosted = uuid4().hex
        self.log.execute("CREATE TABLE IF NOT EXISTS orders "
                         "(sequence INTEGER PRIMARY KEY, turn INTEGER, command TEXT, advance INTEGER, room TEXT, pre_seed INTEGER, targets TEXT, waiting TEXT)")
        self.log.execute("CREATE TABLE IF NOT EXISTS checkpoint "
                         "(sequence INTEGER PRIMARY KEY, turn INTEGER, build TEXT, save BLOB)")
        self.log.execute("CREATE TABLE IF NOT EXISTS elimination (sequence INTEGER, seat INTEGER PRIMARY KEY)")
        self.log.execute("CREATE TABLE IF NOT EXISTS pending_completion (turn INTEGER PRIMARY KEY, seat INTEGER)")
        self.log.execute("CREATE TABLE IF NOT EXISTS pending_window "
                         "(sequence INTEGER PRIMARY KEY, turn INTEGER, room TEXT)")
        self.log.execute("CREATE TABLE IF NOT EXISTS failed_order (turn INTEGER, command TEXT)")
        self.rules = None
        if settings := os.getenv("CHM_MATCH_RULES"):
            from match_rules import MatchRules
            self.rules = MatchRules(self, json.loads(settings))

    send, spoken = staticmethod(send), staticmethod(spoken)

    def clear_match(self):
        with self.log:
            self.log.execute("DELETE FROM checkpoint")
            self.log.execute("DELETE FROM orders")
            self.log.execute("DELETE FROM elimination")
            self.log.execute("DELETE FROM pending_completion")
            self.log.execute("DELETE FROM pending_window")

    def check_worker(self):
        if self.hosted and self.game and self.game.p.poll() is not None:
            # Drop both streams. The supervisor will replay committed orders,
            # including any that never reached a player.
            print(f"Dedicated worker {self.game.p.pid} exited with {self.game.p.returncode}", flush=True)
            self.undo("the game core stopped")
            os._exit(70)

    def undo(self, error):
        """The game core may have stopped halfway through an order, or can't record what it did.
        Start it again from the journal, without that order, and refuse the order from then on."""
        if not self.hosted or not self.deciding:
            return
        print(f"Undone on turn {self.turn}: {', '.join(self.deciding)}: {error}", flush=True)
        try:
            with self.log:
                self.log.executemany("INSERT INTO failed_order VALUES (?, ?)", [(self.turn, c) for c in self.deciding])
        except sqlite3.Error as problem:
            print(f"Could not note it: {problem}", flush=True)
        os._exit(70)

    def watch_worker(self):
        if self.hosted:
            self.check_worker()
            asyncio.get_running_loop().call_later(1, self.watch_worker)
            if self.rules and not hasattr(self.rules, "task"):
                self.rules.start()

    def history(self, sequence):
        rows = self.log.execute("SELECT sequence, turn, command, advance, room, pre_seed, targets, waiting FROM orders "
                                "WHERE sequence > ? ORDER BY sequence", (sequence,))
        result = []
        for s, t, c, a, r, seed, targets, waiting in rows:
            entry = dict(sequence=s, turn=t, command=c, advance=bool(a), room=r)
            if seed is not None:
                entry["before"] = seed
            if targets is not None:
                entry["targets"] = json.loads(targets)
            if waiting is not None:
                entry["waiting"] = json.loads(waiting)
            if lost := self.lost_at(s):
                entry["eliminated"] = lost
            if self.result and s == self.sequence:
                entry["result"] = self.result
            result.append(entry)
        return result

    def seat_save(self, seat, request):
        # A fresh local game starts at the most recent settled opening.
        # Normal reconnects keep their existing game and never request a save.
        if (self.scenario != "duel" or not self.game or seat in self.joined or
                request["room"] != self.room or request["build"] != self.build):
            return dict(incompatible=True)
        checkpoint = self.log.execute("SELECT sequence, turn, build, save FROM checkpoint").fetchone()
        if checkpoint:
            sequence, turn, build, data = checkpoint
            if build != self.build:
                return dict(incompatible=True)
        else:
            first = self.log.execute("SELECT sequence FROM orders ORDER BY sequence LIMIT 1").fetchone()
            sequence, turn, data = first[0] - 1 if first else self.sequence, 0, self.seed.read_bytes()
        return dict(room=self.room, build=self.build, sequence=sequence, turn=turn, seats=self.seats,
                    save=b64encode(data).decode("ascii"))

    def local_load(self, seat, build):
        # This is an initial load for a fresh process. A network interruption
        # in a running game resumes the journal without serializing the map.
        if self.result or self.rules and self.rules.over:
            return dict(incompatible=True, result=self.result or dict(team=-1, victory=-1))
        if seat not in self.living or self.rules and seat in self.rules.shut:
            return dict(incompatible=True, eliminated=True)
        if seat in self.joined or build != self.build:
            return dict(incompatible=True)
        state = self.game.send("seat save")
        if state["turn"] != self.turn:
            raise RuntimeError("Game advanced during seat assignment")
        data = (self.game.run / "saves/Client.Civ5Save").read_bytes()
        # A held click restores every other slot as closed. If this player's
        # End Turn was already recorded before the loss, restore that instead.
        held = self.held == seat and seat not in self.completed
        closed = set(range(self.seats)) - {seat} if held else self.completed & self.living
        completed = sum(1 << i for i in closed)
        if self.rules:
            self.rules.loads(seat)
        return dict(room=self.room, build=self.build, sequence=self.sequence, turn=self.turn,
                    seats=self.seats, completed=completed, held=held, seed=state["seed"], save=b64encode(data).decode("ascii"))

    def check_elimination(self, sequence):
        # With a delayed first settlement a player can lose their last unit
        # before the SDK is allowed to award any victory. A disconnected
        # player still counts. Only the game core can close a seat.
        if not self.hosted:
            return
        alive = self.game.send("duel view alive")
        if any(alive):
            for seat in [i for i in self.living if not alive[i]]:
                self.lost[seat] = sequence
                self.living.remove(seat)

    def lost_at(self, sequence):
        return sorted(seat for seat, at in self.lost.items() if at == sequence)

    def settle_movement(self):
        # The headless SDK only updates on request. A multi-hex move can
        # leave a mission timer running after the unit reaches its tile.
        # Finish the same updates on a live order and on journal recovery.
        for _ in range(2000):
            state = self.game.send("duel state")
            if state.get("result") or not self.game.send("duel view units busy"):
                if not state.get("result") and not all(state["active"][i] for i in self.living):
                    self.check_elimination(self.sequence + 1)
                return state.get("result")
        raise RuntimeError(f"Unit movement stalled on turn {self.turn}")

    def recover(self):
        self.repeat_journal()
        self.refuse_failed()

    def refuse_failed(self):
        # The same order for the rest of its turn, and for good once it has failed again.
        self.refused = {command for command, in self.log.execute(
            "SELECT command FROM failed_order GROUP BY command HAVING MAX(turn) = ? OR COUNT(*) > 1", (self.turn,))}

    def repeat_journal(self):
        # A client may already be holding its selection even if the coordinator
        # never committed a decision. Consume that sequence once without a draw.
        with self.log:
            self.log.execute("INSERT INTO orders SELECT sequence, turn, 'duel cancel', 0, room, NULL, NULL, NULL FROM pending_window")
            self.log.execute("DELETE FROM pending_window")
        if not self.log.execute("SELECT 1 FROM orders LIMIT 1").fetchone():
            if self.hosted:
                self.start("duel")
                if self.watching:
                    self.watching.opened()
                if self.retained and self.saved_build is None:
                    with self.log:
                        self.log.execute("INSERT INTO saved_match VALUES (?, ?, ?)",
                                         (self.room, self.build, self.seed.read_bytes()))
                print(f"Dedicated game ready, worker {self.game.p.pid}, no seats connected", flush=True)
            return
        started = ms()
        self.start("duel", restoring=True)
        if self.watching:
            self.watching.opened()
        orders = self.history(self.sequence)
        self.recovery = dict(turn=self.turn, sequence=self.sequence, replayed=len(orders))
        for order in orders:
            if order["command"] != "duel cancel":
                try:
                    self.result = self.game.duel_order(order["command"], order["turn"], order["advance"])
                except RuntimeError as error:
                    if order["advance"] or self.game.p.poll() is not None:
                        raise
                    # Go on without it rather than lose the match. A player's
                    # game that differs afterwards has to load the match again.
                    print(f"Order {order['sequence']} could not be repeated, {order['command']}: {error}", flush=True)
            if (order["command"].startswith(("duel steps ", "duel resume ", "duel disband ", "duel unitmission ", "duel automate ",
                                             "duel routeto ", "duel sametype "))
                    or hands_over_city(order["command"])):
                self.result = self.settle_movement()
            elif order["command"].split(" ", 2)[1] in SETTLE_ACTIONS or changes_augments(order["command"]):
                # Match the live referee's next SDK update, so movement and
                # delayed removals finish before the next decision.
                self.result = self.game.send("duel state").get("result")
            if order["advance"] and not self.result:
                self.check_elimination(order["sequence"])
            self.progress(order)
            if self.watching:
                self.watching.order(order)
        # Only the request survives. Fresh reports from every client are still required.
        held = self.log.execute("SELECT seat FROM pending_completion WHERE turn=?", (self.turn,)).fetchone()
        if held:
            self.held = held[0]
        self.recovery["elapsed_ms"] = ms() - started
        self.stall_handshake = os.getenv("CHM_TEST_STALL") == "1"
        print(f"Recovered to turn {self.turn} from {self.recovery}", flush=True)

    def progress(self, order):
        self.sequence = order["sequence"]
        self.verified.clear()
        if order["advance"]:
            self.turn += 1
            self.completed.clear()
            self.arrivals.clear()
            self.held = None
            self.prepared = False
            self.ready_at.clear()
            self.open_at = None
            if self.refused:
                self.refuse_failed()
            if self.rules:
                self.rules.advanced()
        elif self.lost_at(self.sequence) and self.living <= self.completed:
            # The last attacker may die after everyone else ended their turn.
            # The elimination receipt itself persists this new barrier on replay.
            self.held = min(self.living)
        elif order["command"] in ("duel prepare", "duel prepare manual"):
            self.prepared = True
        elif self.hosted and order["command"].startswith("duel resume "):
            # The journal names the next goal. The unit can stop short of it or
            # go on to a queued leg. Record what the SDK actually reached after
            # settling, both on the live turn and on replay.
            owner, uid, _, y = map(int, order["command"].split()[3:7])
            if y >= 0:  # A resumed excavation carries a build ID and -1.
                for unit in self.game.send(f"duel view {owner}")["player"]["units"]:
                    if (unit["id"] == uid and unit["owner"] == owner and not unit.get("busy")
                            and unit["moves"] <= 0):
                        self.arrivals[self.sequence] = (unit["type"], unit["x"], unit["y"], unit["moves"])
                        break
        elif order["command"].startswith("duel complete "):
            self.completed.add(int(order["command"].split()[-1]))
        elif order["command"].startswith("duel reopen "):
            self.completed.discard(int(order["command"].split()[-1]))
        elif order["command"].startswith("duel encounter "):
            self.opening = order["command"].split()[-1]
            # Full-health archers issue normal orders, without a single-winner race.
            self.judged = self.opening == "exchange"
        elif order["command"].startswith("duel race "):
            self.judged = True

    def start(self, scenario, restoring=False):
        if self.window is not None or scenario not in (
                "ranged", "ruin", "city", "move", "draft", "duel", "damage", "march", "sp_roundtrip"):
            raise ValueError("Invalid case")
        self.resources.close()
        self.recovery = None
        if not restoring:
            self.clear_match()
        run = Path(self.resources.enter_context(tempfile.TemporaryDirectory()))
        self.scenario = scenario
        self.step_units = {}
        self.joined.clear()
        self.expected = None
        settings = {}
        if scenario == "move":
            # Capture the real DLL's reference packet in the worker's private loopback namespace.
            self.endpoint = self.resources.enter_context(socket.socket(socket.AF_INET, socket.SOCK_DGRAM))
            self.endpoint.bind(("127.0.0.1", 0))
            self.endpoint.settimeout(2)
            settings.update(CHM_PROBE_ROLE="source", CHM_PROBE_PORT=str(self.endpoint.getsockname()[1]))
        if scenario in ("duel", "damage", "march"):
            settings.update(CHM_TEST_SEAT="server")
        if scenario == "duel" and self.hosted:
            settings.update(CHM_TEST_ROOM=self.hosted)
        script = scenario if scenario in ("ruin", "ranged", "city", "duel", "damage", "march", "sp_roundtrip") else None
        self.process = self.resources.enter_context(ExitStack())
        save = self.seed
        checkpoint = self.log.execute("SELECT sequence, turn, build, save FROM checkpoint").fetchone() if restoring else None
        if checkpoint:
            self.sequence, saved_turn, saved_build, data = checkpoint
            save = run / "recovery.Civ5Save"
            save.write_bytes(data)
        self.game = self.process.enter_context(self.launch_game(run, script, save, settings))
        baseline = self.game.send("state")
        if scenario == "sp_roundtrip":
            from sp_roundtrip import Referee
            if baseline["net"] or not baseline["build"].endswith("-sp-smoke"):
                raise ValueError("Expected the private single-player build")
            self.single = self.process.enter_context(Referee(self.game))
            return self.single.view()
        if scenario == "duel":
            self.turn = baseline["turn"]
            self.build = baseline["build"]
            if self.saved_build is not None and self.saved_build != self.build:
                raise RuntimeError("Restore the gameplay build used by this saved match")
            if checkpoint and (self.turn != saved_turn or self.build != saved_build):
                raise RuntimeError("Checkpoint belongs to a different turn or gameplay build")
            self.room = (self.log.execute("SELECT room FROM orders LIMIT 1").fetchone()[0]
                         if restoring else self.hosted or uuid4().hex)
            if self.hosted and self.hosted != self.room:
                raise RuntimeError("The journal belongs to another dedicated match")
            self.result = None
            self.completed = set()
            self.arrivals = {}
            alive = self.game.send("duel view alive")
            self.seats = len(alive)
            self.living = set(range(self.seats))
            self.lost = {}
            if checkpoint and self.hosted:
                # A checkpoint includes defeated players. Preserve the original
                # receipts for any client catching up from before those losses.
                self.lost = dict(self.log.execute("SELECT seat, sequence FROM elimination WHERE sequence <= ?",
                                                  (self.sequence,)))
                self.living -= self.lost.keys()
                if self.living != {i for i in range(self.seats) if alive[i]}:
                    raise RuntimeError("The saved match and journal disagree on player elimination")
            self.verified = set()
            self.ready_at = {}
            self.open_at = None
            self.held = None
            self.prepared = False
            self.opening = self.race_timing = None
            self.step_timing = []
            self.judged = False
            return dict(turn=self.turn, sequence=self.sequence, coordinator=os.getpid(), worker=self.game.p.pid,
                        build=self.build, room=self.room)
        if scenario == "draft":
            self.run = run
            self.actions = []
            return dict(baseline=baseline)
        if scenario in ("move", "city", "damage"):
            self.initial = fields.setup(self.game, scenario)
        else:
            self.initial = self.game.send("contest setup")
        if scenario == "march":
            self.room = uuid4().hex
            self.last_move = None
            return dict(baseline=baseline, initial=self.initial, room=self.room)
        return dict(baseline=baseline, initial=self.initial)

    def draft(self, req):
        if self.scenario != "draft" or req["action"] not in ("pick", "reroll"):
            raise ValueError("Not a draft action")
        action = "draft {} {} {} {}".format(req["action"], int(req["round"]),
                                            int(req["slot"]), int(req["revision"]))
        before = self.game.send("state")
        after = self.game.send(action)
        accepted = after["draft"]["revision"] != before["draft"]["revision"]
        if accepted:
            self.actions.append((after["draft"]["revision"], action))
        reply = dict(accepted=accepted, state=after, action=action)
        if accepted and 1 in self.clients:
            send(self.clients[1], reply)
        return reply

    def resume(self, revision):
        if self.scenario != "draft":
            raise ValueError("Not in a draft")
        return dict(state=self.game.send("state"),
                    actions=[action for rev, action in self.actions if rev > revision])

    def checkpoint(self):
        if self.scenario != "draft":
            raise ValueError("Not in a draft")
        self.checkpoint_path = self.run / "checkpoint.Civ5Save"
        shutil.copyfile(self.game.send("save"), self.checkpoint_path)
        self.saved_count = len(self.actions)
        return dict(bytes=self.checkpoint_path.stat().st_size)

    def restart(self):
        # Leave the coordinator, seats and journal alive while replacing the game process.
        if self.scenario != "draft":
            raise ValueError("Not in a draft")
        old_pid = self.game.p.pid
        self.process.close()
        run = Path(self.process.enter_context(tempfile.TemporaryDirectory()))
        self.game = self.process.enter_context(self.launch_game(run, None, self.checkpoint_path, {}))
        state = self.game.send("state")
        for revision, action in self.actions[self.saved_count:]:
            state = self.game.send(action)
            assert state["draft"]["revision"] == revision
        return dict(old_pid=old_pid, pid=self.game.p.pid, state=state,
                    replayed=len(self.actions) - self.saved_count)

    def advance(self):
        if self.scenario not in ("move", "city", "damage") or self.expected is not None:
            raise ValueError("Order already issued or unavailable")
        self.sequence += 1
        self.expected = fields.apply_order(self.game, self.initial)
        if self.scenario == "move":
            self.packet = self.endpoint.recv(128)
            assert len(self.packet) == 28
        for stream in self.clients.values():
            send(stream, dict(sequence=self.sequence, action=self.scenario))

    def compare(self, seat, req):
        if req["sequence"] != self.sequence:
            return dict(stale=True)
        actual = req["observed"]
        if self.scenario == "duel":
            expected = self.game.send(f"duel view {seat}")
            seen, own = actual.pop("whole", None), expected.pop("whole", None)
            whole_game(self, seat, seen, own)
            if self.watching:
                self.watching.view(seat, self.sequence, expected)
            if actual == expected:
                return dict(matched=True)
            if dict(actual, seed=expected["seed"]) == expected:
                # Never overwrite the stream when any other observed value differs. Beyond a single
                # discarded draw, every unit, city, tile and player in the whole game has to match too.
                once = actual.get("seed") == self.game.send("rng mark")["next"]
                if once or own and seen == own:
                    if not once:
                        print(f"Seat {seat}'s random numbers alone differ on turn {self.turn} after {self.sequence}: "
                              f"{expected['seed']}, {actual['seed']}. Corrected", flush=True)
                    return dict(room=self.room, sequence=self.sequence,
                                random=[self.turn, actual["seed"], expected["seed"]])
                self.note_gaps(seat, expected, actual)
                return dict(unhandled=True)
            changes = local_differences(seat, self.turn, actual, expected, getattr(self, "hosted", None),
                                        getattr(self, "log", None), getattr(self, "arrivals", None))
            if not changes:
                self.note_gaps(seat, expected, actual)
                return dict(unhandled=True)
            # Each grant is followed by a fresh full read. Never queue writes
            # prepared against an old position on the client.
            field, target = changes[0]
            result = dict(room=self.room, sequence=self.sequence, **{field: target})
            if len(changes) > 1:
                result["remaining"] = len(changes) - 1
            return result
        elif self.expected is None:
            return dict(stale=True)
        else:
            expected = self.expected
        field = {"move": "moves", "damage": "damage"}.get(self.scenario, "production100")
        if actual == expected:
            return dict(matched=True)
        if dict(actual, **{field: expected[field]}) != expected:
            return dict(unhandled=True)
        if self.scenario == "move":
            return dict(movement=self.packet.hex())
        if self.scenario == "damage":
            if not 0 < actual["damage"] < expected["max"] or not 0 < expected["damage"] < expected["max"]:
                return dict(unhandled=True)
            return dict(damage=[expected[k] for k in ("turn", "owner", "id", "type", "x", "y")] +
                               [actual[field], expected[field]])
        progress = city_progress(actual, expected)
        return dict(city=progress) if progress else dict(unhandled=True)

    def note_gaps(self, seat, expected, actual):
        """Keep what differs, so the cause can be repaired later."""
        found = f"{gaps(expected, actual)[:4]}"[:600]
        if self.strange.get(seat) != found:
            self.strange[seat] = found
            print(f"Seat {seat} differs on turn {self.turn} after {self.sequence}: {found}", flush=True)

    def rescue(self, seat, sequence, cause):
        """A player's game can't go on: it refused a confirmed order or stays different.
        Have it load the server's state, but not again and again."""
        order = next((order["command"] for order in self.history(sequence)), None) if sequence < self.sequence else None
        now = ms()
        recent = [at for at in self.rescues.get(seat, ()) if now - at < RESCUE_TIME] + [now]
        stuck = len(recent) > RESCUES
        # After that the player can still try again themselves.
        self.rescues[seat] = [] if stuck else recent
        print(f"Seat {seat} can't go on, turn {self.turn}, decision {sequence} of {self.sequence}, {str(cause)[:200]}, "
              f"next {order}, differs {self.strange.pop(seat, None)}, {'left out' if stuck else 'loads again'}", flush=True)
        if self.rules:
            self.rules.rescued(seat, stuck)
        return dict(over=dict(reason="stuck")) if stuck else dict(reload=True)

    def refuse_late(self, seat, action):
        reply = dict(stale=True, room=self.room, turn=self.turn, sequence=self.sequence)
        if self.hosted and action == "complete":
            reply["ending"] = True  # An order may follow End Turn, so say which one this answers.
        send(self.clients[seat], reply)

    def take_back(self, seat, turn):
        """As in Civ V, any order after End Turn takes it back while someone else is still playing."""
        rules, w = self.rules, self.window
        if (not self.hosted or self.result or turn != self.turn or seat not in self.living & self.completed
                or self.held is not None or self.living <= self.completed or w is not None and w["contest"]
                or self.ready_at and (self.open_at is None or ms() < self.open_at)
                or rules and (rules.halted or rules.over or rules.expired or rules.stands_in(seat) or
                          rules.regents and rules.regents[seat])):
            return False
        started, command = ms(), f"duel reopen {seat}"
        self.deciding = [command]
        self.game.duel_order(command, self.turn, False)
        # A window which another player opened keeps its deadline and its clicks, behind this order.
        self.record(command, False, started, "reopen", following=w is not None)
        if w is not None:
            w["sequence"] = self.sequence + 1
        return True

    async def contested_choice(self, seat, req, now):
        # Priority also orders competing conversions before the SDK rechecks the city.
        # Use the movement clock and draw, with one ticket per seat.
        stamp = req.get("stamp")
        valid = (valid_choice_fields(req, CONTEST_FIELDS[req["action"]]) and
                 type(stamp) in (int, float) and stamp <= now and
                 not (self.ready_at and (self.open_at is None or stamp < self.open_at)))
        if valid:
            req = dict(req, stamp=admit(stamp, now))
        if not valid or now > midpoint(req["stamp"]) + HALF:
            send(self.clients[seat], dict(rejected=True, room=self.room, turn=self.turn, sequence=self.sequence))
            return
        center = int(midpoint(req["stamp"]))
        entries = self.contested.setdefault(center, {})
        entries[seat] = (now, req)
        while (remaining := center + HALF - ms()) > 0:
            await asyncio.sleep(remaining / 1000)
        while self.window is not None:
            await self.held_selection(now)
        # One reader resolves every choice. The SDK rechecks each in order.
        if self.contested.pop(center, None) is None:
            return
        arrivals = [(at, i, data["stamp"]) for i, (at, data) in entries.items()]
        priority = order(arrivals, Random())
        if len(priority) >= 2:
            print("Shared", req["action"], "window", center, "priority", [i for i, _ in priority], flush=True)
        for i, _ in priority:
            # Someone may have left since. The others still get their answer.
            if i in self.clients:
                self.duel(i, entries[i][1], apply_at=center + TARGET)
            if self.result:
                break

    def duel(self, seat, req, *, apply_at=None):
        if self.scenario != "duel" or not self.game:
            raise ValueError("No active duel")
        # Once time is up, open choices wait for the next turn.
        forced = self.rules is not None and (self.rules.expired or self.rules.stands_in(seat))
        if self.result:
            send(self.clients[seat], dict(result=self.result, sequence=self.sequence))
            return
        action = req["action"]
        stale = (req["turn"] != self.turn or seat not in self.living or seat in self.completed or self.window is not None
                 or (self.ready_at and (self.open_at is None or ms() < self.open_at))
                 or (self.held is not None and action != "complete")
                 or (action == "prepare" and (self.prepared or self.opening and not self.judged))
                 or (action == "encounter" and (self.turn or self.prepared or self.opening)))
        if not stale and action in ("pick", "reroll"):
            before = self.game.send(f"duel view {seat}")["player"]["draft"]
            stale = (not before or before["locked"] or req["round"] != before["round"]
                     or req["revision"] != before["revision"])
        if not stale and action == "complete" and not forced:
            if self.hosted:
                hand = self.game.send(f"duel view {seat}")["player"]["draft"]
                force = " force" if req.get("force") is True else ""
                stale = bool(hand and not hand["locked"]) or not self.game.send(f"duel view can end {seat}{force}")
            elif self.prepared:
                stale = self.game.send(f"duel view needs orders {seat}")
        if not stale and action == "research":
            item, free, append = req["item"], req.get("free", 0), req.get("append", False)
            selection = f"research {seat} {item}" + (" append" if append else f" {free}" if free else "")
            stale = (not self.hosted or type(append) is not bool or (append and free)
                     or not all(type(n) is int and 0 <= n <= 2147483647 for n in (item, free))
                     or not self.game.send("duel view " + selection))
        if action == "found":
            unit, target = req["unit"], req["target"]
            if (stale or self.prepared or not isinstance(target, list) or len(target) != 2 or
                    not all(type(n) is int and 0 <= n <= 2147483647 for n in (unit, *target))):
                stale = True
            else:
                selection = f"found {seat} {unit} {target[0]} {target[1]}"
                stale = not self.game.send("duel view " + selection)
        if action == "produce":
            city, kind, item = req["city"], req["kind"], req["item"]
            mode = req.get("queue", "")
            selection = f"produce {seat} {city} {kind} {item}" + (f" {mode}" if mode else "")
            if (stale or not (self.prepared or self.hosted) or kind not in ("train", "construct", "create", "maintain") or
                    mode not in ("", "replace", "append", "front", "repeat", "replacerepeat", "appendrepeat", "frontrepeat")
                    or (mode and not self.hosted) or
                    not all(type(n) is int and 0 <= n <= 2147483647 for n in (city, item)) or
                    not self.game.send("duel view " + selection)):
                send(self.clients[seat], dict(rejected=True, rejected_city=city, room=self.room,
                                              turn=self.turn, sequence=self.sequence))
                return
        if stale or action == "reopen":
            # Identify a duplicate request even if its receipt crosses a later state report.
            self.refuse_late(seat, action)
            return
        advance = False
        if action == "prepare" and seat == 0 and not self.prepared:
            command = "duel prepare manual" if req.get("kind") == "manual" else "duel prepare"
        elif action in ("produce", "found", "research"):
            command = "duel " + selection
        elif action == "encounter" and seat == 0 and req["kind"] in ("ruin", "ranged", "exchange"):
            if not all(self.game.send(f"duel view {i}")["player"]["draft"]["locked"] for i in range(self.seats)):
                raise ValueError("Every player must pick before the encounter")
            command = "duel encounter " + req["kind"]
        elif action in ("resume", "skip") and (self.prepared or self.hosted):
            target = req.get("target") if self.hosted and action == "skip" else None
            args = req["order"] if action == "resume" else [seat, req["unit"]]
            if isinstance(target, list):
                args += target
            count = 7 if action == "resume" else 4 if target is not None else 2
            valid = (isinstance(args, list) and len(args) == count
                     # A queued build carries (build ID, -1) instead of coordinates, a new city (-1, -1).
                     # A route continued on turn 0 counts as given on turn -1.
                     and all(type(n) is int and (-1 if action == "resume" and i in (3, 4, 5) else 0) <= n <= 2147483647
                             for i, n in enumerate(args))
                     and (action != "resume" or args[:2] == [self.turn, seat]))
            if valid:
                instruction = action + " " + " ".join(map(str, args))
            if not valid or not self.game.send("duel valid " + instruction):
                send(self.clients[seat], dict(rejected=True, room=self.room, turn=self.turn, sequence=self.sequence))
                return
            command = "duel " + instruction
        elif action in ("build", "pillage", "stance", "wake") and self.hosted:
            fields, target = [req.get("unit")], req.get("target")
            if action != "wake":
                fields.append(req.get("item"))
            if (not isinstance(target, list) or len(target) != 2 or
                    not all(type(n) is int and 0 <= n <= 2147483647 for n in (*fields, *target))):
                send(self.clients[seat], dict(rejected=True, room=self.room, turn=self.turn, sequence=self.sequence))
                return
            command = f"duel {action} {seat} " + " ".join(map(str, [*fields, *target]))
        elif action in CHOICE_FIELDS and self.hosted:
            keys = CHOICE_FIELDS[action]
            if not valid_choice_fields(req, keys) or not self.valid_rival(seat, req):
                send(self.clients[seat], dict(rejected=True, room=self.room, turn=self.turn, sequence=self.sequence))
                return
            command = f"duel {action} {seat} " + " ".join(str(req[k]) for k in keys)
        elif action == "purchase" and self.hosted:
            fields = [req.get(k) for k in ("city", "kind", "item", "cost")]
            faith = req.get("faith", False)
            if (type(faith) is not bool or fields[1] not in (0, 1) or
                    not all(type(n) is int and 0 <= n <= 2147483647 for n in fields)):
                send(self.clients[seat], dict(rejected=True, room=self.room, turn=self.turn, sequence=self.sequence))
                return
            command = f"duel purchase {seat} " + " ".join(map(str, fields)) + (" faith" if faith else "")
        elif action == "capture" and self.hosted:
            city, kind = req.get("city"), req.get("kind")
            if kind not in ("annex", "puppet", "raze", "liberate") or type(city) is not int or not 0 <= city <= 2147483647:
                send(self.clients[seat], dict(rejected=True, room=self.room, turn=self.turn, sequence=self.sequence))
                return
            command = f"duel capture {seat} {city} {kind}"
        elif action == "rename" and self.hosted:
            # The game core checks the characters. Only printable text of a
            # sane length reaches its command line, in hexadecimal.
            kind, item, name = req.get("kind"), req.get("item"), req.get("name")
            if (type(kind) is not str or kind not in NAME_LIMITS or type(item) is not int or not 0 <= item <= 2147483647 or
                    not isinstance(name, str) or len(name) > NAME_LIMITS[kind] or
                    not name.replace("\u3000", " ").isprintable()):
                send(self.clients[seat], dict(rejected=True, room=self.room, turn=self.turn, sequence=self.sequence))
                return
            command = f"duel rename {seat} {kind} {item} {name.encode().hex() or '-'}"
        elif action == "citizen" and self.hosted:
            city, kind, item, fill = req.get("city"), req.get("kind"), req.get("item"), req.get("fill", False)
            if (type(fill) is not bool or kind not in ("focus", "avoid", "work", "unwork", "reset", "manual", "assign", "remove", "sell",
                             "take", "takefill")
                    or type(city) is not int or not 0 <= city <= 2147483647
                    or type(item) is not int or not -1 <= item <= 2147483647):
                send(self.clients[seat], dict(rejected=True, room=self.room, turn=self.turn, sequence=self.sequence))
                return
            command = f"duel citizen {seat} {city} {kind} {item}" + (" fill" if fill else "")
        elif action == "queue" and self.hosted:
            city, index, other = req.get("city"), req.get("index"), req.get("other")
            if (not all(type(n) is int and 0 <= n <= 2147483647 for n in (city, index)) or
                    type(other) is not int or not -1 <= other <= 2147483647):
                send(self.clients[seat], dict(rejected=True, room=self.room, turn=self.turn, sequence=self.sequence))
                return
            command = f"duel queue {seat} {city} {index}" + ("" if other == -1 else f" {other}")
        elif action == "plot" and self.hosted:
            command = (f"duel plot {seat} {req['city']} {req['x']} {req['y']} {req['cost']} {int(midpoint(req['stamp']))}"
                       + (" fill" if req.get("fill") is True else ""))
        elif action in ("spread", "purge") and self.hosted:
            command = (f"duel {action} {seat} {req['unit']} {req['origin']} {req['target']} "
                       f"{int(midpoint(req['stamp']))}")
        elif action == "spy" and self.hosted:
            agent, target, city = req.get("agent"), req.get("target"), req.get("city")
            if (type(req.get("diplomat")) is not bool or type(agent) is not int or not 0 <= agent <= 2147483647
                    or not all(type(n) is int and -1 <= n <= 2147483647 for n in (target, city))):
                send(self.clients[seat], dict(rejected=True, room=self.room, turn=self.turn, sequence=self.sequence))
                return
            command = f"duel spy {seat} {agent} {target} {city} {int(req['diplomat'])}"
        elif action == "spaceship" and self.hosted:
            command = (f"duel spaceship {seat} {req['unit']} {req['tile']} {req['project']} "
                       f"{req['previous']} {int(midpoint(req['stamp']))}")
        elif action == "proposal" and self.hosted:
            choice = req.get("choice")
            if req["repeal"] not in (0, 1) or type(choice) is not int or not -1 <= choice <= 2147483647:
                send(self.clients[seat], dict(rejected=True, room=self.room, turn=self.turn, sequence=self.sequence))
                return
            command = (f"duel proposal {seat} {req['league']} {req['repeal']} {req['item']} "
                       f"{choice} {int(midpoint(req['stamp']))}")
        elif action == "ballot" and self.hosted:
            votes = [req.get(key) for key in ("first", "a", "second", "b")]
            if type(req.get("abstain")) is not bool or not all(type(n) is int and abs(n) <= 2147483647 for n in votes):
                send(self.clients[seat], dict(rejected=True, room=self.room, turn=self.turn, sequence=self.sequence))
                return
            command = f"duel ballot {seat} {int(req['abstain'])} " + " ".join(map(str, votes))
        elif action == "prophet" and self.hosted:
            unit, tile, enhance = req.get("unit"), req.get("tile"), req.get("enhance")
            if type(enhance) is not bool or not all(type(n) is int and 0 <= n <= 2147483647 for n in (unit, tile)):
                send(self.clients[seat], dict(rejected=True, room=self.room, turn=self.turn, sequence=self.sequence))
                return
            command = f"duel prophet {seat} {unit} {tile}" + (" enhance" if enhance else "")
        elif action in ("religion", "enhance") and self.hosted:
            # As for a rename, the game core checks the characters. A Chinese keyboard also types a wide space.
            name = req.get("name", "") if action == "religion" else ""
            if not isinstance(name, str) or len(name) > RELIGION_NAME or not name.replace("\u3000", " ").isprintable():
                send(self.clients[seat], dict(rejected=True, room=self.room, turn=self.turn, sequence=self.sequence))
                return
            command = (f"duel {action} {seat} {req['religion']} {req['tile']} "
                       f"{req['first']} {req['last']} {int(midpoint(req['stamp']))}")
            if name:
                command += " " + name.encode().hex()
        elif action in ("pantheon", "reformation", "ideology") and self.hosted:
            command = f"duel {action} {seat} {req['item']} {int(midpoint(req['stamp']))}"
        elif action == "deal" and self.hosted:
            # The game core checks every item. Here only the shape and the
            # other player matter: four integers an item, sent to a rival.
            kind, other, terms = req.get("kind"), req.get("other"), req.get("terms")
            if (kind not in DEAL_KINDS or type(other) is not int or other == seat or other not in self.living or
                    not isinstance(terms, list) or not 0 < len(terms) <= 192 or len(terms) % 4 or
                    not all(type(n) is int and 0 <= n <= 2147483647 for n in terms)):
                send(self.clients[seat], dict(rejected=True, room=self.room, turn=self.turn, sequence=self.sequence))
                return
            command = f"duel deal {seat} {kind} {other} " + " ".join(map(str, terms))
        elif action == "greatperson" and self.hosted:
            item, remaining, maya = req.get("item"), req.get("remaining"), req.get("maya", False)
            if type(maya) is not bool or not all(type(n) is int and 0 <= n <= 2147483647 for n in (item, remaining)):
                send(self.clients[seat], dict(rejected=True, room=self.room, turn=self.turn, sequence=self.sequence))
                return
            command = f"duel greatperson {seat} {item} {remaining}" + (" maya" if maya else "")
        elif action == "policy" and self.hosted:
            kind = req.get("kind")
            fields = ("item", "previous", "tenets") if kind == "switch" else ("item",)
            values = [req.get(k) for k in fields]
            if kind not in ("branch", "policy", "switch") or not all(type(n) is int and 0 <= n <= 2147483647 for n in values):
                send(self.clients[seat], dict(rejected=True, room=self.room, turn=self.turn, sequence=self.sequence))
                return
            command = f"duel policy {seat} {kind} " + " ".join(map(str, values))
        elif action == "complete" and (self.prepared or self.hosted):
            command = f"duel complete {seat}"
            advance = self.living <= self.completed | {seat}
            if advance and (self.held is None or not self.watched() <= self.verified):
                # An earlier report can predate the last click even at this
                # sequence. Ask every seat for its post-click view.
                held = dict(held=True, sequence=self.sequence, turn=self.turn)
                if self.held is None:
                    with self.log:
                        self.log.execute("INSERT INTO pending_completion VALUES (?, ?)", (self.turn, seat))
                    self.held = seat
                    self.verified.clear()
                    for observer in self.joined & self.living:
                        send(self.clients[observer], held)
                elif seat in self.clients:
                    send(self.clients[seat], held)
                return
        elif action in ("pick", "reroll"):
            command = "duel draft {} {} {} {} {}".format(
                seat, action, int(req["round"]), int(req["slot"]), int(req["revision"]))
        else:
            raise ValueError("Invalid duel action")
        if command in self.refused and action != "complete":
            send(self.clients[seat], dict(rejected=True, room=self.room, turn=self.turn, sequence=self.sequence))
            return
        started, seed = ms(), None
        self.deciding = [command]
        if action in DIRECT_ACTIONS:
            # Apply through the SDK and journal only accepted choices.
            result = self.game.send(command)
            if result is False:
                self.deciding = None
                send(self.clients[seat], dict(rejected=True, room=self.room, turn=self.turn, sequence=self.sequence))
                return
            seed = result.get("before")
            if action in ("disband", "unitmission", "automate", "routeto", "sametype"):
                # Before settlement the last unit can also be the last piece of a civilization.
                # A landing or an air sweep can stay busy for several updates.
                # A newly automated unit makes its first moves here.
                self.result = self.settle_movement()
            elif hands_over_city(command):
                self.result = self.settle_movement()
                result.pop("result", None)
            elif action in SETTLE_ACTIONS:
                # The SDK removes the original unit at the end of this frame.
                result = self.game.send("duel state")
            if action == "spaceship":
                self.result = result.pop("result", None)
            # Direct choices and replay must agree on a human phase when
            # one living seat has already finished its temporary AI turn.
            if result.get("result") or not self.game.human_phase(result, self.turn):
                raise RuntimeError(f"Unexpected human phase at {command}: {result}")
        else:
            self.result = self.game.duel_order(command, self.turn, advance)
            if action == "resume":
                self.result = self.settle_movement()
            elif action in ("pick", "reroll"):
                # P22 replaces Swordsmen. The SDK removes them on its next update.
                self.result = self.game.send("duel state").get("result")
        if action in ("pick", "reroll"):
            after = self.game.send(f"duel view {seat}")["player"]["draft"]
            # The next hand can open at once, with the same revision number.
            if before == after:
                self.deciding = None
                send(self.clients[seat], dict(rejected=True, room=self.room, turn=self.turn, sequence=self.sequence))
                return
        self.record(command, advance, started, action, apply_at=apply_at, before=seed,
                    stand_in=seat if self.rules and self.rules.stands_in(seat) else None)

    def chat(self, seat, stream, text, to):
        # The sender is the authenticated seat. Room chat has no journal
        # entry, so a rejoining game sees no old messages.
        readers, reason, text = set(), (), spoken(text)
        if (seat in self.watchers and text and type(to) is int and
                (OWN_SIDE <= to < self.seats or to == ADMINISTRATOR) and to != seat):
            # A command goes to the server alone, whoever the line was meant for.
            if self.rules and self.rules.say(seat, text):
                return
            # Chat works with only one player connected.
            if to == EVERYONE:
                readers = set(self.watchers)
            elif to == OWN_SIDE:
                side = next((side for side in (self.rules and self.rules.sides) or () if seat in side), ())
                readers, reason = self.watchers & set(side), ("noside",)
            elif to == ADMINISTRATOR:
                if self.watching and self.watching.here:
                    readers = {seat}
                reason = ("unwatched",)
            elif to in self.watchers:
                readers = {seat, to}
            else:
                reason = ("gone", to)
        for i in readers:
            send(self.clients[i], dict(sender=seat, chat=text, to=to))
        if readers and to in (EVERYONE, ADMINISTRATOR) and self.watching:
            self.watching.tell(dict(sender=seat, chat=text, to=to))
        if not readers:
            if reason and self.rules:
                self.rules.notice(*reason, seats=[seat])
            else:
                send(stream, dict(sender=-1, chat=""))

    def valid_rival(self, seat, req):
        # A stolen technology outlives the player it came from.
        key = RIVALS.get(req["action"])
        return key is None or (req[key] != seat and req[key] in (range(self.seats) if key == "target" else self.living))

    def resume_for(self, seat, route):
        # Time is up for an absent player. Continue one of their queued routes.
        if "duel resume " + route in self.refused or not self.game.send("duel valid resume " + route):
            return False
        started = ms()
        self.deciding = ["duel resume " + route]
        self.game.duel_order("duel resume " + route, self.turn, False)
        self.result = self.settle_movement()
        self.record("duel resume " + route, False, started, "resume", stand_in=seat)
        return self.result

    def regent(self, seat, kind, side=0):
        # From the next turn on, Civ V plays this seat or its player does.
        started = ms()
        command = f"duel regent {seat} {kind} {side}"
        self.deciding = [command]
        self.game.duel_order(command, self.turn, False)
        self.record(command, False, started, "regent")

    def augment(self, seat, kind, value):
        """The administrator adds or removes an augment. The game decides whether it can."""
        command = f"duel regent {seat} {kind} {value}"
        if command in self.refused:
            return False
        started = ms()
        self.deciding = [command]
        if self.game.send(command) is False:
            self.deciding = None
            return False
        # A card can place or replace units. The SDK finishes that on its next update.
        state = self.game.send("duel state")
        self.result = state.get("result")
        if not self.result and not self.game.human_phase(state, self.turn):
            raise RuntimeError(f"Unexpected human phase at {command}: {state}")
        self.record(command, False, started, "augment")
        return True

    def record(self, command, advance, started, action, following=False, before=None, targets=None, waiting=None, apply_at=None,
               stand_in=None):
        # Record the game core's decision before any connection can see it.
        update = dict(sequence=self.sequence + 1, command=command, turn=self.turn, advance=advance,
                      room=self.room)
        if before is not None:
            update["before"] = before
        if targets:
            update["targets"] = targets
        if waiting:
            update["waiting"] = waiting
        if self.result:
            update["result"] = self.result
        elif advance:
            self.check_elimination(update["sequence"])
        if lost := self.lost_at(update["sequence"]):
            update["eliminated"] = lost
        # Save at a settled opening. Earlier orders remain available to
        # clients reconnecting from before the checkpoint.
        checkpoint = advance and not self.result and (self.turn + 1) % 10 == 0
        if checkpoint:
            data = self.game.send("save").read_bytes()
            update["checkpoint_bytes"] = len(data)
        outage = os.getenv("CHM_TEST_OUTAGE")
        selection = action in ("race", "steps", "cancel")
        if outage == "uncommitted" and selection:
            os._exit(70)
        with self.log:
            self.log.execute("INSERT INTO orders VALUES (:sequence, :turn, :command, :advance, :room, :before, :targets, :waiting)",
                             dict(update, before=before, targets=json.dumps(targets) if targets else None,
                                  waiting=json.dumps(waiting) if waiting else None))
            if stand_in is not None:
                self.log.execute("INSERT INTO stand_in VALUES (?, ?)", (update["sequence"], stand_in))
            self.log.executemany("INSERT INTO elimination VALUES (?, ?)", [(update["sequence"], i) for i in lost])
            if selection or following:
                self.log.execute("DELETE FROM pending_window WHERE sequence=?", (update["sequence"],))
            if following:
                # A later click is already held by the other game. A restart
                # must close that hold even if it interrupts the next window.
                self.log.execute("INSERT INTO pending_window VALUES (?, ?, ?)",
                                 (update["sequence"] + 1, self.turn, self.room))
            if advance and self.held is not None:
                self.log.execute("DELETE FROM pending_completion WHERE turn=?", (self.turn,))
            if checkpoint:
                self.log.execute("DELETE FROM checkpoint")
                self.log.execute("INSERT INTO checkpoint VALUES (?, ?, ?, ?)",
                                 (update["sequence"], self.turn + 1, self.build, data))
        self.deciding = None
        if action == "race":
            self.race_timing["committed"] = ms()
        if outage == "worker" and action == "reroll" and self.hosted:
            # Interrupt the actual private game core before any receipt.
            self.game.p.kill()
            self.game.p.wait()
            self.check_worker()
        if (outage == "draft" and action == "reroll" or
                outage == "promote" and action == "promote" or
                outage in ("pillage", "archaeology", "upgrade", "traderoute", "rebase", "expend", "spaceship", "prophet", "religion", "enhance", "spread", "purge") and action == outage or
                outage in ("pantheon", "reformation", "greatperson", "proposal", "ballot", "spy", "steal") and action == outage or
                outage == "production" and action == "produce" or
                outage == "switch" and action == "policy" and command.split()[3] == "switch" or
                outage == "deal" and action == "deal" and command.split()[3] == "accept" or
                outage in ("workmove", "workoffer", "workswap") and action == outage or
                outage in ("purchase", "gift", "tribute", "unitgift", "pledge", "capture", "rename", "buyout") and action == outage or
                outage == "use" and action == "use" or
                outage == "advance" and advance or
                outage == "step" and action == "steps" or
                outage == "elimination" and "eliminated" in update or
                outage == "survivor" and checkpoint and self.lost or
                outage == "race" and action == "race" or
                outage == "exchange" and self.opening == "exchange" and action == "steps" or
                outage == "between" and following or
                outage in ("resume", "cancelunit", "disband", "unitmission", "queuemove", "routeto", "sametype", "citytask", "reopen") and action == outage or
                # Lose the first COMMAND_STOP_AUTOMATION, after automated turns are in the journal.
                outage == "automate" and action == "automate" and command.split()[5] == "6" or
                outage == "1" and self.turn == 10 and action == "pick" or
                (outage, self.turn) in (("skip", 1), ("late", 84), ("turn144", 144))
                and action == "complete" and not advance):
            os._exit(70)
        self.progress(update)
        update["elapsed_ms"] = ms() - started
        # Live presentation only. Reconnects replay the journal's original
        # CHM commands without a second draw or a new deadline.
        if apply_at is not None:
            update["applyAt"] = apply_at
        for observer in self.joined:
            if observer in self.living or observer in lost:
                send(self.clients[observer], update)
                if self.held is not None and lost and observer in self.living:
                    send(self.clients[observer], dict(held=True, sequence=self.sequence, turn=self.turn))
        if self.watching:
            if checkpoint:
                self.watching.keep(data)
            self.watching.order(update)

    def open_turn(self, seat, request, now):
        # The launcher has finished simulating the AI turn and verified its view.
        # A slow load must not give another seat a head start on the first click.
        if (request["turn"] != self.turn or request["sequence"] != self.sequence
                or seat not in self.living or seat not in self.verified or not self.selecting() or self.window is not None):
            send(self.clients[seat], dict(stale=True))
            return
        self.ready_at[seat] = now
        if self.open_at is None:
            self.try_open(now)
        else:
            # A reconnect or a repeated ready cannot move an announced opening.
            self.announce_opening([seat])

    def try_open(self, now=None):
        # The first turn waits for everyone. With match rules, a later one
        # opens without a player who has left.
        shut = self.rules.shut if self.rules else set()
        needed = self.living - shut if self.turn == (self.rules.first if self.rules else 0) else self.watched()
        if self.open_at is not None or not self.ready_at or not needed <= self.ready_at.keys() | self.completed:
            return
        if self.turn == 1 and os.getenv("CHM_TEST_OUTAGE") == "opening":
            # Every client has loaded the turn. None has a start time yet.
            os._exit(70)
        # Allow one downlink and put the opening at a window midpoint.
        self.open_at = midpoint((ms() if now is None else now) + HALF + WINDOW / 2)
        self.announce_opening(self.ready_at)
        if self.rules:
            self.rules.opened()

    def watched(self):
        """Living seats whose games must agree before a turn opens or closes."""
        return self.living & self.rules.present() if self.rules else self.living

    def release_held(self):
        needed = self.watched()
        if self.held is None or not needed or not needed <= self.verified:
            return
        if self.held in self.completed:
            # Release the already-journaled survivor's End
            # Turn after checking the post-combat position.
            started = ms()
            self.deciding = ["duel advance"]
            self.result = self.game.duel_order("duel advance", self.turn, True)
            self.record("duel advance", True, started, "advance")
        else:
            # Nothing changed since this End Turn was accepted, by button or by force.
            self.duel(self.held, dict(turn=self.turn, action="complete", force=True))

    def announce_opening(self, audience):
        for i in audience:
            send(self.clients[i], dict(turn=self.turn, sequence=self.sequence,
                                       arrived=self.ready_at[i], opens=self.open_at))

    def resume_opening(self, seat, turn):
        # A restart forgets the shared start, but a game that already has it
        # never sends ready again. Do not leave a returning opponent waiting,
        # which would also refuse every order from the games still in play.
        if self.open_at is None and turn == self.turn and seat in self.living:
            self.open_at = ms()
            self.announce_opening(self.ready_at)
            if self.rules:
                self.rules.opened()

    def selecting(self):
        return (self.scenario == "duel" and self.game is not None and not self.result and not self.prepared
                and self.held is None and (not self.completed or self.hosted))

    def arm(self, seed, drop=None, requested=None, direct=False):
        if self.scenario == "duel" and requested is not None:
            if requested != self.sequence + 1:
                return dict(stale=True, sequence=self.sequence)
            if self.window is not None:
                # A lost arm receipt must not create a new draw or move the deadline.
                if self.window["direct"]:
                    return dict(sequence=requested)
                return dict(sequence=requested, center=self.window["center"])
        # A player's own selection remains playable while an opponent
        # reconnects. Only the scripted simultaneous start needs every seat.
        if (self.window is not None or (len(self.clients) != self.seats and not direct)
                or self.scenario not in ("ruin", "ranged", "march", "duel")):
            raise ValueError("Every seat connected and an idle match required")
        sequence = self.sequence + 1
        contest = self.scenario if self.scenario in ("ruin", "ranged") else None
        if self.scenario == "duel":
            if (len(self.joined) != self.seats and not direct) or not self.selecting():
                raise ValueError("Open a movement window before ending the human phase")
            # Reserve only. The durable sequence advances when the core decides.
            orders = {}
            seed = None
            if self.opening and not self.judged:
                contest = self.opening
                self.initial = self.game.send("contest state")
        elif self.scenario == "march":
            self.sequence = sequence
            self.last_move = None
            self.step_units.clear()
            self.game.send("clear")
            self.initial = self.game.send(f"march begin {self.sequence}")
            orders = {}
        else:
            self.sequence = sequence
        if contest:
            queued = self.game.send(f"gate queue {sequence} 0")
            if queued["state"] != self.initial:
                raise ValueError("An unconfirmed mission changed the world")
            orders = queued["orders"]
        if self.scenario == "duel":
            with self.log:
                self.log.execute("INSERT INTO pending_window VALUES (?, ?, ?)", (sequence, self.turn, self.room))
            if os.getenv("CHM_TEST_OUTAGE") == "arm":
                os._exit(70)
        direct = direct or (seed is None and contest is not None)
        self.window = dict(sequence=sequence, center=None, seed=seed, arrivals=[], orders=orders,
                           drop=drop, contest=contest, direct=direct)
        if direct:
            # The first eligible input sets the clock.
            return dict(sequence=sequence)
        self.schedule(midpoint(ms() + 350))
        return dict(sequence=sequence, center=self.window["center"])

    def schedule(self, center):
        if self.window["center"] is not None:
            self.timer.cancel()
        self.window["center"] = center
        self.timer = asyncio.get_running_loop().call_later((center + HALF - ms()) / 1000, self.resolve)

    def follows_steps(self, seat, sequence, stamp):
        # During a hitch several earlier moves may still be waiting for
        # presentation. Opponent actions can also precede this click.
        # A retry must never carry our own accepted move forward.
        if (not self.selecting() or stamp is None or sequence is None
                or not 1 <= sequence <= self.sequence):
            return False
        center = midpoint(stamp)
        for entry in self.history(sequence - 1):
            words = entry["command"].split()
            if entry["turn"] != self.turn:
                return False
            if words[1] in ("draft", "reopen", "regent") or words[1] in SEAT_ACTIONS:
                owner = words[3] if words[1] == "resume" else words[2]
                # This click took back an End Turn which was still on its way.
                if int(owner) == seat and words[1] not in ("complete", "reopen", "regent"):
                    return False
                continue
            if words[:2] != ["duel", "steps"] or int(words[2]) >= center or str(seat) in words[3::11]:
                return False
        return True

    @staticmethod
    def selected(mission):
        return "move " + " ".join(map(str, mission))

    def submit(self, seat, request, now):
        # A seat is bound to its connection. Retries in this contest get a single ticket.
        if self.result or (self.hosted and seat not in self.living):
            return
        if self.hosted and (seat in self.completed or self.held is not None):
            # The turn is closing. The game still holds this click and needs an answer.
            send(self.clients[seat], dict(rejected=True, room=self.room, turn=self.turn, sequence=self.sequence))
            return
        stamp = request["stamp"]
        sequence = request["sequence"]
        if self.follows_steps(seat, sequence, stamp):
            sequence = self.sequence + 1
        if self.window is None and self.selecting() and sequence == self.sequence + 1:
            # The first selection can come from either game. Count its
            # arrival at the socket, before asking the SDK for the legal orders.
            self.arm(None, requested=sequence, direct=True)
        w = self.window
        if w is None or sequence != w["sequence"]:
            if (self.scenario == "duel" and self.race_timing
                    and request["sequence"] == self.race_timing["sequence"]):
                self.race_timing["late"] = [now, seat, request["stamp"]]
            return
        mission = request["order"]
        center = midpoint(stamp)
        if any(item[1] == seat for item in w["arrivals"]):
            return
        if w["contest"]:
            valid = mission == w["orders"][seat]
        else:
            # Bind the submitted target to its sender. The DLL decides
            # whether the unit can enter that hex at the time of execution.
            valid = (len(mission) == 8 and mission[1] == seat and
                     # A click held back by a pause still needs its reply.
                     not (self.rules and self.rules.halted and not w["arrivals"]) and
                     self.selected(mission) not in self.refused and
                     all(type(n) is int and -2147483648 <= n <= 2147483647 for n in mission))
        if w["direct"]:
            if self.scenario == "duel" and self.ready_at and (self.open_at is None or stamp < self.open_at):
                valid = False
            if not valid or stamp > now or (w["contest"] and now > center + HALF):
                # A lone expired input still needs a no-winner reply. A valid
                # packet can replace this deadline, even in a later window.
                if w["center"] is None:
                    w["cancel_empty"] = not valid
                    self.schedule(midpoint(now))
                return
            if not w["contest"]:
                stamp = admit(stamp, now)
                center = midpoint(stamp)
            if not w["arrivals"] or center < w["center"]:
                self.schedule(center)
        elif not valid or center != w["center"]:
            return
        if not w["contest"]:
            w["orders"][seat] = mission
        w["arrivals"].append((now, seat, stamp))

    def resolve(self):
        start = ms()
        w = self.window
        # Some event loops dispatch timers up to a clock tick early. Keep
        # accepting eligible arrivals until the same deadline used by order().
        remaining = w["center"] + HALF - start
        if remaining > 0:
            self.timer = asyncio.get_running_loop().call_later(remaining / 1000, self.resolve)
            return
        self.window = None
        try:
            # A later click cannot compete for an already claimed ruin or first shot.
            priority = [seat for seat, center in order(w["arrivals"], Random(w["seed"])) if center == w["center"]]
            if self.scenario == "duel" and not w["contest"]:
                if not w["arrivals"] and w.get("cancel_empty"):
                    self.record("duel cancel", False, start, "cancel")
                    return
                # Unlike a contested shot, the second move can still be
                # legal. Keep its own deadline and judge the resulting board.
                # A step can move the next player's unit, free its way or
                # change its cost. So one decision of a match settles one
                # step, and the others of the window follow right away. The
                # two-launcher tests still send two steps in one datagram.
                steps = 1 if self.hosted else 2
                priority, rest = priority[:steps], priority[steps:]
                later = [item for item in w["arrivals"] if item[1] in rest or midpoint(item[2]) > w["center"]]
                # The decisions and remaining movement are one ordered batch.
                # Replaying an accepted batch must never draw priority a second time.
                query = ["duel", "judge", str(w["sequence"])]
                for seat in priority:
                    query.extend(map(str, w["orders"][seat]))
                self.deciding = [self.selected(w["orders"][seat]) for seat in priority]
                judged = self.game.send(" ".join(query))
                if os.getenv("CHM_TEST_OUTAGE") == "undo" and judged["accepted"] and not self.refused:
                    raise RuntimeError("Test: the game core moved but gave no usable result")
                if self.hosted and len(priority) + len(rest) >= 2:
                    # Test evidence that the inputs arrived by the cutoff.
                    offsets = [round(arrival - w["center"], 2) for arrival, _, _ in w["arrivals"]]
                    print("Shared window", int(w["center"]), "arrival offsets", offsets,
                          "priority", priority + rest, "accepted", len(judged["accepted"]), flush=True)
                self.result = self.settle_movement()
                if self.result:
                    # The final receipt settles every input. A later click cannot
                    # create another command or a pending turn on a finished map.
                    later = []
                else:
                    later = [item for item in later if item[1] in self.living]
                command = ["duel", "steps", str(int(w["center"]))]
                for step in judged["accepted"]:
                    command.extend(map(str, step))
                self.record(" ".join(command), False, start, "steps", following=bool(later),
                            waiting=sorted(i for _, i, _ in later), apply_at=int(w["center"]) + TARGET,
                            before=judged["before"] if judged["accepted"] else None,
                            targets=judged["targets"] if any(t[1] for t in judged["targets"]) else None)
                self.step_timing.append(dict(sequence=self.sequence, center=w["center"], began=start,
                                             committed=ms(), arrivals=[item for item in w["arrivals"]
                                                                      if midpoint(item[2]) == w["center"]]))
                self.step_timing = self.step_timing[-2:]
                if later:
                    self.window = dict(sequence=self.sequence + 1, center=None, seed=None, arrivals=later,
                                       orders={i: w["orders"][i] for _, i, _ in later},
                                       drop=None, contest=None, direct=True)
                    self.schedule(min(midpoint(stamp) for _, _, stamp in later))
                return
            results = []
            accepted = []
            for seat in priority:
                order_fields = w["orders"][seat]
                if self.scenario == "march":
                    result = self.game.send(f"march decide {self.sequence} " + " ".join(map(str, order_fields)))
                else:
                    result = fields.confirm(self.game, w["sequence"], order_fields)
                results.append(dict(result["state"], accepted=result["applied"]))
                if result["applied"]:
                    accepted.append(order_fields)
            if self.scenario == "duel" and not accepted:
                empty = fields.confirm(self.game, w["sequence"], [self.turn, -1, 0, 0, 0, 0, 0, 0])
                assert empty["applied"] and empty["state"] == self.initial
            final = self.game.send("contest state")
            if self.scenario == "duel":
                winner = final["winner"]
                assert len(accepted) <= 1 and winner == (accepted[0][1] if accepted else -1)
                if not w["arrivals"] and w.get("cancel_empty"):
                    self.record("duel cancel", False, start, "cancel")
                    return
                center = int(w["center"])
                command = f"duel race {w['contest']} {center}"
                if accepted:
                    command += " " + " ".join(map(str, accepted[0][1:6]))
                self.race_timing = dict(sequence=w["sequence"], center=center, began=start,
                                        arrivals=w["arrivals"], priority=priority, winner=winner)
                self.record(command, False, start, "race")
                return
            reply = dict(sequence=self.sequence, center=w["center"], priority=priority, outcomes=results,
                         final=final, arrivals=w["arrivals"], began=start, done=ms())
            if self.scenario == "march":
                # The core rechecks each move after the previous one. Unrelated
                # moves can both succeed. Preserve the draw order on every client.
                for step in accepted:
                    owner = step[1]
                    unit = final["units"][owner]
                    assert [unit[k] for k in ("owner", "id", "x", "y")] == [
                        owner, step[2], step[4], step[5]]
                    self.step_units[owner] = unit["id"]
                reply["accepted"] = accepted
                # An interrupted seat can retrieve this exact draw without running the missions again.
                self.last_move = reply
            else:
                assert len(accepted) <= 1
                winner = accepted[0][1] if accepted else -1
                assert final.get("winner", winner) == winner
                reply.update(winner=winner, order=accepted[0] if accepted else None)
        except Exception as error:
            self.check_worker()
            self.undo(error)
            reply = dict(error=str(error))
        finally:
            if "waiting" in w:
                w["waiting"].set()
        for seat, stream in self.clients.items():
            if self.scenario == "march" and w["drop"] == seat:
                stream.close()  # Test a lost connection after applying the decision, before delivery.
            else:
                send(stream, reply)

    async def held_selection(self, now):
        # A local selection may have been lost before the server reserved a
        # sequence. Do not resubmit or give it a new timestamp. Allow an
        # in-flight opponent through the remaining cutoff before canceling.
        if self.window is None:
            self.arm(None, requested=self.sequence + 1, direct=True)
        w = self.window
        if w["center"] is None:
            w["cancel_empty"] = True
            self.schedule(midpoint(now))
        if "waiting" not in w:
            w["waiting"] = asyncio.Event()
        await w["waiting"].wait()

    def busy(self):
        """Milliseconds spent waiting for the game. Nobody's answer is read meanwhile."""
        return getattr(self.game, "busy", 0)

    def answered(self, seat, now):
        """Measure a player's connection by the presence update they answer."""
        if self.asked.get(seat):
            asked, busy = self.asked[seat].pop(0)
            if self.busy() - busy < 20:
                self.pings[seat] = now - asked

    def publish_roster(self):
        # Use the assigned helper's existing stream, including while a turn
        # is idle. A pulse never asks the worker for a gameplay frame.
        if self.pulse:
            self.pulse.cancel()
            self.pulse = None
        if not self.watchers:
            return
        connected = sum(1 << i for i in self.clients)
        joined = sum(1 << i for i in self.joined)
        now, busy = ms(), self.busy()
        for seat in self.watchers:
            send(self.clients[seat], dict(roster=[connected, joined]))
        if self.rules:
            # An update without an answer already shows how long its player has been out of reach.
            slow = {seat: now - asked[0][0] - busy + asked[0][1] for seat, asked in self.asked.items() if asked}
            self.rules.notice("ping", *(round(max(self.pings[seat], slow.get(seat, 0))) if seat in self.pings else -1
                                        for seat in range(self.seats)))
            for seat in self.watchers:
                self.asked.setdefault(seat, []).append((now, busy))
        self.pulse = asyncio.get_running_loop().call_later(3, self.publish_roster)

    async def connect(self, seat, reader, stream):
        if seat in self.clients:
            stream.close()
            return
        self.clients[seat] = stream
        try:
            self.publish_roster()
            while True:
                # Joined helpers acknowledge the three-second presence update.
                # A broken route need not deliver EOF. Release its seat after
                # five missed updates, including when nobody is moving.
                if seat in self.watchers:
                    line = await asyncio.wait_for(reader.readline(), 15)
                else:
                    line = await reader.readline()
                if not line:
                    break
                now = ms()
                req = json.loads(line)
                op = req["op"]
                if seat in self.joined and seat in self.completed:
                    if op == "duel" and req["action"] in PLAYER_ACTIONS - OWN_STEPS:
                        if self.take_back(seat, req["turn"]) and req["action"] == "reopen":
                            continue
                    elif op == "submit":
                        self.take_back(seat, req["order"][0])
                if op == "pulse" and seat in self.watchers:
                    self.answered(seat, now)
                    if "sent" in req:
                        send(stream, dict(clock=now, sent=req["sent"]))
                    continue
                if self.hosted and (op not in ("time", "enter", "seat_save", "catchup", "report", "chat",
                                                "ready", "submit", "duel", "rescue") or
                                    op == "duel" and req["action"] not in PLAYER_ACTIONS):
                    # No player can replace, advance, script or tear down the game.
                    send(stream, dict(denied=True))
                elif op == "enter" and self.hosted:
                    if req.get("local_load"):
                        while self.window is not None:
                            await self.held_selection(now)
                        send(stream, self.local_load(seat, req["build"]))
                    else:
                        send(stream, self.seat_save(seat, dict(room=self.room, build=self.build)))
                elif op == "time":
                    if self.stall_handshake and seat == 0:
                        # One SSH channel is open but never returns its first
                        # clock sample. Wait for the launcher to replace it.
                        self.stall_handshake = False
                        await reader.read()
                        break
                    send(stream, dict(time=now, seat=seat))
                elif op == "seat_save":
                    send(stream, self.seat_save(seat, req))
                elif (self.scenario == "duel" and seat not in self.joined and
                      op in ("report", "duel", "audit", "verify_unit", "verify_city", "reset_deltas", "submit", "arm", "ready")):
                    send(stream, dict(incompatible=True))
                elif op == "rescue":
                    if seat in self.joined and type(req["sequence"]) is int:
                        send(stream, self.rescue(seat, req["sequence"], req.get("cause")))
                elif op == "chat":
                    self.chat(seat, stream, req.get("text"), req.get("to", EVERYONE))
                elif op == "ready" and self.scenario == "duel":
                    self.open_turn(seat, req, now)
                elif op in ("verify_unit", "verify_city") and self.scenario == "duel":
                    # Private test input only. Read the original human SDK
                    # record against the authoritative object without ticking.
                    if req["sequence"] != self.sequence:
                        send(stream, dict(stale=True))
                    else:
                        (self.game.run / "incoming.bin").write_bytes(bytes.fromhex(req["packet"]))
                        kind = op.removeprefix("verify_")
                        send(stream, self.game.send(f"duel view archive {kind} {seat} {int(req[kind])}"))
                elif op == "audit" and self.scenario == "duel":
                    if req["sequence"] != self.sequence:
                        send(stream, dict(stale=True))
                    else:
                        send(stream, fields.archives(self.game, seat, self.sequence, server=True))
                elif op == "report" and self.hosted and req.get("sample"):
                    # A live sample may race a later order or a request to close
                    # the turn. It can never certify a boundary or advance play.
                    result = (self.compare(seat, req) if seat in self.joined and self.held is None
                              else dict(stale=True))
                    send(stream, dict(result, sample=req["sample"]))
                elif op == "report":
                    if (self.scenario == "duel" and self.held is not None and
                            (self.turn, os.getenv("CHM_TEST_OUTAGE")) in ((23, "held"), (0, "barrier"))):
                        # The player has the hold receipt but no view is verified.
                        os._exit(70)
                    comparison = self.compare(seat, req)
                    send(stream, comparison)
                    if self.scenario == "duel" and self.sequence == req["sequence"]:
                        if not comparison.get("matched"):
                            self.verified.discard(seat)
                        elif self.held is None or req.get("barrier"):
                            self.verified.add(seat)
                        # The final comparison reply precedes the new turn on this channel.
                        self.release_held()
                elif op == "duel" and self.rules and (self.rules.halted or self.rules.over):
                    # The game blocks new input too. This order was already on its way.
                    self.refuse_late(seat, req["action"])
                elif op == "duel" and self.hosted and req["action"] in CONTEST_FIELDS:
                    await self.contested_choice(seat, req, now)
                elif op == "duel":
                    # An opponent's reserved move can precede an ordinary
                    # click. Check that click on the board after the move.
                    if self.hosted or req["action"] in ("pick", "reroll"):
                        while self.window is not None and not self.window["contest"]:
                            await self.held_selection(now)
                    self.duel(seat, req)
                elif op == "catchup":
                    if (self.scenario != "duel" or not self.game or
                            req["room"] != self.room or req["build"] != self.build or
                            self.rules and seat in self.rules.shut):
                        send(stream, dict(incompatible=True))
                    elif self.rules and self.rules.replaced(seat, req["sequence"]):
                        # The server finished a turn for this player. Their
                        # running game needs a new copy of the match.
                        send(stream, dict(reload=True))
                    else:
                        if (req["sequence"] == self.sequence and req.get("selection") == self.sequence + 1
                                and self.selecting()):
                            await self.held_selection(now)
                        while self.follows_steps(seat, req.get("selection"), req.get("stamp")):
                            await self.held_selection(now)
                        self.joined.add(seat)
                        send(stream, dict(coordinator=os.getpid(), worker=self.game.p.pid, turn=self.turn,
                                          room=self.room, build=self.build, sequence=self.sequence,
                                          recovery=self.recovery, held=self.held == seat, barrier=self.held is not None,
                                          orders=self.history(req["sequence"])))
                        self.resume_opening(seat, req.get("opened"))
                        if (self.hosted and seat in self.completed and self.held is None and self.open_at is not None
                                and req.get("opened") != self.turn):
                            # A new copy of the game whose player had ended the turn. They can still go on with it.
                            self.ready_at.setdefault(seat, now)
                            self.announce_opening([seat])
                        if self.hosted and req.get("watch"):
                            self.watchers.add(seat)
                        self.publish_roster()
                        if self.rules:
                            self.rules.joined(seat)
                elif op == "submit":
                    self.submit(seat, req, now)
                elif op == "recover_move" and self.scenario == "march":
                    if (self.game and self.last_move is not None and req["room"] == self.room
                            and req["sequence"] == self.sequence):
                        send(stream, self.last_move)
                    else:
                        send(stream, dict(stale=True))
                elif op == "resume":
                    send(stream, self.resume(req["revision"]))
                elif seat != 0:
                    raise ValueError("Driver command on second connection")
                elif op == "create":
                    # A player can never replace the live room via the lobby.
                    send(stream, dict(occupied=True) if self.game is not None else self.start("duel"))
                elif op == "start":
                    send(stream, self.start(req["scenario"]))
                elif op == "sp" and self.scenario == "sp_roundtrip" and self.game:
                    if "order" in req:
                        send(stream, self.single.decide(req["order"]))
                    else:
                        send(stream, self.single.advance() if req.get("advance") else self.single.view())
                elif op == "arm":
                    send(stream, self.arm(req.get("seed"), req.get("drop"), req.get("sequence")))
                elif op == "race_timing" and self.scenario == "duel":
                    timing = self.race_timing
                    send(stream, timing if timing and timing["sequence"] == req["sequence"] else dict(stale=True))
                elif op == "step_timing" and self.scenario == "duel":
                    send(stream, self.step_timing)
                elif op == "advance":
                    self.advance()
                elif op == "draft":
                    send(stream, self.draft(req))
                elif op == "checkpoint":
                    send(stream, self.checkpoint())
                elif op == "restart":
                    send(stream, self.restart())
                elif op == "turn":
                    send(stream, self.game.send("turn"))
                elif op == "reset_deltas" and self.scenario == "duel":
                    fields.clear_archives(self.game)
                    send(stream, dict(sequence=self.sequence))
                elif op == "audit_move" and self.scenario == "march":
                    owner = req["owner"]
                    if req["sequence"] != self.sequence or owner not in self.step_units:
                        send(stream, dict(stale=True))
                    else:
                        # Capture just the moving human's native outgoing message.
                        samples = fields.archives(self.game, owner, self.sequence, server=True)
                        unit = self.step_units.pop(owner)
                        send(stream, dict(delta=samples[f"unit-{owner}-{unit}.bin"]))
                elif op == "audit":
                    # Test instrumentation, sampled after the clients have recorded their deltas.
                    data = fields.delta(self.game, self.expected, "reference")
                    send(stream, dict(reference=self.expected, delta=data.hex()))
                elif op == "follow":
                    send(stream, fields.follow_up(self.game, self.scenario, self.initial))
                    self.expected = None
                elif op == "end":
                    self.resources.close()
                    self.game = None
                    self.clear_match()
                    send(stream, dict(closed=True))
                else:
                    raise ValueError("Unknown command")
                await stream.drain()
        except (asyncio.TimeoutError, ConnectionError):
            pass
        except Exception as error:
            self.check_worker()
            self.undo(error)
            send(stream, dict(error=str(error)))
        finally:
            if self.rules:
                self.rules.disconnected(seat, seat in self.joined)
            self.joined.discard(seat)
            if self.scenario == "duel":
                self.verified.discard(seat)
                self.ready_at.pop(seat, None)
            self.watchers.discard(seat)
            self.asked.pop(seat, None)
            self.pings.pop(seat, None)
            self.clients.pop(seat)
            stream.close()
            self.publish_roster()


async def main():
    match = Match()
    if os.getenv("CHM_INVITE_PORT"):
        from match_watch import Watching
        match.watching = Watching(match)
    match.recover()
    match.watch_worker()
    if os.getenv("CHM_INVITE_PORT"):
        import seat_access
        servers = [await seat_access.listen(match)]
    else:
        runtime = Path(os.environ["RUNTIME_DIRECTORY"])
        servers = []
        for seat in range(match.seats):
            listener = await asyncio.start_unix_server(
                lambda r, w, i=seat: match.connect(i, r, w), runtime / f"seat{seat}.sock", limit=1 << 20)
            servers.append(listener)
    print(f"Ready for {match.seats} players", flush=True)
    if match.rules:
        match.rules.listening()
        # The supervisor reads the saved outcome. A remake starts a new match.
        await match.rules.done.wait()
        await asyncio.sleep(1)
        match.game = None  # Its exit is expected now, not a lost worker.
        match.resources.close()
        return
    await asyncio.gather(*(s.serve_forever() for s in servers))


if __name__ == "__main__":
    asyncio.run(main())
