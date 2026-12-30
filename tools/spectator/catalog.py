"""Resolve the dashboard's display names from the same installation as the game."""
from contextlib import closing
from functools import cache
import json
from pathlib import Path
import re
import sqlite3
import xml.etree.ElementTree as ET


TABLES = {"civ": "Civilizations", "unit": "Units", "tech": "Technologies",
          "building": "Buildings", "project": "Projects", "process": "Processes",
          "specialist": "Specialists", "religion": "Religions", "pantheon": "Beliefs"}

# Script conversion alone leaves some regional names and terms unrecognizable.
_MAINLAND = {
    "衣索比亚": "埃塞俄比亚", "马雅": "玛雅", "马雅金字塔": "玛雅金字塔", "鄂图曼": "奥斯曼",
    "玻里尼西亚": "波利尼西亚", "匈": "匈人", "俄国": "俄罗斯", "契琴伊萨城": "奇琴伊察",
    "阿迪斯阿贝巴": "亚的斯亚贝巴", "凯萨琳堡": "叶卡捷琳堡", "波多": "波尔图",
    "信仰扞卫者": "信仰捍卫者", "禁慾主义": "禁欲主义", "大商业家": "大商人",
    "商业家": "商人", "曼哈顿计画": "曼哈顿计划", "阿波罗计画": "阿波罗计划",
}


@cache
def _characters():
    """OpenCC's table, also embedded in the launcher. The first form is the usual one."""
    table = Path(__file__).resolve().parents[2] / "launcher/assets/opencc/TSCharacters.txt"
    rows = (line.split("\t") for line in table.read_text(encoding="utf-8").splitlines() if "\t" in line)
    return str.maketrans({key: forms.split()[0] for key, forms in rows})


def _simplify(text):
    # The game only includes Traditional Chinese. Convert its localized
    # labels, never player-entered strings.
    text = text.translate(_characters())
    return _MAINLAND.get(text, text)


def _installed_names(game, language):
    """The merged cache can omit inactive languages."""
    assets = Path(game) / "Assets"
    result = {}
    roots = [assets / "Gameplay/XML/NewText"]
    roots.extend(sorted((assets / "DLC").glob("**/Gameplay/XML/Text")))
    for root in roots:
        for file in sorted((root / language).glob("*.xml")):
            for row in ET.parse(file).iterfind("./*/Row[@Tag]"):
                text = row.findtext("Text")
                if text:
                    result[row.get("Tag")] = text
    return result


def _translations(db, game):
    translation = db.with_name("Localization-Merged.db")
    english, chinese = {}, {}
    if translation.is_file():
        with closing(sqlite3.connect(translation.as_uri() + "?mode=ro", uri=True)) as loc:
            available = {name.lower() for name, in loc.execute("SELECT name FROM sqlite_master")}
            if "language_en_us" in available:
                english.update(loc.execute("SELECT Tag, Text FROM Language_en_US"))
            if "language_zh_hant_hk" in available:
                chinese.update(loc.execute("SELECT Tag, Text FROM Language_ZH_HANT_HK"))
    if game:
        english = english or _installed_names(game, "en_US")
        chinese = chinese or _installed_names(game, "ZH_Hant_HK")
    return english, chinese


def _clean(text):
    return re.sub(r"\[.*?]", "", text).strip()


def catalogs(db, game=None):
    """Use string IDs for database objects and exact source names for live city labels."""
    db = Path(db).resolve()
    english, chinese = _translations(db, game)
    en, zh = {}, {}
    with closing(sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)) as conn:
        # CHM inserts localized descriptions directly into the active DB. Retain
        # access to both languages even if the user switched the game language.
        chm = {}
        tables = {name for name, in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        for table in ("CHM_UnitText", "CHM_ProcessText"):
            if table in tables:
                for code, us, hk in conn.execute(f"SELECT Type, EnglishName, ChineseName FROM {table}"):
                    chm[code] = (us, hk)

        for kind, table in {**TABLES, "eras": "Eras"}.items():
            field = "ShortDescription" if kind in ("civ", "pantheon") else "Description"
            query = f"SELECT ID, Type, {field} FROM {table}"
            if kind == "eras":
                query = "SELECT t.ID, e.Type, e.Description FROM Technologies t JOIN Eras e ON t.Era=e.Type"
            en[kind], zh[kind] = {}, {}
            for number, code, tag in conn.execute(query):
                us, hk = chm.get(code, (english.get(tag), chinese.get(tag)))
                label = _clean(us or code.split("_", 1)[-1].replace("_", " ").title())
                en[kind][str(number)] = label
                zh[kind][str(number)] = _simplify(_clean(hk)) if hk else label

        # The DLL reports the rendered name. Only map exact default names so
        # user-supplied labels are preserved. Include conquered city-states.
        for kind, query in (
            ("cities", "SELECT CityName FROM Civilization_CityNames UNION ALL "
                       "SELECT ShortDescription FROM MinorCivilizations"),
            ("leaders", "SELECT Description FROM Leaders"),
        ):
            en[kind], zh[kind] = {}, {}
            for tag, in conn.execute(query):
                us, hk = english.get(tag), chinese.get(tag)
                if not (us and hk):
                    continue
                us, hk = _clean(us), _clean(hk)
                simple = _simplify(hk)
                for name in (tag, us, hk, us.rstrip("'")):
                    en[kind].setdefault(name, us)
                    zh[kind].setdefault(name, simple)

    return {"en": en, "zh-CN": zh}


def map_catalog(db, game):
    """Terrain types are stable across installations. Numeric IDs can differ."""
    english, chinese = _translations(db, game)
    types, en, zh = {}, {}, {}
    tables = {"terrain": "Terrains", "feature": "Features", "resource": "Resources",
              "improvement": "Improvements", "route": "Routes", "unitclass": "UnitClasses",
              "branch": "PolicyBranchTypes", "belief": "Beliefs", "unit": "Units"}
    with closing(sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)) as conn:
        for kind, table in tables.items():
            types[kind], en[kind], zh[kind] = {}, {}, {}
            label = "ShortDescription" if kind == "belief" else "Description"
            for i, code, tag in conn.execute(f"SELECT ID, Type, {label} FROM {table}"):
                key = str(i)
                types[kind][key] = code
                if kind == "unit":
                    continue  # Already localized in the main catalog.
                en[kind][key] = _clean(english.get(tag) or code.split("_", 1)[-1].replace("_", " ").title())
                zh[kind][key] = _simplify(_clean(chinese[tag])) if tag in chinese else en[kind][key]
        path = game / "Assets/DLC/HextechMayhem/CHM_Encyclopedia.json"
        if path.is_file() and conn.execute("SELECT 1 FROM sqlite_master WHERE name='CHM_Augments'").fetchone():
            cards = {card["code"]: card for card in json.loads(path.read_text(encoding="utf-8-sig"))["cards"]}
            en["augment"], zh["augment"] = {}, {}
            for i, code in conn.execute("SELECT CardID,Code FROM CHM_Augments"):
                if code in cards:
                    en["augment"][str(i)] = cards[code]["english"]
                    zh["augment"][str(i)] = _simplify(cards[code]["name"])
    return {"types": types, "en": en, "zh-CN": zh}
