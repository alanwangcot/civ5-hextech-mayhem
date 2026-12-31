# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Collect what a custom room can choose from the game's own database and text.

    python3 server/web/build_custom.py --database Civ5DebugDatabase.db --game "Sid Meier's Civilization V"

It writes custom.json. The website accepts nothing outside that list. Run it
again only when the game's maps or rules change.
"""
import argparse
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "server/multiplayer"))
from game_setup import maps
from tournament import WORLDS, match_spec

# Later files replace earlier text, as in the game.
TEXTS = ("Gameplay/XML/NewText", "DLC/Expansion/Gameplay/XML/Text", "DLC/Expansion2/Gameplay/XML/Text")
# Maps that every Brave New World player has. Map packs and downloaded scripts are left out.
MAPS = ("Assets\\Maps\\", "Assets\\DLC\\Expansion\\Maps\\")
DOWNLOADED = ("HorseMania",)  # A changed copy of Ring that kept its name
# Shown on the setup screen and useful between people. match_service.py and
# the settings below cover the turn timer, the turn order and barbarians.
RULES = ("COMPLETE_KILLS", "NO_GOODY_HUTS", "NO_CITY_RAZING", "ONE_CITY_CHALLENGE", "NO_ESPIONAGE",
         "DISABLE_START_BIAS", "POLICY_SAVING", "PROMOTION_SAVING", "NO_LEAGUES")
# The setup screen hides this one. In a match it still introduces the players (hooks.py).
CONGRESS = dict(en="No World Congress", zh="关闭世界议会", help=dict(
    en="No proposals, sessions or Diplomatic Victory. All players still meet each other once one of them knows every "
       "other civilization and has researched Printing Press.",
    zh="没有提案、会议和外交胜利。只要有一名玩家认识所有其他文明并研究了印刷术，所有玩家仍会互相认识。"))


def read_texts(game, language):
    out = {}
    for folder in TEXTS:
        # The game's own folders differ in upper and lower case.
        place = next(p for p in (game / "Assets" / folder).iterdir() if p.name.lower() == language)
        for path in sorted(place.glob("*.xml")):
            for table in ET.parse(path).getroot():
                if table.tag.lower() != "language_" + language:
                    continue
                for row in table:
                    where, change = row.find("Where"), row.find("Set")
                    if where is not None and change is not None and where.get("Tag") and change.get("Text"):
                        out[where.get("Tag")] = change.get("Text")
                    elif row.get("Tag") and row.findtext("Text"):
                        out[row.get("Tag")] = row.findtext("Text")
    return out


def collect(db, name):
    """The lists. name turns a text key into both languages."""
    rows = lambda table: db.execute(f"SELECT ID, Type, Description FROM {table} ORDER BY ID").fetchall()
    plain = lambda table: {kind: name(text) for _, kind, text in rows(table) if kind != "HANDICAP_AI_DEFAULT"}
    texts, chosen = {}, {}
    for key, file in maps(db).items():
        title, about = db.execute("SELECT Name, Description FROM MapScripts WHERE FileName=?", (file,)).fetchone()
        if not file.startswith(MAPS) or not title.startswith("TXT_KEY_") or key in DOWNLOADED:
            continue
        options = {}
        for option, label, usual in db.execute("""SELECT OptionID, Name, DefaultValue FROM MapScriptOptions
                WHERE FileName=? AND Hidden=0 AND ReadOnly=0 ORDER BY OptionID""", (file,)).fetchall():
            values = db.execute("""SELECT Value, Name FROM MapScriptOptionPossibleValues WHERE FileName=? AND OptionID=?
                ORDER BY SortIndex, Value""", (file, option)).fetchall()
            for text in (label, *(text for _, text in values)):
                texts[text] = name(text)
            options[str(option)] = dict(name=label, usual=usual, values={str(value): text for value, text in values})
        chosen[key] = dict(name(title), help=name(about), options=options)
    worlds = {kind: dict(name(text), players=players, cityStates=states) for kind, text, players, states in
              db.execute("SELECT Type, Description, DefaultPlayers, DefaultMinorCivs FROM Worlds ORDER BY ID")}
    rules = {}
    for short in RULES:
        kind, text, about = db.execute("SELECT Type, Description, Help FROM GameOptions WHERE Type=?",
                                       ("GAMEOPTION_" + short,)).fetchone()
        rules[kind] = CONGRESS if short == "NO_LEAGUES" else dict(name(text), help=name(about))
    most, = db.execute("SELECT Value FROM Defines WHERE Name='MAX_MINOR_CIVS'").fetchone()
    return dict(maps=dict(sorted(chosen.items(), key=lambda item: item[1]["en"])), worlds=worlds,
                speeds={kind: dict(entry, turns=length(db, kind)) for kind, entry in plain("GameSpeeds").items()},
                difficulties=plain("HandicapInfos"), eras=eras(db, name), victories=plain("Victories"), rules=rules,
                cityStates=int(most), texts=texts,
                tournament={str(size): tournament(size) for size in WORLDS})


def eras(db, name):
    return {kind: dict(name(text), noReligion=bool(without)) for kind, text, without in
            db.execute("SELECT Type, Description, NoReligion FROM Eras ORDER BY ID").fetchall()}


def length(db, speed):
    """The game's own turn limit."""
    return db.execute("SELECT SUM(TurnsPerIncrement) FROM GameSpeed_Turns WHERE GameSpeedType=?", (speed,)).fetchone()[0]


def tournament(size):
    """A new custom room starts from the tournament settings of its size."""
    spec = match_spec([str(i) for i in range(size)])
    rules = set(spec["gameOptions"])
    barbarians = "none" if "GAMEOPTION_NO_BARBARIANS" in rules else "normal"
    return dict(
        map=Path(spec["map"]["script"]).stem, options=spec["map"]["options"], world=spec["map"]["size"], speed=spec["speed"],
        difficulty=spec["difficulty"], era="ERA_ANCIENT", cityStates=spec.get("cityStates"), barbarians=barbarians,
        victories=spec["victories"], turns=0, timer="auto",
        rules=sorted(rules - {"GAMEOPTION_NO_BARBARIANS"}))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--database", type=Path, required=True)
    parser.add_argument("--game", type=Path, required=True)
    args = parser.parse_args()
    pairs = (line.split("\t") for line in
             (ROOT / "launcher/assets/opencc/TSCharacters.txt").read_text(encoding="utf-8").splitlines() if "\t" in line)
    simple = str.maketrans({old: new.split(" ")[0] for old, new in pairs})
    english, chinese = read_texts(args.game, "en_us"), read_texts(args.game, "zh_hant_hk")

    def name(key):
        return dict(en=english[key].strip(), zh=chinese[key].translate(simple).strip())

    with closing(sqlite3.connect(f"file:{args.database.resolve()}?mode=ro", uri=True)) as db:
        value = collect(db, name)
    # One line for each entry keeps later changes readable.
    line = lambda item: json.dumps(item, ensure_ascii=False)
    parts = []
    for section, entries in value.items():
        if not isinstance(entries, dict):
            parts.append(f"  {line(section)}: {line(entries)}")
        else:
            body = ",\n".join(f"    {line(key)}: {line(entry)}" for key, entry in entries.items())
            parts.append(f"  {line(section)}: {{\n{body}\n  }}")
    target = Path(__file__).with_name("custom.json")
    target.write_text("{\n" + ",\n".join(parts) + "\n}\n", encoding="utf-8")
    print(target, len(value["maps"]), "maps")


if __name__ == "__main__":
    main()
