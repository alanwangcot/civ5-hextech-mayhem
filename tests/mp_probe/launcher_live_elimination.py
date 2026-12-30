# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Use fresh_stage.py --map Pangaea with default seeds and all standard victories."""
from functools import partial
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from launcher_live import Network, observe, play, shared_opening
from launcher_live_opening import collect
from link import wait_until
from online import arguments
from promotion_live import PromotionPlayer
from run import DLL


class Player(PromotionPlayer):
    def _launch(self, args, settings):
        with (self.run / "peer.lua").open("a", encoding="utf8") as script:
            script.write("""
local before=DuelRequest
function DuelRequest(text,state)
    if text ~= "duel view invade" then return before(text,state) end
    Game.DoFromUIDiploEvent(FromUIDiploEventTypes.FROM_UI_DIPLO_EVENT_HUMAN_DECLARES_WAR,1-Game.GetActivePlayer(),1,0)
    return "[" .. table.concat({Game.ChmProbeOrder(Game.GetActivePlayer())}, ",") .. "]"
end
""")
        super()._launch(args, settings)


def elimination(games, receipt, report, outage, *, args, saved):
    living = [0, 1]
    reverse = os.getenv("CHM_TEST_FIRST_SEAT_LOSS") == "1"
    last_attacker = not reverse and os.getenv("CHM_TEST_LAST_ATTACKER") == "1"
    survivor, lost = (1, 0) if reverse else (0, 1)
    home = games[survivor]

    def view(i):
        return games[i].send(f"duel view {i}")

    def accept(expected):
        if len(living) == 2:
            command = collect(receipt, report)
        else:
            row = receipt(survivor)
            assert row.get("settled") == len(report["decisions"]) + 1, row
            command = row["command"]
            report["decisions"].append(dict(receipts=[None, row] if reverse else [row]))
            print(row["settled"], command, flush=True)
        assert command == "duel " + expected, command

    def unit(i, kind):
        return next(u for u in reversed(view(i)["player"]["units"]) if u["type"] == "UNIT_" + kind)

    def action(i, actor, mission):
        click = games[i].send(f"duel view action {actor['id']} {mission}")
        assert not click["sent"] and click["order"][:4] == [turn, i, actor["id"], mission], click
        key = "found" if mission == 21 else "skip"
        accept(f"{key} {i} {actor['id']} {actor['x']} {actor['y']}")

    def move(i, kind, x, y, target=None):
        uid = unit(i, kind)["id"]
        victim = unit(1-i, target)["id"] if target else 0
        fields = [i, uid, -22 if victim else 0, x, y]
        click = games[i].send(f"duel click {uid} {x} {y}")
        assert click == dict(sent=0, order=[turn, *fields, victim, 0]), click
        step = collect(receipt, report).split()
        assert step[:2] == ["duel", "steps"] and list(map(int, step[3:8])) == fields, step

    def end(i):
        for uid in games[i].send("duel view needs")["ready"]:
            action(i, next(u for u in view(i)["player"]["units"] if u["id"] == uid), 4)
        click = games[i].send("duel view endnow")
        assert click == [turn+1, turn, i, 13], (click, games[i].send("duel view needs"))
        accept(f"complete {i}")

    # Rome delays founding. Both armies meet on turn three.
    march = [
        [(0, "WARRIOR", 21, 11), (0, "WARRIOR", 22, 12), (1, "SETTLER", 27, 16),
         (1, "SETTLER", 26, 16), (1, "WARRIOR", 28, 16), (1, "WARRIOR", 27, 16)],
        [(0, "WARRIOR", 22, 13), (1, "SETTLER", 25, 16), (1, "SETTLER", 25, 15),
         (1, "WARRIOR", 26, 16)],
        [(0, "WARRIOR", 23, 14), (1, "SETTLER", 24, 15), (1, "WARRIOR", 25, 16),
         (1, "WARRIOR", 24, 16)],
        [(1, "WARRIOR", 23, 15)],
    ]
    if reverse:
        # Carthage delays settling. Rome sends the second warrior
        # that appears in its new capital.
        march = [
            [(0, "WARRIOR", 21, 11), (0, "WARRIOR", 22, 12), (0, "SETTLER", 21, 10)],
            [(0, "WARRIOR", 22, 13), (0, "SETTLER", 21, 11), (0, "SETTLER", 22, 12),
             (1, "WARRIOR", 27, 16), (1, "WARRIOR", 26, 16)],
            [(0, "WARRIOR", 23, 14), (0, "SETTLER", 22, 13), (1, "WARRIOR", 25, 16),
             (1, "WARRIOR", 24, 16)],
            [(0, "SETTLER", 23, 14), (1, "WARRIOR", 23, 15)],
        ]
    loss_turn = 7 if reverse else 6 if last_attacker else 5
    for turn in range(11):
        for i in living:
            hand = view(i)["player"]["draft"]
            if hand and not hand["locked"]:
                assert games[i].send(f"duel view hand pick {2-i}")["pending"]
                accept(f"draft {i} pick {hand['round']} {2-i} {hand['revision']}")
        if not turn:
            action(survivor, unit(survivor, "SETTLER"), 21)
        if not view(survivor)["city"]["queue"]:
            items = home.send("duel view production")
            row = next(r for name in ("BUILDING_MONUMENT", "BUILDING_GRANARY")
                       for r in items if r["name"] == name)
            assert home.send("duel view livepopup {city} {kind} {item}".format(**row))
            accept("produce {} {city} {kind} {item}".format(survivor, **row))
        if view(survivor)["tech"] < 0:
            tech = min(home.send("duel view research"))
            assert home.send(f"duel view science popup {tech}")
            accept(f"research {survivor} {tech}")
        branch = home.send(f"duel view civic {survivor}")["tradition"]
        if branch >= 0:
            assert home.send(f"duel view choose branch {branch}")
            accept(f"policy {survivor} branch {branch}")
        if turn < len(march):
            for step in march[turn]:
                move(*step)
        if turn == (4 if reverse else 3):
            assert games[lost].send("duel view invade") == [turn, lost, -18, survivor, 0, 0, 0, 0]
            accept(f"war {lost} {survivor}")
        if reverse:
            if 4 <= turn <= 7:
                move(0, "WARRIOR", 23, 15, "WARRIOR")
            if turn == 7:
                move(1, "WARRIOR", 23, 14, "SETTLER")
        elif 3 <= turn <= 4:
            move(1, "WARRIOR", 23, 14, "WARRIOR")
        if last_attacker:
            if turn == 4:
                move(1, "SETTLER", 24, 14)
                move(0, "WARRIOR", 24, 14, "SETTLER")
            elif turn in (5, 6):
                if turn == 6:
                    end(0)
                move(1, "WARRIOR", 24, 14, "WARRIOR")
        elif not reverse and turn == 5:
            move(1, "WARRIOR", 23, 14, "WARRIOR")
            move(0, "WARRIOR", 23, 15)
            move(0, "WARRIOR", 24, 15, "SETTLER")
        if turn == loss_turn:
            report["defeat"] = receipt(lost)
            assert report["defeat"] == dict(eliminated=lost, settled=len(report["decisions"])), report["defeat"]
            assert view(lost)["eliminated"] and not view(lost)["player"]["units"]
            assert unit(survivor, "WORKER") and "result" not in view(survivor) and "result" not in view(lost)
            living.remove(lost)
            if outage == "elimination":
                assert all(len(rows) == 1 for rows in report["recoveries"])
            print("Last unit lost before a native victory", report["defeat"], flush=True)
        promotion = home.send("duel view promotion")
        if promotion:
            uid, item = promotion
            assert home.send(f"duel view promote {uid} {item}")["order"]
            accept(f"promote {survivor} {uid} {item}")
        if last_attacker and turn == 6:
            accept("advance")
        else:
            for i in living:
                end(i)
        if len(living) == 2:
            shared_opening(turn+1, receipt, report)
        else:
            row = receipt(survivor)
            assert row["settled"] == len(report["decisions"]), row
            if turn == 9 and outage == "survivor":
                resumed, = report["recoveries"][survivor]
                assert resumed["joined"] == row["settled"] and not report["recoveries"][lost]
                info = report["sessions"][survivor]["info"]
                assert resumed["worker"] != report["sessions"][survivor]["joined"]["worker"]
                saved.update(room=info["room"], build=info["build"], checkpoint=row["settled"],
                             loss=report["defeat"]["settled"], lost=lost)
            if turn == 8:
                # The defeated game is still showing its result but no longer
                # occupies a socket or needs to send another End Turn.
                with observe(args, lost) as link:
                    build = report["sessions"][lost]["info"]["build"]
                    assert link.request("enter", build=build, local_load=True) == dict(incompatible=True, eliminated=True)
            if turn == 10:
                assert row["finished"] == view(survivor)["result"] == dict(team=survivor, victory=3), row
                print("SDK victory on turn eleven", row, flush=True)
            else:
                assert row.get("opened") == turn+1 and "result" not in view(survivor), row
                wait_until(row["deadline"])
                if turn == 8 and os.getenv("CHM_TEST_REJOIN") == "1":
                    saved["view"] = view(survivor)
                    return


