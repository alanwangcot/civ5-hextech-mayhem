# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Deal civilizations like faithful-civ5-utility: shuffle by seed, then deal without repeats."""
import json
from pathlib import Path
from random import Random

from store import Refuse

CIVS = json.loads(Path(__file__).with_name("civs.json").read_text(encoding="utf-8"))
SIZES = (2, 4, 6, 8)
_SMALL = ("INCA", "SPAIN", "SHOSHONE", "HUNS", "BABYLON", "ARABIA", "MONGOL", "CARTHAGE", "POLAND")
_LARGE = tuple(c for c in _SMALL if c != "CARTHAGE")


def rules(db, size):
    """The administrator's rules for this size, or the tournament defaults."""
    row = db.execute("SELECT options, bans FROM draft_rules WHERE size=?", (size,)).fetchone()
    if row:
        return dict(options=row["options"], bans=json.loads(row["bans"]))
    return dict(options=5 if size <= 6 else 4, bans=list(_SMALL if size <= 4 else _LARGE))


def set_rules(store, size, options, bans):
    if size not in SIZES:
        raise Refuse("size")
    if not 1 <= options <= 10 or not set(bans) <= CIVS.keys():
        raise Refuse("rules")
    bans = sorted(set(bans))
    if (len(CIVS) - len(bans)) < size * options:
        raise Refuse("too_many_bans")
    with store.write() as db:
        db.execute("INSERT OR REPLACE INTO draft_rules VALUES (?,?,?)", (size, options, json.dumps(bans)))


def deal(seed, players, options, bans):
    allowed = [civ for civ in sorted(CIVS) if civ not in bans]
    if len(allowed) < players * options:
        raise Refuse("too_many_bans")
    Random(seed).shuffle(allowed)
    return [allowed[i * options:(i + 1) * options] for i in range(players)]
