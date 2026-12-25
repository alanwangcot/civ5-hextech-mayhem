"""Optional synthetic match for exploring the local dashboard without a running game."""
from contextlib import closing
from math import ceil
from pathlib import Path
import sqlite3


# Fixed seats make the example reproducible. Resolve keys against the installed DLC.
_SEATS = [
    ("MAYA", "Nightjar", "Palenque|Tikal|Chichen Itza|Uxmal|Copan", "CROSSBOWMAN", "SACRED_PATH", "BUDDHISM", 34),
    ("RUSSIA", "Polaris", "Moscow|St. Petersburg|Novgorod|Rostov|Yaroslavl|Yekaterinburg", "KNIGHT", "DANCE_AURORA", "ORTHODOXY", 33),
    ("AZTEC", "Quetzal", "Tenochtitlan|Teotihuacan|Tlatelolco|Texcoco", "LONGSWORDSMAN", "GOD_WAR", None, 32),
    ("KOREA", "Inkstone", "Seoul|Busan|Daegu|Jeonju", "KOREAN_HWACHA", "MESSENGER_GODS", "CONFUCIANISM", 39),
    ("ENGLAND", "Meridian", "London|York|Nottingham|Hastings|Canterbury", "ENGLISH_SHIPOFTHELINE", "GOD_SEA", "PROTESTANTISM", 37),
    ("PORTUGAL", "Sextant", "Lisbon|Porto|Coimbra", "PORTUGUESE_NAU", "GOD_FESTIVALS", "CHRISTIANITY", 35),
    ("DENMARK", "Copperfin", "Copenhagen|Aarhus|Kaupang|Ribe", "DANISH_BERSERKER", "OPEN_SKY", None, 31),
    ("ETHIOPIA", "Highland", "Addis Ababa|Harar|Adwa|Lalibela", "PIKEMAN", "FERTILITY_RITES", None, 36),
]


