# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Scores, match history and statistics from the old scorekeeper, this site's own results and matches the administrator added.

Nothing derived is stored. Every total comes from replaying the matches, resets and the
administrator's score changes. A match of this site also has the numbers stats.py read
from its game. Old records have none.
Only tournament matches count. A custom room's match has its own page and nothing else.
"""
from datetime import datetime, timedelta, timezone
import json
from math import isfinite
from pathlib import Path
from time import time
import zlib

from draft import CIVS
import scoring
from store import Refuse

BEIJING = timezone(timedelta(hours=8))
SIDES = ("left", "right")
CARDS = json.loads(Path(__file__).with_name("cards.json").read_text(encoding="utf-8"))
CARD_HELP = json.loads(Path(__file__).with_name("card_help.json").read_text(encoding="utf-8"))
ADDED = ("destroyed", "losses", "kills", "lost", "damage", "received", "gold", "faith")
TOTALS = ("score", "rank", "prize", "wins", "losses", "played", "teamPlayed", "duels", "lastDelta")


def _clock(seconds):
    return datetime.fromtimestamp(seconds, BEIJING).strftime("%Y-%m-%dT%H:%M")


def _old(db):
    rows = lambda sql: db.execute(sql).fetchall()
    return dict(
        players=[dict(id=p["id"], name=p["name"], host=bool(p["host"]), removed=bool(p["removed"]))
                 for p in rows("SELECT * FROM old_players ORDER BY rowid")],
        matches=[dict(id=m["id"], time=m["time"], winner=m["winner"], **dict(zip(SIDES, json.loads(m["sides"]))))
                 for m in rows("SELECT * FROM old_matches ORDER BY place")],
        resets=[dict(playerId=r["player"], time=r["time"], after=r["after"]) for r in rows("SELECT * FROM old_resets")])


def _played(db, custom=False, stopped=False):
    """Finished tournament matches of this site, in the order they ended. With custom, only the custom rooms' matches.
    With stopped, only draws and those the administrator ended without a winner."""
    out = []
    for m in db.execute("""SELECT matches.*, rooms.code, rooms.size FROM matches JOIN rooms ON rooms.id = matches.room
            WHERE matches.state='over' AND (rooms.custom IS NOT NULL) = ? ORDER BY matches.ended, matches.id""", (custom,)).fetchall():
        result = json.loads(m["result"])
        # A voted remake doesn't count. Its next map has its own row.
        if (result["reason"] in ("stopped", "draw")) != stopped or not stopped and (result["winner"] is None or not result["sides"]):
            continue
        seats = {s["seat"]: s for s in db.execute("SELECT seat, user, civ FROM seats WHERE match=?", (m["id"],))}
        # A match stopped before the capitals stood has no sides yet.
        sides = [[f"u{seats[i]['user']}" for i in side] for side in result["sides"] or [sorted(seats), []]]
        out.append(dict(id=f"m{m['id']}", number=m["id"], ended=m["ended"], time=_clock(m["ended"]), void=bool(m["void"]),
                        winner=None if stopped else SIDES[result["winner"]], left=sides[0], right=sides[1], room=m["code"],
                        reason=result["reason"], turn=result["turn"],
                        civs={f"u{s['user']}": s["civ"] for s in seats.values()},
                        seats={str(number): f"u{s['user']}" for number, s in seats.items()}))
    return out


def _added(db, void=False):
    """Matches played elsewhere. The winners are the left side. They have no turn and no numbers."""
    out = []
    for m in db.execute("SELECT * FROM added_matches WHERE void <= ? ORDER BY ended, id", (void,)):
        sides = json.loads(m["sides"])
        out.append(dict(id=f"a{m['id']}", number=m["id"], ended=m["ended"], time=_clock(m["ended"]), void=bool(m["void"]),
                        winner="left", left=sides[0], right=sides[1], civs=json.loads(m["civs"]), added=True))
    return out


def _replay(db, old=None, links=None):
    """Score every match. Old players are "o-" and their old id until they are linked to an account."""
    old = old or _old(db)
    if links is None:
        links = {r["id"]: r["user"] for r in db.execute("SELECT id, user FROM old_players WHERE user IS NOT NULL")}
    key = lambda player: f"u{links[player]}" if player in links else "o-" + player
    players = [dict(id=f"u{u['id']}", name=u["name"], host=bool(u["host"]), removed=bool(u["disabled"]))
               for u in db.execute("SELECT id, name, host, disabled FROM users ORDER BY id")]
    players += [dict(p, id=key(p["id"])) for p in old["players"] if p["id"] not in links]
    matches = [dict(m, id="o-" + m["id"], **{side: [key(p) for p in m[side]] for side in SIDES}) for m in old["matches"]]
    resets = [dict(r, playerId=key(r["playerId"])) for r in old["resets"]]
    own = lambda player: key(player[2:]) if player.startswith("o-") else player
    added = [dict(m, **{side: [own(p) for p in m[side]] for side in SIDES}, civs={own(p): civ for p, civ in m["civs"].items()})
             for m in _added(db)]
    # Within one minute an added match comes before this site's own and before the administrator's changes.
    matches += added
    played = [m for m in _played(db) if not m["void"]]
    known = {p["id"] for p in players}

    def decided(rows):
        for r in rows:
            player = own(r["player"])
            # A newer import can drop an old player.
            if player in known:
                yield dict(r, playerId=player, time=_clock(r["time"]), at=r["time"],
                           after=len(matches) + sum(m["ended"] <= r["time"] for m in played))

    resets += decided(db.execute("SELECT player, time FROM score_resets"))
    changes = list(decided(db.execute("SELECT id, player, amount, reason, time FROM score_changes WHERE NOT undone ORDER BY id")))
    result = scoring.replay(dict(players=players, matches=matches + played, resets=resets, changes=changes))
    result["played"] = {m["id"]: m for m in added + played}
    return result


def _shown(result):
    """Matches as the pages list them, newest first."""
    names = {row["id"]: row["name"] for row in result["rows"] + result["removed"]}
    out = []
    for game in reversed(result["games"]):
        more = result["played"].get(game["id"], {})
        civs = more.get("civs", {})
        out.append(dict(id=game["id"], time=game["time"], winner=SIDES.index(game["winner"]),
                        reason=more.get("reason"), turn=more.get("turn"), added=more.get("added", False),
                        sides=[[dict(p, name=names[p["id"]], civ=civs.get(p["id"])) for p in game[side]] for side in SIDES]))
    return out


def _halted(db):
    """Draws and matches the administrator ended without a winner. They are shown and never scored."""
    names = {f"u{u['id']}": u["name"] for u in db.execute("SELECT id, name FROM users")}
    return [dict({k: m[k] for k in ("id", "time", "winner", "reason", "turn")},
                 sides=[[dict(id=p, name=names[p], civ=m["civs"][p]) for p in m[side]] for side in SIDES])
            for m in _played(db, stopped=True) if not m["void"]]


def _history(result, halted, player):
    """One player's matches and score changes, newest first. A change says how many of these matches are older."""
    inside = lambda m: any(p["id"] == player for side in m["sides"] for p in side)
    entries = [((len(result["games"]) - 1 - i, 1, ""), m) for i, m in enumerate(_shown(result)) if inside(m)]
    entries += [((sum(g["time"] <= m["time"] for g in result["games"]), 0, m["time"]), m) for m in halted if inside(m)]
    entries.sort(key=lambda e: e[0], reverse=True)
    changes = [dict({k: c[k] for k in ("time", "amount", "reason", "after")},
                    older=sum(place < (c["games"], 0, c["time"]) for place, _ in entries))
               for c in reversed(result["changes"]) if c["player"] == player]
    return [m for _, m in entries], changes


