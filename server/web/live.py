# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""The live map of a running match, cut down to what each viewer may see.

The game writes two private files per match (server/multiplayer/live_view.py).
Board reads them. A View is one way to look at the board: everything, or the
shared sight of some seats. Changes sent to a browser are the difference
between two finished Views, so nothing hidden can slip in as an update.
"""
from collections import deque
import json
from pathlib import Path
import secrets
import sys
from threading import Lock
from time import monotonic
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/spectator"))
from accounts import tidy
from feed import Feed
from pages import HERE, TYPES
from rooms import Rooms, latest
from stats import Timeline, parse
from store import Refuse

# The page draws with the same map code as the local observer.
SHARED = [ROOT / "tools/spectator" / name for name in ("worldmap.js", "cast.js", "cast.css")]
PAGE = [HERE / "static" / name for name in ("live.html", "live.css", "live.js")]
READ_SECONDS, KEEP_SECONDS = .3, 120
HIDDEN, REMEMBERED, IN_SIGHT, UNKNOWN_RESOURCE = 0, 1, 2, 4
FIGHTS = ("siege", "battle", "capture")
TREATIES = ("war", "peace", "friendship", "denounce", "pact", "research")
STATS = ("science", "gold", "gpt", "faith", "fpt", "pantheon", "religion", "religionName", "beliefs")
# What anyone can read on another civilization's banner and flag.
BANNER = ("owner", "x", "y", "name", "nameKey", "capital", "population", "hp", "maxHp", "strength")
MEMORY = ("owner", "x", "y", "name", "nameKey", "capital", "population")
FLAG = ("owner", "x", "y", "type", "hp", "maxHp", "embarked", "civilian", "air")
ROSTER = ("id", "civ", "team", "name", "minor", "barbarian", "alive", "color", "secondary")


def pick(row, names):
    return {name: row[name] for name in names if name in row}


class Sight:
    """What one player's team can see and remembers."""

    def __init__(self, size):
        self.state = [HIDDEN] * size
        self.memory = [None] * size  # Owner, improvement and route of a remembered tile
        self.changed = [0] * size
        self.unseen = set()

    def visible(self, tile):
        return self.state[tile] & 3 == IN_SIGHT


class Log(Feed):
    def _line(self, line):
        try:
            super()._line(line)
        except KeyError as error:
            raise ValueError("Incomplete record") from error

    def read(self):
        try:
            with self.path.open("rb") as stream:
                self._read(stream)
        except FileNotFoundError:
            pass


