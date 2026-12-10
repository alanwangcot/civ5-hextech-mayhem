"""Resolve the exact text of a draft at each Quick-speed turn."""
import runpy
import re
import sqlite3
from functools import lru_cache
from pathlib import Path
from xml.etree import ElementTree


ROOT = Path(__file__).resolve().parents[1]
TURNS = (0, 10, 25, 40, 60, 85, 110, 130)
NUMBER = re.compile(r"(?<![\d{])\d+(?:,\d{3})*(?![\d_])")


def interpolate(anchors, turn):
    if turn <= 60:
        left, right, offset, span = anchors[0], anchors[1], turn, 60
    else:
        left, right, offset, span = anchors[1], anchors[2], turn - 60, 70
    return (left*(span-offset) + right*offset + span//2)//span


def series(texts, turn):
    # Preserve the nearest anchor's unit names, articles and plural forms.
    anchor = min(range(3), key=lambda i: abs((0,60,130)[i]-turn))
    original = texts[anchor]
    numbers = [NUMBER.findall(text) for text in texts]
    if len({len(items) for items in numbers})!=1: return original
    values = iter(interpolate([int(s.replace(",", "")) for s in column],turn)
                  for column in zip(*numbers))
    def number(match):
        amount=next(values)
        return f"{amount:,}" if "," in match.group() else str(amount)
    return NUMBER.sub(number,original)


@lru_cache(maxsize=2)
def quick_strings(language):
    strings = {}
    for rel in ("Hextech Mayhem - Localization.xml", "ui/CHM_UI_Text.xml", "gameplay/CHM_ExpansionText.xml"):
        section = ElementTree.parse(ROOT / rel).find("Language_" + language)
        strings.update({row.get("Tag"): row.findtext("Text") for row in section})
    zh = language == "ZH_HANT_HK"
    for key in list(strings):
        if not key.endswith("_EARLY"): continue
        base = key[:-5]
        texts = [strings[base + suffix] for suffix in ("EARLY","MID","LATE")]
        for i, turn in enumerate(TURNS):
            strings[base+f"R{i+1}"] = (texts[0 if i<=2 else 1 if i<=5 else 2]
                                        if base.startswith("TXT_KEY_CHM_P24_") else series(texts,turn))
    for key,value in list(strings.items()):
        if key.endswith("_HELP"):
            for i in range(1,9):
                strings.setdefault(f"{key}_R{i}",value)
                strings.setdefault(f"{key[:-5]}_DETAIL_R{i}",value)
    for i in range(8):
        def card(code,en,tw,preview=None):
            prefix = f"TXT_KEY_CHM_{code}_"
            for key in ("HELP", "DETAIL"):
                strings[f"{prefix}{key}_R{i+1}"] = tw if zh else en
            if preview:
                strings[f"{prefix}PREVIEW_R{i+1}"] = preview[1 if zh else 0]
        def platoon(number,unit,xp):
            if zh: return f"{number} 支{unit}" + (f"（每支 {xp} 經驗）" if xp else "")
            return f"{number} {unit}" + (f" ({xp} XP each)" if xp else "")
        horse = (("騎手","騎士","近代騎兵") if zh else ("Horseman","Knight","Cavalry"))[0 if i<5 else 1 if i<7 else 2]
        n = (1,1,1,2,2,1,1,1)[i]
        if not zh and n>1: horse="Horsemen"
        steeds=platoon(n,horse,(0,15,30,0,15,0,15,0)[i])
        card("G05",f"Gain 2 Horses permanently and {steeds} at your capital. Use your civilization’s replacement.",f"永久獲得 2 匹馬，並在首都獲得{steeds}。適用本文明的替代兵種。")
        n=(1,1,1,1,2,2,2,3)[i]
        troop=(("勇士","槍兵","長槍兵","火槍兵") if zh else ("Warrior","Spearman","Pikemen","Musketmen"))[0 if i<2 else 1 if i<5 else 2 if i==5 else 3]
        if not zh and n==2 and troop=="Spearman": troop="Spearmen"
        force=platoon(n,troop,(0,15,0,15,0,0,0,0)[i])
        def gates(unit):
            return (f"Gain {unit} (your civilization’s replacement). Twice per turn, transfer a land military unit between your cities. It keeps its remaining Movement. The destination must have a free tile with no adjacent enemy.",
                    f"獲得{unit}，適用本文明替代兵種。每回合可將陸軍在己方城市間轉移兩次，保留剩餘移動力；目的地須有空位，且相鄰格沒有敵軍。")
        card("P15",*gates(force),preview=gates(platoon(n,"{1_Unit}",(0,15,0,15,0,0,0,0)[i])))
        xp=min(TURNS[i],25)
        card("S46", f"Gain an Archer or its civilization replacement with {xp} XP.",
             f"獲得 1 支弓箭手或本文明替代兵種，初始經驗值為 {xp}。")
        card("S18","Your capital gains +1 Science and +1 Culture per turn. A Library adds +1 Science and an Amphitheater adds +1 Culture.","首都每回合 +1 科技、+1 文化。圖書館再 +1 科技，圓形劇場再 +1 文化。")
        card("S21","Gain 50 Gold every 7 turns after choosing this augment, up to four times (200 Gold total).","自選取日起，每過 7 回合獲得 50 金幣，最多 4 次，合計 200 金幣。")
        card("G12","Your intact Mines yield +2 Gold.","己方完好的礦場 +2 金幣。")
        for key in ("HELP","DETAIL","PREVIEW"):
            tag=f"TXT_KEY_CHM_G19_{key}_R{i+1}"
            suffix=" 贈送的部隊以 30 經驗值登場。" if zh else " The granted unit starts with 30 XP."
            if tag in strings and suffix.strip() not in strings[tag]: strings[tag]+=suffix
        card("G25","Hills with an unpillaged improvement yield +1 Food. Empire-wide Happiness increases by 1.","有完好改良設施的丘陵地塊產出 +1 糧食。帝國幸福度 +1。")
        card("P04","Non-Flood-Plains Desert yields +1 Food and +1 Production, including city centers. You can no longer build Petra. Any Production already invested in Petra is refunded as Gold.","泛濫平原以外的沙漠（含城市中心）+1 糧食、+1 生產力。你無法再建造佩特拉；已投入佩特拉的生產力等額退為金幣。")
        gold=(100,130,170,210,250,310,380,450)[i]
        card("P11",f"Gain {gold} Gold. Once per era, finish a World Wonder already in production for 2 Gold per remaining Production.",f"獲得 {gold} 金幣。每時代一次，以每點剩餘生產力 2 金幣的價格，完成正在建造的世界奇觀。")
        card("P13","Gain a Worker. After researching Construction, your Workers can build Incan Terrace Farms on eligible Hills.","獲得 1 名工人。研究「建築學」後，工人可依原版規則在合適的丘陵建造印加梯田。")
        card("P14","Your next 6 non-nuclear land military units killed in combat return next turn at full HP near your city closest to their defeat. They retain XP and promotions. If deployment is blocked, the unit waits for space.","接下來 6 支在戰鬥中陣亡的非核陸軍，於下個己方回合在距陣亡處最近的己方城市附近滿血歸隊，保留經驗與晉升。沒有合法空位時會等待部署。")
    return strings
# Fixed payouts in the expansion modules do not vary by draft round. The SQL table
# supplies the other eight-value sequences. A number is marked only if it matches
# an entire sequence in its card; another number that happens to match in one round
# retains its own meaning. Percentages, resource counts and passive yields stay literal.
FIXED_REWARDS = {
    "S33": (15,), "S35": (12,), "S37": (12,), "S40": (20,), "S48": (40,),
    "S55": (20,), "G45": (25,), "G55": (15,), "G60": (30,), "P50": (60,250),
    "P52": (50,), "P59": (150,300,500),
}
ROUND_KEY = re.compile(r"TXT_KEY_CHM_([SGP]\d+)_(.+)_R1$")
SPEED_MARK = re.compile(r"\{q(\d+)x(\d+)\}")
# BNW's Faith price for a unit FaithCost: train speed, rounded down to tens.
FAITH_MARK = re.compile(r"\{faith(\d+)\}")
CARD_EFFECT = re.compile(r"TXT_KEY_CHM_[SGP]\d+_(?:HELP|DETAIL|PREVIEW)(?:_\w+)?$")
TEXT_TOKEN = re.compile(r"(\{[^{}]+\}|\[[A-Z][^\[\]]*\])")


def format_card_effect(text, traditional_chinese):
    """Use one vocabulary for both authored and generated card descriptions."""
    if traditional_chinese:
        vocabulary = (
            ("快樂度", "幸福度"), ("科研", "科技值"), ("產能", "生產力"),
            ("地格", "地塊"), ("普通建築", "一般建築"), ("無償獲得", "免費獲得"),
            ("選牌後", "選取後"), ("領牌後", "選取後"), ("選牌時", "選取時"), ("符文", "海克斯"),
            ("滿血歸隊", "以完整生命值歸隊"), ("同額賞金", "等額金幣"),
            ("守家", "防守己方領土"), ("造兵生產力", "軍事單位生產力"), ("食物", "糧食"),
        )
        # Keep count, bonus sign and percentage together. Leave markup and
        # speed tokens intact so the same text can render in every language UI.
        value = r"[+−-]?\d+(?:,\d{3})*(?::\d+)?%?"
        han = r"[\u3400-\u9fff]"
        for before, after in vocabulary:
            text = text.replace(before, after)
        text = re.sub(r"(?<=\d)\s*枚(?=[^。；，]{0,12}海克斯)", " 張", text)
        text = re.sub(r"([+−-])\s+(?=\d)", r"\1", text)
        text = re.sub(r"(\d\s*)科技(?!值)", r"\1科技值", text)
        # A yield amount reads "N 文化值". A text part that starts here follows a number token.
        text = re.sub(r"(?:(?<=\d)|^)(\s*)文化(?!值)", r"\1文化值", text)
        text = re.sub(r"(?<=" + han + r")(?=" + value + ")", " ", text)
        text = re.sub("(" + value + r")(?=" + han + ")", r"\1 ", text)
        text = re.sub(r" *([，。、；：！？）]) *", r"\1", text)
        text = re.sub(r"（ *", "（", text)
        return text
    for before, after in (
        ("go straight on Intercept duty", "immediately enter Intercept mode"),
        ("pay out immediately", "grant their rewards immediately"),
        ("payout", "reward"), ("hit points", "HP"), ("Hit Points", "HP"),
        ("trade-route slot", "trade route slot"), ("per-turn income", "income per turn"),
        (" gets +", " gains +"), (" get +", " gain +"),
        ("Use your civilization’s replacement.", "Receive your civilization’s unique replacement, if applicable."),
    ):
        text = text.replace(before, after)
    return text


@lru_cache(maxsize=1)
def reward_series():
    eligible={code:{(v,)*8 for v in values} for code,values in FIXED_REWARDS.items()}
    with sqlite3.connect(":memory:") as db:
        for rel in ("CHM_Rules.sql","CHM_ZRoundValues.sql"):
            db.executescript((ROOT / "gameplay" / rel).read_text(encoding="utf-8"))
        for code,*values in db.execute("SELECT a.Code,R1,R2,R3,R4,R5,R6,R7,R8 FROM CHM_RoundValues "
                                       "JOIN CHM_Augments a USING(CardID) WHERE SpeedScaled=1"):
            eligible.setdefault(code,set()).add(tuple(values))
    return eligible


@lru_cache(maxsize=2)
def speed_templates(language):
    templates=quick_strings(language).copy()
    for key in list(templates):
        group=ROUND_KEY.fullmatch(key)
        if not group: continue
        code=group[1]
        if code=="P27":
            for n in range(1,9):
                tag=key[:-1]+str(n)
                templates[tag]=templates[tag].replace("110","{nuclearTurn}",1)
            continue
        if code not in reward_series(): continue
        tags=[key[:-1]+str(n) for n in range(1,9)]
        texts=[templates[tag] for tag in tags]
        matches=[list(NUMBER.finditer(t)) for t in texts]
        if len({len(m) for m in matches})!=1:
            raise ValueError(f"{key}: different number of numeric tokens across rounds")
        changes=[{} for _ in tags]
        for column in zip(*matches):
            values=tuple(int(m[0].replace(",","")) for m in column)
            if any(t[m.end():].lstrip().startswith(("%","％")) for t,m in zip(texts,column)): continue
            if code=="S21" and values==(200,)*8:
                # Four payments, each individually rounded by the DLL.
                amounts, multiplier=(50,)*8,4
            elif code=="S21" and values==(7,)*8 or values in reward_series()[code]:
                amounts,multiplier=values,1
            else: continue
            for i,m in enumerate(column):
                changes[i][m.start()]="{q%dx%d}"%(amounts[i],multiplier)
        for i,tag in enumerate(tags):
            templates[tag]=NUMBER.sub(lambda m: changes[i].get(m.start(),m[0]),texts[i])
    design=ROOT/"design/pool-next"
    speed_rules=runpy.run_path(str(design/"speed.py"))
    for card in runpy.run_path(str(design/"build.py"))["read_proposals"]():
        if not (card["mask"] or card["withdrawn"]):continue
        prefix="TXT_KEY_CHM_"+card["code"]+"_"
        zh=language=="ZH_HANT_HK"
        templates[prefix+"NAME"]=card["zh" if zh else "en"]
        scaled=speed_rules["VARIABLE"].get(card["code"],())
        effect=speed_rules["NUMBER"].sub(lambda m: "{q"+m[0]+"x1}" if int(m[0]) in scaled else m[0],card["zht" if zh else "ent"])
        if card["code"]=="G77": effect=effect.replace("15","{duelTurns}",1)
        if card["code"]=="S123": effect=effect.replace("200","{faith300}",1)
        templates[prefix+"HELP"]=effect
        for i in range(1,9):
            for kind in ("HELP","DETAIL"):
                templates[prefix+kind+"_R"+str(i)]=effect
    for tag, text in templates.items():
        if CARD_EFFECT.fullmatch(tag):
            templates[tag] = "".join(
                part if index % 2 else format_card_effect(part, language == "ZH_HANT_HK")
                for index, part in enumerate(TEXT_TOKEN.split(text))
            )
    return templates


def at_game_speed(quick,percent):
    return (quick*percent+33)//67


def dictionaries(language,speed_percent=67):
    """Resolved card text in a new BNW game at this ResearchPercent (Quick by default)."""
    duel=runpy.run_path(str(ROOT/"design/pool-next/speed.py"))["duel_turns"](speed_percent)
    def resolve(text):
        text=text.replace("{nuclearTurn}",str(at_game_speed(110,speed_percent))).replace("{duelTurns}",str(duel))
        text=FAITH_MARK.sub(lambda m:str(int(m[1])*speed_percent//100//10*10),text)
        return SPEED_MARK.sub(lambda m:str(int(m[2])*at_game_speed(int(m[1]),speed_percent)),text)
    return {key:resolve(text) for key,text in speed_templates(language).items()}
