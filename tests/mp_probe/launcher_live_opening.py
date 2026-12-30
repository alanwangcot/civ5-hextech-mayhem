# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Play a CHM opening through the game controls and two passive network helpers."""
from concurrent.futures import ThreadPoolExecutor

from draft_live import DraftClient
import full_state
from launcher_live import play
from online import arguments
from production_live import CityClient
from research_live import ResearchClient


class OpeningClient(DraftClient, CityClient, ResearchClient):
    """Load all three UI callback fixtures into the same running game."""


def collect(receipt, report):
    rows = [receipt(i) for i in report.get("players", (0, 1))]
    n = report.get("initialSequence", 0) + len(report["decisions"]) + 1
    assert all(r["settled"] == n and r["command"] == rows[0]["command"] for r in rows), rows
    report["decisions"].append(dict(receipts=rows))
    print(n, rows[0]["command"], flush=True)
    full_state.check(label=f"{n} {rows[0]['command']}")
    return rows[0]["command"]


def opening(games, receipt, report, outage):
    def views():
        return [g.send(f"duel view {i}") for i, g in enumerate(games)]

    def unit(i, name):
        return next(u for u in games[i].send(f"duel view {i}")["player"]["units"] if u["type"] == name)

    def pair(inputs, expected):
        # Separate game threads can submit before either sees a receipt.
        with ThreadPoolExecutor(2) as pool:
            clicks = list(pool.map(lambda i: games[i].send(inputs[i]), (0, 1)))
        report["clicks"].append(dict(inputs=inputs, clicks=clicks))
        decisions = [collect(receipt, report) for _ in range(2)]
        assert sorted(decisions) == sorted(expected), (decisions, expected)
        return clicks

    def actions(mission, name, action):
        actors = [unit(i, name) for i in (0, 1)]
        inputs = [f"duel view action {u['id']} {mission}" for u in actors]
        expected = [f"duel {action} {i} {u['id']} {u['x']} {u['y']}" for i, u in enumerate(actors)]
        for i, result in enumerate(pair(inputs, expected)):
            u = actors[i]
            assert result == dict(sent=0, order=[0, i, u["id"], mission, u["x"], u["y"], 0, 0]), result

    initial = views()
    assert all(v["city"] is None for v in initial)
    hands = [v["player"]["draft"] for v in initial]
    inputs = [f"duel view hand pick {2-i}" for i in (0, 1)]
    expected = [f"duel draft {i} pick {h['round']} {2-i} {h['revision']}" for i, h in enumerate(hands)]
    assert all(r["pending"] for r in pair(inputs, expected))
    for i, view in enumerate(views()):
        assert view["player"]["draft"]["locked"] == hands[i]["slots"][1-i][0]
        assert len(games[i].send("duel view hand")["events"]) == 1

    actions(21, "UNIT_SETTLER", "found")
    assert all(v["city"]["owner"] == i and not v["city"]["queue"] for i, v in enumerate(views()))
    actions(4, "UNIT_WARRIOR", "skip")
    rows = [next(r for r in g.send("duel view production") if r["name"] == name)
            for g, name in zip(games, ("UNIT_SCOUT", "BUILDING_MONUMENT"))]
    inputs = ["duel view livepopup {city} {kind} {item}".format(**row) for row in rows]
    expected = ["duel produce {} {city} {kind} {item}".format(i, **row) for i, row in enumerate(rows)]
    for i, click in enumerate(pair(inputs, expected)):
        assert click == [0, i, -3, i, rows[i]["city"], rows[i]["item"], 0, 0], click
    if outage == "production":
        assert all(len(r) == 1 and r[0]["joined"] >= 7 for r in report["recoveries"]), report["recoveries"]

    choices = [g.send("duel view research") for g in games]
    techs = [min(choices[0]), max(choices[1])]
    inputs = [f"duel view science {source} {t}" for source, t in zip(("popup", "tree"), techs)]
    expected = [f"duel research {i} {t}" for i, t in enumerate(techs)]
    for i, click in enumerate(pair(inputs, expected)):
        assert click == [0, i, -4, techs[i], 0, 0, 0, 0], click
    for i, view in enumerate(views()):
        assert view["tech"] == techs[i] and view["city"]["queue"] == 1
        assert view["city"]["building" if i else "unit"] == rows[i]["item"]
        science = games[i].send("duel view science")
        assert not science["native"] and science["queues"] == [[t, 1] for t in techs]
        assert games[i].send("duel view popup counts")["sent"] == 0
        assert games[i].send("duel view turngate")["canEnd"]


if __name__ == "__main__":
    play(arguments(__doc__), opening, OpeningClient)
