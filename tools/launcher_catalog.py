"""Export the launcher encyclopedia from a packaged game's cards and text."""

import argparse
from io import BytesIO
import json
from pathlib import Path
import re
import runpy
import sqlite3
import zipfile

CATALOG = "CHM_Encyclopedia.json"
ICONS = "CHM_EncyclopediaIcons.png"
NOTES = "CHM_PatchNotes.json"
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
ROOT = Path(__file__).resolve().parents[1]
POOL_CATALOG = ROOT / "native/pool/CHMPoolCatalog.h"
DRAFT = ROOT / "native/ChmDraft.cpp"
CIVS = {
    "AMERICA": ("美國", "America"), "ARABIA": ("阿拉伯", "Arabia"), "ASSYRIA": ("亞述", "Assyria"),
    "AUSTRIA": ("奧地利", "Austria"), "AZTEC": ("阿茲特克", "the Aztecs"), "BABYLON": ("巴比倫", "Babylon"),
    "BRAZIL": ("巴西", "Brazil"), "CHINA": ("中國", "China"),
    "ENGLAND": ("英格蘭", "England"), "FRANCE": ("法國", "France"),
    "GERMANY": ("德國", "Germany"), "HUNS": ("匈奴", "the Huns"), "INCA": ("印加", "the Inca"),
    "IROQUOIS": ("易洛魁", "the Iroquois"), "JAPAN": ("日本", "Japan"), "MAYA": ("馬雅", "the Maya"),
    "MOROCCO": ("摩洛哥", "Morocco"), "NETHERLANDS": ("荷蘭", "the Netherlands"),
    "OTTOMAN": ("鄂圖曼", "the Ottomans"), "PERSIA": ("波斯", "Persia"), "POLAND": ("波蘭", "Poland"),
    "POLYNESIA": ("玻里尼西亞", "Polynesia"), "PORTUGAL": ("葡萄牙", "Portugal"), "ROME": ("羅馬", "Rome"),
    "SIAM": ("暹羅", "Siam"), "SONGHAI": ("桑海", "Songhai"), "SWEDEN": ("瑞典", "Sweden"),
    "VENICE": ("威尼斯", "Venice"),
}
COAST = ("須有沿海城市", "Requires a coastal city")
RELIGION = ("須啟用宗教", "Requires religion")
ESPIONAGE = ("須啟用間諜", "Requires espionage")
NO_HIGHLANDS = ("高地地圖（含戰略平衡版）不會抽到", "Not offered on Highlands or Highlands (Strategic Balance)")
# Card-specific draft checks from the native Eligible functions, as players see them.
# Rounds, civilizations and the barbarian, city-state and nuclear rules come from the card data.
RENAISSANCE = ("至少有一位玩家進入文藝復興時代", "At least one player must have reached the Renaissance")
CONDITIONS = {
    "S132": [RELIGION, ("凱爾特不會抽到。城市或初始開拓者須鄰接未改良的森林", "Requires an unimproved Forest adjacent to a city or your starting Settler. Excludes the Celts")],
    "S133": [RELIGION, ("衣索比亞不會抽到", "Not offered to Ethiopia")],
    "S134": [("須有尚未與任何主要文明見面的城邦", "Requires a living city-state unknown to all major civilizations")],
    "G146": [("尚未研發建築學。巴比倫、印加與馬雅不會抽到", "Before Construction. Excludes Babylon, the Inca and the Maya")],
    "G148": [COAST, ("尚未研發蒸汽動力。葡萄牙不會抽到", "Before Steam Power. Excludes Portugal")],
    "G149": [("德國與波斯不會抽到", "Not offered to Germany or Persia")],
    "G150": [ESPIONAGE],
    "G152": [ESPIONAGE, RENAISSANCE],
    "G153": [ESPIONAGE, RENAISSANCE],
    "G155": [("須有至少 2 座城市", "Requires at least two cities")],
    "G160": [("僅限第 0 回合且尚未建立首都", "Only on turn 0 before founding your capital")],
    "P145": [("威尼斯不會抽到", "Not offered to Venice")],
    "P148": [("須已研發神學。馬雅不會抽到", "Requires Theology. Excludes the Maya")],
    "P149": [("阿拉伯、蒙古、暹羅、桑海與西班牙不會抽到", "Excludes Arabia, Mongolia, Siam, Songhai and Spain")],
    "G43": [("祖魯與俄羅斯不會抽到", "Not offered to the Zulu or Russia")],
    "P151": [("拜占庭、迦太基、凱爾特、希臘、匈人與波斯不會抽到", "Excludes Byzantium, Carthage, the Celts, Greece, the Huns and Persia")],
    "P153": [("境內須有可開鑿運河的平地", "Requires a suitable flat canal site in your territory")],
    "S30": [RELIGION, ("第5輪起須已創立宗教、有城市信奉宗教，或有可用信仰購買的單位或建築",
                        "From round 5, requires a founded religion, a city with a majority religion, or an available Faith purchase")],
    "S31": [("城市或初始開拓者 3 格內須有沼澤", "Requires Marsh within three tiles of a city or your starting Settler")],
    "S32": [("城市或初始開拓者 3 格內須有湖泊", "Requires a lake within three tiles of a city or your starting Settler")],
    "S33": [("城市或初始開拓者 3 格內須有已發現的石材或大理石", "Requires revealed Stone or Marble within three tiles of a city or your starting Settler")],
    "S48": [("須有音樂家公會", "Requires a Musicians’ Guild")],
    "S49": [("城市或初始開拓者 3 格內須有種植園資源", "Requires a Plantation resource within three tiles of a city or your starting Settler")],
    "S75": [("須有至少兩座人口少於3的城市", "Requires at least two cities with fewer than 3 citizens each")],
    "S118": [ESPIONAGE, ("須有存活的間諜", "Requires a living Spy")],
    "S123": [RELIGION, ("須已建立萬神殿", "Requires a Pantheon")],
    "G32": [("城市或初始開拓者 3 格內須有無森林的凍土", "Requires non-forested Tundra within three tiles of a city or your starting Settler")],
    "G33": [NO_HIGHLANDS],
    "G45": [RELIGION, ("首都須有主流宗教，且有空間放置傳教士", "Requires a majority religion in the capital and room to place a Missionary")],
    "G48": [("須有收藏文物的博物館", "Requires a Museum containing an Artifact")],
    "G60": [("任一己方市中心 10 格內須有雪地或凍土", "Requires Snow or Tundra within 10 tiles of one of your City Centers")],
    "G67": [("城市或初始開拓者 3 格內須有沼澤或氾濫平原", "Requires Marsh or Flood Plains within three tiles of a city or your starting Settler")],
    "S34": [("首都 3 格內須有你境內、沒有資源和改良的雨林",
             "Requires a Jungle tile with no resource or improvement inside your borders within three tiles of your capital")],
    "S35": [COAST], "S36": [COAST], "S47": [COAST], "S50": [COAST], "S51": [COAST],
    "S52": [("擁有金字塔或已採用公民權時不會抽到", "Not offered if you own the Pyramids or have adopted Citizenship")],
    "S62": [COAST],
    "S63": [RELIGION],
    "S64": [RELIGION, ("你創立的宗教已能用信仰購買陸軍單位時不會抽到",
                       "Not offered if your founded religion already lets you buy land units with Faith")],
    "S65": [RELIGION, ("你創立的宗教已能用信仰購買大學時不會抽到",
                       "Not offered if your founded religion already lets you buy Universities with Faith")],
    "S68": [("須有擁有軍隊的同盟城邦", "Requires an allied city-state that has military units")],
    "G35": [COAST],
    "G38": [("你的城市 3 格內須有無主或你境內、沒有資源、改良和地貌、可形成綠洲的平坦沙漠",
             "Requires a flat Desert tile within three tiles of one of your cities, unclaimed or inside your borders, "
             "with no resource, improvement or feature, where an Oasis can form")],
    "G44": [COAST], "G53": [COAST],
    "G54": [("須已研發教育，且你的城市能工作境內的雨林", "Requires Education and a Jungle tile your cities can work")],
    "G57": [COAST], "G61": [COAST], "G68": [COAST],
    "G77": [("須正與主要文明交戰", "Requires a war with a major civilization")],
    "G116": [ESPIONAGE],
    "G126": [("僅限單人遊戲", "Single-player games only")],
    "G136": [ESPIONAGE],
    "S129": [RELIGION, ("須能購買審判官，且境內有其他宗教的信徒", "Requires an available Inquisitor purchase and followers of a rival religion in your cities")],
    "G137": [("須已發現一處無人佔有或屬於你的自然奇觀", "Requires a natural wonder you have found that is unclaimed or yours")],
    "P04": [("擁有佩特拉時不會抽到", "Not offered if you own Petra"),
            ("城市或初始開拓者 3 格內須有至少 3 格非氾濫平原的沙漠", "Requires at least three Desert tiles without Flood Plains within three tiles of a city or your starting Settler")],
    "P13": [NO_HIGHLANDS],
    "P31": [COAST],
    "P32": [("擁有長城時不會抽到", "Not offered if you own the Great Wall")],
    "P34": [COAST],
    "P35": [("須有沿海城市，且其 3 格內有可放置珍珠的海面",
             "Requires a coastal city with a sea tile within three tiles where Pearls can be placed")],
    "P36": [COAST],
    "P37": [("任一己方市中心 10 格內須有海冰", "Requires sea ice within 10 tiles of one of your City Centers")],
    "P39": [("首都 3 格內須有可放置小麥、香蕉、野牛或牛的己方空地，尚未建城時不限",
             "After founding a city, requires an empty tile you own within three tiles of your capital suitable for Wheat, Bananas, Bison or Cattle")],
    "P42": [("須已有首都，且尚無人建成紫禁城", "Requires a capital, and no one may have built the Forbidden Palace")],
    "P44": [RELIGION],
    "P45": [RELIGION, ("僅在你仍可建立萬神殿、且至少剩兩種萬神殿信仰時抽到",
                       "Only while you can still found a Pantheon and at least two Pantheon beliefs remain")],
    "P46": [RELIGION],
    "P53": [("須已結識城邦", "Requires a met city-state")],
    "P55": [COAST],
    "P56": [("英格蘭不會抽到", "Not offered to England")],
    "P58": [("須啟用科研", "Requires science"),
            ("須有生效中的研究協定，或已與某文明滿足簽訂研究協定的條件",
             "Requires an active Research Agreement, or a civilization you meet the conditions to sign one with")],
    "P60": [("須有城市已建成水力、太陽能或核能發電廠", "Requires a city with a Hydro, Solar or Nuclear Plant")],
}


