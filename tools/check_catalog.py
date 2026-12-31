"""Check draft availability and effect data against the game's localized card text."""
import argparse
import re
import runpy
import sqlite3
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree


ROOT = Path(__file__).resolve().parents[1]
CIV_TABLES = ("Buildings", "BuildingClasses", "Units", "UnitClasses", "Civilizations",
              "Features", "Terrains", "Technologies", "UnitPromotions", "Projects",
              "Resources", "Improvements", "Routes", "Builds", "Eras", "UnitCombatInfos")


def check_unit_icons(db):
    from PIL import Image

    atlas = "CHM_AUGMENT_PROMOTION_ATLAS"
    assert db.execute("SELECT DISTINCT IconAtlas,PortraitIndex FROM UnitPromotions "
                      "WHERE Type GLOB 'PROMOTION_CHM_*'").fetchall() == [(atlas, 0)]
    icons = db.execute("SELECT IconSize,Filename FROM IconTextureAtlases WHERE Atlas=? ORDER BY IconSize",
                       (atlas,)).fetchall()
    assert [size for size, _ in icons] == [32, 45, 64, 256]
    for size, filename in icons:
        with Image.open(ROOT / "ui" / filename) as icon:
            assert icon.size == (size, size) and icon.getchannel("A").getextrema() == (0, 255), filename

    for unit in ("OBSERVATION_BALLOON", "DRONE", "FOX_APOSTLE"):
        icons = db.execute("""
            SELECT a.IconSize, a.Filename FROM Units u
            JOIN IconTextureAtlases a ON a.Atlas IN (u.IconAtlas, u.UnitFlagAtlas)
            WHERE u.Type=? ORDER BY a.IconSize DESC""", ("UNIT_CHM_" + unit,)).fetchall()
        assert [size for size, _ in icons] == [256, 128, 80, 64, 45, 32], unit
        for size, filename in icons:
            with Image.open(ROOT / "ui" / filename) as icon:
                assert icon.size == (size, size), filename
                # Measure the visible symbol, ignoring the antialiased fringe.
                alpha = icon.getchannel("A").point(lambda a: 255 if a >= 128 else 0)
                x0, y0, x1, y1 = alpha.getbbox()
                expected = 22 if size == 32 else round(size * 172 / 256)
                assert abs(max(x1-x0, y1-y0) - expected) <= 1, filename


def check_launcher_limits(db):
    launcher = runpy.run_path(str(ROOT / "tools/launcher_catalog.py"))
    card_limits = launcher["card_limits"]
    highlands = [("高地", "Highlands"), ("戰略平衡", "Strategic Balance")]
    required = {
        "G33": highlands,
        "G40": highlands,
        "P04": highlands,
        "G147": [("衣索比亞不會抽到", "Not offered to Ethiopia")],
        "G162": [("種植園資源", "Plantation resource")],
        "G43": [("祖魯", "Zulu"), ("俄羅斯", "Russia")],
        "P13": [("印加", "Inca"), *highlands],
        "P56": [("中國", "China"), ("英格蘭", "England")],
        "P58": [("科研", "science"), ("研究協定", "Research Agreement")],
    }
    # These offer requirements belong in the wiki, even when removed from the card text.
    filters = launcher["CONDITIONS"]
    for code in ("S35 S36 S47 S48 S50 S51 S75 S118 S123 S129 G35 G44 G48 G53 G54 G57 G60 G61 "
                 "P31 P32 P34 P35 P36 P37 P55 P56").split():
        assert all(filters[code][0]), code
    # P53 only checks whether the chosen city-state has been met when spending the charge.
    assert "P53" not in filters
    for code, terms in required.items():
        row = db.execute("SELECT CardID, Code, NativeCiv FROM CHM_Augments WHERE Code=?", (code,)).fetchone()
        limits = card_limits(*row, {})
        for zh, en in terms:
            assert any(zh in limit["text"] and en in limit["english"] for limit in limits), (code, zh, en)