class Board(Log):
    """The whole map as the server knows it. Never sent as it is."""

    def __init__(self, folder):
        self.plots, self.width, self.height = [], 0, 0
        self.facts, self.clock, self.turn, self.row = {}, 0, None, 0
        self.seen, self.towns, self.ready = {}, {}, False
        super().__init__(Path(folder) / "CHMWorld.jsonl")
        self.ledger = Ledger(Path(folder) / "CHMSpectator.jsonl")

    def _reset(self):
        # Only the file starts over here. The first complete map decides
        # whether what the players remember still counts.
        super()._reset()
        self.started = False

    def _start(self, row):
        width, height = row["width"], row["height"]
        size = width * height
        plots = [None] * size
        for plot in row["plots"]:
            plots[plot["i"]] = plot
        if None in plots:
            raise ValueError("Incomplete map")
        if (width, height) != (self.width, self.height) or row["turn"] < (self.turn or 0):
            self.seen, self.towns = {}, {}
        self.width, self.height, self.plots = width, height, plots
        self.facts = pick(row, ("width", "height", "wrapX", "wrapY", "peopleStartTurn"))
        self.base, self.players, self.cities, self.units, self.sight = self.clock, [], [], {}, {}
        self.changed = [self.row] * size
        self.moments, self.started, self.ready = deque(maxlen=400), True, True

    def _row(self, row):
        if not isinstance(row, dict) or type(row.get("turn")) is not int:
            raise ValueError("Missing turn")
        self.row += 1
        if row.get("initial"):
            self._start(row)
        elif not self.started:
            return
        self.turn, self.clock = row["turn"], self.base + row["ms"]
        self.players = row.get("players", self.players)
        self.cities = row.get("cities", self.cities)
        before, units = self.units, dict(self.units)
        for unit in row.get("unitRemoved", ()):
            units.pop((unit["owner"], unit["id"]), None)
        for unit in (*row.get("units", ()), *row.get("unitChanges", ())):
            units[unit["owner"], unit["id"]] = unit
        self.units = units
        touched = set()
        for plot in row.get("plots", ()):
            self.plots[plot["i"]] = plot
            touched.add(plot["i"])
        unseen = {seat: sight.unseen for seat, sight in self.sight.items()}
        for player in row.get("sight", {}).get("players", ()):
            sight = self.sight.setdefault(player["id"], Sight(len(self.plots)))
            for tile, state, *memory in player["tiles"]:
                sight.state[tile], sight.memory[tile], sight.changed[tile] = state, memory, self.row
                touched.add(tile)
            sight.unseen = {tuple(unit) for unit in player["unseen"]}
        for tile in touched:
            self.changed[tile] = self.row
        self._remember(touched)
        self._moments(row, before, unseen)

    def _remember(self, touched):
        """Keep the last look at a tile and its city, for when it is out of sight."""
        towns = {city["y"] * self.width + city["x"]: city for city in self.cities}
        for seat, sight in self.sight.items():
            seen = self.seen.setdefault(seat, {})
            known = self.towns.get(seat)
            if known is None:
                # The start of a file only says who owned a remembered tile.
                known = self.towns[seat] = {tile: pick(city, MEMORY[:-1]) for tile, city in towns.items()
                                            if sight.state[tile] & 3 == REMEMBERED and sight.memory[tile][0] == city["owner"]}
            for tile in touched:
                if sight.visible(tile):
                    seen[tile] = self.plots[tile]
            for tile in [tile for tile in known if tile not in towns and sight.visible(tile)]:
                del known[tile]
            for tile, city in towns.items():
                if sight.visible(tile):
                    known[tile] = pick(city, MEMORY)

    def _moments(self, row, before, unseen):
        """Who could see a hit or a camera shot is settled when it happens."""
        for hit in row.get("hits", ()):
            tile = hit["y"] * self.width + hit["x"]
            here = {key for units in (before, self.units) for key, unit in units.items()
                    if key[0] == hit["owner"] and unit["y"] * self.width + unit["x"] == tile}
            seats = {seat for seat, sight in self.sight.items() if sight.visible(tile) and
                     (hit["city"] or here - sight.unseen - unseen.get(seat, set()))}
            self.moments.append((self.row, "hits", dict(hit, ms=self.clock), seats | {hit["owner"]}))
        for event in row.get("news", ()):
            seats = {event["owner"]}
            if event["kind"] in TREATIES:
                seats.add(event["target"])
            self.moments.append((self.row, "news", dict(event, ms=self.clock, turn=event.get("turn", self.turn)), seats))
        if shot := row.get("shot"):
            tile = shot["y"] * self.width + shot["x"]
            here = {key for key, unit in self.units.items() if unit["y"] * self.width + unit["x"] == tile}
            town = any(city["y"] * self.width + city["x"] == tile for city in self.cities)
            seats = {seat for seat, sight in self.sight.items() if sight.visible(tile) and
                     (seat == shot.get("owner") or shot["reason"] in FIGHTS and (town or here - sight.unseen))}
            self.moments.append((self.row, "shot", dict(shot, ms=self.clock), seats))

    def read(self):
        super().read()
        self.ledger.read()


