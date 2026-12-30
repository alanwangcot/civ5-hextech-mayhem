# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Stand in for new_match.py: the same opening, with a war, two fights at arm's length and armies nobody can pay for.

tests/ledger_from_website.py puts it in the game package's place. CHM_TEST_PAYLOAD is the real package.
"""
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

STAGE = Path(os.environ["CHM_TEST_PAYLOAD"])
sys.path.insert(0, str(STAGE))
import new_match
from wine_worker import command

FIXTURE = """
do
    local before = DuelRequest
    function DuelRequest(text, state)
        if text ~= "duel ledger fixture" then return before(text, state) end
        local team, other = Teams[Players[0]:GetTeam()], Players[1]:GetTeam()
        team:Meet(other, true)
        team:DeclareWar(other, false)
        local taken = {}
        for seat = 0, 1 do
            for u in Players[seat]:Units() do taken[#taken+1] = u:GetPlot() end
        end
        local function open(p)
            if not p or p:IsWater() or p:IsMountain() or p:IsUnit() or p:GetImprovementType() ~= -1 then return false end
            local feature = GameInfo.Features[p:GetFeatureType()]
            return not (feature and (feature.NaturalWonder or feature.Impassable))
        end
        local function clear(p, distance)
            for _, q in ipairs(taken) do
                if Map.PlotDistance(p:GetX(), p:GetY(), q:GetX(), q:GetY()) < distance then return false end
            end
            return true
        end
        local function spawn(seat, p)
            assert(Players[seat]:InitUnit(GameInfoTypes.UNIT_WARRIOR, p:GetX(), p:GetY()))
        end
        -- One warrior of each player starts between four of the other's.
        for seat = 0, 1 do
            local found
            for i = 0, Map.GetNumPlots() - 1 do
                local p = Map.GetPlotByIndex(i)
                local around = {}
                for d = 0, 5 do
                    local q = Map.PlotDirection(p:GetX(), p:GetY(), d)
                    if open(q) then around[#around+1] = q end
                end
                if open(p) and #around >= 4 and clear(p, 6) then
                    spawn(1 - seat, p)
                    for n = 1, 4 do spawn(seat, around[n]) end
                    taken[#taken+1] = p
                    found = true
                    break
                end
            end
            assert(found, "No room for a fight")
        end
        local owners = {28, 28}
        for i = Map.GetNumPlots() - 1, 0, -1 do
            local p, seat = Map.GetPlotByIndex(i), owners[1] > owners[2] and 0 or 1
            if owners[seat+1] > 0 and open(p) and clear(p, 4) then
                spawn(seat, p)
                owners[seat+1] = owners[seat+1] - 1
            end
        end
        assert(owners[1] < 8 and owners[2] < 8, "No room for the armies")
        Players[0]:SetGold(430)
        Players[1]:SetGold(30)
        return "true"
    end
end
"""


class Scene(new_match.WinePeer):
    def _launch(self, args, settings):
        with (self.run / "peer.lua").open("a", encoding="utf-8") as script:
            script.write(FIXTURE)
        super()._launch(args, settings)


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    data, _ = new_match.create_match(sys.argv[2:])
    with TemporaryDirectory(prefix="ledger-") as tmp:
        plain = Path(tmp) / "plain.Civ5Save"
        plain.write_bytes(data)
        with Scene(Path(tmp) / "scene", lambda run: command(STAGE, run, plain),
                   dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server")) as game:
            assert game.send("duel ledger fixture")
            state = game.send("state")
            data = game.send("save").read_bytes()
    (folder / "baseline.json").write_text(json.dumps(state))
    (folder / "Probe.Civ5Save").write_bytes(data)
