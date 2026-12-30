# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Reopen a dedicated game with one completion recorded or both controls held."""
from contextlib import ExitStack
import json
import os
from pathlib import Path
import tempfile

from launcher_live import Network, observe, shared_opening
from launcher_live_opening import OpeningClient, collect, opening
from online import arguments
from run import DLL


def main():
    args = arguments(__doc__)
    if os.getenv("CHM_TEST_EUI"):
        OpeningClient.eui = Path(os.environ["CHM_TEST_EUI"])
    stage = args.stage.resolve()
    run = Path(tempfile.mkdtemp(prefix="replaced-", dir=stage))
    print(run, flush=True)
    report = dict(decisions=[], clicks=[], sessions=[], openings=[], checks=[[], []])
    games, links = [None, None], [None, None]
    outage = os.getenv("CHM_TEST_OUTAGE")

    def receipt(i):
        event = links[i].event()
        while "verified" in event or "joined" in event:
            if "joined" in event:
                # Only a coordinator restart reconnects a running helper here.
                assert outage, event
                report["sessions"][0]["joined"] = event
            else:
                assert not event["correction"], event
                report["checks"][i].append(event)
            event = links[i].event()
        return event

    def join(i, turn=0, completed=0, held=False):
        folder = run / ("seat" + str(i) + "-" + str(len(report["sessions"])))
        scope = stack.enter_context(ExitStack())
        link = scope.enter_context(Network(args, stage, folder, i, True))
        info = link.event()
        save = folder / "Match.Civ5Save"
        assert info["next"] == len(report["decisions"]) + 1 and info["turn"] == turn, info
        assert info["completed"] == completed and info["held"] == held and info["seat"] == i, info
        game = scope.enter_context(OpeningClient(stage.parent, DLL, folder / "client", save,
                                                  dict(CHM_TEST_LIVE_FRAMES="1"), "duel"))
        link.bind(game)
        initial = game.send(f"duel view {i}")
        assert initial["seat"] == i and initial["seed"] == info["seed"]
        joined = link.event()
        assert joined["joined"] == info["next"] - 1 and not save.exists(), joined
        if report["sessions"]:
            first = report["sessions"][0]
            assert info["room"] == first["info"]["room"] and joined["worker"] == first["joined"]["worker"]
        report["sessions"].append(dict(info=info, joined=joined, pid=game.p.pid))
        games[i], links[i] = game, link
        print("Seat", i, "PID", game.p.pid, "registered", joined["joined"], completed, held, flush=True)
        return scope

    def end(i, turn):
        event = games[i].send("turngate click")
        assert event["held"] == [turn + 1, turn, i, 13] and not event["sent"], event

    def skip(i):
        # A fresh offer can grant another warrior when the capital is founded.
        warriors = [u for u in games[i].send(f"duel view {i}")["player"]["units"] if u["type"] == "UNIT_WARRIOR"]
        assert warriors
        for unit in warriors:
            assert games[i].send(f"duel view action {unit['id']} 4")["order"]
            assert collect(receipt, report) == f"duel skip {i} {unit['id']} {unit['x']} {unit['y']}"

    with ExitStack() as stack:
        # The second seat connects first. Neither player starts a server.
        second, first = join(1), join(0)
        shared_opening(0, receipt, report)
        opening(games, receipt, report, None)
        if outage == "production":
            # The restarted server never saw this turn open. Seat 0 is still
            # playing it, so the returning seat must not wait for both.
            second.close()
            second = join(1)
            assert receipt(1)["opened"] == 0
        end(0, 0)
        assert collect(receipt, report) == "duel complete 0"
        first.close()
        end(1, 0)
        closing = links[1].event()
        assert closing["closing"] and closing["verified"] == 0 and closing["settled"] == 11, closing
        second.close()
        # Both original processes are gone. The second click is durable but
        # needs two fresh game frames before the server may advance.
        first, second = join(0, 0, 1), join(1, 0, 1, True)
        assert collect(receipt, report) == "duel complete 1"
        shared_opening(1, receipt, report)

        # Writing needs Pottery, already in progress. Shift-clicking Optics
        # must append Sailing and Optics without another copy of Pottery.
        pottery, writing, sailing, optics = games[0].send("duel view science route")
        current, = games[0].send("duel view 0")["researchQueue"]
        assert current[0] == pottery and current[1] > 0
        for source, target, shift in (("tree", writing, 0), ("shift", optics, 1)):
            click = games[0].send(f"duel view science {source} {target}")
            assert click == [1, 0, -4, target, 0, shift, 0, 0], click
            assert collect(receipt, report) == f"duel research 0 {target}" + (" append" if shift else "")
            plan = games[0].send("duel view 0")["researchQueue"]
            assert plan == [current, [writing, 0]] + ([[sailing, 0], [optics, 0]] if shift else []), plan
        assert not games[0].send(f"duel view science shift {optics}")
        assert not games[0].send("duel view grants")
        skip(1)
        end(1, 1)
        assert collect(receipt, report) == "duel complete 1"
        first.close()
        second.close()
        # Seat 1 has finished. Its turn opens as well, in case it takes back End Turn.
        first, second = join(0, 1, 2), join(1, 1, 2)
        assert [receipt(i)["opened"] for i in (0, 1)] == [1, 1]
        assert games[0].send("duel view 0")["researchQueue"] == plan
        assert not games[0].send("duel view science")["blocked"]
        skip(0)
        end(0, 1)
        assert collect(receipt, report) == "duel complete 0"
        shared_opening(2, receipt, report)
        resumed = games[0].send("duel view 0")["researchQueue"]
        assert resumed[1:] == plan[1:] and resumed[0][0] == pottery and resumed[0][1] > current[1]
        print("Restored research after rejoin", plan, "advanced to", resumed, flush=True)
        for i in (0, 1):
            assert games[i].send("duel state") == dict(turn=2, active=[True, True])
            assert not games[i].send("duel view turngate")["sent"]
        first.close()
        second.close()
        info = report["sessions"][0]["info"]
        with observe(args, 0) as channel:
            match = channel.request("catchup", room=info["room"], build=info["build"], sequence=0)
            assert [row["command"] for row in match["orders"]] == [
                d["receipts"][0]["command"] for d in report["decisions"]]
            assert match["turn"] == 2 and match["sequence"] == len(report["decisions"]) and not match["barrier"]
        (run / "results.json").write_text(json.dumps(report, indent=2))
        print(len(report["sessions"]), "game processes, four End Turn decisions across two turns", flush=True)


if __name__ == "__main__":
    main()
