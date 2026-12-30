# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Use the shared BNW/EUI Culture Overview to rearrange art and exchange two listings."""
import json
from pathlib import Path
import sys
import tempfile

from join_ui import culture_input
from launcher_live import Network, play, shared_opening
from launcher_live_arts import Artists
from launcher_live_opening import collect
from online import arguments
from run import DLL


class Gallery(Artists):
    def _launch(self, args, settings):
        culture_input(Path(args[args.index("--game-dir") + 1]), self.run)
        ui = (self.run / "CultureOverview.lua").read_text(encoding="utf-8-sig")

        def block(anchor, end="end);"):
            start = ui.index(anchor)
            return ui[start:ui.index(end, start) + len(end)]

        move = block("selectionPoint.Control:RegisterCallback(Mouse.eLClick, function()")
        list_work = block("pullDown:RegisterSelectionCallback(function(workType, index)")
        swap = block("function DoSwap ()", "\nend")
        with (self.run / "peer.lua").open("a", encoding="utf8") as script:
            script.write("""
do
local prior, Network, Mouse = DuelRequest, {}, {eLClick=1}
function DuelRequest(text, state)
    local creator = tonumber(text:match("^duel artist ([01])$"))
    if creator then
        local p = Players[creator]
        local c = p:GetCapitalCity()
        if c:GetNumGreatWorks() > 0 then c:SetNumRealBuilding(GameInfoTypes.BUILDING_MUSEUM, 1) end
        return tostring(p:InitUnit(GameInfoTypes.UNIT_ARTIST, c:GetX(), c:GetY()):GetID())
    elseif text == "duel introduce" then
        Teams[0]:Meet(1, true)
        return "true"
    elseif text == "duel view galleries" then
        return string.format("[%d,%d]", GameInfoTypes.BUILDINGCLASS_PALACE, GameInfoTypes.BUILDINGCLASS_MUSEUM)
    end
    if not text:match("^duel view gallery ") then return prior(text, state) end
    local activePlayerID = Game.GetActivePlayer()
    local p = Players[activePlayerID]
    local a, x, b, y = text:match("^duel view gallery move (%d+) (%d+) (%d+) (%d+)$")
    local work = tonumber(text:match("^duel view gallery list (%-?%d+)$"))
    if a then
        local c, g_CurrentGreatWorkSlot, g_GreatWorkSlots = p:GetCapitalCity(), nil, {}
        local function click(kind, slot)
            local info = GameInfo.Buildings[GameInfo.BuildingClasses[kind].DefaultBuilding]
            local selectionPoint = {Control={}, CityID=c:GetID(), BuildingClassID=kind, GreatWorkSlotIndex=slot,
                GreatWorkIndex=c:GetBuildingGreatWork(kind, slot), GreatWorkSlotType=info.GreatWorkSlotType}
            function selectionPoint.Control:RegisterCallback(_, callback) callback() end
""" + move + """
        end
        click(tonumber(a), tonumber(x))
        click(tonumber(b), tonumber(y))
    elseif work then
        local previous, pullDown = p:GetSwappableGreatArt(), {}
        function pullDown:RegisterSelectionCallback(callback) callback(1, work) end
""" + list_work + """
    else
        assert(text == "duel view gallery swap")
        local other = assert(p:GetOthersGreatWorks()[1])
        local g_iYourItem, g_iTradingPartner, g_iTheirItem = p:GetSwappableGreatArt(), other.iPlayer, other.ArtIndex
        local DoSwap
""" + swap + """
        DoSwap()
    end
    assert(ProbeNativeSends() == 0)
    return "[" .. table.concat({Game.ChmProbeOrder(activePlayerID)}, ",") .. "]"
end
end
""")
        super()._launch(args, settings)


