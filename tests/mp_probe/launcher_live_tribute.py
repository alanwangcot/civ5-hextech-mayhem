# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Both players demand tribute from one city-state through its actual confirmation."""
import json
import os
from pathlib import Path
import sys
import tempfile

from launcher_live import Network, play
from launcher_live_opening import collect
from online import arguments
from peer import Peer
from run import DLL


def buttons(game, eui):
    if eui:
        src = (eui / "CityStatePopup/CityStateDiploPopup.lua").read_bytes()
        start = src.index(b"Controls.GoldTributeButton:RegisterCallback")
        return src[start:src.index(b"local function OnNoBully", start)].decode("ascii")
    src = (game / "Assets/DLC/Expansion2/UI/InGame/Popups/CityStateDiploPopup.lua").read_text(encoding="utf-8-sig")
    return src[src.index("function OnGoldTributeButtonClicked"):src.index("function OnCloseTake")] + \
        src[src.index("function OnYesBully"):src.index("function OnNoBully")]


class Tribute(Peer):
    def _launch(self, args, settings):
        game = Path(args[args.index("--game-dir")+1])
        eui = Path(os.environ["CHM_TEST_EUI"]) if self.run.name == "1" and os.getenv("CHM_TEST_EUI") else None
        with (self.run / "peer.lua").open("a", encoding="utf8") as script:
            script.write("""
do
    local g_iMinorCivID, g_minorCivID, m_iPendingAction, m_pendingAction
    local kiBulliedGold, kiBulliedUnit, kiNoAction = 1, 2, 0
    local Mouse, Controls = {eLClick=1}, {}
    for _, name in ipairs({"GoldTributeButton", "UnitTributeButton", "YesBully", "BullyConfirm", "BGBlock"}) do
        Controls[name] = {SetHide=function() end, RegisterCallback=function(self, _, handler) self.click=handler end}
    end
    local UIManager = {DequeuePopup=function() end}
    local function OnCloseTake() end
    local function AutoClosePopup() end
    local function OnBullyButtonClicked() end
    local function BullyAction(kind) m_pendingAction = kind end
""" + buttons(game, eui) + """
    local old = DuelRequest
    function DuelRequest(text, state)
        if text == "duel view settle" then
            for id = GameDefines.MAX_MAJOR_CIVS, GameDefines.MAX_CIV_PLAYERS-1 do
                local minor = Players[id]
                if minor:IsAlive() and minor:IsMinorCiv() and not Teams[0]:IsHasMet(minor:GetTeam()) then
                    local plot = minor:GetStartingPlot()
                    local city = assert(minor:InitCity(plot:GetX(), plot:GetY()))
                    for u in minor:Units() do
                        if u:GetUnitType() == GameInfoTypes.UNIT_SETTLER then u:Kill(false, -1) end
                    end
                    return string.format("[%d,%d,%d]", id, minor:GetTeam(), minor:GetMinorCivBullyGoldAmount(0))
                end
            end
        end
        local id, action = text:match("^duel view minor (%d+) (%a+)$")
        if id then
            local minor = Players[tonumber(id)]
            local city = minor:GetCapitalCity()
            if action == "meet" then
                for i = 0, 1 do Teams[i]:Meet(minor:GetTeam(), true) end
            elseif action == "army" then
                local count = 0
                for n = 0, Map.GetNumPlots()-1 do
                    local p = Map.GetPlotByIndex(n)
                    local x, y = p:GetX(), p:GetY()
                    if Map.PlotDistance(x,y,city:GetX(),city:GetY()) == 3 and p:GetOwner() == -1 and
                       not p:IsWater() and not p:IsMountain() and p:GetNumUnits() == 0 then
                        Players[count%2]:InitUnit(GameInfoTypes.UNIT_MODERN_ARMOR, x, y)
                        count = count+1
                        if count == 4 then break end
                    end
                end
                assert(count == 4)
            elseif action == "grow" then
                city:SetPopulation(4, true)
            elseif action == "quote" then
                return tostring(minor:GetMinorCivBullyGoldAmount(Game.GetActivePlayer()))
            end
            return "true"
        end
        local id, kind = text:match("^duel view demand (%d+) (%a+)$")
        if id then
            g_iMinorCivID, g_minorCivID = tonumber(id), tonumber(id)
            Controls[kind.."TributeButton"].click()
            if m_pendingAction == kiBulliedGold or m_pendingAction == kiBulliedUnit or
               m_iPendingAction == kiBulliedGold or m_iPendingAction == kiBulliedUnit then
                Controls.YesBully.click()
            end
            return "[" .. table.concat({Game.ChmProbeOrder(Game.GetActivePlayer())}, ",") .. "]"
        end
        return old(text, state)
    end
end
""")
        super()._launch(args, settings)


