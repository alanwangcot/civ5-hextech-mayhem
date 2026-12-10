"""Build the offline review board from the same data, wording and art as the game."""
import base64
import io
import json
import runpy
from pathlib import Path
from xml.etree import ElementTree

from PIL import Image


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "dist/Hextech Mayhem - Augment Review.html"
ROUND_TEXT=runpy.run_path(str(ROOT / "tools/round_text.py"))
STAGES=[f"R{i}" for i in range(1,9)]
DESIGN = ROOT / "design/pool-next"
SPEED_RULES = runpy.run_path(str(DESIGN / "speed.py"))


dictionaries=ROUND_TEXT["dictionaries"]


def icon(atlas, cell):
    left, top = cell % 5 * 128, cell // 5 * 128
    buf = io.BytesIO()
    atlas.crop((left, top, left + 128, top + 128)).save(buf, format="WEBP", quality=94, method=6)
    return "data:image/webp;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def card_icon(row, sheets):
    sheet = row["sheet"]
    if sheet not in sheets:
        with Image.open(ROOT / f"ui/CHM_{sheet}.dds") as source:
            sheets[sheet] = source.convert("RGBA")
    return icon(sheets[sheet], row["cell"])


def read_review_cards():
    languages = (("en", "en_US"), ("zh", "ZH_HANT_HK"))
    texts = {key: dictionaries(lang) for key, lang in languages}
    other_speeds = {speed:{key:dictionaries(lang,speed) for key,lang in languages}
                    for speed in SPEED_RULES["SPEEDS"][1:]}
    read_catalog = runpy.run_path(str(ROOT / "tools/ui_strings.py"))["read_card_catalog"]
    sheets = {}
    cards = []
    for row in read_catalog(include_pool=False):
        code = row["Code"]
        card = {
            "id": code, "tier": row["Tier"].lower(), "family": row["family"],
            "retired": row["RoundMask"] == 0, "icon": card_icon(row, sheets),
            "turns": [t for i, t in enumerate(ROUND_TEXT["TURNS"]) if row["RoundMask"] & (1 << i)],
            "native": (row["NativeCiv"] or "").removeprefix("CIVILIZATION_"),
            "requires": [label for label, flag in (("barbarians", "NeedsBarbarians"),
                         ("cityStates", "NeedsCityStates"), ("nukes", "NeedsNukes")) if row[flag]],
        }
        prefix = f"TXT_KEY_CHM_{code}_"
        for lang, strings in texts.items():
            card[lang] = {"name": strings[prefix + "NAME"],
                          "family": strings[f"TXT_KEY_CHM_UI_F{card['family']}"],
                          "short": [strings[prefix + "HELP_" + stage] for stage in STAGES],
                          "full": [strings[prefix + "DETAIL_" + stage] for stage in STAGES]}
            for speed, translations in other_speeds.items():
                for field, kind in (("short","HELP"),("full","DETAIL")):
                    lines=[translations[lang][prefix+kind+"_"+stage] for stage in STAGES]
                    if lines!=card[lang][field]:
                        card.setdefault("speedText",{}).setdefault(speed,{}).setdefault(lang,{})[field]=lines
        cards.append(card)
    return cards


def read_expansion(live_cards):
    source = runpy.run_path(str(ROOT / "design/pool-next/build.py"))
    proposals=source["read_proposals"]()
    refs,families=runpy.run_path(str(DESIGN/"art.py"))["art_for"](proposals)
    read_catalog = runpy.run_path(str(ROOT / "tools/ui_strings.py"))["read_card_catalog"]
    rows = {row["Code"]: row for row in read_catalog()}
    sheets = {}
    tiers = {"S": "silver", "G": "gold", "P": "prismatic"}
    by_id = {c["id"]:c for c in live_cards}
    family_exemplars = {c["family"]: c for c in live_cards}
    cards = []
    for p in proposals:
        base = by_id[refs[p["code"]]]
        family = families.get(p["code"], base["family"])
        card = dict(id=p["code"], tier=tiers[p["t"]], family=family, artFrom=base["id"],
                    expansion=True, retired=not p["mask"], source=p["origin"], onlyCiv=p["civ"], gate=p["gate"], designNote=p["note"],
                    turns=[t for i,t in enumerate(source["TURNS"]) if p["mask"] & (1<<i)],
                    native="", requires=[])
        if p["code"] in rows:
            resolved, former = rows[p["code"]], rows[base["id"]]
            if (resolved["sheet"], resolved["cell"]) != (former["sheet"], former["cell"]):
                card["icon"] = card_icon(resolved, sheets)
                del card["artFrom"]
        for lang, effect in (("en","ent"), ("zh","zht")):
            card[lang] = dict(name=p[lang], family=family_exemplars[family][lang]["family"], short=[p[effect]]*len(STAGES),
                              full=[p[effect]]*len(STAGES))
            for speed in SPEED_RULES["SPEEDS"][1:]:
                line=SPEED_RULES["scaled_text"](p["code"],p[effect],speed)
                if line!=p[effect]:
                    card.setdefault("speedText",{}).setdefault(speed,{})[lang]={"effect":line}
        cards.append(card)
    return cards


def read_review_catalog():
    cards = read_review_cards()
    cards.extend(read_expansion(cards))
    checks=runpy.run_path(str(ROOT/"tools/ui_strings.py"))["read_manual_checks"]()
    for card in cards:
        if card["id"] in checks:
            card["manual"]=checks[card["id"]]
    return cards


def build():
    cards = read_review_catalog()
    template = (ROOT / "tools/review_board.html").read_text(encoding="utf-8")
    data = json.dumps(cards, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    marker = "__CHM_AUGMENT_CATALOG__"
    assert template.count(marker) == 1
    OUTPUT.parent.mkdir(exist_ok=True)
    app = (ROOT / "tools/review_board.js").read_text(encoding="utf-8")
    OUTPUT.write_text(template.replace(marker, data).replace("/* APP */", app), encoding="utf-8")
    print(f"{OUTPUT} ({len(cards)} augments)")


if __name__ == "__main__":
    build()