def _numbers(db, played):
    """{match: {player: numbers}} of the matches that count, and the same matches' whole summaries."""
    out = {}
    for row in db.execute("SELECT match, data FROM match_stats"):
        if match := played.get(f"m{row['match']}"):
            data, seats = json.loads(row["data"]), match["seats"]
            players = {}
            for number, seat in data["seats"].items():
                if number in seats:
                    against = {seats[k]: hits for k, hits in seat["against"].items() if k in seats}
                    players[seats[number]] = dict(seat, against=against)
            out[match["id"]] = dict(turn=data["turn"], whole=data["whole"], players=players)
    return out


class _Sum:
    """Matches, wins and added numbers of one player, civilization or match size."""

    def __init__(self):
        self.played = self.wins = self.measured = 0
        self.totals = dict.fromkeys(ADDED, 0)

    def add(self, won, numbers):
        self.played += 1
        self.wins += won
        if numbers:
            self.measured += 1
            for key in ADDED:
                self.totals[key] += numbers[key]

    def row(self, **more):
        return dict(more, played=self.played, wins=self.wins, measured=self.measured, **self.totals)


class _Picks:
    """How often each augment was picked, and how often that side won."""

    def __init__(self):
        self.cards = {}

    def add(self, won, numbers):
        for card in numbers and numbers["augments"] or ():
            row = self.cards.setdefault(card, [0, 0])
            row[0] += 1
            row[1] += won

    def rows(self, most):
        ordered = sorted(self.cards.items(), key=lambda c: (-c[1][0], -c[1][1], c[0]))
        return [dict(card=str(card), played=n, wins=w) for card, (n, w) in ordered[:most]]


