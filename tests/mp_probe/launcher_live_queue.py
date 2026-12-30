# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Exercise normal production changes through two launchers and the same running cities."""
import os

from launcher_live import play, shared_opening
from launcher_live_opening import collect
from launcher_live_turns import Player
from online import arguments


def queues(games, receipt, report, outage):
    for i, game in enumerate(games):
        player = game.send(f"duel view {i}")["player"]
        hand, slot = player["draft"], 2-i
        assert game.send(f"duel view hand pick {slot}")["pending"]
        assert collect(receipt, report) == f"duel draft {i} pick {hand['round']} {slot} {hand['revision']}"
        for name, mission, action in (("UNIT_SETTLER", 21, "found"), ("UNIT_WARRIOR", 4, "skip")):
            unit = next(u for u in player["units"] if u["type"] == name)
            assert game.send(f"duel view action {unit['id']} {mission}")["order"]
            assert collect(receipt, report) == f"duel {action} {i} {unit['id']} {unit['x']} {unit['y']}"
        name = "BUILDING_MONUMENT" if i else "UNIT_SCOUT"
        row = next(r for r in game.send("duel view production") if r["name"] == name)
        assert game.send("duel view livepopup {city} {kind} {item}".format(**row))
        assert collect(receipt, report) == f"duel produce {i} {row['city']} {row['kind']} {row['item']}"
        tech = min(game.send("duel view research"))
        assert game.send(f"duel view science popup {tech}")
        assert collect(receipt, report) == f"duel research {i} {tech}"
    for i, game in enumerate(games):
        assert game.send("duel view endnow") == [1, 0, i, 13]
        assert collect(receipt, report) == f"duel complete {i}"
    shared_opening(1, receipt, report)

    def cities():
        return [g.send(f"duel view {i}")["city"] for i, g in enumerate(games)]

    original = cities()
    assert all(c["production100"] > 0 and c["queue"] == 1 for c in original)
    scout, monument = [0, original[0]["unit"]], [1, original[1]["building"]]

    def check(owner, expected):
        city = original[owner]["id"]
        for game in games:
            orders = game.send(f"duel view queue {owner} {city}")
            assert orders == expected, (owner, orders, expected)

    def click(owner, mode, choice, expected):
        game, city = games[owner], original[owner]["id"]
        order, item = choice
        kind = ("train", "construct")[order]
        pending = game.send(f"duel view {mode} {city} {kind} {item}")
        placement = {"livepopup": 0, "replace": 1, "append": 2, "front": 3}[mode]
        assert pending == [1, owner, -3, order, city, item, placement, 0], (owner, mode, pending)
        suffix = f" {mode}" if placement else ""
        assert collect(receipt, report) == f"duel produce {owner} {city} {kind} {item}" + suffix
        check(owner, expected)

    for owner, first in enumerate((scout, monument)):
        city = original[owner]["id"]
        game = games[owner]
        # Stale initial order and invalid replacements leave the running job alone.
        assert not game.send(f"duel view produce {owner} {city} train {scout[1]}")
        assert not game.send(f"duel view produce {owner} {city} train 2147483647 replace")
        assert not game.send(f"duel view produce {owner} {city+1} train {scout[1]} replace")
        check(owner, [first])
        click(owner, "append", scout, [first, scout])
    if os.environ.get("CHM_TEST_EUI"):
        click(1, "front", scout, [scout, monument, scout])
    click(0, "replace", monument, [monument])
    click(1, "replace", scout, [scout])
    assert all(not c["production100"] for c in cities())
    click(0, "replace", scout, [scout])
    click(1, "replace", monument, [monument])
    assert cities() == original
    def edit(owner, index, other, expected):
        city = original[owner]["id"]
        click = games[owner].send(f"duel view modify {city} {index} {other}")
        assert click == [1, owner, -17, city, index, other, 0, 0], click
        suffix = f" {other}" if other >= 0 else ""
        assert collect(receipt, report) == f"duel queue {owner} {city} {index}" + suffix
        check(owner, expected)

    for i, game in enumerate(games):
        # Rome can earn a second Warrior on the first turn.
        for uid in game.send("duel view needs")["ready"]:
            order = game.send(f"duel view action {uid} 4")["order"]
            assert order[:4] == [1, i, uid, 4], order
            assert collect(receipt, report) == f"duel skip {i} {uid} {order[4]} {order[5]}"
        assert not game.send(f"duel view modify {original[i]['id']} 3 -1")
        edit(i, 0, -1, [])
        assert game.send("duel view production prompt")
        assert not game.send(f"duel view can end {i}")
        first = (scout, monument)[i]
        click(i, "livepopup", first, [first])
        assert not game.send("duel view production prompt")
    assert cities() == original
    def repair(i, offset):
        before = games[i].send(f"duel view {i}")
        city = before["city"]
        assert city["queue"] == 2 and city["production100"] == original[i]["production100"]
        # Change only this test process. Leave both helpers idle until the
        # next regular read detects, corrects and verifies the fractional error.
        wrong = city["production100"] + offset
        fault = "city repair {turn} {owner} {id} {unit} {building} {production100} ".format(**city)
        # A project-shaped grant must not match an active unit or building.
        item = max(city["unit"], city["building"])
        stale = f"city repair 1 {i} {city['id']} {item} 2 {city['production100']} {wrong}"
        assert games[i].send(stale)["production100"] == city["production100"]
        assert games[i].send(fault + str(wrong))["production100"] == wrong
        notice = receipt(i, during=True)
        assert notice["correction"] == "city" and notice["settled"] == len(report["decisions"]), notice
        assert games[i].send(f"duel view {i}") == before

    click(0, "append", monument, [scout, monument])
    repair(0, 137)
    edit(0, 0, 1, [monument, scout])
    edit(0, 1, -1, [monument])
    click(0, "append", scout, [monument, scout])
    click(1, "append", scout, [monument, scout])
    repair(1, -53)
    if os.environ.get("CHM_TEST_EUI"):
        click(1, "append", scout, [monument, scout, scout])
        edit(1, 0, 2, [scout, scout, monument])
        assert cities()[1]["tail"] == [scout, monument]
    # The closing and opening reports include each queued item in its actual order.
    for i, game in enumerate(games):
        assert game.send("duel view endnow") == [2, 1, i, 13]
        assert collect(receipt, report) == f"duel complete {i}"
    shared_opening(2, receipt, report)
    assert all(not game.send("duel view popup counts")["sent"] for game in games)
    print("Both cities restored production and verified the queue through turn 2", flush=True)


if __name__ == "__main__":
    play(arguments(__doc__), queues, Player, assigned=True)
