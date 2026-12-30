# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Convert a city, remove the new faith, then spend the last Missionary charge."""
import json
from pathlib import Path
import sys
import tempfile

from launcher_live import play, shared_opening
from launcher_live_opening import collect
from launcher_live_turns import Player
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
    if text == "duel view position" then
        local units = {}
        for i = 0, 1 do
            local p = Players[i]
            local city = p:GetCapitalCity()
            local kind = i == 0 and GameInfoTypes.UNIT_MISSIONARY or GameInfoTypes.UNIT_INQUISITOR
            local unit = p:InitUnit(kind, city:GetX(), city:GetY())
            unit:SetXY(7, i == 0 and 8 or 6)
            units[#units+1] = unit:GetID()
        end
        return "[" .. table.concat(units, ",") .. "]"
    end
    if text == "duel view defend" then
        for u in Players[1]:Units() do
            if u:GetUnitType() == GameInfoTypes.UNIT_INQUISITOR then
                u:SetXY(7, 7)
                return tostring(u:GetPlot():GetPlotIndex())
            end
        end
    end
    return old(text, state)
end
end
""")
        super()._launch(args, settings)


def prepare(stage):
    # Use launcher_live_faith's two enhanced holy cities. The Missionary
    # starts beside the other city, and the Inquisitor two tiles away.
    folder = Path(tempfile.mkdtemp(prefix="spread-", dir=stage.parent))
    env = dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server")
    with Fixture(stage.parent, DLL, folder / "seed", stage / "seed/saves/Probe.Civ5Save", env, "duel") as server:
        m, inquisitor = server.send("duel view position")
        before = [server.send(f"duel view {i}") for i in (0, 1)]
        assert before[1]["religion"]["holy"] == 328
        for order in (f"spread 1 {m} 327 328", f"spread 0 {m} 326 328", f"spread 0 {m} 327 587",
                      f"purge 0 {m} 327 328", f"purge 1 {inquisitor} 247 328"):
            assert not server.send(f"duel {order} 100")
        assert [server.send(f"duel view {i}") for i in (0, 1)] == before
        (folder / "baseline.json").write_text(json.dumps(server.send("state")))
        server.send("save")
        assert server.send("duel view defend") == 287
        assert not server.send(f"duel spread 0 {m} 327 328 100")
        assert not server.send(f"duel purge 1 {inquisitor} 287 328 100")
        # The numbers for the whole game cover the moved Inquisitor as well.
        assert dict(server.send("duel view 0"), whole=before[0]["whole"]) == before[0]
    return folder


class PlayerWithFaith(Player):
    def _launch(self, args, settings):
        settings.pop("CHM_PROBE_STEP_FAULT", None)
        with (self.run / "peer.lua").open("a", encoding="utf8") as script:
            script.write("""
do
local old = DuelRequest
function DuelRequest(text, state)
    if text ~= "duel view local followers" then return old(text, state) end
    local c = Players[1]:GetCapitalCity()
    if not c:Plot():IsVisible(Players[Game.GetActivePlayer()]:GetTeam(), false) then return "null" end
    return string.format("[%d,%d,%d]", c:GetReligiousMajority(), c:GetNumFollowers(1), c:GetNumFollowers(2))
end
end
""")
        super()._launch(args, settings)


def exercise(games, receipt, report, outage):
    def actor(i):
        units = games[i].send(f"duel view {i}")["player"]["units"]
        return next((u for u in units if u["type"] == ("UNIT_MISSIONARY", "UNIT_INQUISITOR")[i]), None)

    def city(majority):
        actual = games[1].send("duel view 1")["city"]
        assert actual["majority"] == majority and actual["followers"] == {str(majority): 1}, actual
        for game in games:
            visible = game.send("duel view local followers")
            if visible is not None:
                assert visible == [majority, int(majority == 1), int(majority == 2)], visible
        print("City", 328, "majority", majority, "followers", actual["followers"], flush=True)

    def act(i, uid, origin, turn):
        mission = ("MISSION_SPREAD_RELIGION", "MISSION_REMOVE_HERESY")[i]
        action = ("spread", "purge")[i]
        click = games[i].send(f"duel view posture {uid} {mission}")
        assert click == dict(sent=0, order=[turn, i, -46, uid, i, origin, 328, 0]), click
        report["clicks"].append(click)
        assert collect(receipt, report).split()[:-1] == ["duel", action, str(i), str(uid), str(origin), "328"]

    missionary, inquisitor = actor(0), actor(1)
    uid, guard = missionary["id"], inquisitor["id"]
    assert missionary["religion"] == 1 and missionary["spreads"] == 2 and inquisitor["religion"] == 2
    city(2)
    act(0, uid, 327, 0)
    if outage == "spread":
        assert all(len(rows) == 1 and rows[0]["joined"] == 1 for rows in report["recoveries"])
    city(1)
    assert actor(0) == dict(missionary, moves=0, spreads=1)
    move = games[1].send(f"duel click {guard} 7 7")
    assert move == dict(sent=0, order=[0, 1, guard, 0, 7, 7, 0, 0]), move
    assert collect(receipt, report).startswith("duel steps ")
    act(1, guard, 287, 0)
    assert actor(1) is None
    city(2)
    for i, game in enumerate(games):
        assert game.send(f"duel view can end {i}"), game.send("duel view needs")
        assert game.send("duel view endnow") == [1, 0, i, 13]
        assert collect(receipt, report) == f"duel complete {i}"
    shared_opening(1, receipt, report)
    assert actor(0)["spreads"] == 1 and actor(0)["moves"] > 0
    act(0, uid, 327, 1)
    assert actor(0) is None
    city(1)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--prepare":
        print(prepare(Path(sys.argv[2]).resolve()))
    else:
        play(arguments(__doc__), exercise, PlayerWithFaith, assigned=True)