def _names(cards):
    """Tier and names of these augments. A card this list doesn't know is shown by its number."""
    return {card: CARDS[card] for card in map(str, cards) if card in CARDS}


def _grouped(entries, key):
    groups = {}
    for entry in entries:
        if (value := entry[key]) is not None:
            groups.setdefault(value, _Sum()).add(entry["won"], entry["numbers"])
    return sorted((group.row(**{key: value}) for value, group in groups.items()),
                  key=lambda r: (-r["played"], -r["wins"], r[key]))


def _entries(result, numbers):
    """One entry for each player of each match that counts."""
    for game in result["games"]:
        civs, measured = result["played"].get(game["id"], {}).get("civs", {}), numbers.get(game["id"])
        for side in SIDES:
            for p in game[side]:
                yield dict(player=p["id"], won=side == game["winner"], civ=civs.get(p["id"]),
                           size=len(game["left"]) + len(game["right"]),
                           numbers=measured and measured["players"].get(p["id"]))


def _row(row):
    return dict({k: row[k] for k in TOTALS}, id=row["id"], name=row["name"], host=row["host"])


def stats_open(db):
    """Whether players may open the tournament statistics. They may until the administrator closes them."""
    row = db.execute("SELECT value FROM settings WHERE name='stats'").fetchone()
    return row is None or bool(row["value"])


def open_stats(store, opened):
    """Open or close that page. The saved numbers stay."""
    with store.write() as db:
        db.execute("INSERT INTO settings VALUES ('stats',?) ON CONFLICT (name) DO UPDATE SET value=excluded.value", (opened,))


def table(store):
    with store.read() as db:
        result, stats = _replay(db), stats_open(db)
    return dict(rows=[_row(row) for row in result["rows"] if row["played"] or row["changed"]], matches=_shown(result)[:20],
                needed=scoring.REQUIRED_TEAM_GAMES, stats=stats)


def profile(store, player):
    with store.read() as db:
        result, halted = _replay(db), _halted(db)
        numbers = _numbers(db, result["played"])
    row = next((r for r in result["rows"] + result["removed"] if r["id"] == player), None)
    if not row:
        raise Refuse("player_unknown", 404)
    own, total, picks = [e for e in _entries(result, numbers) if e["player"] == player], _Sum(), _Picks()
    for entry in own:
        total.add(entry["won"], entry["numbers"])
        picks.add(entry["won"], entry["numbers"])
    picks = picks.rows(12)
    matches, changes = _history(result, halted, player)
    for m in matches:
        mine = m["id"] in numbers and numbers[m["id"]]["players"].get(player)
        m["mine"] = mine and {k: mine[k] for k in ("destroyed", "losses")} or None
    return dict(_row(row), removed=row["removed"], needed=scoring.REQUIRED_TEAM_GAMES, matches=matches, changes=changes,
                total=total.row(), civs=_grouped(own, "civ"), sizes=_grouped(own, "size"),
                augments=picks, cards=_names(p["card"] for p in picks))