class Ledger(Log):
    """Each player's last full report and combat totals, counted like a finished match's numbers."""

    def _reset(self):
        super()._reset()
        self.match, self.reports = None, {}
        self.version = getattr(self, "version", 0) + 1

    def _line(self, line):
        row = parse(line)
        if self.match is None:
            if not row or not row.get("initial"):
                raise ValueError("Not the start of a match")
            self.match = Timeline(row["turn"])
        try:
            self.match.add(row)
            if row and "players" in row:
                self.reports = {p["id"]: dict(
                    pick(p, STATS), known=len(p["techs"]), production=sum(c["production"] for c in p["cities"]),
                    food=sum(c["food"] for c in p["cities"]), army=sum(u["value"] for u in p["units"]),
                    ruins=p["ruins"]) for p in row["players"]}
        except KeyError as error:
            raise ValueError("Incomplete record") from error
        self.version += 1
        if row is None:
            raise ValueError("Unreadable line")

    def player(self, seat, majors):
        """One card's numbers, summed over every turn played."""
        seats = self.match.count.seats if self.match else {}
        if seat not in seats:
            return {}
        own, report = seats[seat], self.reports.get(seat, {})
        value = lambda a, b: seats[a]["against"].get(b, (0, 0, 0))[2] if a in seats else 0
        vs = {other: amount for other in majors if (amount := value(seat, other))}
        return dict(report, kills=sum(hits[1] for hits in own["against"].values()), destroyed=sum(vs.values()), vs=vs,
                    losses=sum(value(other, seat) for other in seats) + own["disbandedValue"], upgrade=own["upgradeGold"],
                    lostTo={other: amount for other in majors if (amount := value(other, seat))},
                    ruins=own["ruinsBefore"] + report.get("ruins", 0),
                    militaryProduction=own["military"] / 100, otherProduction=own["other"] / 100)


