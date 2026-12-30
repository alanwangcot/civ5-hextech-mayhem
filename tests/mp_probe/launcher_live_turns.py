# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Continue a dedicated Quick Duel through three drafts, policies and worker improvements."""
import os
from pathlib import Path

from draft_live import DraftClient
from launcher_live import play, shared_opening
from launcher_live_opening import collect
from online import arguments
from policy_live import PolicyClient


class Player(DraftClient, PolicyClient):
    def _launch(self, args, settings):
        if self.run.name == "1" and os.environ.get("CHM_TEST_EUI"):
            self.eui = Path(os.environ["CHM_TEST_EUI"])
        super()._launch(args, settings)


def turns(games, receipt, report, outage, *, fieldwork=False):
    def accept(command):
        result = collect(receipt, report)
        assert result == command, (result, command)

    def action(i, unit, mission):
        name = "found" if mission == 21 else "skip"
        click = games[i].send(f"duel view action {unit['id']} {mission}")
        assert not click["sent"] and click["order"][:4] == [turn, i, unit["id"], mission], click
        accept(f"duel {name} {i} {unit['id']} {unit['x']} {unit['y']}")

    def posture(i, uid):
        a, b = [game.send(f"duel view posture {i} {uid}") for game in games]
        assert a == b, (turn, i, uid, a, b)
        return a

    def stance(i, unit, mission):
        uid, x, y = unit["id"], unit["x"], unit["y"]
        name = {5: "MISSION_SLEEP", 6: "MISSION_ALERT", 7: "MISSION_FORTIFY", -15: "COMMAND_WAKE"}[mission]
        wake = mission == -15
        click = games[i].send(f"duel view posture {uid} {name}")
        kind = [-15, uid] if wake else [uid, mission]
        assert click == dict(sent=0, order=[turn, i, *kind, x, y, 0, 0]), (i, unit, name, click)
        prefix = f"wake {i} {uid}" if wake else f"stance {i} {uid} {mission}"
        accept(f"duel {prefix} {x} {y}")
        state = posture(i, uid)
        assert state["waiting"] != wake and state["ready"] == wake, (i, name, state)

    worksites, jobs = {}, {}

    def work(i, elapsed=None):
        uid, x, y = worksites[i]
        build, field, expected = jobs[i][0]
        command = f"duel view work {i} {uid} {build} {x} {y}"
        a, b = [game.send(command) for game in games]
        assert a == b and [a["x"], a["y"]] == [x, y], (a, b)
        if fieldwork:
            view = games[i].send(f"duel view {i}")
            worker = next(u for u in view["player"]["units"] if u["id"] == uid)
            assert worker["build"] == a["build"], (worker, a)
            if worker["build"] == build:
                assert worker["progress"] == a["progress"], (worker, a)
            tile = view["terrain"].get(str(a["plot"]), [-1, -1, 0, -1, 0, -1, 0])
            assert tile[:5] == [a["feature"], a["improvement"], 0, a["route"], 0], (tile, a)
            assert dict(zip(tile[7::2], tile[8::2])).get(build, 0) == a["progress"], (tile, a)
            if i == 1:
                assert tile[5] == 1 and (tile[6] > 0) == (a["improvement"] == 8), tile
        if a[field] == expected:
            if len(jobs[i]) > 1:
                jobs[i].pop(0)
            else:
                report["completed"].setdefault(i, turn if elapsed is None else elapsed)
        return a

    def improve(i, worker):
        uid, game = worker["id"], games[i]
        if i not in worksites:
            stance(i, worker, 5)
            stance(i, worker, -15)
            if fieldwork:
                # Quick Duel seed. Chop the forest, build a road and remove it.
                # The second worker connects the horse deposit with a pasture.
                x, y = ((8, 7), (26, 15))[i]
                jobs[i] = ([(15, "feature", -1), (0, "route", 0), (19, "route", -1)]
                           if not i else [(6, "improvement", 8)])
            else:
                build, x, y, improvement = game.send(f"duel view neighbor {uid}")[0]
                jobs[i] = [(build, "improvement", improvement)]
            worksites[i] = uid, x, y
            click = game.send(f"duel click {uid} {x} {y}")
            assert click == dict(sent=0, order=[turn, i, uid, 0, x, y, 0, 0]), click
            step = collect(receipt, report).split()
            assert step[:2] == ["duel", "steps"] and list(map(int, step[3:10])) == [i, uid, 0, x, y, x, y], step
        if uid != worksites[i][0] or i in report["completed"]:
            return False
        _, x, y = worksites[i]
        before = work(i)
        build, field, expected = jobs[i][0]
        if not before["ready"]:
            return True
        click = game.send(f"duel view improve {uid} {build}")
        if not build and not click["order"]:
            return False  # The road waits for the Wheel.
        assert click == dict(sent=0, order=[turn, i, uid, 33, x, y, build, 0]), click
        accept(f"duel build {i} {uid} {build} {x} {y}")
        after = work(i)
        assert after["progress"] or after["clearing"] or after[field] == expected, after
        return True

    report["completed"] = {}
    report["policies"] = []
    report["drafts"] = []
    for turn in range(30):
        order = (turn % 2, 1 - turn % 2)
        for i in order:
            game = games[i]
            player = game.send(f"duel view {i}")["player"]
            hand = player["draft"]
            if hand and not hand["locked"]:
                slot = 2-i
                assert game.send(f"duel view hand pick {slot}")["pending"]
                accept(f"duel draft {i} pick {hand['round']} {slot} {hand['revision']}")
                selected = game.send(f"duel view {i}")["player"]["draft"]["locked"]
                assert selected == hand["slots"][slot-1][0]
                report["drafts"].append(dict(turn=turn, seat=i, card=selected))
            if not turn:
                action(i, next(u for u in player["units"] if u["type"] == "UNIT_SETTLER"), 21)
            production = game.send("duel view production")
            if production:
                priorities = ("BUILDING_MONUMENT", "BUILDING_GRANARY", "BUILDING_LIBRARY", "UNIT_WORKER")
                row = next(r for name in priorities for r in production if r["name"] == name)
                assert game.send("duel view livepopup {city} {kind} {item}".format(**row))
                accept(f"duel produce {i} {row['city']} {row['kind']} {row['item']}")
            science = game.send("duel view research")
            if science:
                # Learn the Wheel once Mining is complete.
                item = 9 if fieldwork and not i and 9 in science and 4 not in science else min(science)
                assert game.send(f"duel view science popup {item}")
                accept(f"duel research {i} {item}")
            civic = game.send(f"duel view civic {i}")
            if civic["options"] or civic["tradition"] >= 0:
                kind, item = ("policy", min(civic["options"])) if civic["options"] else ("branch", civic["tradition"])
                assert game.send(f"duel view choose {kind} {item}")
                accept(f"duel policy {i} {kind} {item}")
                after = game.send(f"duel view civic {i}")
                assert after == games[1-i].send(f"duel view civic {i}")
                assert item in after["policies" if kind == "policy" else "branches"]
                report["policies"].append(dict(turn=turn, seat=i, before=civic, after=after))
            if turn in (1, 3):
                warrior = next(u for u in player["units"] if u["type"] == "UNIT_WARRIOR")
                if turn == 1:
                    stance(i, warrior, 6 if i else 7)
                else:
                    state = posture(i, warrior["id"])
                    assert state["waiting"] and (i or state["fortified"] > 0), (i, state)
                    stance(i, warrior, -15)
            for uid in game.send("duel view needs")["ready"]:
                units = game.send(f"duel view {i}")["player"]["units"]
                actor = next(u for u in units if u["id"] == uid)
                if actor["type"] == "UNIT_WORKER" and improve(i, actor):
                    continue
                action(i, actor, 4)
        for i in order:
            player = games[i]
            while player.send("duel view needs")["blocker"] == 9:
                # A card's experience has to be spent first.
                uid, item = player.send("duel view promotion")
                assert player.send(f"duel view promote {uid} {item}")["order"]
                accept(f"duel promote {i} {uid} {item}")
            click = player.send("duel view endnow")
            assert click == [turn+1, turn, i, 13], (click, player.send("duel view needs"))
            accept(f"duel complete {i}")
        shared_opening(turn+1, receipt, report)
        for i in worksites:
            print("Worker", turn+1, i, work(i, turn+1), flush=True)
    assert set(report["completed"]) == {0, 1}, report["completed"]
    for i in (0, 1):
        assert [x["turn"] for x in report["drafts"] if x["seat"] == i] == [0, 10, 25]
        assert games[i].send(f"duel view civic {i}")["policies"][:3] == [6, 7, 8]
        assert len([r for r in report["checks"][i] if r["closing"]]) == 30
        if outage:
            item, = report["recoveries"][i]
            assert item["worker"] != report["sessions"][i]["joined"]["worker"]
    print("Both starting games still running on turn 30", flush=True)


if __name__ == "__main__":
    from promotion_live import PromotionPlayer  # It extends this file's Player.
    play(arguments(__doc__), turns, PromotionPlayer, assigned=True)