def rejoin(args, expected):
    seat = expected["seat"]
    stage = args.stage.resolve()
    with TemporaryDirectory(prefix="survivor-", dir=stage) as tmp:
        folder = Path(tmp)
        with Network(args, stage, folder, seat, True) as link:
            info = link.event()
            with Player(stage.parent, DLL, folder / str(seat), folder / "Match.Civ5Save",
                        dict(CHM_TEST_LIVE_FRAMES="1"), "duel") as game:
                link.bind(game)
                assert game.send(f"duel view {seat}") == expected
                assert link.event()["joined"] == info["next"] - 1
                assert link.event()["verified"] == 9
                opening = link.event()
                assert opening["opened"] == 9, opening
                wait_until(opening["deadline"])
                branch = game.send(f"duel view civic {seat}")["tradition"]
                assert branch >= 0 and game.send(f"duel view choose branch {branch}")
                assert link.event()["command"] == f"duel policy {seat} branch {branch}"
                print("The survivor reopened turn nine and chose a policy", flush=True)


if __name__ == "__main__":
    args = arguments(__doc__)
    saved = {}
    play(args, partial(elimination, args=args, saved=saved), Player, assigned=True)
    if "view" in saved:
        rejoin(args, saved["view"])
    elif "checkpoint" in saved:
        with observe(args, 1-saved["lost"]) as link:
            history = link.request("catchup", room=saved["room"], build=saved["build"], sequence=0)
            recovery = history["recovery"]
            assert (recovery["turn"], recovery["sequence"], recovery["replayed"]) == (10, saved["checkpoint"], 0)
            loss, = [o for o in history["orders"] if "eliminated" in o]
            assert (loss["sequence"], loss["eliminated"]) == (saved["loss"], [saved["lost"]])
            print("Restored the turn-10 checkpoint with the original loss at", loss["sequence"], flush=True)
