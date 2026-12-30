# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Tournament scores. The same rules as tools/scorekeeper/scoring.js, number for number.

tests/test_scoring.py runs both on the same matches. Change them together. Only this
site has the administrator's score changes.
"""
from datetime import datetime
from math import floor, isfinite

PRIZES = (180, 120, 90, 60, 50)
PARTICIPATION = 30
REQUIRED_TEAM_GAMES = 5
# Beijing time. Matches before it keep their original results.
FLOOR_FROM = "2026-12-27T11:29"
MINIMUM = 950


class BadRecord(ValueError):
    pass


def _round(value):
    """Halves go up, as in JavaScript."""
    whole = floor(value)
    return whole + 1 if value - whole >= .5 else whole


def odds(left, right, time=FLOOR_FROM):
    """Each side's changes if the left side wins and if the right side wins."""
    size = len(left)
    if size != len(right) or not 1 <= size <= 4:
        raise BadRecord("teams")
    base = 10 if size == 1 else 20
    # Sum tenths first, so a .05 boundary does not depend on float error.
    totals = [sum(_round(score * 10) for score in side) for side in (left, right)]

    def changes(scores, against, won):
        out = []
        for score in scores:
            adjustment = (against - _round(score * 10) * size) / (size * 20)
            points = max(0, _round(base * 10 + (adjustment if won else -adjustment)))
            if not won and time >= FLOOR_FROM:
                points = min(points, max(0, _round((score - MINIMUM) * 10)))
            out.append((points if won or not points else -points) / 10)
        return out
    return [(changes(left, totals[1], won), changes(right, totals[0], not won)) for won in (True, False)]


def _rank(rows):
    group = lambda row: 2 if row["host"] else 1 if row["teamPlayed"] < REQUIRED_TEAM_GAMES else 0
    rows.sort(key=lambda row: (group(row), -row["score"], -row["teamWins"]))
    start = 0
    while start < len(rows) and group(rows[start]) == 0:
        # Tied players share the prizes of the places they take together.
        end, tie = start, (rows[start]["score"], rows[start]["teamWins"])
        while end < len(rows) and group(rows[end]) == 0 and (rows[end]["score"], rows[end]["teamWins"]) == tie:
            end += 1
        total = sum(PRIZES[i] if i < len(PRIZES) else PARTICIPATION for i in range(start, end))
        for row in rows[start:end]:
            row["rank"], row["prize"] = start + 1, total / (end - start)
        start = end


def valid_time(value):
    try:
        return isinstance(value, str) and datetime.strptime(value, "%Y-%m-%dT%H:%M").strftime("%Y-%m-%dT%H:%M") == value
    except ValueError:
        return False


def replay(data):
    """Every score from the first match on. A correction or a late entry recounts everything after it."""
    players = {}
    for p in data["players"]:
        if not isinstance(p["id"], str) or not p["id"].strip() or p["id"] in players:
            raise BadRecord("players")
        players[p["id"]] = dict(id=p["id"], name=p["name"], host=bool(p["host"]), removed=bool(p.get("removed")),
                                score=1000, wins=0, losses=0, played=0, teamWins=0, duels=0, rank=None, prize=0,
                                lastDelta=0, lastReset=None, changed=False)
    events, seen = [], set()
    for index, match in enumerate(data["matches"]):
        if (not isinstance(match["id"], str) or not match["id"].strip() or match["id"] in seen
                or not valid_time(match["time"]) or match["winner"] not in ("left", "right")):
            raise BadRecord("matches")
        seen.add(match["id"])
        events.append((match["time"], index, 0, "match", match))
    for reset in data.get("resets", ()):
        # "after" counts the matches already entered, which orders a reset within one minute.
        if (reset["playerId"] not in players or not valid_time(reset["time"]) or type(reset["after"]) is not int
                or not 0 <= reset["after"] <= len(data["matches"])):
            raise BadRecord("resets")
        events.append((reset["time"], reset["after"] - .5, reset.get("at", 0), "reset", reset["playerId"]))
    for change in data.get("changes", ()):
        if (change["playerId"] not in players or not valid_time(change["time"]) or not isfinite(change["amount"])
                or not 0 <= change["after"] <= len(data["matches"])):
            raise BadRecord("changes")
        events.append((change["time"], change["after"] - .5, change["at"], "change", change))
    events.append((FLOOR_FROM, -1, 0, "floor", None))
    games, changed = [], []
    for time, _, _, kind, value in sorted(events, key=lambda event: event[:3]):
        if kind == "floor":
            for row in players.values():
                row["score"] = max(MINIMUM, row["score"])
        elif kind == "reset":
            players[value].update(score=1000, lastReset=time)
        elif kind == "change":
            # Taking points away stops at the minimum, as a loss does. Later matches use the new score.
            row = players[value["playerId"]]
            before = row["score"]
            after = max(MINIMUM, _round((before + value["amount"]) * 10) / 10)
            row.update(score=after, changed=True)
            changed.append(dict(id=value["id"], player=row["id"], time=time, amount=_round((after - before) * 10) / 10, reason=value["reason"],
                                before=before, after=after, games=len(games)))
        else:
            sides = [value["left"], value["right"]]
            ids = [*sides[0], *sides[1]]
            if any(i not in players for i in ids) or len(set(ids)) != len(ids):
                raise BadRecord("teams")
            won = value["winner"] == "left"
            changes = odds(*([players[i]["score"] for i in side] for side in sides), time)[0 if won else 1]
            game = dict(id=value["id"], time=time, winner=value["winner"])
            for name, side, deltas, victory in zip(("left", "right"), sides, changes, (won, not won)):
                game[name] = []
                for player, delta in zip(side, deltas):
                    row = players[player]
                    before, after = row["score"], _round((row["score"] + delta) * 10) / 10
                    row.update(score=after, lastDelta=delta, played=row["played"] + 1)
                    row["wins" if victory else "losses"] += 1
                    if len(side) == 1:
                        row["duels"] += 1
                    elif victory:
                        row["teamWins"] += 1
                    game[name].append(dict(id=player, before=before, delta=delta, after=after))
            games.append(game)
    # A removed player still counts in old matches, but not in the ranking.
    rows, removed = [], []
    for row in players.values():
        row["teamPlayed"] = row["played"] - row["duels"]
        (removed if row["removed"] else rows).append(row)
    _rank(rows)
    return dict(rows=rows, removed=removed, games=games, changes=changed)
