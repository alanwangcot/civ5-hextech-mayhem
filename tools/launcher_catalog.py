"""Export the launcher encyclopedia from a packaged game's cards and text."""

import argparse
from io import BytesIO
import json
from pathlib import Path
import re
import sqlite3
import zipfile

from PIL import Image


CATALOG = "CHM_Encyclopedia.json"
ICONS = "CHM_EncyclopediaIcons.png"
ICON_SIZE = 96
ICON_COLUMNS = 10
TIERS = ("SILVER", "GOLD", "PRISMATIC")
LUA_TEXT = re.compile(
    r'^[ \t]+(TXT_KEY_CHM_(?:[SGP]\d+_(?:NAME|DETAIL_R[1-8])|UI_F\d+)) = '
    r'(?:rewardText\()?("(?:\\.|[^"\\])*")\)?,[ \t]*\r?$',
    re.MULTILINE,
)
ART = re.compile(
    r'^[ \t]+\[\d+\] = \{code="([SGP]\d+)", tier=\d+, family=(\d+), '
    r'texture="(CHM_[A-Za-z0-9_]+\.dds)", cell=(\d+),',
    re.MULTILINE,
)
QUICK_AMOUNT = re.compile(r"\{q(\d+)x(\d+)\}")


def quick_card_text(lua):
    # Generated Lua uses Quick-speed amounts as the base of each scaled token.
    nuclear = re.search(r"math\.floor\(\((\d+)\*percent\+33\)/67\)", lua)
    duel = re.search(r"local duelTurns = percent <= 67 and (\d+)", lua)
    texts = {}
    for tag, literal in LUA_TEXT.findall(lua):
        value = QUICK_AMOUNT.sub(lambda match: str(int(match[1]) * int(match[2])), json.loads(literal))
        if "{nuclearTurn}" in value:
            value = value.replace("{nuclearTurn}", nuclear[1])
        if "{duelTurns}" in value:
            value = value.replace("{duelTurns}", duel[1])
        texts[tag] = value
    return texts


def draftable_cards(gameplay):
    # Read only the generated card table. The rest of the SQL belongs to BNW.
    schema = re.search(r"^CREATE TABLE CHM_Augments\s*\(.*?^\);", gameplay, re.M | re.S)
    if not schema:
        raise ValueError("The package does not contain CHM_Augments")
    with sqlite3.connect(":memory:") as database:
        database.row_factory = sqlite3.Row
        database.execute(schema[0])
        for line in gameplay.splitlines():
            if line.startswith("INSERT INTO CHM_Augments ("):
                database.execute(line)
        return database.execute(
            "SELECT Code, Tier, RoundMask, NeedsBarbarians, NeedsCityStates, NeedsNukes "
            "FROM CHM_Augments WHERE RoundMask <> 0 "
            "ORDER BY CASE Tier WHEN 'SILVER' THEN 0 WHEN 'GOLD' THEN 1 ELSE 2 END, CardID"
        ).fetchall()


def icon_atlas(references, read):
    """Pack shared thumbnails from the exact tiles the in-game card panel uses."""
    sheets = {}
    rows = (len(references) + ICON_COLUMNS - 1) // ICON_COLUMNS
    atlas = Image.new("RGBA", (ICON_COLUMNS * ICON_SIZE, rows * ICON_SIZE))
    for (texture, cell), index in references.items():
        if texture not in sheets:
            with Image.open(BytesIO(read("UI/" + texture))) as source:
                sheets[texture] = source.convert("RGBA")
        x, y = cell % 5 * 128, cell // 5 * 128
        tile = sheets[texture].crop((x, y, x + 128, y + 128))
        tile = tile.resize((ICON_SIZE, ICON_SIZE), Image.Resampling.LANCZOS)
        atlas.paste(tile, (index % ICON_COLUMNS * ICON_SIZE, index // ICON_COLUMNS * ICON_SIZE))
    output = BytesIO()
    atlas.save(output, format="PNG", optimize=True)
    return output.getvalue()


def encode(build_id, read):
    zh_lua = read("UI/CHM_TraditionalChinese.lua").decode("utf-8-sig")
    zh = quick_card_text(zh_lua)
    en = quick_card_text(read("UI/CHM_English.lua").decode("utf-8-sig"))
    art = {code: (family, texture, int(cell)) for code, family, texture, cell in ART.findall(zh_lua)}
    references = {}
    cards = []
    for row in draftable_cards(read("CHM_Gameplay.sql").decode("utf-8-sig")):
        code, tier, mask, barbarians, city_states, nukes = row
        family, texture, cell = art[code]
        icon = references.setdefault((texture, cell), len(references))
        prefix = f"TXT_KEY_CHM_{code}_"
        by_effect = {}
        for number in range(1, 9):
            if mask & (1 << (number - 1)):
                tag = f"{prefix}DETAIL_R{number}"
                effect = (zh[tag], en[tag])
                by_effect.setdefault(effect, []).append(number)
        cards.append({
            "code": code, "tier": TIERS.index(tier), "name": zh[prefix + "NAME"],
            "english": en[prefix + "NAME"], "family": zh[f"TXT_KEY_CHM_UI_F{family}"], "icon": icon,
            "englishFamily": en[f"TXT_KEY_CHM_UI_F{family}"],
            "barbarians": bool(barbarians), "cityStates": bool(city_states), "nukes": bool(nukes),
            "effects": [{"rounds": rounds, "text": text, "english": english}
                        for (text, english), rounds in by_effect.items()],
        })
    if not cards:
        raise ValueError("The package does not contain draftable cards")
    data = {"buildId": build_id, "iconSize": ICON_SIZE, "cards": cards}
    catalog = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return catalog.encode("utf-8"), icon_atlas(references, read)


def write_package_catalog(directory, build_id):
    catalog, icons = encode(build_id, lambda name: (directory / name).read_bytes())
    (directory / CATALOG).write_bytes(catalog)
    (directory / ICONS).write_bytes(icons)


def from_archive(archive):
    with zipfile.ZipFile(archive) as package:
        def read(name):
            return package.read("HextechMayhem/" + name)

        build_id = read("build-id.txt").decode("utf-8-sig").strip()
        if not re.fullmatch(r"\d+\.\d+\.\d+(?:-alpha\d+)?", build_id):
            raise ValueError("Build the launcher against an ordinary multiplayer package")
        if {"HextechMayhem/" + name for name in (CATALOG, ICONS)}.issubset(package.namelist()):
            catalog = read(CATALOG)
            missing_source = "HextechMayhem/UI/CHM_English.lua" not in package.namelist()
            if missing_source or all("englishFamily" in card for card in json.loads(catalog)["cards"]):
                return catalog, read(ICONS)
        return encode(build_id, read)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--previous-archive", type=Path)
    args = parser.parse_args()
    catalog, icons = from_archive(args.archive)
    args.directory.mkdir(parents=True, exist_ok=True)
    (args.directory / CATALOG).write_bytes(catalog)
    (args.directory / ICONS).write_bytes(icons)
    if args.previous_archive:
        previous_catalog, previous_icons = from_archive(args.previous_archive)
        previous = args.directory / "previous"
        previous.mkdir(exist_ok=True)
        (previous / CATALOG).write_bytes(previous_catalog)
        previous_atlas = previous / ICONS
        if previous_icons == icons:
            previous_atlas.unlink(missing_ok=True)
        else:
            previous_atlas.write_bytes(previous_icons)