def prepare(stage):
    folder = Path(tempfile.mkdtemp(prefix="culture-", dir=stage.parent))
    with Gallery(stage.parent, DLL, folder / "seed", stage / "seed/saves/Probe.Civ5Save",
                 dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server"), "duel") as game:
        for i in (0, 1):
            hand = game.send(f"duel view {i}")["player"]["draft"]
            game.duel_order(f"duel draft {i} pick {hand['round']} {2-i} {hand['revision']}", 0, False)
        game.duel_order("duel prepare", 0, False)
        for i in (0, 1, 0):
            artist = game.send(f"duel artist {i}")
            uid, tile, _, work, _ = game.send(f"duel view culture {i}")["city"]
            assert artist == uid and work >= 0
            game.duel_order(f"duel expend {i} {uid} {tile} 53 {work}", 0, False)
            game.send("duel state")
        assert game.send("duel introduce")
        (folder / "baseline.json").write_text(json.dumps(game.send("state")))
        game.send("save")

        # A missing or withdrawn listing must not consume the other offer.
        for bad in ("workoffer 0 1 1 -1", "workoffer 0 3 0 -1", "workoffer 1 1 9999 -1"):
            assert game.send("duel " + bad) is False
        game.duel_order("duel workoffer 0 1 0 -1", 0, False)
        first = game.send("duel view 0")
        assert game.send("duel workoffer 0 1 2 -1") is False
        assert game.send("duel workswap 0 0 1 1") is False
        assert game.send("duel view 0") == first
        game.duel_order("duel workoffer 1 1 1 -1", 0, False)
        game.duel_order("duel war 0 1", 0, False)
        assert game.send("duel workswap 0 0 1 1") is False
    return folder


def exercise(games, receipt, report, outage):
    palace, museum = games[0].send("duel view galleries")

    def view(i):
        return games[i].send(f"duel view {i}")

    def slots(i):
        return {(building, index): work for building, index, work, _ in view(i)["city"]["works"]}

    def move(source, left, right):
        click = games[0].send(f"duel view gallery move {source} 0 {museum} 1")
        assert click[:3] == [0, 0, -74] and click[3] != click[4] and click[5:] == [left, right, 0], click
        assert collect(receipt, report) == "duel workmove 0 " + " ".join(map(str, click[3:7]))

    def offer(i, work, previous):
        click = games[i].send(f"duel view gallery list {work}")
        assert click == [0, i, -75, 1, work, previous, 0, 0], click
        assert collect(receipt, report) == f"duel workoffer {i} 1 {work} {previous}"
        expected = [-1, work, -1] if work >= 0 else None
        assert view(i).get("workOffers") == view(1-i).get("rivalWorks") == expected

    assert slots(0) == {(palace, 0): 0, (museum, 0): 2} and slots(1) == {(palace, 0): 1}
    move(palace, 0, -1)
    assert slots(0) == {(museum, 0): 2, (museum, 1): 0}
    move(museum, 2, 0)
    assert slots(0) == {(museum, 0): 0, (museum, 1): 2}
    offer(0, 0, -1)
    offer(1, 1, -1)
    offer(1, -1, 1)
    offer(1, 1, -1)
    assert games[0].send("duel view gallery swap") == [0, 0, -76, 0, 1, 1, 0, 0]
    assert collect(receipt, report) == "duel workswap 0 0 1 1"
    assert slots(0) == {(museum, 0): 1, (museum, 1): 2} and slots(1) == {(palace, 0): 0}
    assert all("workOffers" not in view(i) and "rivalWorks" not in view(i) for i in (0, 1))
    offer(0, 2, -1)
    if outage:
        index = {"workmove": 1, "workoffer": 3, "workswap": 7}[outage]
        assert all(len(rows) == 1 and rows[0]["joined"] == index for rows in report["recoveries"])
    for i, game in enumerate(games):
        assert game.send("duel view endnow") == [1, 0, i, 13]
        assert collect(receipt, report) == f"duel complete {i}"
    shared_opening(1, receipt, report)


def test(args):
    play(args, exercise, Gallery, assigned=True)
    stage = args.stage.resolve()
    run, = stage.glob("live-games-*")
    saved = json.loads((run / "results.json").read_bytes())["views"]
    assert saved[0]["workOffers"] == saved[1]["rivalWorks"] == [-1, 2, -1]
    for i in (0, 1):
        with tempfile.TemporaryDirectory(dir=stage) as tmp, Network(args, stage, Path(tmp), i, True) as link:
            info = link.event()
            assert info["next"] == 11 and info["turn"] == 1
            with Gallery(stage.parent, DLL, Path(tmp) / str(i), Path(tmp) / "Match.Civ5Save",
                         dict(CHM_TEST_LIVE_FRAMES="1"), "duel") as game:
                link.bind(game)
                assert game.send(f"duel view {i}") == saved[i] and link.event()["joined"] == 10
                print("Rejoined", i, "with exchanged works and the new listing", flush=True)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--prepare":
        print(prepare(Path(sys.argv[2]).resolve()))
    else:
        test(arguments(__doc__))