def prepare(stage):
    folder = Path(tempfile.mkdtemp(prefix="tribute-", dir=stage.parent))
    with Tribute(stage.parent, DLL, folder / "seed", stage / "seed/saves/Probe.Civ5Save",
                 dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server"), "duel") as game:
        for i in (0, 1):
            hand = game.send(f"duel view {i}")["player"]["draft"]
            game.duel_order(f"duel draft {i} pick {hand['round']} {2-i} {hand['revision']}", 0, False)
        game.duel_order("duel prepare", 0, False)
        minor, team, quote = game.send("duel view settle")
        gold = f"duel tribute 0 {minor} 0 {quote}"
        worker = f"duel tribute 1 {minor} 1 0"
        scene = f"duel view minor {minor} "
        assert not game.send(gold)
        assert game.send(scene + "meet") and not game.send(gold)
        assert game.send(scene + "army") and not game.send(worker)
        assert game.send(scene + "grow")
        before = game.send("duel view 0")
        assert not game.send(f"duel tribute 0 1 0 {quote}")
        assert not game.send(f"duel tribute 0 {minor} 0 {quote+1}")
        assert not game.send(f"duel tribute 0 {minor} 1 {quote}")
        assert game.send("duel view 0") == before
        (folder / "baseline.json").write_text(json.dumps(game.send("state")))
        game.send("save")
        game.duel_order(worker, 0, False)
        settled = game.send("duel view 1")
        assert not game.send(worker) and game.send("duel view 1") == settled
        game.duel_order(f"duel war 0 {team}", 0, False)
        assert not game.send(gold)
    return folder


def exercise(games, receipt, report, outage):
    for i, kind in ((1, "Unit"), (0, "Gold")):
        game = games[i]
        before = game.send(f"duel view {i}")
        # The first living city-state was settled. The army can meet others.
        minor, _, influence, _, last = before["cityStates"][0][:5]
        assert last == -1
        amount = 0 if i else game.send(f"duel view minor {minor} quote")
        order = game.send(f"duel view demand {minor} {kind}")
        assert order == [0, i, -66, minor, i, amount, 0, 0], (order, amount)
        assert collect(receipt, report) == f"duel tribute {i} {minor} {i} {amount}"
        after = game.send(f"duel view {i}")
        assert after["gold100"] == before["gold100"] + amount*100
        assert after["cityStates"][0][2] < influence and after["cityStates"][0][4] == 0
        workers = [u for u in after["player"]["units"] if u["type"] == "UNIT_WORKER"]
        if i:
            assert len(workers) == 1 and workers[0]["moves"] == 0, workers
        else:
            assert amount > 0 and not workers
        assert not game.send(f"duel view demand {minor} {kind}")
        print("Seat", i, "received", amount, "gold and", len(workers), "worker. Influence",
              influence, "to", after["cityStates"][0][2])
    if outage == "tribute":
        assert all(len(rows) == 1 and rows[0]["joined"] == 1 for rows in report["recoveries"])


def test(args):
    stage = args.stage.resolve()
    runs = set(stage.glob("live-games-*"))
    play(args, exercise, Tribute, assigned=True)
    run, = set(stage.glob("live-games-*")) - runs
    saved = json.loads((run / "results.json").read_bytes())["views"]
    for i in (0, 1):
        with tempfile.TemporaryDirectory(dir=stage) as tmp, Network(args, stage, Path(tmp), i, True) as link:
            assert link.event()["next"] == 3
            with Tribute(stage.parent, DLL, Path(tmp) / str(i), Path(tmp) / "Match.Civ5Save",
                         dict(CHM_TEST_LIVE_FRAMES="1"), "duel") as game:
                link.bind(game)
                view = game.send(f"duel view {i}")
                assert link.event()["joined"] == 2 and view == saved[i]
                print("Rejoined", i, view["cityStates"], view["gold100"])


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--prepare":
        print(prepare(Path(sys.argv[2]).resolve()))
    else:
        test(arguments(__doc__))