class View:
    """The board as some seats see it together, or all of it for seats=None."""

    def __init__(self, board, seats):
        self.board, self.seats = board, seats
        self.session, self.seq, self.done = secrets.token_hex(8), 0, (0, 0)
        self.tiles, self.tile_seq = {}, {}
        self.units, self.unit_seq, self.gone, self.names = {}, {}, deque(maxlen=2000), {}
        self.lists, self.list_seq = {}, {}
        self.moments = deque(maxlen=200)
        self.next, self.floor = 1, 0

    # What these seats may know

    def _tile(self, tile):
        """Terrain, owner and works as [i, terrain, kind, feature, resource, improvement, route, owner, rivers, marks, yields]."""
        board = self.board
        plot, marks, yields, memory = board.plots[tile], 0, None, None
        resource = plot["resource"]
        if self.seats is None:
            yields = plot["yields"]
        else:
            looks = [(sight, seat) for seat in self.seats if (sight := board.sight.get(seat)) and sight.state[tile] & 3]
            if not looks:
                return None
            if any(sight.visible(tile) for sight, _ in looks):
                # Yields of other land can give away a resource nobody here has discovered.
                yields = plot["yields"] if plot["owner"] in self.seats else None
            else:
                sight, seat = max(looks, key=lambda look: look[0].changed[tile])
                plot, memory, marks = board.seen[seat].get(tile, plot), sight.memory[tile], 4
            resource = plot["resource"] if any(not sight.state[tile] & UNKNOWN_RESOURCE for sight, _ in looks) else -1
        owner, improvement, route = memory or (plot["owner"], plot["improvement"], plot["route"])
        if not memory:
            marks |= bool(plot["pillaged"]) + 2 * bool(plot["routePillaged"])
        row = [tile, plot["terrain"], plot["kind"], plot["feature"], resource, improvement, route, owner, plot["rivers"], marks]
        return row + [yields] if yields else row

    def _sees(self, tile):
        return any(sight.visible(tile) for seat in self.seats if (sight := self.board.sight.get(seat)))

    def _cities(self):
        board = self.board
        if self.seats is None:
            return board.cities
        result, here = [], set()
        for city in board.cities:
            tile = city["y"] * board.width + city["x"]
            if city["owner"] in self.seats:
                result.append(city)
            elif self._sees(tile):
                result.append(dict(pick(city, BANNER), id=1000000 + tile))
            else:
                continue
            here.add(tile)
        for seat in self.seats:
            for tile, city in board.towns.get(seat, {}).items():
                if tile not in here and not self._sees(tile) and city["owner"] not in self.seats:
                    result.append(dict(city, id=1000000 + tile, fog=True))
                    here.add(tile)
        return result

    def _units(self):
        """Engine unit numbers count everything a civilization ever built. Strangers get new ones."""
        board = self.board
        if self.seats is None:
            return {key: unit for key, unit in board.units.items()}
        result, names = {}, {}
        for key, unit in board.units.items():
            if key[0] in self.seats:
                result[key] = unit
                continue
            tile = unit["y"] * board.width + unit["x"]
            if any(sight.visible(tile) and key not in sight.unseen
                   for seat in self.seats if (sight := board.sight.get(seat))):
                number = names[key] = self.names.get(key) or self._number()
                result[key[0], number] = dict(pick(unit, FLAG), id=number)
        self.names = names
        return result

    def _number(self):
        self.next += 1
        return 1000000 + self.next

    def _players(self, cities, units):
        board = self.board
        majors = {p["id"] for p in board.players if not p["minor"]}
        own = majors if self.seats is None else self.seats
        met = {p["id"] for p in board.players} if self.seats is None else (
            {row[7] for row in self.tiles.values()} | {c["owner"] for c in cities} | {key[0] for key in units})
        result = []
        for player in board.players:
            seat = player["id"]
            if seat in own:
                # The game's own ruin count starts over with each load. The ledger's does not.
                card = board.ledger.player(seat, majors)
                row = {**card, **player, **pick(card, ("ruins",))}
            elif not player["minor"] or player["barbarian"]:
                row = pick(player, ROSTER)
            elif seat in met:
                row = pick(player, ROSTER)
                row["wars"] = [other for other in player.get("wars", ()) if other in own]
                row["quests"] = [quest for quest in player.get("quests", ()) if quest["player"] in own]
                if self.seats is None:
                    row["alive"] = player["alive"]
                else:
                    row["alive"] = True  # Its end is only news to those who see it.
            else:
                continue
            result.append(row)
        return result

    def _moment(self, kind, event, seats):
        if self.seats is None:
            return event
        if not self.seats & seats:
            return None
        if kind != "news" and event.get("owner") not in self.seats:
            return {name: value for name, value in event.items() if name in ("x", "y", "ms", "amount", "city", "reason")}
        return event

    # Changes for the browser

    def update(self):
        board, now = self.board, (self.board.row, self.board.ledger.version)
        if self.done == now:
            return
        self.seq += 1
        seq, last, self.done = self.seq, self.done[0], now
        for tile, row in enumerate(board.changed):
            if row > last:
                look = self._tile(tile)
                if look != self.tiles.get(tile):
                    if look is None:
                        # Sight never shrinks to nothing unless the match went back.
                        self.floor = seq
                        del self.tiles[tile]
                        continue
                    self.tiles[tile], self.tile_seq[tile] = look, seq
        units = self._units()
        for key in [key for key in self.units if key not in units]:
            if len(self.gone) == self.gone.maxlen:
                self.floor = max(self.floor, self.gone[0][0])
            self.gone.append((seq, key))
            del self.unit_seq[key]
        for key, unit in units.items():
            if self.units.get(key) != unit:
                self.unit_seq[key] = seq
        self.units = units
        cities = self._cities()
        for name, rows in (("cities", cities), ("players", self._players(cities, units))):
            if self.lists.get(name) != rows:
                self.lists[name], self.list_seq[name] = rows, seq
        for row, kind, event, seats in board.moments:
            if row > last and (event := self._moment(kind, event, seats)):
                if kind == "shot":
                    self.lists["shot"], self.list_seq["shot"] = event, seq
                else:
                    self.moments.append((seq, kind, event))

    def packet(self, session, after):
        self.update()
        board = self.board
        whole = session != self.session or not self.floor <= after <= self.seq
        if whole:
            after = 0
        result = dict(session=self.session, seq=self.seq, turn=board.turn, ms=board.clock)
        if after == self.seq:
            return result
        if whole:
            result["world"] = board.facts
        result["plots"] = [self.tiles[tile] for tile, seq in self.tile_seq.items() if seq > after and tile in self.tiles]
        result["units"] = [self.units[key] for key, seq in self.unit_seq.items() if seq > after]
        for name, seq in self.list_seq.items():
            if seq > after:
                result[name] = self.lists[name]
        if not whole:
            result["gone"] = [key for seq, key in self.gone if seq > after]
            for seq, kind, event in self.moments:
                # A phone that was asleep does not need old news.
                if seq > after and board.clock - event["ms"] < 10000:
                    result.setdefault(kind, []).append(event)
        return result


