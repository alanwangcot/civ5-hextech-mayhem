# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Each player's numbers from one match, reduced from the files its game wrote.

CHMSpectator.jsonl has a line for every hit, purchase and forced disband, and one
for everything the players own as each turn ends. A match that continues from a save
plays the turns since that save again, so its file repeats them. The line "initial"
starts each run. The line "saved" holds what the saved turn had counted by then.
"""
from copy import deepcopy
import json
from pathlib import Path
import re
import zlib

LEDGER, WORLD = "CHMSpectator.jsonl", "CHMWorld.jsonl"
START = re.compile(rb'\{"(?:turn|event|player)":')
COMBAT = ("damage", "kills", "destroyed")
SPENT = ("gold", "faith", "upgradeGold", "upgrades", "disbanded", "disbandedValue", "military", "other", "ruins")


def _load(line):
    row = json.loads(line.decode("utf-8", "replace"))
    if not isinstance(row, dict) or type(row.get("turn")) is not int:
        raise ValueError("Not a ledger line")
    return row


def parse(line):
    """The row on this line, or None if it is lost."""
    try:
        return _load(line)
    except ValueError:
        pass
    # A crash can cut a line short. The next run then continues on the same line.
    for found in START.finditer(line, 1):
        try:
            return _load(line[found.start():])
        except ValueError:
            pass
    return None


def _hundredths(production):
    # The game counts production in hundredths. Whole numbers add up the same in any order.
    return round(production * 100)


class _Count:
    def __init__(self):
        self.turn, self.seats, self.early = None, {}, {}
        self.events = 0

    def seat(self, number):
        return self.seats.setdefault(number, dict(dict.fromkeys(SPENT, 0), ruinsBefore=0, against={}, now=None))

    def add(self, row):
        self.events += 1
        seat, event = self.seat(row["player"]), row["event"]
        if event == "damage":
            hits = seat["against"].setdefault(row["target"], [0, 0, 0])
            hits[0] += row["damage"]
            if row["kill"]:
                hits[1] += 1
                hits[2] += row["fullValue"]
        elif event == "deficit":
            seat["disbanded"] += 1
            seat["disbandedValue"] += row["fullValue"]
        elif event in ("gold", "faith"):
            seat[event] += row["amount"]
            if event == "gold" and row["kind"] == "upgrade":
                seat["upgrades"] += 1
                seat["upgradeGold"] += row["amount"]

    def again(self, saved):
        """The game loaded this save and counts from zero again."""
        for row in saved:
            self.seat(row["id"])["ruinsBefore"] += row["ruins"]
            before = self.early.get(row["id"], (0, 0))
            self.early[row["id"]] = before[0] + _hundredths(row["militaryProduction"]), before[1] + _hundredths(row["otherProduction"])

    def look(self, players):
        for p in players:
            cities, units = p["cities"], p["units"]
            self.seat(p["id"])["now"] = dict(
                cities=len(cities), population=sum(c["population"] for c in cities), techs=len(p["techs"]),
                science=p["science"], units=len(units), army=sum(u["value"] for u in units))

    def close(self, row):
        self.turn = row["turn"]
        self.look(row["players"])
        for p in row["players"]:
            seat, early = self.seat(p["id"]), self.early.get(p["id"], (0, 0))
            seat["military"] += _hundredths(p["militaryProduction"]) + early[0]
            seat["other"] += _hundredths(p["otherProduction"]) + early[1]
            seat["ruins"] = seat["ruinsBefore"] + p["ruins"]
        self.early = {}


class Timeline:
    """The match so far, one row at a time. The live view follows a running match with it."""

    def __init__(self, first):
        self.first, self.count, self.saves, self.turns, self.whole = first, None, {}, {}, True

    def add(self, row):
        if row is None:
            self.whole = False
            return
        turn, event = row["turn"], row.get("event")
        if row.get("initial"):
            if turn == self.first:
                self.count, self.saves, self.turns, self.whole = _Count(), {}, {}, True
            elif turn in self.saves:
                self.count = deepcopy(self.saves[turn][0])
                self.count.again(self.saves[turn][1])
            else:
                self.whole = False
                self.count = deepcopy(self.turns.get(turn - 1)) or _Count()
            if self.count.turn is None:
                self.count.look(row["players"])
        elif self.count is None:
            self.whole = False
        elif event == "saved":
            # The checkpoint comes first. Later saves of a turn are for players joining it.
            self.saves.setdefault(turn, (deepcopy(self.count), row["seats"]))
        elif event:
            self.count.add(row)
        else:
            self.whole = self.whole and turn == (self.first if self.count.turn is None else self.count.turn + 1)
            self.count.close(row)
            self.turns[turn] = deepcopy(self.count)
            self.saves = {t: save for t, save in self.saves.items() if t <= turn}


def _ledger(path, first, history):
    line = Timeline(first)
    with path.open("rb") as stream:
        for text in stream:
            row = parse(text)
            line.add(row)
            if history is not None and row and line.count:
                history.record(row, line.count)
    return line.count, line.whole


def cards(path):
    """The augments of each seat in the last full list. The game rebuilds it from its own history."""
    latest = {}
    try:
        with path.open("rb") as stream:
            for line in stream:
                # Sight also has a nested players list. It can change many times between roster updates.
                if b'"augments"' not in line:
                    continue
                row = parse(line)
                if not row or "players" not in row:
                    continue
                roster = {p["id"]: p["augments"] for p in row["players"] if not p["minor"] and isinstance(p.get("augments"), list)}
                if roster:
                    latest = roster
    except FileNotFoundError:
        return {}
    return latest


def summary(folder, first=0, history=None):
    """What the website keeps of a finished match, or None without any readable file.

    first is the turn the match started on. A later starting era begins on a later one. Hits and purchases count to the last moment. Everything else is as the last complete turn ended.
    """
    folder = Path(folder)
    if not (folder / LEDGER).exists():
        return None
    count, whole = _ledger(folder / LEDGER, first, history)
    if not count:
        return None
    picks, seats = cards(folder / WORLD), {}
    for number, seat in sorted(count.seats.items()):
        if not seat["now"]:
            continue
        dealt = [sum(hits[i] for hits in seat["against"].values()) for i in range(3)]
        taken = [sum(other["against"].get(number, (0, 0, 0))[i] for other in count.seats.values()) for i in range(3)]
        seats[str(number)] = dict(
            seat["now"], **{k: seat[k] / 100 if k in ("military", "other") else seat[k] for k in SPENT}, **dict(zip(COMBAT, dealt)),
            received=taken[0], lost=taken[1] + seat["disbanded"], losses=taken[2] + seat["disbandedValue"],
            against={str(k): v for k, v in sorted(seat["against"].items())}, augments=picks.get(number))
    return dict(turn=count.turn, whole=whole, seats=seats)


def _empire(player, seat):
    """One seat's end-of-turn values. Unit counts per type keep long games small."""
    info = {k: player[k] for k in ("alive", "gold", "gpt", "faith", "fpt", "religion", "religionName", "pantheon",
                                    "beliefs", "prophets", "techs", "research", "researchCost", "researchProgress",
                                    "greatPeople", "cities", "science") if k in player}
    forces = {}
    for unit in player["units"]:
        group = forces.setdefault(unit.get("type", -1), dict(count=0, hp=0, maxHp=0, strength=0, ranged=0, value=0))
        group["count"] += 1
        for key in ("hp", "maxHp", "strength", "ranged", "value"):
            group[key] += unit.get(key, 0)
    return dict(info, forces=forces, military=seat["military"] / 100, other=seat["other"] / 100, ruins=seat["ruins"])


class History:
    """Keep the settled sequence of end turns and individual events, including the final open turn."""

    def __init__(self):
        self.frames, self.events = {}, []

    def record(self, row, count):
        turn = row["turn"]
        if row.get("initial"):
            # The checkpoint already includes this turn's early transactions. Drop only abandoned actions.
            del self.events[count.events:]
            self.frames = {n: frame for n, frame in self.frames.items() if n < turn}
            if count.turn is not None:
                return
        elif row.get("event"):
            if row["event"] != "saved":
                self.events.append(row)
            return
        self.frames[turn] = dict(turn=turn, seats={str(p["id"]): _empire(p, count.seats[p["id"]]) for p in row["players"]})

    def pack(self):
        data = dict(frames=list(self.frames.values()), events=self.events)
        return zlib.compress(json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