def card_templates(lua):
    """Card text with the game-speed tokens the generated Lua resolves in play."""
    return {tag: json.loads(literal) for tag, literal in LUA_TEXT.findall(lua)}


def quick_card_text(lua):
    # Generated Lua uses Quick-speed amounts as the base of each scaled token.
    nuclear = re.search(r"math\.floor\(\((\d+)\*percent\+33\)/67\)", lua)
    texts = {}
    for tag, value in card_templates(lua).items():
        value = QUICK_AMOUNT.sub(lambda match: str(int(match[1]) * int(match[2])), value)
        if "{nuclearTurn}" in value:
            value = value.replace("{nuclearTurn}", nuclear[1])
        value = re.sub(r"\{faith(\d+)\}", lambda match: str(int(match[1]) * 67 // 1000 * 10), value)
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
            "SELECT CardID, Code, Tier, RoundMask, NativeCiv, NeedsBarbarians, NeedsCityStates, NeedsNukes "
            "FROM CHM_Augments WHERE RoundMask <> 0 "
            "ORDER BY CASE Tier WHEN 'SILVER' THEN 0 WHEN 'GOLD' THEN 1 ELSE 2 END, CardID"
        ).fetchall()


def card_limits(card_id, code, native_civ, only_civs):
    """Civilization and situational checks, in the order a player meets them."""
    limits = []
    if card_id in only_civs:
        zh, en = CIVS[only_civs[card_id]]
        limits.append((f"僅限{zh}", f"Only for {en}"))
    if native_civ:
        zh, en = CIVS[native_civ.removeprefix("CIVILIZATION_")]
        limits.append((f"{zh}不會抽到", f"Not offered to {en}"))
    limits += CONDITIONS.get(code, [])
    return [{"text": zh, "english": en} for zh, en in limits]


def icon_atlas(references, read):
    """Pack shared thumbnails from the exact tiles the in-game card panel uses."""
    from PIL import Image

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
    en_lua = read("UI/CHM_English.lua").decode("utf-8-sig")
    zh, en = quick_card_text(zh_lua), quick_card_text(en_lua)
    # Launchers that predate speed selection read only the Quick text, so the tokens travel alongside it.
    zh_template, en_template = card_templates(zh_lua), card_templates(en_lua)
    art = {code: (family, texture, int(cell)) for code, family, texture, cell in ART.findall(zh_lua)}
    # The engine reads civilization-exclusive pool cards from this generated table, not the database.
    only_civs = {int(card): civ for card, civ in
                 re.findall(r'\{(\d+),\d+,\d+,"CIVILIZATION_(\w+)"\}', POOL_CATALOG.read_text(encoding="utf-8"))}
    references = {}
    cards = []
    for row in draftable_cards(read("CHM_Gameplay.sql").decode("utf-8-sig")):
        card_id, code, tier, mask, native_civ, barbarians, city_states, nukes = row
        family, texture, cell = art[code]
        icon = references.setdefault((texture, cell), len(references))
        prefix = f"TXT_KEY_CHM_{code}_"
        by_effect = {}
        for number in range(1, 9):
            if mask & (1 << (number - 1)):
                tag = f"{prefix}DETAIL_R{number}"
                by_effect.setdefault((zh_template[tag], en_template[tag]), []).append(number)
        effects = []
        for (text_template, english_template), rounds in by_effect.items():
            tag = f"{prefix}DETAIL_R{rounds[0]}"
            effect = {"rounds": rounds, "text": zh[tag], "english": en[tag]}
            if text_template != zh[tag]:
                effect["template"] = text_template
            if english_template != en[tag]:
                effect["englishTemplate"] = english_template
            effects.append(effect)
        cards.append({
            "code": code, "tier": TIERS.index(tier), "name": zh[prefix + "NAME"],
            "english": en[prefix + "NAME"], "family": zh[f"TXT_KEY_CHM_UI_F{family}"], "icon": icon,
            "englishFamily": en[f"TXT_KEY_CHM_UI_F{family}"],
            "barbarians": bool(barbarians), "cityStates": bool(city_states), "nukes": bool(nukes),
            "limits": card_limits(card_id, code, native_civ, only_civs),
            "effects": effects,
        })
    if not cards:
        raise ValueError("The package does not contain draftable cards")
    # Quick-speed turns of the draft rounds, which every other speed scales.
    turns = re.search(r"^const int turns\[\] = \{([\d, ]+)\};", DRAFT.read_text(encoding="utf-8"), re.M)
    data = {"buildId": build_id, "iconSize": ICON_SIZE, "roundTurns": [int(turn) for turn in turns[1].split(",")],
            "cards": cards}
    data.update(runpy.run_path(str(ROOT / "tools/tier_odds.py"))["catalog_odds"]())
    catalog = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return catalog.encode("utf-8"), icon_atlas(references, read)


def write_patch_notes(directory, build_id):
    # Resolve shared sections once. Only the selected channel travels in the ZIP and EXE.
    history = json.loads((ROOT / "launcher/assets/PatchNotes.json").read_text(encoding="utf-8"))
    entries = history["dev" if build_id.endswith("-dev") else "release"]
    for entry in entries:
        entry["sections"] = [history["sections"][name] for name in entry["sections"]]
    data = {"buildId": build_id, "entries": entries}
    (directory / NOTES).write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def write_package_catalog(directory, build_id):
    catalog, icons = encode(build_id, lambda name: (directory / name).read_bytes())
    (directory / CATALOG).write_bytes(catalog)
    (directory / ICONS).write_bytes(icons)
    write_patch_notes(directory, build_id)


def from_archive(archive, dev=False):
    with zipfile.ZipFile(archive) as package:
        def read(name):
            return package.read("HextechMayhem/" + name)

        build_id = read("build-id.txt").decode("utf-8-sig").strip()
        # Each launcher edition carries the catalog of its own channel's packages.
        pattern = r"\d+\.\d+\.\d+-build\d+-dev" if dev else r"\d+\.\d+\.\d+(?:-alpha\d+)?"
        if not re.fullmatch(pattern, build_id):
            raise ValueError("Build the launcher against a multiplayer package of its own channel")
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
    parser.add_argument("--channel", choices=("release", "dev"), default="release")
    args = parser.parse_args()
    dev = args.channel == "dev"
    catalog, icons = from_archive(args.archive, dev)
    args.directory.mkdir(parents=True, exist_ok=True)
    (args.directory / CATALOG).write_bytes(catalog)
    (args.directory / ICONS).write_bytes(icons)
    write_patch_notes(args.directory, json.loads(catalog)["buildId"])
    if args.previous_archive:
        previous_catalog, previous_icons = from_archive(args.previous_archive, dev)
        previous = args.directory / "previous"
        previous.mkdir(exist_ok=True)
        (previous / CATALOG).write_bytes(previous_catalog)
        previous_atlas = previous / ICONS
        if previous_icons == icons:
            previous_atlas.unlink(missing_ok=True)
        else:
            previous_atlas.write_bytes(previous_icons)
