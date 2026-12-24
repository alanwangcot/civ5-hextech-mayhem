"""Build the panel's Lua dictionaries and card index from the game text and rule tables."""
import argparse
import json
import runpy
import sqlite3
from pathlib import Path
import xml.etree.ElementTree as ET


ROOT = Path(__file__).resolve().parents[1]
TIERS = ("SILVER", "GOLD", "PRISMATIC")
# Art belongs to the stable CardID. Moving a card to a different tier retains its illustration.
FAMILIES = (
    0,1,5,10,6,3,4,6,7,15,0,2,0,1,8,5,0,7,8,11,1,0,5,0,3,7,9,8,15,2,
    10,15,1,5,9,2,3,7,4,8,0,6,5,8,8,11,2,3,9,11,7,12,11,8,1,0,8,6,9,2,
    7,7,10,6,12,2,3,9,4,1,0,3,6,8,10,8,7,11,8,11,5,5,13,9,1,0,14,10,6,3,
    6,
)
LANDSCAPES = {13:0, 14:1, 16:2, 24:3, 48:4, 55:5, 58:6, 64:7, 81:8, 89:9}


def read_manual_checks():
    checks = {}
    for filename in ("manual.json", "manual-new.json"):
        checks.update(json.loads((ROOT / "design/pool-next" / filename).read_text(encoding="utf-8")))
    return checks


def read_card_catalog(include_pool=True):
    with sqlite3.connect(":memory:") as db:
        db.row_factory = sqlite3.Row
        db.executescript((ROOT / "gameplay/CHM_Rules.sql").read_text(encoding="utf-8"))
        cards = [dict(row) for row in db.execute("SELECT * FROM CHM_Augments ORDER BY CardID")]
    new_art=json.loads((ROOT / "gameplay/CHM_ExpansionArt.json").read_text(encoding="utf-8"))
    checks = read_manual_checks()
    for card in cards:
        card_id, code = card["CardID"], card["Code"]
        card["playtest"] = code in checks
        if code in new_art:
            family,sheet,cell=new_art[code]
            card.update(family=family,sheet=sheet,cell=cell)
            continue
        if card_id in LANDSCAPES:
            sheet, cell = "Landscapes", LANDSCAPES[card_id]
        elif card_id <= 90:
            original_tier, offset = divmod(card_id - 1, 30)
            page, cell = divmod(offset, 15)
            sheet = f"{'SGP'[original_tier]}{page + 1}"
        else:
            sheet, cell = code, 0
        card.update(family=FAMILIES[card_id - 1], sheet=sheet, cell=cell)
    if include_pool:
        design=ROOT/"design/pool-next"
        proposals=runpy.run_path(str(design/"build.py"))["read_proposals"]()
        refs,families=runpy.run_path(str(design/"art.py"))["art_for"](proposals)
        by_code={c["Code"]:c for c in cards}
        with sqlite3.connect(":memory:") as db:
            db.row_factory=sqlite3.Row
            for name in ("CHM_Rules.sql","CHM_YPools.sql"):
                db.executescript((ROOT/"gameplay"/name).read_text(encoding="utf8"))
            for row in db.execute("SELECT * FROM CHM_Augments WHERE CardID>179 ORDER BY CardID"):
                c=dict(row)
                code=c["Code"]
                art=by_code[refs[code]]
                c.update(playtest=code in checks,family=families.get(code,art["family"]),sheet=art["sheet"],cell=art["cell"])
                cards.append(c)
    # Resolve replacements after shared art so changing one card never changes
    # another card that originally borrowed the same illustration.
    replacements = json.loads((ROOT / "gameplay/CHM_IconArt.json").read_text(encoding="utf-8"))
    for card in cards:
        if card["Code"] in replacements:
            card["sheet"], card["cell"] = replacements[card["Code"]]
    return cards


def write_ui_strings(directory):
    runpy.run_path(str(ROOT / "tools/tier_odds.py"))["write_odds"](directory)
    dictionary=runpy.run_path(str(ROOT / "tools/round_text.py"))["speed_templates"]
    languages = (("en_US", "English"), ("ZH_HANT_HK", "TraditionalChinese"))
    cards = read_card_catalog()
    by_lang = {lang: dictionary(lang) for lang,_ in languages}
    # The combat panel runs in its own Lua context. It only needs the names.
    names = ['local chinese = string.upper(Locale.GetCurrentLanguage().Type) == "ZH_HANT_HK"',
             'CHMCombatNames = {']
    for card in cards:
        key = f"TXT_KEY_CHM_{card['Code']}_NAME"
        en, zh = (json.dumps(by_lang[lang][key], ensure_ascii=False) for lang,_ in languages)
        names.append(f'    [{card["CardID"]}] = chinese and {zh} or {en},')
    (directory / "CHMCombatNames.lua").write_text("\n".join(names + ["}", ""]), encoding="utf-8")
    for language, name in languages:
        strings = by_lang[language]
        lines = [
            "-- Built from the CHM localization XML and Quick-speed reward parameters.",
            "local percent = GameInfo.GameSpeeds[Game.GetGameSpeedType()].ResearchPercent",
            "local dates = Game.ChmGetRoundTurns and Game.ChmGetRoundTurns()",
            "local nuclearTurn = dates and dates[#dates == 6 and 6 or 7] or math.floor((110*percent+33)/67)",
            "local train = GameInfo.GameSpeeds[Game.GetGameSpeedType()].TrainPercent",
            "local function rewardText(s)",
            "    return (s:gsub('{nuclearTurn}', tostring(nuclearTurn)):gsub('{q(%d+)x(%d+)}', function(q,n)",
            "        return tostring(math.floor((tonumber(q)*percent+33)/67)*tonumber(n))",
            "    end):gsub('{faith(%d+)}', function(n)",
            "        return tostring(math.floor(tonumber(n)*train/1000)*10)",
            "    end))",
            "end",
            "CHMStrings = {",
        ]
        for tag, value in sorted(strings.items()):
            literal=json.dumps(value, ensure_ascii=False)
            if "{q" in value or "{nuclearTurn}" in value or "{faith" in value:
                literal=f"rewardText({literal})"
            lines.append(f"    {tag} = {literal},")
        other = "en_US" if language == "ZH_HANT_HK" else "ZH_HANT_HK"
        lines.extend(["}", "CHMCardCatalog = {"])
        for card in cards:
            code, card_id = card["Code"], card["CardID"]
            alt_name = json.dumps(by_lang[other][f"TXT_KEY_CHM_{code}_NAME"], ensure_ascii=False)
            playtest = "playtest=true, " if card["playtest"] else ""
            lines.append(f'    [{card_id}] = {{code="{code}", tier={TIERS.index(card["Tier"])}, '
                         f'family={card["family"]}, texture="CHM_{card["sheet"]}.dds", cell={card["cell"]}, '
                         f'{playtest}altName={alt_name}, roundMask={card["RoundMask"]}}},')
        ordered = sorted((card for card in cards if card["RoundMask"]), key=lambda c: (TIERS.index(c["Tier"]), c["CardID"]))
        lines.extend(["}", "CHMAvailableCards = {", "    " + ", ".join(str(card["CardID"]) for card in ordered)])
        (directory / f"CHM_{name}.lua").write_text("\n".join(lines + ["}", ""]), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    write_ui_strings(parser.parse_args().directory)
