# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Resume or cancel multi-turn map clicks on both assigned games."""
from launcher_live import play
from launcher_live_bound import finish
from launcher_live_opening import collect, opening
from launcher_live_turns import Player
from online import arguments


def route(games, receipt, report, outage):
    def warrior(i):
        player = games[i].send(f"duel view {i}")["player"]
        return next(u for u in player["units"] if u["type"] == "UNIT_WARRIOR")

    def skip(i):
        unit = warrior(i)
        result = games[i].send(f"duel view action {unit['id']} 4")
        assert result["sent"] == 0 and result["order"]
        assert collect(receipt, report) == f"duel skip {i} {unit['id']} {unit['x']} {unit['y']}"

    opening(games, receipt, report, outage)
    finish(games, receipt, report, 0, 1, "city")
    legs = [(5, 5, 6, 6), (28, 15, 27, 15)]
    units = [warrior(i) for i in (0, 1)]
    resumes = set()
    for i, (x, y, first_x, first_y) in enumerate(legs):
        uid = units[i]["id"]
        result = games[i].send(f"duel click {uid} {x} {y}")
        assert result == dict(sent=0, order=[1, i, uid, 0, x, y, 0, 0]), result
        step = list(map(int, collect(receipt, report).split()[3:11]))
        # Fresh maps and the saved opening can charge different terrain costs.
        # Both routes must stop, with the exact signed remainder on the client.
        moves = step[-1]
        assert step[:-1] == [i, uid, 0, *legs[i]] and moves <= 0, step
        assert warrior(i) == dict(units[i], x=first_x, y=first_y, moves=moves)
        resumes.add(f"duel resume 2 {i} {uid} {x} {y} 1 0")

    if outage == "cancelunit":
        # Both units exhausted their moves. Interrupt the first cancellation
        # after the referee journals it and before either game sees it.
        first = len(report["decisions"]) + 1
        for i, command in enumerate(("COMMAND_CANCEL", "COMMAND_CANCEL_ALL")):
            uid = units[i]["id"]
            x, y = legs[i][:2]
            target = games[i].send(f"duel view work {i} {uid} 0 {x} {y}")["plot"]
            button = f"duel view posture {uid} {command}"
            click = games[i].send(button)
            assert click == dict(sent=0, order=[1, i, -72, uid, 4+i, 0, target, 0]), click
            assert collect(receipt, report) == f"duel cancelunit {i} {uid} {4+i} 0 {target}"
            assert games[i].send(button) == dict(sent=0, order=[])
        assert all(len(rows) == 1 and rows[0]["joined"] == first for rows in report["recoveries"])

    # An extra warrior from a capital reward would need an order before
    # Civ V visits the route in AutoMoves. Leave it guarding the capital.
    for i, game in enumerate(games):
        for u in game.send(f"duel view {i}")["player"]["units"]:
            if u["type"] == "UNIT_WARRIOR" and u["id"] != units[i]["id"]:
                assert game.send(f"duel view posture {u['id']} MISSION_FORTIFY")["order"]
                assert collect(receipt, report) == f"duel stance {i} {u['id']} 7 {u['x']} {u['y']}"

    first_resume = len(report["decisions"]) + 3
    finish(games, receipt, report, 1, 0, "city")

    if outage == "cancelunit":
        for i in (0, 1):
            unit = warrior(i)
            assert (unit["x"], unit["y"]) == legs[i][2:4] and unit["moves"] > 0, unit
            skip(i)
        finish(games, receipt, report, 2, 1, "moves")
        return

    # Both queues resume after the same opening. Either order is valid.
    assert {collect(receipt, report) for _ in games} == resumes
    assert warrior(0) == dict(units[0], x=5, y=5, moves=0)
    assert warrior(1) == dict(units[1], x=28, y=15, moves=60)
    skip(1)
    # Carthage's route ended at zero. Its closing check must repair -1
    # without another step, even after the coordinator replayed the route.
    finish(games, receipt, report, 2, 0, "moves")
    if outage == "resume":
        for i, events in enumerate(report["recoveries"]):
            recovery, = events
            assert recovery["joined"] in (first_resume, first_resume+1)
            assert recovery["worker"] != report["sessions"][i]["joined"]["worker"]


if __name__ == "__main__":
    play(arguments(__doc__), route, Player, assigned=True)