def _unscored(db, number):
    """A custom room's match as its page shows it, without scores."""
    match = next((m for m in _played(db, custom=True) + _played(db, custom=True, stopped=True) if m["id"] == number and not m["void"]), None)
    if not match:
        return None, None
    names = {f"u{u['id']}": u["name"] for u in db.execute("SELECT id, name FROM users")}
    shown = dict({k: match[k] for k in ("id", "time", "reason", "turn")}, custom=True, winner=match["winner"] and SIDES.index(match["winner"]),
                 sides=[[dict(id=p, name=names[p], civ=match["civs"][p]) for p in match[side]] for side in SIDES])
    return shown, _numbers(db, {number: match}).get(number)


def game(store, number):
    """One finished match. Voided matches and remakes have no page."""
    with store.read() as db:
        shown, numbers = _unscored(db, number)
        if not shown:
            result, stopped = _replay(db), {m["id"]: m for m in _played(db, stopped=True)}
            numbers = _numbers(db, result["played"] | stopped).get(number)
            shown = next((m for m in _shown(result) + _halted(db) if m["id"] == number), None)
        if shown and number.startswith("m"):
            # Do not read the per-turn report for the standings or for an inaccessible game.
            key = int(number[1:])
            row = db.execute("""SELECT starts,ended,data FROM matches LEFT JOIN match_reports ON match=matches.id
                                WHERE matches.id=?""", (key,)).fetchone()
            if row["starts"] is not None:
                shown["duration"] = round(row["ended"] - row["starts"])
            if row["data"]:
                report = json.loads(zlib.decompress(row["data"]))
                report["players"] = {str(s["seat"]): f"u{s['user']}" for s in db.execute(
                    "SELECT seat,user FROM seats WHERE match=?", (key,))}
                shown["report"] = report
    if not shown:
        raise Refuse("match_unknown", 404)
    cards = {card for p in (numbers or {"players": {}})["players"].values() for card in p["augments"] or ()}
    return dict(shown, numbers=numbers, cards=_names(cards),
                effects={k: CARD_HELP[k] for k in map(str, cards) if k in CARD_HELP})


def overall(store):
    """Everyone's totals, for the tournament statistics."""
    with store.read() as db:
        if not stats_open(db):
            raise Refuse("stats_closed", 403)
        result = _replay(db)
        numbers = _numbers(db, result["played"])
    entries, picks = list(_entries(result, numbers)), _Picks()
    for entry in entries:
        picks.add(entry["won"], entry["numbers"])
    listed = {row["id"]: row["name"] for row in result["rows"]}
    players = [dict(row, name=listed[row["player"]]) for row in _grouped(entries, "player")
               if row["measured"] and row["player"] in listed]
    sizes = {}
    for match in result["games"]:
        size = sizes.setdefault(len(match["left"]) + len(match["right"]), dict(played=0, timed=0, turns=0))
        size["played"] += 1
        if (turn := result["played"].get(match["id"], {}).get("turn")) is not None:
            size["timed"] += 1
            size["turns"] += turn
    picks = picks.rows(20)
    return dict(matches=len(result["games"]), measured=len(numbers), players=players, civs=_grouped(entries, "civ"),
                sizes=[dict(size=size, **row) for size, row in sorted(sizes.items())],
                augments=picks, cards=_names(p["card"] for p in picks))


# The functions below are only called from the separate administrator process.
def _checked(data):
    """A scorekeeper backup, reduced to the fields this site keeps."""
    try:
        old = dict(
            players=[dict(id=p["id"], name=p["name"].strip(), host=p["host"], removed=p.get("removed", False))
                     for p in data["players"]],
            matches=[{k: m[k] for k in ("id", "time", "winner", *SIDES)} for m in data["matches"]],
            resets=[{k: r[k] for k in ("playerId", "time", "after")} for r in data.get("resets", ())])
        names = [p["name"].lower() for p in old["players"]]
        if (len(set(names)) != len(names) or not all(1 <= len(n) <= 24 for n in names)
                or any(type(p[k]) is not bool for p in old["players"] for k in ("host", "removed"))):
            raise Refuse("bad_file")
        return old, scoring.replay(old)
    except (scoring.BadRecord, KeyError, TypeError, AttributeError):
        raise Refuse("bad_file") from None


