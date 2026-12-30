# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Propose, split a ballot and abstain in an assigned two-player Congress."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys
import tempfile

from fresh_stage import stage_opening
from launcher_live import play, shared_opening
from launcher_live_opening import collect
from launcher_retail import companion
from league_live import LeagueClient
from link import ms
from online import arguments
from peer import Peer, QUICK_DUEL
from promotion_live import PromotionPlayer
from run import DLL
from windows import WINDOW


class Fixture(Peer):
    def _launch(self, args, settings):
        with (self.run / "peer.lua").open("a", encoding="utf8") as script:
            script.write("""
do
local old = DuelRequest
function DuelRequest(text, state)
    if text == "duel view press" then
        local team = Teams[Players[0]:GetTeam()]
        team:Meet(Players[1]:GetTeam(), true)
        team:SetHasTech(GameInfoTypes.TECH_PRINTING_PRESS, true, 0, false)
        return "true"
    end
    return old(text, state)
end
end
""")
        super()._launch(args, settings)


def prepare(work):
    folder = Path(tempfile.mkdtemp(prefix="congress-", dir=work))
    with tempfile.TemporaryDirectory(dir=work) as source:
        save, _ = stage_opening(work, Path(source), QUICK_DUEL)
        env = dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server")
        with Fixture(work, DLL, folder / "seed", save, env, "duel") as server:
            assert server.send("duel view press")
            assert not server.send("duel proposal 0 0 0 5 -1 100")
            assert not server.send("duel ballot 1 1 -1 0 -1 0")
            (folder / "baseline.json").write_text(json.dumps(server.send("state")))
            server.send("save")
    return folder


class Client(LeagueClient, PromotionPlayer):
    def _launch(self, args, settings):
        settings.pop("CHM_PROBE_STEP_FAULT", None)
        super()._launch(args, settings)


def exercise(games, receipt, report, outage):
    def view(i):
        return games[i].send(f"duel view {i}")["league"]

    def advance(turn):
        for i, game in enumerate(games):
            for expected in companion(game, i, turn):
                assert collect(receipt, report) == expected
        shared_opening(turn+1, receipt, report)

    advance(0)
    assert all(view(i)["proposals"] == 1 for i in (0, 1))
    print("Congress founded", view(0), flush=True)
    deadline = sum(r["deadline"] for r in report["openings"][1]) / 2
    deadline += max(10, int((ms() - deadline) / WINDOW) + 8) * WINDOW

    def confirm(i):
        return games[i].send(f"at {deadline:.4f} duel view congress tax")

    with ThreadPoolExecutor(2) as pool:
        proposals = list(pool.map(confirm, (0, 1)))
    for i, click in enumerate(proposals):
        assert click == [1, i, -51, 0, 0, 5, -1, 0], click
    command = collect(receipt, report).split()
    winner = int(command[2])
    loser = 1-winner
    assert command[:7] == ["duel", "proposal", str(winner), "0", "0", "5", "-1"]
    assert receipt(loser) == dict(refused="choice", turn=1, settled=len(report["decisions"]))
    assert view(winner)["proposals"] == 0 and view(loser)["proposals"] == 1
    assert not games[loser].send(f"duel view can end {loser}")
    assert games[loser].send("duel view congress choose")[2] == -51
    assert collect(receipt, report).startswith(f"duel proposal {loser} ")
    assert len(view(0)["enact"]) == 2 and view(0)["enact"] == view(1)["enact"]
    turn = 1
    while not view(0)["session"]:
        assert turn <= 22
        advance(turn)
        turn += 1

    print("Session", view(0), view(1), flush=True)
    # An invalid second allocation must leave the first unspent as well.
    start = view(0)
    assert games[0].send("duel view congress duplicate")[2] == -52
    assert receipt(0) == dict(refused="choice", turn=turn, settled=len(report["decisions"]))
    assert view(0) == start
    for i, action in enumerate(("partial" if outage == "proposal" else "split", "abstain")):
        before = view(i)
        assert not games[i].send(f"duel view can end {i}")
        ballot = games[i].send("duel view congress " + action)
        abstain = int(action != "split")
        assert ballot[2] == -52-abstain, ballot
        assert collect(receipt, report) == f"duel ballot {i} {abstain} " + " ".join(map(str, ballot[3:7]))
        after = view(i)
        assert not after["votes"] and after["spent"] == before["votes"], after
    if outage in ("proposal", "ballot"):
        assert all(len(events) == 1 for events in report["recoveries"])
    advance(turn)
    print("Resolved", view(0), view(1), flush=True)
    assert len(view(0)["active"]) == 1 and view(0)["active"][0][1] == 5
    assert view(1)["active"] == view(0)["active"]
    assert games[0].send("duel view congress repeal")[2:5] == [-51, 0, 1]
    assert collect(receipt, report).startswith("duel proposal 0 0 1 ")
    assert view(1)["repeal"][0][1] == 5


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--prepare":
        print(prepare(Path(sys.argv[2]).resolve()))
    else:
        play(arguments(__doc__), exercise, Client, assigned=True)
