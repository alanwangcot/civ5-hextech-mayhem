# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Turn one match's settings into the complete new-game file the game host reads.

Every name is looked up in the game's own database. A value from a player is
only ever compared with that list. It never becomes a path or script text.
"""
from contextlib import closing
from pathlib import PureWindowsPath
import secrets
import sqlite3

from tournament import match_spec

SLOTS = 22
RANDOM_SEED = 2**31 - 1


def maps(db):
    """Map scripts by short name, as custom settings name them."""
    return {PureWindowsPath(file).stem: file for file, in db.execute(
        "SELECT FileName FROM MapScripts WHERE SupportsMultiplayer=1 AND Hidden=0 ORDER BY FileName DESC")}


def custom_spec(civs, settings, db):
    """The same new-game request as a tournament match, with a custom room's settings."""
    rules = {name: 1 for name in settings["rules"]}
    if settings["barbarians"] != "normal":
        rules[dict(none="GAMEOPTION_NO_BARBARIANS", raging="GAMEOPTION_RAGING_BARBARIANS")[settings["barbarians"]]] = 1
    spec = dict(
        map=dict(script=maps(db)[settings["map"]], options=settings["options"], size=settings["world"]),
        slots=[dict(slot=i, civ=civ) for i, civ in enumerate(civs)], gameOptions=rules, maxTurns=settings["turns"],
        **{name: settings[name] for name in ("speed", "era", "difficulty", "victories")})
    if settings["cityStates"] is not None:
        spec["cityStates"] = settings["cityStates"]
    return spec


def _one(db, sql, *values):
    row = db.execute(sql, values).fetchone()
    if row is None:
        raise ValueError(f"The game has no {values}")
    return row


def _named(db, table, name):
    return dict(type=name, id=_one(db, f"SELECT ID FROM {table} WHERE Type=?", name)[0])


def resolve(spec, db):
    """Every name with its number in the game, in the form civ5headless reads."""
    file, = _one(db, "SELECT FileName FROM MapScripts WHERE FileName=?", spec["map"]["script"].replace("/", "\\"))
    options = {}
    for option, value in spec["map"]["options"].items():
        name, = _one(db, "SELECT Name FROM MapScriptOptions WHERE FileName=? AND OptionID=?", file, int(option))
        _one(db, "SELECT 1 FROM MapScriptOptionPossibleValues WHERE FileName=? AND OptionID=? AND Value=?",
             file, int(option), value)
        options[option] = dict(name=name, value=value)
    world = _named(db, "Worlds", spec["map"]["size"])
    states, = _one(db, "SELECT DefaultMinorCivs FROM Worlds WHERE ID=?", world["id"])
    enabled = spec.get("victories")
    victories = {name: dict(id=number, enabled=enabled is None or name in enabled)
                 for number, name in db.execute("SELECT ID, Type FROM Victories ORDER BY ID")}
    if not set(enabled or ()) <= victories.keys():
        raise ValueError(f"The game has no {enabled}")
    rules = {name: dict(id=_named(db, "GameOptions", name)["id"], value=value)
             for name, value in spec["gameOptions"].items()}
    # The match server handles one turn for everyone at a time.
    rules["GAMEOPTION_SIMULTANEOUS_TURNS"] = dict(value=1)
    players = {slot["slot"]: slot["civ"] for slot in spec["slots"]}
    slots = [dict(slot=i, status="closed", civ="random", civId=-1, team=i) for i in range(SLOTS)]
    for i, civ in players.items():
        number, = _one(db, "SELECT ID FROM Civilizations WHERE Type=? AND Playable=1", civ)
        slots[i].update(status="taken", civ=civ, civId=number)
    return dict(
        specVersion=1, seeds=spec.get("seeds") or {n: secrets.randbelow(RANDOM_SEED) + 1 for n in ("map", "sync")},
        map=dict(kind="script", file=file, options=options), worldSize=world, speed=_named(db, "GameSpeeds", spec["speed"]),
        era=_named(db, "Eras", spec.get("era", "ERA_ANCIENT")), difficulty=_named(db, "HandicapInfos", spec["difficulty"]),
        majors=len(players), cityStates=spec.get("cityStates", states), maxTurns=spec.get("maxTurns", 0),
        victories=victories, gameOptions=rules, slots=slots)


def request(database, civs, settings=None):
    """The request and its complete file. A tournament match has no settings of its own."""
    with closing(sqlite3.connect(f"file:{database}?mode=ro", uri=True)) as db:
        spec = custom_spec(civs, settings, db) if settings else match_spec(civs)
        return spec, resolve(spec, db)