def bring_in(store, data, save):
    """Replace the old records. Without save, only show what every total would become."""
    old, alone = _checked(data)
    with store.write() as db:
        ids = {p["id"] for p in old["players"]}
        links = {r["id"]: r["user"] for r in db.execute("SELECT id, user FROM old_players WHERE user IS NOT NULL")
                 if r["id"] in ids}
        if any(p.startswith("o-") and p[2:] not in ids for m in _added(db, void=True) for side in SIDES for p in m[side]):
            raise Refuse("added_player")
        try:
            after = _replay(db, old, links)
        except scoring.BadRecord:
            raise Refuse("same_match") from None
        if save:
            for name in ("old_players", "old_matches", "old_resets"):
                db.execute("DELETE FROM " + name)
            db.executemany("INSERT INTO old_players VALUES (?,?,?,?,?)",
                           [(p["id"], p["name"], p["host"], p["removed"], links.get(p["id"])) for p in old["players"]])
            db.executemany("INSERT INTO old_matches VALUES (?,?,?,?,?)",
                           [(i, m["id"], m["time"], m["winner"], json.dumps([m["left"], m["right"]]))
                            for i, m in enumerate(old["matches"])])
            db.executemany("INSERT INTO old_resets VALUES (?,?,?)",
                           [(r["playerId"], r["time"], r["after"]) for r in old["resets"]])
    new = {row["id"]: row for row in after["rows"] + after["removed"]}
    return dict(matches=len(old["matches"]), players=[
        dict(old=_row(row), removed=row["removed"],
             new=_row(new[f"u{links[row['id']]}" if row["id"] in links else "o-" + row["id"]]))
        for row in alone["rows"] + alone["removed"]])


def link(store, player, user):
    """Join an old name to an account. The account then owns that name's matches. Zero undoes it."""
    with store.write() as db:
        row = db.execute("SELECT host FROM old_players WHERE id=?", (player,)).fetchone()
        if not row or user and not db.execute("SELECT 1 FROM users WHERE id=?", (user,)).fetchone():
            raise Refuse("player_unknown", 404)
        db.execute("UPDATE old_players SET user=? WHERE id=?", (user or None, player))
        if user and row["host"]:
            db.execute("UPDATE users SET host=1 WHERE id=?", (user,))
        try:
            _replay(db)
        except scoring.BadRecord:
            # Both names played in one match, so they can't be one person.
            raise Refuse("same_match") from None


def reset(store, player):
    """Set one player back to 1000 from now on. Earlier matches stay as they were."""
    with store.write() as db:
        if not any(row["id"] == player for row in _replay(db)["rows"]):
            raise Refuse("player_unknown", 404)
        db.execute("INSERT INTO score_resets VALUES (?,?)", (player, time()))


def change(store, player, amount, reason):
    """Add this many points to one player's score, or take them away down to the minimum. Later matches start from the new score."""
    reason = " ".join(reason.split())
    if type(amount) not in (int, float) or not isfinite(amount) or not .1 <= abs(amount) <= 10000 or amount != round(amount, 1):
        raise Refuse("amount")
    if not 1 <= len(reason) <= 100 or not reason.isprintable():
        raise Refuse("reason")
    with store.write() as db:
        result = _replay(db)
        row = next((row for row in result["rows"] + result["removed"] if row["id"] == player), None)
        if not row:
            raise Refuse("player_unknown", 404)
        if amount < 0 and row["score"] <= scoring.MINIMUM:
            raise Refuse("minimum")
        db.execute("INSERT INTO score_changes (player,amount,reason,time) VALUES (?,?,?,?)", (player, amount, reason, time()))


def undo(store, number, undone):
    """Take one score change back, or apply it again. Everything after it is recounted."""
    with store.write() as db:
        if not db.execute("UPDATE score_changes SET undone=? WHERE id=?", (undone, number)).rowcount:
            raise Refuse("change_unknown", 404)


