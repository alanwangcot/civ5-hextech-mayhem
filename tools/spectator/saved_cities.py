"""Augment the older build 50 map log from matching multiplayer autosaves."""
from contextlib import closing
import re
import sqlite3
from struct import Struct, error, pack, unpack_from
import zlib


# The BNW stream stores compressed bytes in length-prefixed 64 KiB chunks.
def _payload(path):
    data = path.read_bytes()
    start = data.index(b"\x00\x00\x01\x00\x78\x9c")
    stream = zlib.decompressobj()
    raw = bytearray()
    while True:
        size, = unpack_from("<I", data, start)
        start += 4
        if not 0 < size <= 65536 or start+size > len(data):
            raise ValueError("Incomplete chunk")
        raw.extend(stream.decompress(data[start:start+size]))
        start += size
        if size < 65536:
            break
    if not raw.startswith(pack("<ii", 4, 17)+b"0.1.0-build50-dev"):
        raise ValueError("Different save layout")
    return raw


_entry = Struct("<iiBiii")  # CvReligionInCity v2: version, ID, holy, followers, pressure, routes


def _city(data, city):
    owner, ident, x, y, name = city
    # CvCity::write v6. Confirm the owner and both copies of the city name
    # before reading past the build-specific strategy and citizen arrays.
    pos = data.find(pack("<4i", 6, ident, x, y))
    if pos < 0 or unpack_from("<i", data, pos+278)[0] != owner:
        return
    population, = unpack_from("<i", data, pos+32)
    encoded = name.encode("utf8")
    label = pack("<I", len(encoded))+encoded
    if not data.startswith(label, pos+958):
        return
    second = data.find(label, pos+958+len(label), pos+23000)
    if second < 0:
        return
    offset = second+len(label)+6062
    version, _, _, count = unpack_from("<iBii", data, offset)
    if version != 3 or not 0 < count <= 15:
        return
    rows = []
    for i in range(count):
        v, rid, holy, followers, pressure, _ = _entry.unpack_from(data, offset+13+_entry.size*i)
        if v != 2 or not -1 <= rid <= 13 or holy > 1 or followers < 0 or pressure < 0:
            return
        rows.append((rid, holy, followers, pressure))
    if sum(r[2] for r in rows) == population:
        return rows, pos, second, second+len(label)


# BNW stores database Type names in hashed arrays and order queues as FString keys.
def _type_key(name):
    return zlib.crc32(name.encode("ascii")) ^ 0xffffffff


def _rules(path, database):
    with path.open("rb") as stream:
        header = stream.read(512)
    options = re.findall(rb"(?:HANDICAP|ERA|GAMESPEED)_[A-Z_]+", header)
    if len(options) < 4:
        return
    difficulty, start, _, speed = (s.decode("ascii") for s in options[:4])
    with closing(sqlite3.connect(database.as_uri()+"?mode=ro", uri=True)) as db:
        # CvPlayer scales growth, training and construction in that order of columns.
        speed_pct = db.execute("SELECT GrowthPercent, TrainPercent, ConstructPercent "
                               "FROM GameSpeeds WHERE Type=?", (speed,)).fetchone()
        era_pct = db.execute("SELECT GrowthPercent, TrainPercent, ConstructPercent "
                             "FROM Eras WHERE Type=?", (start,)).fetchone()
        ai = db.execute("SELECT AIGrowthPercent, AITrainPercent, AIConstructPercent, AIPerEraModifier "
                        "FROM HandicapInfos WHERE Type=?", (difficulty,)).fetchone()
        if not (speed_pct and era_pct and ai):
            return
        orders = {}
        for kind, table in ((0, "Units"), (1, "Buildings"), (4, "Processes")):
            cost = "0" if kind == 4 else "Cost"
            for name, item, base in db.execute(f"SELECT Type, ID, {cost} FROM {table}"):
                orders[kind, _type_key(name)] = (item, base)
    return orders, speed_pct, era_pct, ai


def _minor_eras(data, players):
    # CvTeam v1. City-states have one member and advance independently.
    teams = {p["team"]: p["id"] for p in players if p["minor"] and not p.get("barbarian")}
    eras = {}
    for entry in re.finditer(pack("<4i", 1, 1, 1, 1), data):
        pos = entry.start()
        team, era, liberator, killer = unpack_from("<4i", data, pos+128)
        if team in teams and 0 <= era <= 7 and liberator == killer == -1 and unpack_from("<i", data, pos+16)[0] > 0:
            eras[teams[team]] = era
    return eras


def _threshold(base, column, era, rules):
    # Build 50's minor growth and production percentages are both 150.
    # CvPlayer truncates after each multiplier, including the current era.
    _, speed, start, ai = rules
    for pct in (150, speed[column], start[column], ai[column], max(0, 100+era*ai[3])):
        base = base*pct//100
    return max(1, base)


def _order(data, pos, second, orders):
    # The order list follows the final free promotion in build 50.
    end = second-2235
    last = data.rfind(pack("<I", _type_key("PROMOTION_CHM_DIPLOMATIC_IMMUNITY")), pos+958, end)
    if last < 0:
        return
    count, = unpack_from("<I", data, last+8)
    if not count or last+12+14*count != end:
        return
    kind, code = unpack_from("<iI", data, last+12)
    if (kind, code) not in orders:
        return
    item, base = orders[kind, code]
    if kind == 4:
        return dict(kind="process", item=item, cost=0), 0
    # The first array for each type is accumulated production in hundredths.
    idx = data.find(pack("<I", code), pos+958, last)
    if idx < 0:
        return
    progress, = unpack_from("<i", data, idx+4)
    overflow, feature = unpack_from("<ii", data, pos+148)
    return dict(kind=("unit", "building")[kind], item=item, progress=progress/100,
                productionBonus=overflow/100+feature), base


