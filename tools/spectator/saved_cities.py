"""Augment the older build 50 map log from matching multiplayer autosaves."""
from collections import Counter
from contextlib import closing
import re
import sqlite3
from struct import Struct, error, pack, unpack_from
import zlib

from feed import Feed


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
            mod = "NumCityCostMod" if kind == 1 else "0"
            for name, item, base, extra in db.execute(f"SELECT Type, ID, {cost}, {mod} FROM {table}"):
                orders[kind, _type_key(name)] = (item, base, extra)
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


class TurnOrders(Feed):
    """Only the received production commands for the current multiplayer turn."""
    _start = re.compile(rb"^\[[\d.]+\] Net RECV \(\d+\) :NetInitialAIProcessed, \d+, Game Turn (\d+),")
    _push = re.compile(rb"^\[[\d.]+\] Net RECV \((\d+)\) :NetPushOrder : City ID (\d+) \((.*)\) "
                       rb"pushing order (\d+) \(ORDER_\w+\), data is (\d+) \((\w+)\)")
    _edit = re.compile(rb"^\[[\d.]+\] Net RECV \((\d+)\) :Net(?:Swap|Pop)Order .*city ID is (\d+)")

    def _reset(self):
        super()._reset()
        self.turn = None
        self.orders = {}

    def _line(self, line):
        if b"NetInitialAIProcessed" in line:
            start = self._start.match(line)
            if start and int(start[1]) != self.turn:
                self.turn = int(start[1])
                self.orders.clear()
        elif b"Order" in line:
            push = self._push.match(line)
            if push:
                owner, city, name, kind, item, code = push.groups()
                self.orders[int(owner), int(city), name.decode("utf8")] = (
                    int(kind), _type_key(code.decode("ascii")), int(item))
            else:
                # The log omits the queue index. Don't keep claiming the last push is current.
                edit = self._edit.match(line)
                if edit:
                    pair = int(edit[1]), int(edit[2])
                    self.orders = {k: v for k, v in self.orders.items() if k[:2] != pair}


def _pending_players(data):
    # CvPlayer::Write in build 50, from m_bAlive through m_bEverAlive.
    # AI and city-states have already started their turn when the save is made.
    for m in re.finditer(rb"\x01\x01\x00\x00\x01\x01[\x00\x01]{3}\x01", data):
        owner, _, yields = unpack_from("<3i", data, m.start()+23)
        if yields == 6 and 0 <= owner < 64:
            yield owner


class CityQueue:
    def __init__(self, data, pos, second, rules):
        self.orders, self.speed, self.start, _ = rules
        overflow, feature = unpack_from("<ii", data, pos+148)
        self.bonus = overflow+100*feature
        self.head = self.next = None
        # The order list follows the final free promotion in build 50.
        end = second-2235
        last = data.rfind(pack("<I", _type_key("PROMOTION_CHM_DIPLOMATIC_IMMUNITY")), pos+958, end)
        if last < 0:
            return
        count, = unpack_from("<I", data, last+8)
        if not count or last+12+14*count != end:
            return
        self.stock = data[pos+958:last]
        self.head = unpack_from("<iI", data, last+12)
        if count > 1:
            self.next = unpack_from("<iI", data, last+26)
        elif data[last+24]:  # bSave repeats a completed order.
            self.next = self.head

    def read(self, key):
        if key not in self.orders:
            return
        item = self.orders[key][0]
        kind, code = key
        if kind == 4:
            return dict(kind="process", item=item, cost=0, progress=0)
        # The first array for each type is accumulated production in hundredths.
        idx = self.stock.find(pack("<I", code))
        if idx < 0:
            return
        progress, = unpack_from("<i", self.stock, idx+4)
        return dict(kind=("unit", "building")[kind], item=item, progress=progress/100)

    def project(self, report, command, city_count, known_costs):
        # The multiplayer autosave and previous report both precede the
        # human player's doProduction(). Apply one tick only if they agree.
        current = self.read(self.head)
        if not current or any(report[k] != current[k] for k in ("kind", "item", "progress")):
            return
        rate = round(report["production"]*100)
        cost = report["cost"]*100
        total = round(current["progress"]*100)+rate+self.bonus
        finished = cost > 0 and total >= cost
        target = self.next if finished else self.head
        if command:
            if command[:2] not in self.orders or self.orders[command[:2]][0] != command[2]:
                return
            target = command[:2]
        if not finished and target == self.head:
            if not cost or rate <= 0:
                return
            return dict(current, progress=total/100, cost=report["cost"], production=rate/100)
        if not target:
            return dict(kind="pending", item=-1, cost=0, progress=0)
        selected = self.read(target)
        if not selected or selected["kind"] == "process":
            return selected
        if target == self.head:
            selected["progress"] = 0
        # A switch can resume an earlier project with stored production.
        # Only excess hammers from a completed order carry into the next one.
        bonus = min(total-cost, max(cost, rate)) if finished else 0
        item, base, per_city = self.orders[target]
        col = target[0]+1
        needed = report["cost"] if target == self.head else known_costs.get((selected["kind"], item))
        if not needed:
            needed = (base+city_count*per_city)*self.speed[col]//100*self.start[col]//100
        return dict(selected, productionBonus=bonus/100, production=rate/100, cost=needed)