class Live:
    """Every match someone is watching, read from the match service's folder."""

    def __init__(self, store, folder):
        self.store, self.folder = store, folder and Path(folder)
        self.boards, self.lock = {}, Lock()

    def _open(self, match):
        now = monotonic()
        with self.lock:
            for key in [key for key, entry in self.boards.items() if entry["used"] < now - KEEP_SECONDS]:
                del self.boards[key]
            entry = self.boards.setdefault(match, dict(
                board=Board(self.folder / str(match) / "live"), views={}, lock=Lock(), read=-1))
            entry["used"] = now
        return entry

    @staticmethod
    def _read(entry):
        now = monotonic()
        if entry["read"] < now - READ_SECONDS:
            entry["read"] = now
            entry["board"].read()
        return entry["board"].ready

    def augments(self, code):
        """The augments of every seat, or None before the match has reported. Only for the administrator."""
        with self.store.read() as db:
            match = latest(db, Rooms._room(db, code)["id"])
        if not match or self.folder is None:
            return None
        entry = self._open(match["id"])
        with entry["lock"]:
            return [p["augments"] for p in sorted(entry["board"].players, key=lambda p: p["id"])
                    if not p["minor"] and "augments" in p] if self._read(entry) else None

    def look(self, code, user, wanted, session, after):
        """user=None is the administrator, who may see everything."""
        with self.store.read() as db:
            room = Rooms._room(db, code)
            match = latest(db, room["id"])
            seats = db.execute("""SELECT seats.seat, seats.user, users.name FROM seats JOIN users ON users.id = seats.user
                WHERE match=? ORDER BY seat""", (match["id"],)).fetchall() if match else []
            plays = user is not None and bool(db.execute("SELECT 1 FROM members WHERE room=? AND user=?",
                                                         (room["id"], user)).fetchone())
        status = json.loads(match["status"]) if match and match["status"] else {}
        result = dict(code=room["code"], size=room["size"], state=room["state"], match=match and match["id"],
                      map=match and match["map"], mod=json.loads(room["custom"] or room["terms"] or "{}").get("mod", "chm"),
                      paused=status.get("paused", False), sides=status.get("sides"), admin=user is None)
        own = {row["seat"] for row in seats if row["user"] == user}
        sides = [set(side) for side in result["sides"] or ()]
        if own or plays:
            # A player gets one view and cannot ask for another. Until the
            # sides are decided there are no teammates.
            result["views"] = ["own"]
            view = next((side for side in sides if own & side), own)
        else:
            result["views"] = ["full", "west", "east"] if sides else ["full"]
            choice = wanted if wanted in result["views"] else "full"
            view = {"full": None, "west": sides and sides[0], "east": sides and sides[-1]}[choice]
        result["view"] = "own" if own or plays else choice
        result["own"] = sorted(view or ())
        if not match or self.folder is None or view is not None and not view:
            return dict(result, waiting=True)
        entry = self._open(match["id"])
        with entry["lock"]:
            if not self._read(entry):
                return dict(result, waiting=True)
            key = None if view is None else frozenset(view)
            shown = entry["views"].get(key)
            if not shown:
                shown = entry["views"][key] = View(entry["board"], key)
            packet = shown.packet(session, after)
        names = {row["seat"]: row["name"] for row in seats}
        if "players" in packet:
            packet["players"] = [dict(p, name=names.get(p["id"], p["name"])) for p in packet["players"]]
        return {**result, **packet}


def answer(page, user):
    """One GET /api/live. The site and the administrator's panel share it."""
    query = parse_qs(urlsplit(page.path).query)
    word = lambda name: query.get(name, [""])[0][:32]
    after = word("after")
    return page.live.look(tidy(word("code")), user, word("view"), word("session"),
                          int(after) if after.isascii() and after.isdigit() else -1)


def shared(page=False):
    """The map code as published files. The panel also borrows the site's live page."""
    return {"/" + path.name: (TYPES[path.suffix], path.read_bytes()) for path in SHARED + (PAGE if page else [])}