def count(store, match, counts, added=False):
    with store.write() as db:
        own = "UPDATE added_matches SET void=? WHERE id=?" if added else "UPDATE matches SET void=? WHERE id=? AND state='over'"
        if not db.execute(own, (not counts, match)).rowcount:
            raise Refuse("match_unknown", 404)
        try:
            _replay(db)
        except scoring.BadRecord:
            # Two of its names were joined to one account while it didn't count.
            raise Refuse("same_match") from None


def add_match(store, ended, winners, losers, civs, save):
    """Enter a match that was played elsewhere. Later matches are recounted. Without save, only show what would change."""
    now, sides = time(), [winners, losers]
    players = winners + losers
    if type(ended) not in (int, float) or not isfinite(ended) or not datetime(2025, 1, 1, tzinfo=BEIJING).timestamp() <= ended <= now + 60:
        raise Refuse("ended")
    if not all(isinstance(p, str) for p in players) or len(winners) != len(losers) or not 1 <= len(winners) <= 4:
        raise Refuse("teams")
    if len(set(players)) != len(players):
        raise Refuse("twice")
    if not civs.keys() <= set(players) or not all(isinstance(civ, str) and civ in CIVS for civ in civs.values()):
        raise Refuse("bad_request")
    with store.write() as db:
        before = _replay(db)
        rows = {row["id"]: row for row in before["rows"] + before["removed"]}
        if not rows.keys() >= set(players):
            raise Refuse("player_unknown", 404)
        # The same people within an hour is most likely one match entered twice.
        near = lambda m: abs(datetime.fromisoformat(m["time"] + "+08:00").timestamp() - ended) < 3600
        again = any(near(g) and {p["id"] for side in SIDES for p in g[side]} == set(players) for g in before["games"])
        number = db.execute("INSERT INTO added_matches (ended,sides,civs,made) VALUES (?,?,?,?)",
                            (ended, json.dumps(sides), json.dumps(civs), now)).lastrowid
        after = _replay(db)
        if not save:
            db.execute("DELETE FROM added_matches WHERE id=?", (number,))
    game = next(g for g in after["games"] if g["id"] == f"a{number}")
    delta = {p["id"]: p["delta"] for side in SIDES for p in game[side]}
    return dict(again=again, players=[dict(id=row["id"], name=row["name"], delta=delta.get(row["id"]), old=_row(rows[row["id"]]), new=_row(row))
                                      for row in after["rows"] + after["removed"] if row["id"] in delta or row["score"] != rows[row["id"]]["score"]])


def overview(db):
    """The panel's score section."""
    result = _replay(db)
    names = {f"u{u['id']}": u["name"] for u in db.execute("SELECT id, name FROM users")}
    old = {"o-" + r["id"]: r["name"] for r in db.execute("SELECT id, name FROM old_players")}
    counted = {c["id"]: c["amount"] for c in result["changes"]}
    return dict(
        rows=[_row(row) for row in result["rows"] if row["played"] or row["changed"]],
        people=[dict(id=row["id"], name=row["name"], score=row["score"], removed=row["removed"])
                for row in result["rows"] + result["removed"]],
        changes=[dict(r, amount=counted.get(r["id"], r["amount"]), name=names.get(r["player"]) or old.get(r["player"], "–"))
                 for r in db.execute("SELECT * FROM score_changes ORDER BY id DESC LIMIT 100")],
        old=[dict(r) for r in db.execute("SELECT id, name, host, removed, user FROM old_players ORDER BY rowid")],
        oldMatches=db.execute("SELECT COUNT(*) FROM old_matches").fetchone()[0], stats=stats_open(db),
        matches=[dict(id=m["number"], ended=m["ended"], room=m.get("room"), void=m["void"], turn=m.get("turn"), reason=m.get("reason"),
                      added="room" not in m, winner=SIDES.index(m["winner"]),
                      sides=[[names.get(p) or old[p] for p in m[side]] for side in SIDES])
                 for m in sorted(_played(db) + _added(db, void=True), key=lambda m: -m["ended"])[:50]])