def example(db: Path) -> dict:
    """Build a labeled preview from synthetic numbers and real local database IDs."""
    with closing(sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
        ids = {name: i for table in ("Civilizations", "Units", "Technologies", "Buildings", "Religions", "Beliefs")
               for name, i in conn.execute("SELECT Type, ID FROM " + table)}
        techs = conn.execute("SELECT ID, Cost FROM Technologies ORDER BY ID").fetchall()
        stats = {i: (combat, ranged, cost) for i, combat, ranged, cost in conn.execute(
            "SELECT ID, Combat, RangedCombat, Cost FROM Units")}

    beliefs = {
        "BUDDHISM": ("TITHE", "PAGODAS"), "ORTHODOXY": ("CHURCH_PROPERTY", "MOSQUES"),
        "CONFUCIANISM": ("INTERFAITH_DIALOGUE", "GURUSHIP"),
        "PROTESTANTISM": ("CEREMONIAL_BURIAL", "RELIGIOUS_COMMUNITY"),
        "CHRISTIANITY": ("PILGRIMAGE", "CATHEDRALS"),
    }
    frames, events = [], []
    first_turn = 92
    for step in range(15):
        turn = first_turn + step
        players = []
        for i, (civ, name, names, unique, belief, religion, depth) in enumerate(_SEATS):
            level = depth - (17 - step + i % 4) // 5
            research, cost = techs[level]
            army = [ids["UNIT_" + key] for key in (unique, "CROSSBOWMAN", "PIKEMAN", "KNIGHT", "TREBUCHET")]
            cities, units, people = [], [], []
            military = other = 0
            for j, place in enumerate(names.split("|")):
                population = 10 + (2*i + j) % 6 + 4*(j == 0) - 2*j + step // 8
                surplus = round(4.5 + 0.4*population - 1.8*j, 1)
                if j == 2 and i == 4:
                    surplus = -2.1
                if j == 1 and i == 2:
                    surplus = 0
                needed = population*12 + 25
                stored = round((67 + j*19 + i*13 + step*surplus) % needed, 1)
                production = round(2.1*population + 3 + i % 3 + step*0.3, 1)
                if (j + i + step//4) % 5 < (1 + i % 3):
                    kind, item = "unit", army[j % len(army)]
                    required = stats[item][2]
                    military += production
                else:
                    key = ["UNIVERSITY", "WORKSHOP", "GARDEN", "MARKET", "AQUEDUCT", "BANK"][(i+j+step//5) % 6]
                    kind, item = "building", ids["BUILDING_"+key]
                    required = 120 + 10*(j % 3)
                    other += production
                city_id = 8192 + j
                cities.append(dict(id=city_id, name=place, capital=j == 0, population=population,
                                   food=round(2*population+surplus, 1), surplus=surplus,
                                   growthTurns=ceil((needed-stored)/surplus) if surplus > 0 else -1,
                                   foodStored=stored, foodNeeded=needed, production=production, kind=kind,
                                   item=item, progress=round((17+j*33+step*production) % required, 1), cost=required))
                gp = ("SCIENTIST", "ENGINEER", "MERCHANT", "WRITER", "ARTIST", "MUSICIAN")[(j+i) % 6]
                points, rate = (i*33 + j*47 + step*7) % 196, 6 + (i+j) % 9
                people.append(dict(type=ids["UNIT_"+gp], city=city_id, points=points, rate=rate,
                                   threshold=200, turns=ceil((200-points)/rate)))

            for uid in range((11, 20, 16, 9, 15, 7, 18, 10)[i] + step//7):
                unit_type = army[uid % 5]
                combat, ranged, value = stats[unit_type]
                hp = 100 if uid % 3 else 32 + (uid*5+i*7+step*3) % 68
                modifier = 0.5 + hp/200
                units.append(dict(id=1000+uid, type=unit_type, hp=hp, maxHp=100, value=value,
                                  strength=round(combat*modifier, 1), ranged=round(ranged*modifier, 1)))
            gold = (102, 247, 49, 360, 273, 924, 130, 594)[i]
            gpt = (18, 26, -3, 36, 46, 63, -11, 21)[i]
            fpt = (42, 26, 8, 19, 22, 17, 6, 34)[i]
            pantheon = ids["BELIEF_"+belief]
            players.append(dict(id=i, name=name, civ=ids["CIVILIZATION_"+civ], alive=True,
                                techs=[k for k, _ in techs[:level]], science=(205, 144, 116, 312, 238, 149, 91, 197)[i]+step*(i%4+2),
                                research=research, researchCost=cost, researchProgress=round(cost*((step+i)%5+1)/6),
                                cities=cities, gold=max(0, gold+step*gpt), gpt=gpt, faith=70+i*22+step*fpt, fpt=fpt,
                                pantheon=pantheon, religion=ids["RELIGION_"+religion] if religion else -1,
                                religionName="", prophets=2 if religion else 0,
                                beliefs=[pantheon] + [ids["BELIEF_"+b] for b in beliefs[religion]] if religion else [],
                                units=units, greatPeople=people, militaryProduction=round(military,1), otherProduction=round(other,1)))
            if step in (1, 6, 10, 13):
                currency = "faith" if step in (1, 10) else "gold"
                key = {1: "UNIT_MISSIONARY", 6: "BUILDING_MARKET", 10: "BUILDING_PAGODA", 13: "UNIT_CROSSBOWMAN"}[step]
                events.append(dict(event=currency, turn=turn, player=i, city=8192+step%len(cities),
                                   amount={1:160,6:320,10:200,13:460}[step], kind=key.split("_")[0].lower(),
                                   item=ids[key], label=""))
            if step in (2 + i % 3, 8 + i % 4, 14) and (step != 14 or i % 2):
                upgrade = army[1 if step < 8 else 3]
                events.append(dict(event="gold", turn=turn, player=i, amount=60+10*((i+step)%9),
                                   kind="upgrade", item=upgrade, city=-1, label=""))
            if step == 13 and i == 6:
                events.append(dict(event="deficit", turn=turn, player=i,
                                   unit=army[2], fullValue=stats[army[2]][2]))
            if step % (i%3+1) == 0:
                damage = 18+(i*11+step*23)%50
                enemy = i ^ (1, 1, 2, 3, 1)[step % 5]
                target = ids["UNIT_"+_SEATS[enemy][3]]
                killed = (i*3+step//(i%3+1))%4==0
                events.append(dict(event="damage", turn=turn, player=i, target=enemy, unit=target,
                                   damage=damage, kill=killed, fullValue=stats[target][2] if killed else 0))
        frames.append(dict(turn=turn, startTurn=first_turn, initial=False, players=players))
    return dict(frames=frames, events=events, revision=1, updated=0, skipped=0, demo=True)
