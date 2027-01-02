# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Collect the site's pictures from the launcher and a local Civ V install. The output stays out of Git."""
import argparse
from contextlib import closing
from io import BytesIO
import json
from pathlib import Path
import re
import shutil
import sqlite3
import sys

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/spectator"))
from catalog import catalogs, map_catalog
from draft import CIVS
from icons import Icons

SIZES = {"civ": 96, "augment": 96, "wonder": 480, "terrain": 256, "flag": 32}
LIVE = ("civ", "yield", "unit", "building", "project", "process", "specialist", "religion", "resource",
        "improvement", "flag", "wonder", "augment", "terrain")
NAMES = ("civ", "unit", "building", "project", "process", "specialist", "religion", "cities", "terrain", "feature",
         "resource", "improvement", "unitclass", "branch", "belief", "augment", "tech")
TYPES = ("terrain", "feature", "improvement", "route", "unitclass", "branch")
# City-states and their quests arrive as English words from the match server.
WORDS = ("civ", "resource", "building", "feature", "unitclass", "religion")


def live_terrain():
    """The map textures named in worldmap.js."""
    code = (ROOT / "tools/spectator/worldmap.js").read_text(encoding="utf-8")
    names = {name for group in re.findall(r'new Set\("([a-z ]+)"\.split', code) for name in group.split()}
    names |= {"terrainhex" + name for name in re.findall(r"(\w+):\"#", re.search(r"const terrain=\{.*?\}", code)[0])}
    names |= {f"ancientafrica{size}city" for size in ("small", "medium", "large")}
    return names | set("mountains mountainsonsnow hills hillsonsnow hillsontundra forest forestonplains jungle marsh "
                       "floodplains ice".split())


def export_live(icons, game, db, folder):
    """Pictures and names for the live map, by the match server's own database numbers."""
    terrain, art, total = live_terrain(), {}, 0
    # One texture holds many icons. Finish each before opening the next.
    for (kind, key), _ in sorted(icons._sources.items(), key=lambda item: (item[1][0], item[0])):
        if kind not in LIVE or kind == "terrain" and key not in terrain:
            continue
        data = icons.get(kind, key)
        if not data:
            continue
        picture = Image.open(BytesIO(data))
        picture.thumbnail((SIZES.get(kind, 64),) * 2, Image.LANCZOS)
        (folder / kind).mkdir(parents=True, exist_ok=True)
        path = folder / kind / f"{key}.webp"
        picture.save(path, quality=82, lossless=kind in ("flag", "yield"))
        art.setdefault(kind, []).append(key)
        total += path.stat().st_size
    for keys in art.values():
        keys.sort()
    main, maps = catalogs(db, game), map_catalog(db, game)
    for code, name in (("zh-CN", "zh"), ("en", "en")):
        names = {kind: maps[code].get(kind) or main[code][kind] for kind in NAMES}
        types = {kind: maps["types"][kind] for kind in TYPES}
        words = {}
        for kind in WORDS if name == "zh" else ():
            english = maps["en"].get(kind) or main["en"][kind]
            words.update({english[key]: text for key, text in names[kind].items() if key in english and english[key] != text})
        (folder / f"names-{name}.json").write_text(json.dumps(dict(names=names, types=types, words=words, art=art), ensure_ascii=False,
                                                              separators=(",", ":")), encoding="utf-8")
    print(sum(map(len, art.values())), "live pictures,", total >> 10, "KB")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--game", type=Path, required=True)
    parser.add_argument("--db", type=Path, required=True, help="Civ5DebugDatabase.db from the cache of a game that has run CHM")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    folder = args.output / "civ"
    folder.mkdir(parents=True, exist_ok=True)
    for name in ("campaign.jpg", "hextech.ico"):
        shutil.copyfile(ROOT / "launcher/assets" / name, args.output / name)
    icons = Icons(args.game, args.db, args.output.with_name(args.output.name + "-cache"))
    with closing(sqlite3.connect(args.db.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        # CHM adds its units and augments when the game loads it.
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='CHM_Augments'").fetchone():
            raise SystemExit(f"{args.db} has no CHM content. Start a CHM game once and use its cached database.")
        for number, code in db.execute("SELECT ID, Type FROM Civilizations WHERE Playable=1").fetchall():
            civ = code.removeprefix("CIVILIZATION_")
            data = icons.get("civ", number)
            if civ not in CIVS or not data:
                raise SystemExit(f"No portrait for {code}")
            Image.open(BytesIO(data)).resize((96, 96), Image.LANCZOS).save(folder / f"{civ}.png", optimize=True)
    export_live(icons, args.game, args.db.resolve(), args.output / "live")
    print(args.output)


if __name__ == "__main__":
    main()
