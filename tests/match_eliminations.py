#!/usr/bin/env python3
# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Run a real four-player match in which three players fall, for scripted players.

    python3 tests/match_eliminations.py PAYLOAD FOLDER COMMAND...

COMMAND runs tests/mp_probe/eliminations_match.py with Windows Python. FOLDER is new and private.
"""
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
from time import monotonic, sleep

CIVS = ["CIVILIZATION_" + name for name in ("ROME", "EGYPT", "GREECE", "CHINA")]
# The easternmost player gets three warriors. Each of the others keeps one unit beside one of them.
LAST_STAND = """
do
local previous = DuelRequest
function DuelRequest(text, state)
    if text ~= "duel view last stand" then return previous(text, state) end
    local order = {}
    for seat = 0, Game.ChmProbeSeats()-1 do order[#order+1] = seat end
    table.sort(order, function(a, b)
        local x, y = Players[a]:GetStartingPlot():GetX(), Players[b]:GetStartingPlot():GetX()
        return x < y or x == y and a < b
    end)
    local hunter = table.remove(order)
    local home, used = Players[hunter]:GetStartingPlot(), {}
    local function free(p)
        return p and not used[p:GetPlotIndex()] and not p:IsWater() and not p:IsMountain() and not p:IsUnit() and
            not p:IsGoody() and Map.PlotDistance(home:GetX(), home:GetY(), p:GetX(), p:GetY()) > 1
    end
    local function pair()
        for distance = 2, 9 do
            for i = 0, Map.GetNumPlots()-1 do
                local a = Map.GetPlotByIndex(i)
                if free(a) and Map.PlotDistance(home:GetX(), home:GetY(), a:GetX(), a:GetY()) == distance then
                    for direction = 0, 5 do
                        local b = Map.PlotDirection(a:GetX(), a:GetY(), direction)
                        if free(b) then
                            used[a:GetPlotIndex()], used[b:GetPlotIndex()] = true, true
                            return a, b
                        end
                    end
                end
            end
        end
        error("No room beside the capital")
    end
    for i, seat in ipairs(order) do
        local a, b = pair()
        local player, old = Players[seat], {}
        for unit in player:Units() do old[#old+1] = unit end
        Players[hunter]:InitUnit(GameInfoTypes.UNIT_WARRIOR, a:GetX(), a:GetY())
        local unit = player:InitUnit(i == 1 and GameInfoTypes.UNIT_SETTLER or GameInfoTypes.UNIT_WARRIOR, b:GetX(), b:GetY())
        if i > 1 then unit:SetDamage(99) end
        for _, other in ipairs(old) do other:Kill(false, -1) end
        Teams[Players[hunter]:GetTeam()]:Meet(player:GetTeam(), false)
        Teams[Players[hunter]:GetTeam()]:DeclareWar(player:GetTeam())
    end
    return "true"
end
end
"""


def main():
    payload, folder, command = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), sys.argv[3:]
    sys.path.insert(0, str(payload))
    import new_match

    class LastStand(new_match.WinePeer):
        def _launch(self, args, settings):
            with (self.run / "peer.lua").open("a", encoding="utf-8") as script:
                script.write(LAST_STAND)
            self.armed = self.run.name == "seed"
            super()._launch(args, settings)

        def send(self, text):
            if text == "state" and self.armed:
                self.armed = False
                assert super().send("duel view last stand")
            return super().send(text)

    new_match.WinePeer = LastStand
    folder.mkdir(parents=True, exist_ok=True)
    save, state = new_match.create_match(CIVS)
    (folder / "Probe.Civ5Save").write_bytes(save)
    (folder / "baseline.json").write_text(json.dumps(state))
    with socket.create_server(("127.0.0.1", 0)) as spare:
        port = spare.getsockname()[1]
    (folder / "match.json").write_text(json.dumps(dict(
        civs=CIVS, host="127.0.0.1", port=port, listen="127.0.0.1", rules=dict(timer=None, remakeBefore=15))))
    with (folder / "worker.log").open("wb") as log:
        server = subprocess.Popen([sys.executable, "-B", "-u", payload / "run_match.py", folder], stdout=log, stderr=log)
    try:
        until = monotonic() + 60
        while not (folder / "status.json").exists():
            assert server.poll() is None and monotonic() < until, (folder / "worker.log").read_text()
            sleep(.2)
        invitations = [json.loads((folder / f"seat{i}.chmjoin").read_text()) for i in range(len(CIVS))]
        code = subprocess.run(command, env=dict(os.environ, CHM_TEST_INVITATIONS=json.dumps(invitations))).returncode
        assert code == 0, code
        assert server.wait(30) == 0
    finally:
        if server.poll() is None:
            server.terminate()
    over = json.loads((folder / "status.json").read_text())["over"]
    assert over["reason"] == "eliminated" and over["turn"] == 1, over
    print("Result", json.dumps(over))


if __name__ == "__main__":
    main()
