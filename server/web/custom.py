# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Every room's map, rules and draft, the tournament's own defaults, and each account's saved presets.

custom.json lists everything a custom room can use. build_custom.py makes it
from the game's own database. Anything else is refused.
"""
import json
from pathlib import Path
from time import time

from draft import CIVS, SIZES, rules
from store import Refuse

SETUP = json.loads(Path(__file__).with_name("custom.json").read_text(encoding="utf-8"))
# Which games a room can play. Each needs its match build on the server and in the launcher's downloads.
MODS = dict(chm=True, bnw=True)
# The match server's own scripts switch these on for every match, tournament ones too.
ALWAYS = ("GAMEOPTION_POLICY_SAVING", "GAMEOPTION_QUICK_COMBAT", "GAMEOPTION_QUICK_MOVEMENT")
BARBARIANS = ("normal", "none", "raging")
FIELDS = {"map", "options", "world", "speed", "difficulty", "era", "cityStates", "barbarians", "victories", "turns", "timer", "rules"}
TURNS, SECONDS = (20, 1500), (30, 600)
KINDS = ("settings", "draft")
NAME, PRESETS = 24, 20


def defaults(size):
    """The tournament's original settings."""
    return json.loads(json.dumps(SETUP["tournament"][str(size)]))


def house(db, size):
    """The settings of a new room: the administrator's for this size, or the original ones."""
    row = db.execute("SELECT value FROM house_settings WHERE size=?", (size,)).fetchone()
    return json.loads(row["value"]) if row else defaults(size)


def set_house(store, size, value):
    if size not in SIZES:
        raise Refuse("size")
    with store.write() as db:
        db.execute("INSERT OR REPLACE INTO house_settings VALUES (?,?)", (size, json.dumps(settings(value, size))))


def usual_timer(db, size, speed):
    """What switching the turn timer on means. Marathon has no automatic one."""
    timer = house(db, size)["timer"] or "auto"
    return 120 if timer == "auto" and speed == "GAMESPEED_MARATHON" else timer


def options(name):
    """The map script's own usual options."""
    return {option: row["usual"] for option, row in SETUP["maps"][name]["options"].items()}


def _whole(value, low, high):
    # JSON true is an int in Python.
    return type(value) is int and low <= value <= high


def _some(value, known):
    """A list without repeats, put in the order of the known names."""
    if type(value) is not list or len(value) > len(known) or not all(type(v) is str and v in known for v in value):
        raise Refuse("settings")
    return [name for name in known if name in value]


def settings(value, size):
    """Check every field against the fixed lists. The answer holds nothing else."""
    if type(value) is not dict or value.keys() != FIELDS:
        raise Refuse("settings")
    for name, table in dict(map="maps", world="worlds", speed="speeds", difficulty="difficulties", era="eras").items():
        if type(value[name]) is not str or value[name] not in SETUP[table]:
            raise Refuse("settings")
    known, chosen = SETUP["maps"][value["map"]]["options"], value["options"]
    if type(chosen) is not dict or chosen.keys() != known.keys() or not all(
            type(v) is int and str(v) in known[option]["values"] for option, v in chosen.items()):
        raise Refuse("settings")
    if (value["cityStates"] is not None and not _whole(value["cityStates"], 0, SETUP["cityStates"])
            or type(value["barbarians"]) is not str or value["barbarians"] not in BARBARIANS
            or value["timer"] != "auto" and not _whole(value["timer"], *SECONDS) and not _whole(value["timer"], 0, 0)):
        raise Refuse("settings")
    clean = dict(value, options={option: chosen[option] for option in known},
                 victories=_some(value["victories"], list(SETUP["victories"])), rules=_some(value["rules"], list(SETUP["rules"])))
    if "GAMEOPTION_NO_LEAGUES" in clean["rules"]:
        clean["victories"] = [name for name in clean["victories"] if name != "VICTORY_DIPLOMATIC"]
    if not _whole(value["turns"], *TURNS) and not _whole(value["turns"], 0, 0):
        raise Refuse("turns")
    if SETUP["worlds"][value["world"]]["players"] < size:
        raise Refuse("world_small")
    # The game ends at a turn limit even without a time victory. It has no automatic timer at Marathon speed.
    if value["turns"] and "VICTORY_TIME" not in clean["victories"]:
        raise Refuse("turns_time")
    if value["timer"] == "auto" and value["speed"] == "GAMESPEED_MARATHON":
        raise Refuse("timer_marathon")
    return clean


def draft(value, size):
    if type(value) is not dict or value.keys() != {"free", "options", "bans"} or type(value["free"]) is not bool:
        raise Refuse("settings")
    if not _whole(value["options"], 1, 10):
        raise Refuse("settings")
    bans = _some(value["bans"], sorted(CIVS))
    if len(CIVS) - len(bans) < size * (1 if value["free"] else value["options"]):
        raise Refuse("too_many_bans")
    return dict(free=value["free"], options=value["options"], bans=bans)