def _progress(data, pos, second, after_name, era, rules):
    order = _order(data, pos, second, rules[0])
    if era is None:
        # Major civilizations have a full report. Only supplement its first turn.
        if order and order[0].get("productionBonus"):
            return order[0]
        return

    population, = unpack_from("<i", data, pos+32)
    stored, = unpack_from("<i", data, pos+136)
    # CvCity yield arrays: terrain, buildings, specialists, misc, religion,
    # per-population, per-religion, city modifiers, power and resources.
    yields = [unpack_from("<3i", data, pos+406+28*i) for i in range(10)]
    if any(row[0] != 6 for row in yields):
        return

    def rate(column):
        base = 100*sum(row[column] for row in yields[:5])+population*yields[5][column]
        return base*max(0, 100+yields[7][column]+yields[9][column])//100

    n = population-1
    needed = _threshold(15+8*n+int(n**1.5), 0, era, rules)
    surplus = rate(1)-200*population
    locked = data[after_name+3359]  # CvCityCitizens::m_bForceAvoidGrowth
    turns = max(1, (needed*100-stored+surplus-1)//surplus) if surplus > 0 and not locked else -1
    result = dict(foodNeeded=needed, foodStored=stored/100, growthTurns=turns)
    if order:
        item, base = order
        result.update(item)
        if base > 0:
            result["cost"] = _threshold(base, 1 if item["kind"] == "unit" else 2, era, rules)
            result["production"] = rate(2)/100
    return result


def _key(c):
    return c["owner"], c["id"], c["x"], c["y"], c["nameKey"]


def _read(path, cities, players=None, database=None):
    faith, progress = {}, {}
    try:
        data = _payload(path)
        rules = _rules(path, database) if database else None
        if rules:
            eras = _minor_eras(data, players)
        for key in map(_key, cities):
            city = _city(data, key)
            if not city:
                continue
            faith[key], pos, second, after_name = city
            if rules:
                info = _progress(data, pos, second, after_name, eras.get(key[0]), rules)
                if info:
                    progress[key] = info
    except (OSError, ValueError, error, zlib.error, sqlite3.Error):
        return {}, {}
    return faith, progress


def _religion(rows, previous, turn, pantheon, founders):
    # Match CvCityReligions::GetReligiousMajority, including unaffiliated citizens.
    rid, _, followers, _ = max(rows, key=lambda r: (r[2], r[3]))
    majority = rid if 2*followers >= sum(r[2] for r in rows) else -1
    old = {r[0]: r[3] for r in previous}
    faiths = []
    for rid, holy, followers, pressure in rows:
        if rid < 0 or not (followers or holy):
            continue
        # A founder identifies beliefs, never the religion of any given city.
        founder = founders.get(rid, {})
        beliefs = founder.get("beliefs", [])
        if rid == 0 and pantheon >= 0:
            beliefs = [pantheon]
        faith = dict(id=rid, holy=bool(holy), followers=followers, beliefs=beliefs)
        if founder.get("religionName"):
            faith["name"] = founder["religionName"]
        # Stored pressure is cumulative, not the live per-turn spread rate.
        if rid > 0 and rid in old:
            faith["pressureChange"] = (pressure-old[rid])/10
        faiths.append(faith)
    return dict(religionTurn=turn, majority=majority, religions=faiths)


class SavedCities:
    def __init__(self, directory, feed, database=None):
        self.directory = directory
        self.database = database
        self.feed = feed
        self.source = None
        self.records = {}

    def _file(self, turn):
        return max(self.directory.glob(f"AutoSave_{turn:04}*.Civ5Save"),
                   key=lambda p: p.stat().st_mtime_ns, default=None)

    def supplement(self, session, state):
        turn, cities = state["turn"], state.get("cities")
        if not cities or "majority" in cities[0] or "nameKey" not in cities[0]:
            return
        try:
            latest = self._file(turn)
            if not latest:
                return
            source = session, latest, latest.stat().st_mtime_ns
            if self.source != source:
                current, progress = _read(latest, cities, state["players"], self.database)
                older = self._file(turn-1)
                previous = _read(older, cities)[0] if current and older else {}
                self.source = source
                self.records = {}
                if not current:
                    return
                frames = self.feed.poll()["frames"]
                frame = next((f for f in reversed(frames) if f["turn"] <= turn), {})
                civs = {p["id"]: p["civ"] for p in state["players"] if not p["minor"]}
                stats = [p for p in frame.get("players", []) if civs.get(p["id"]) == p["civ"]]
                founders = {p["religion"]: p for p in stats if p.get("religion", -1) > 0}
                pantheons = {p["id"]: p.get("pantheon", -1) for p in stats}
                for key, rows in current.items():
                    self.records[key] = _religion(rows, previous.get(key, []), turn,
                                                  pantheons.get(key[0], -1), founders)
                    if key in progress:
                        self.records[key]["savedProgress"] = progress[key]
        except OSError:
            return
        if self.records and not any("religionTurn" in c for c in cities):
            updated = [dict(c, **self.records.get(_key(c), {})) for c in cities]
            if updated != cities:
                return updated