def _progress(data, pos, after_name, era, rules, queue):
    order = queue.read(queue.head)
    if era is None:
        if order and queue.bonus:
            return dict(order, productionBonus=queue.bonus/100)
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
        result.update(order)
        _, base, _ = rules[0][queue.head]
        if base > 0:
            result["productionBonus"] = queue.bonus/100
            result["cost"] = _threshold(base, 1 if order["kind"] == "unit" else 2, era, rules)
            result["production"] = rate(2)/100
    return result


def _key(c):
    return c["owner"], c["id"], c["x"], c["y"], c["nameKey"]


def _read(path, cities, players=None, database=None):
    faith, progress, queues = {}, {}, {}
    try:
        data = _payload(path)
        rules = _rules(path, database) if database else None
        if rules:
            eras = _minor_eras(data, players)
            pending = set(_pending_players(data))
        for key in map(_key, cities):
            city = _city(data, key)
            if not city:
                continue
            faith[key], pos, second, after_name = city
            if rules:
                queue = CityQueue(data, pos, second, rules)
                if key[0] in pending:
                    queues[key] = queue
                info = _progress(data, pos, after_name, eras.get(key[0]), rules, queue)
                if info:
                    progress[key] = info
    except (OSError, ValueError, error, zlib.error, sqlite3.Error):
        return {}, {}, {}
    return faith, progress, queues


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
        self.net = TurnOrders(feed.path.with_name("net_message_debug.log"))
        self.source = None
        self.records = {}

    def _file(self, turn):
        return max(self.directory.glob(f"AutoSave_{turn:04}*.Civ5Save"),
                   key=lambda p: p.stat().st_mtime_ns, default=None)

    def supplement(self, session, state):
        turn, cities = state["turn"], state.get("cities")
        if not cities or "nameKey" not in cities[0]:
            return
        if "majority" in cities[0] and "religionTurn" not in cities[0]:
            return
        try:
            latest = self._file(turn)
            if not latest:
                return
            source = session, latest, latest.stat().st_mtime_ns
            if self.source != source:
                current, progress, self.queues = _read(latest, cities, state["players"], self.database)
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
                self.reports = {}
                if frame.get("turn") == turn-1 and not frame.get("initial"):
                    self.reports = {(p["id"], c["id"]): c for p in stats for c in p.get("cities", [])}
                self.known_costs = {p["id"]: {(c["kind"], c["item"]): c["cost"] for c in p.get("cities", [])}
                                    for p in stats}
                founders = {p["religion"]: p for p in stats if p.get("religion", -1) > 0}
                pantheons = {p["id"]: p.get("pantheon", -1) for p in stats}
                for key, rows in current.items():
                    self.records[key] = _religion(rows, previous.get(key, []), turn,
                                                  pantheons.get(key[0], -1), founders)
                    if key in progress:
                        self.records[key]["savedProgress"] = progress[key]
        except OSError:
            return
        if not self.records:
            return
        self.net.poll()
        counts = Counter(c["owner"] for c in cities)
        updated = []
        for c in cities:
            key = _key(c)
            city = dict(c, **self.records.get(key, {}))
            city.pop("turnProduction", None)
            owner, ident = key[:2]
            report = self.reports.get((owner, ident))
            command = self.net.orders.get((owner, ident, key[4])) if self.net.turn == turn else None
            estimate = None
            if report and key in self.queues:
                estimate = self.queues[key].project(report, command, counts[owner], self.known_costs[owner])
            if not estimate and command:
                # Show the order alone when the save lacks its production data,
                # for example when the city was founded after the autosave.
                kind, _, item = command
                if 0 <= kind <= 4:
                    name = ("unit", "building", "project", "specialist", "process")[kind]
                    estimate = dict(kind=name, item=item, cost=0, progress=0)
            if estimate:
                city["turnProduction"] = estimate
            updated.append(city)
        if updated != cities:
            return updated
