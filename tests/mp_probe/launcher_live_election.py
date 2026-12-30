# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Four players elect the third or fourth of them to host the World Congress.

Prepare it from a four-player stage, then run it with local_launcher.py --seats 4.
"""
from contextlib import ExitStack
import json
from pathlib import Path
import sys
import tempfile

from launcher_live_pairs import SEATS, Summit
from launcher_live_turns import Player
from league_live import LeagueClient
from online import arguments
from peer import Peer
from run import DLL


class Fixture(Peer):
    def _launch(self, args, settings):
        with (self.run / "peer.lua").open("a", encoding="utf8") as script:
            script.write("""
do
local old = DuelRequest
function DuelRequest(text, state)
    if text == "duel view printing" then
        for i = 0, 3 do
            for j = i+1, 3 do Teams[i]:Meet(j, true) end
        end
        Teams[0]:SetHasTech(GameInfoTypes.TECH_PRINTING_PRESS, true, 0, false)
    elseif text == "duel view modern" then
        -- The Congress of this era first elects its host in a special session.
        for i = 0, 3 do Teams[i]:SetCurrentEra(GameInfoTypes.ERA_MODERN) end
        -- Nobody proposes anything for the regular session.
        for i = 0, 3 do
            for _, proposal in ipairs(Game.GetActiveLeague():GetInactiveResolutions()) do
                if Game.GetActiveLeague():CanProposeEnact(proposal.Type, i, -1) then
                    assert(Game.ChmProbeLeagueOrder(i, -51, 0, 0, proposal.Type, -1))
                    break
                end
            end
        end
    elseif text == "duel view reset turn" then
        Game.SetGameTurn(0)
    else return old(text, state) end
    return "true"
end
end
""")
        super()._launch(args, settings)


def end_turn(host, turn):
    host.duel_order("duel prepare", turn, False)
    for i in SEATS:
        host.duel_order(f"duel complete {i}", turn, i == SEATS[-1])


def prepare(stage):
    folder = Path(tempfile.mkdtemp(prefix="election-", dir=stage.parent))
    env = dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server")
    with Fixture(stage.parent, DLL, folder / "seed", stage / "seed/saves/Probe.Civ5Save", env, "duel") as host:
        for i in SEATS:
            p = host.send(f"duel view {i}")["player"]
            hand = p["draft"]
            host.duel_order(f"duel draft {i} pick {hand['round']} {1 + i % 3} {hand['revision']}", 0, False)
            unit = next(u for u in p["units"] if u["type"] == "UNIT_SETTLER")
            host.duel_order(f"duel found {i} {unit['id']} {unit['x']} {unit['y']}", 0, False)
        assert host.send("duel view printing")
        end_turn(host, 0)
        assert host.send("duel view modern")
        end_turn(host, 1)
        host.duel_order("duel prepare", 2, False)
        league = host.send("duel view 0")["league"]
        assert league["session"] and league["votes"] and len(league["enact"]) == 1, league
        assert host.send("duel view reset turn")
        ballot, votes = league["enact"][0][0], league["votes"]
        # A player who is not in the match and more delegates than there are.
        for bad in (votes + 4096 * 4, votes + 1, 4096, -votes - 1):
            assert not host.send(f"duel ballot 1 0 {ballot} {bad} -1 0"), bad
        (folder / "baseline.json").write_text(json.dumps(host.send("state")))
        host.send("save")
    return folder


class Voter(LeagueClient, Player):
    pass


def election(args):
    with ExitStack() as stack:
        table = Summit(args, stack, Voter)
        before = [view["league"] for view in table.views()]
        print("Host", before[0]["host"], "votes", [league["votes"] for league in before], flush=True)
        ballot = before[0]["enact"][0][0]
        for i, person in enumerate((3, 3, 0, 1)):
            assert not table.games[i].send(f"duel view can end {i}")
            votes = before[i]["votes"]
            code = votes + 4096 * (person - 1) if person else -votes
            click = table.games[i].send(f"duel view congress elect {person}")
            assert click == [0, i, -52, ballot, code, -1, 0, 0], click
            table.settle(f"duel ballot {i} 0 {ballot} {code} -1 0")
        views = table.views()
        assert not any(view["league"]["votes"] for view in views)
    with Fixture(args.stage.parent, DLL, args.stage / "replay", args.stage / "seed/saves/Probe.Civ5Save",
                 dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server"), "duel") as host:
        for order in table.orders:
            host.duel_order(order, 0, False)
        for i in SEATS:
            assert host.send(f"duel view {i}") == views[i], i
        end_turn(host, 0)
        after = host.send("duel view 0")["league"]
        assert after["host"] == 3 and not after["session"], after
    print("Player 3 hosts the Congress", flush=True)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--prepare":
        print(prepare(Path(sys.argv[2]).resolve()))
    else:
        args = arguments(__doc__)
        args.stage = args.stage.resolve()
        election(args)