def check(stock):
    db = sqlite3.connect(":memory:")
    db.execute("PRAGMA foreign_keys = ON")
    db.executescript((ROOT / "gameplay/CHM_Rules.sql").read_text(encoding="utf-8"))
    texts = ElementTree.parse(ROOT / "Hextech Mayhem - Localization.xml")
    catalogs = {locale.tag: {r.get("Tag"): r.findtext("Text") for r in locale} for locale in texts.getroot()}
    english = catalogs["Language_en_US"]
    traditional = catalogs["Language_ZH_HANT_HK"]
    assert english.keys() == traditional.keys(), "Missing English or Traditional Chinese localization"
    for locale, translations in catalogs.items():
        if locale not in ("Language_ZH_HANT_HK", "Language_en_US"):
            assert translations == english, f"{locale} has diverged from the English fallback"
    db.executescript((ROOT / "gameplay/CHM_YPools.sql").read_text(encoding="utf-8"))
    check_launcher_limits(db)
    cards = db.execute("SELECT * FROM CHM_Augments ORDER BY CardID").fetchall()
    db.executescript((ROOT/"gameplay/CHM_ZRoundValues.sql").read_text(encoding="utf-8"))
    dictionary=runpy.run_path(str(ROOT/"tools/round_text.py"))["dictionaries"]
    english,traditional=dictionary("en_US"),dictionary("ZH_HANT_HK")
    assert english.keys()==traditional.keys()
    # New cards append to the saved numerical IDs even when their tier differs.
    expected_codes = [f"{group}{number:02d}" for group in "SGP" for number in range(1, 31)] + ["G31"]
    expected_codes[15] = "G135"  # ID 16 was drawn as gold while still shown as S16
    expected_codes[13] = "G144"  # ID 14 moved from silver to gold
    expected_codes[56] = "P155"  # ID 57 moved from gold to prismatic
    expected_codes += [f"S{i}" for i in range(31,61)]+["G48"]
    expected_codes += [f"G{i}" for i in range(32,62) if i not in (39,48)]
    expected_codes += [f"P{i}" for i in range(31,61) if i!=51]
    design = ROOT / "design/pool-next"
    proposals = [c for c in runpy.run_path(str(design/"build.py"))["read_proposals"]() if c["mask"] or c["withdrawn"]]
    scaled_text = runpy.run_path(str(design/"speed.py"))["scaled_text"]
    pool = {c["id"]:c for c in proposals}
    assert len(pool)==250 and len(cards)==len(expected_codes)+len(pool)
    library = {c["CardID"]: c for c in runpy.run_path(str(ROOT/"tools/ui_strings.py"))["read_card_catalog"]()}
    assert set(library)=={c[0] for c in cards} and sum(bool(c[3]) for c in cards)==415
    header = (ROOT / "native/pool/CHMPoolCatalog.h").read_text(encoding="ascii")
    table = header.split("draftGroup[LastID+1]={", 1)[1].split("};", 1)[0]
    groups = list(map(int, re.findall(r"\d+", table)))
    assert len(groups)==max(library)+1
    for card_id, card in library.items():
        family = english[f"TXT_KEY_CHM_UI_F{card['family']}"]
        expected = 2 if family in ("Combat", "Recruitment", "Mobility", "Diplomacy", "Atomic project", "Exploration") else 1
        assert groups[card_id]==expected, (card["Code"], "run tools/sync_pool.py")
    localized = {(lang,speed):dictionary(lang,speed) for lang in ("en_US","ZH_HANT_HK") for speed in (67,100,150,300)}
    icon_uses = Counter((c["sheet"], c["cell"]) for c in library.values() if c["RoundMask"])
    # New IDs stay clear of every legacy tier swap, including G144 (ID 14).
    for prefix,first,base,masks in (
        ("S",132,200,[7]),
        ("S",134,200,[7]),
        ("G",145,400,[31,7,124,112,240,248,255,255,255,255,30,240,255,255,63]),
        ("P",145,600,[7,255,255,56,120,0,7,248]),
        ("P",154,600,[255]),
    ):
        for number,mask in enumerate(masks,first):
            row=library[base+number]
            assert (row["Code"],row["RoundMask"])==(prefix+str(number),mask)
            if mask: assert icon_uses[row["sheet"], row["cell"]] == 1, row["Code"]
    assert library[133]["Code"]=="G43" and library[133]["RoundMask"]==124
    plantation=library[562]
    assert (plantation["Code"],plantation["RoundMask"],pool[562]["t"])==("G162",255,"G")
    assert icon_uses[plantation["sheet"],plantation["cell"]]==1
    stele=library[333]
    assert (stele["Code"],stele["RoundMask"],pool[333]["t"])==("G161",7,"G")
    assert icon_uses[stele["sheet"],stele["cell"]]==1
    assert english["TXT_KEY_CHM_G161_NAME"]=="Faith Set in Stone"
    assert traditional["TXT_KEY_CHM_G161_NAME"]=="有碑有保庇"
    canals=library[753]
    assert (canals["Code"],canals["RoundMask"],pool[753]["t"])==("G163",252,"G")
    assert icon_uses[canals["sheet"],canals["cell"]]==1
    assert english["TXT_KEY_CHM_G163_NAME"]=="Strait Through"
    library_card=library[261]
    assert (library_card["Code"],library_card["RoundMask"],pool[261]["t"])==("G164",255,"G")
    assert english["TXT_KEY_CHM_G164_NAME"]=="Required Reading"
    assert traditional["TXT_KEY_CHM_G164_NAME"]=="開卷有益"
    voyage=library[744]
    assert (voyage["Code"],voyage["RoundMask"],pool[744]["t"])==("G160",1,"G")
    assert icon_uses[voyage["sheet"],voyage["cell"]]==1
    assert english["TXT_KEY_CHM_G160_NAME"]=="The Great Voyage"
    assert traditional["TXT_KEY_CHM_G160_NAME"]=="庫佩的遠行"
    assert english["TXT_KEY_CHM_P145_NAME"]=="Founding Fathers"
    for (lang, speed), table in localized.items():
        # The levy threshold stays at four even though the per-citizen reward scales.
        levy = table["TXT_KEY_CHM_S131_DETAIL_R2"]
        reward = (4 * speed + 33) // 67
        if lang == "en_US":
            assert "4 Population" in levy and f"{reward} Production per citizen" in levy, levy
        else:
            assert "4 人口" in levy and f"再加 {reward} 生產力" in levy, levy
        for key, text in table.items():
            if re.fullmatch(r"TXT_KEY_CHM_[SGP]\d+_(HELP|DETAIL|PREVIEW)(_R[1-8])?", key):
                assert not re.search(r"\b(?:Requires (?:a |Education|Snow|sea ice|at least)|Unavailable (?:to|if)|Turn \d+ only\.|to be offered\b)|"
                                     r"須已有沿海城市|才會出現|不會出現|不會抽到|僅限第 ?\d+ 回合", text), (key, text)
    # Resolving the actual unit in a preview must not change the ongoing effect.
    for (lang,speed),table in localized.items():
        stop = "。" if lang=="ZH_HANT_HK" else ". "
        for code in ("G19","P03","P15","P24"):
            for rnd in range(1,9):
                preview = table[f"TXT_KEY_CHM_{code}_PREVIEW_R{rnd}"]
                effect = preview.partition(stop)[2]
                assert "{1_Unit}" in preview and effect, (code,lang,speed,rnd)
                for kind in ("HELP","DETAIL"):
                    description = table[f"TXT_KEY_CHM_{code}_{kind}_R{rnd}"]
                    assert description.partition(stop)[2] == effect, (code,lang,speed,rnd,kind)
    # Eligibility limits from the augment design.
    barbs = {"S19", "P19"}
    minors = {"S20", "G20", "P20"}
    natives = {"G06": "ASSYRIA", "G09": "MAYA", "P155": "ENGLAND", "P07": "POLAND",
               "P12": "PERSIA", "P13": "INCA", "P22": "ROME"}
    retired = {"S05","S11","S15","S23","S28","G10","G13","G28","P08","P19"}
    masks = {"S07":7,"S08":31,"S18":14,"S19":7,"S29":62,"S30":248,"G04":254,"G08":15,"G21":12,"S21":63,"G11":254,"P03":255,"P06":240,"P07":252,"P09":252,"P10":3,"P21":248,"P23":252,"P24":252,"P27":64,"S26":248,"P25":252}
    for index, (card_id, code, tier, mask, civ, barb, minor, nuke, effect) in enumerate(cards):
        if card_id in pool:
            proposal=pool[card_id]
            assert code==proposal["code"] and tier=={"S":"SILVER","G":"GOLD","P":"PRISMATIC"}[proposal["t"]] and mask==proposal["mask"]
            if code=="S124": assert (mask,barb)==(254,0)
            assert library[card_id]["Code"]==code and (ROOT/"ui"/("CHM_"+library[card_id]["sheet"]+".dds")).is_file(), code
            for (lang,speed),table in localized.items():
                title,text=(proposal["en"],proposal["ent"]) if lang=="en_US" else (proposal["zh"],proposal["zht"])
                assert table["TXT_KEY_CHM_"+code+"_NAME"]==title
                actual=scaled_text(code,text,speed)
                for rnd in range(1,9):
                    for kind in ("DETAIL","HELP"):
                        assert table[f"TXT_KEY_CHM_{code}_{kind}_R{rnd}"]==actual,(code,lang,speed,rnd)
            continue
        assert card_id == index + 1 and code == expected_codes[index]
        expected_tier={"P45":"GOLD","P54":"GOLD","P57":"GOLD","G48":"SILVER"}.get(code,{"S":"SILVER","G":"GOLD","P":"PRISMATIC"}[code[0]])
        assert tier == expected_tier
        if card_id<=91:
            assert mask == (0 if code in retired else masks.get(code,3 if int(code[1:])<=3 else 255)), (code,mask)
            assert civ == ("CIVILIZATION_" + natives[code] if code in natives else None)
            assert (bool(barb),bool(minor),bool(nuke)) == (code in barbs,code in minors,code=="P27")
        else:
            assert 0<mask<=255
        assert effect
        if card_id<=91: assert db.execute("SELECT 1 FROM CHM_Triggers WHERE CardID=?", (card_id,)).fetchone()
        for catalog in (english,traditional):
            descriptions=[catalog[f"TXT_KEY_CHM_{code}_DETAIL_R{r}"] for r in range(1,9)]
            assert all(descriptions)
            if card_id>91: continue  # Expansion cards describe fixed rules, including game-native yields.
            for name,*values in db.execute("SELECT Name,R1,R2,R3,R4,R5,R6,R7,R8 FROM CHM_RoundValues WHERE CardID=?",(card_id,)):
                if len(set(values))<=1: continue
                for i,amount in enumerate(values):
                    if name in ("XP","Experience") and not amount: continue
                    numbers={int(m.replace(",","")) for m in re.findall(r"\d+(?:,\d{3})*",descriptions[i])}
                    assert amount in numbers,(code,name,i+1,amount,descriptions[i])
    if stock:
        conn = sqlite3.connect(stock.resolve().as_uri() + "?mode=ro", uri=True)
        available = {v for t in CIV_TABLES for (v,) in conn.execute(f"SELECT Type FROM {t}")}
        refs = {v for (v,) in db.execute("SELECT GameType FROM CHM_References UNION SELECT NativeCiv "
                                         "FROM CHM_Augments WHERE NativeCiv IS NOT NULL")}
        # Replay the extension against a private copy of the actual stock schema and rows.
        stock_copy=sqlite3.connect(":memory:")
        conn.backup(stock_copy)
        stock_copy.execute("DELETE FROM UnitPromotions WHERE Type LIKE 'PROMOTION_CHM_%'")
        for path in sorted((ROOT/"gameplay").glob("*Promotions.sql")):
            stock_copy.executescript(path.read_text(encoding="utf-8"))
        stock_copy.execute("CREATE TABLE IF NOT EXISTS CHM_PromotionText(Type TEXT PRIMARY KEY, EnglishName TEXT, EnglishHelp TEXT, ChineseName TEXT, ChineseHelp TEXT)")
        for path in sorted((ROOT/"gameplay/stock").glob("*.sql")):
            stock_copy.executescript(path.read_text(encoding="utf-8-sig"))
        available = {v for t in CIV_TABLES for (v,) in stock_copy.execute(f"SELECT Type FROM {t}")}
        check_unit_icons(stock_copy)
        # Owner-only bonuses are restored by ApplyOwnerPromotions. The
        # Apostle's native religious penalty expires along with its preaching.
        dropped = {t for (t,) in stock_copy.execute("SELECT Type FROM UnitPromotions "
            "WHERE Type GLOB 'PROMOTION_CHM_*' AND LostWithUpgrade=1")}
        assert dropped=={"PROMOTION_CHM_"+key for key in
                         ("FOX_APOSTLE","PRIZE_CREW","SHOOT_AND_SCOOT","EYES_ON_THE_ROAD")},dropped
        assert stock_copy.execute("SELECT LostWithUpgrade FROM UnitPromotions "
                                  "WHERE Type='PROMOTION_EXTRA_SIGHT_II'").fetchone()==(1,)
        for name in ("EXTRA_MOVES_I","GOODY_HUT_PICKER","LOGISTICS","SECOND_ATTACK","BOARDING_PARTY_1",
                     "MEDIC","TARGETING_1","TARGETING_2","AMPHIBIOUS"):
            assert stock_copy.execute("SELECT LostWithUpgrade FROM UnitPromotions WHERE Type=?",
                                      ("PROMOTION_"+name,)).fetchone()==(0,),name
        # Strategic View can request the icons during loading as well as in the map UI.
        manifest = ElementTree.parse(ROOT / "packaging/CHM.Civ5Pkg")
        for section in ("Gameplay", "UISkin/Skin", "UISkin/GameplaySkin"):
            assert "Art" in [node.text for node in manifest.findall(section + "/Directory")], section
        for landmark in ("CHM_BEACON", "CHM_ATLANTIS_PLATFORM", "CHM_CANAL"):
            icon = stock_copy.execute("SELECT Asset FROM ArtDefine_StrategicView "
                                      "WHERE StrategicViewType=? AND TileType='Improvement'",
                                      ("ART_DEF_IMPROVEMENT_" + landmark,)).fetchone()
            assert icon and (ROOT / "art/improvements" / icon[0]).is_file(), (landmark, icon)
        assert stock_copy.execute("SELECT CombatPercent,LostWithUpgrade,CannotBeChosen FROM UnitPromotions "
                                  "WHERE Type='PROMOTION_CHM_ARMY'").fetchall()==[(20,0,1)]
        for rank in ("CORPS","FIELD_ARMY"):
            assert stock_copy.execute("SELECT CombatPercent,LostWithUpgrade,CannotBeChosen FROM UnitPromotions "
                                      "WHERE Type=?",("PROMOTION_CHM_"+rank,)).fetchall()==[(0,0,1)]
        assert stock_copy.execute("SELECT MovesChange,ExtraNavalMovement FROM UnitPromotions WHERE Type='PROMOTION_CHM_BLITZ_DELIVERY'").fetchall()==[(1,1)]
        assert stock_copy.execute("SELECT COUNT(*) FROM Unit_Builds WHERE UnitType='UNIT_WORKBOAT' AND BuildType='BUILD_FEITORIA'").fetchone()==(1,)
        # Some SDK lookups are shared across cards (e.g. strongest-trainable-unit selection).
        prefixes = "BUILD|BUILDING|BUILDINGCLASS|CIVILIZATION|ERA|FEATURE|IMPROVEMENT|PROMOTION|PROJECT|RESOURCE|TECH|TERRAIN|UNIT|UNITCLASS|UNITCOMBAT"
        pattern = re.compile(r'"((?:' + prefixes + r')_[A-Z_]+)"')
        for path in (ROOT / "native").rglob("*.cpp"):
            refs.update(pattern.findall(path.read_text(encoding="utf-8")))
        assert not refs - available, sorted(refs - available)
        terrace = conn.execute("SELECT PrereqTech FROM Builds JOIN Unit_Builds ON BuildType=Type "
                               "WHERE Type='BUILD_TERRACE_FARM' AND UnitType='UNIT_WORKER'").fetchone()
        assert terrace == ("TECH_CONSTRUCTION",), "P13 must use the stock Worker build and Construction"
    print(f"415 active cards and {len(cards)} saved card IDs: English and Traditional Chinese, 4 game speeds, 8 rounds, and {db.execute('SELECT count(*) FROM CHM_Values').fetchone()[0]} effect parameters verified")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stock", type=Path, help="also verify Civ V references in a BNW debug database")
    check(parser.parse_args().stock)