def mod(value, size):
    if not MODS.get(value):
        raise Refuse("settings")
    return value


def summary(value, scored, mod="chm"):
    """The match settings as short Chinese and English lines, for the room screen in the game."""
    text, world, speed = SETUP["texts"], SETUP["worlds"][value["world"]], SETUP["speeds"][value["speed"]]
    lines = []

    def add(zh, en, entry):
        lines.append([f"{zh}：{entry['zh']}", f"{en}: {entry['en']}"])

    def both(value):
        return dict(zh=value, en=value)

    def several(names, table):
        return dict(zh="、".join(table[n]["zh"] for n in names), en=", ".join(table[n]["en"] for n in names))

    # The game's own room lists these five first.
    add("地图", "Map", SETUP["maps"][value["map"]])
    add("地图大小", "Map size", world)
    add("速度", "Speed", speed)
    add("难度", "Difficulty", SETUP["difficulties"][value["difficulty"]])
    add("起始时代", "Era", SETUP["eras"][value["era"]])
    if mod == "bnw":
        add("游戏", "Game", dict(zh="原版美丽新世界", en="Brave New World, no mod"))
    for option, choice in value["options"].items():
        known = SETUP["maps"][value["map"]]["options"][option]
        name = text[known["name"]]
        add(name["zh"], name["en"], text[known["values"][str(choice)]])
    add("城邦", "City-states", both(world["cityStates"] if value["cityStates"] is None else value["cityStates"]))
    add("蛮族", "Barbarians", dict(normal=dict(zh="正常", en="Normal"), none=dict(zh="无", en="None"),
                                 raging=dict(zh="蛮族之怒", en="Raging"))[value["barbarians"]])
    add("回合计时", "Turn timer", dict(zh="自动", en="Automatic") if value["timer"] == "auto" else
        dict(zh=f"{value['timer']} 秒", en=f"{value['timer']} s") if value["timer"] else dict(zh="不限时", en="No limit"))
    if "VICTORY_TIME" in value["victories"]:
        add("回合上限", "Turn limit", both(value["turns"] or speed["turns"]))
    add("胜利", "Victories", several(value["victories"], SETUP["victories"]) if value["victories"] else
        dict(zh="认输或全部消灭", en="Concede or eliminate"))
    if value["rules"]:
        add("规则", "Rules", several(value["rules"], SETUP["rules"]))
    lines.append(["比赛对局，计入积分", "Tournament match, scored"] if scored else ["自定义对局，不计入积分", "Custom match, not scored"])
    return lines


def fresh(db, size):
    """What a new room starts with. Only a custom room's creator can change it."""
    return dict(mod="chm", settings=house(db, size), draft=dict(rules(db, size), free=False))


def fit(kind, value, size, old=None):
    """Keep a choice valid for another number of players: a large enough world and enough civilizations."""
    value = dict(value)
    if kind == "settings":
        worlds = SETUP["worlds"]
        if (worlds[value["world"]]["players"] < size
                or old and value["world"] == defaults(old)["world"]):
            value["world"] = defaults(size)["world"]
    elif not value["free"]:
        value["options"] = max(1, min(value["options"], (len(CIVS) - len(value["bans"])) // size))
    return check(kind, value, size)


CHECKS = dict(settings=settings, draft=draft, mod=mod)


def check(kind, value, size):
    return CHECKS[kind](value, size)


class Presets:
    """Copies of a custom room's settings or draft, kept by one account."""

    def __init__(self, store):
        self.store = store

    def list(self, user):
        with self.store.read() as db:
            return [dict(row) for row in db.execute("SELECT id, kind, name FROM presets WHERE user=? ORDER BY name", (user,))]

    def save(self, user, kind, name, value):
        name = " ".join(name.split())
        if kind not in KINDS or not 1 <= len(name) <= NAME or not name.isprintable():
            raise Refuse("preset_name")
        with self.store.write() as db:
            others = db.execute("SELECT COUNT(*) FROM presets WHERE user=? AND kind=? AND name<>?", (user, kind, name)).fetchone()[0]
            if others >= PRESETS:
                raise Refuse("presets_full", 409)
            db.execute("""INSERT INTO presets (user,kind,name,value,saved) VALUES (?,?,?,?,?)
                ON CONFLICT (user,kind,name) DO UPDATE SET value=excluded.value, saved=excluded.saved""",
                       (user, kind, name, json.dumps(value), time()))

    def read(self, user, number):
        with self.store.read() as db:
            row = db.execute("SELECT kind, value FROM presets WHERE id=? AND user=?", (number, user)).fetchone()
        if not row:
            raise Refuse("preset_unknown", 404)
        return row["kind"], json.loads(row["value"])

    def remove(self, user, number):
        with self.store.write() as db:
            if not db.execute("DELETE FROM presets WHERE id=? AND user=?", (number, user)).rowcount:
                raise Refuse("preset_unknown", 404)
