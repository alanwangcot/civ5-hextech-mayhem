-- Copyright (c) 2026 Alan Wang
-- SPDX-License-Identifier: GPL-3.0-only
-- Each Standard fixture warrior needs a second turn to reach its goal.
local original = ProbeRequest
local owner, warrior, target
function ProbeRequest(text)
    if text ~= "duel view route" and not text:match("^route ") then return original(text) end
    if text:match("^route setup [01]$") then
        owner = tonumber(text:sub(-1))
        warrior = owner == 0 and 65542 or 16385
        target = owner == 0 and Map.GetPlot(40, 42) or Map.GetPlot(55, 24)
        return "true"
    elseif text == "route enable" then
        Game.ChmProbeEnableAutoMoves()
        return "true"
    end
    local player = Players[owner]
    local unit = assert(player:GetUnitByID(warrior))
    if text == "duel view route" then
        local goal = unit:LastMissionPlot()
        local _, _, _, _, requests, early, late = ProbeTurnStatus()
        return string.format('{"status":%s,"at":[%d,%d],"goal":[%d,%d],"moves":%d,"busy":%s,"ready":%s,' ..
            '"requests":%d,"early":%d,"late":%d,"auto":[%s]}', turnGate("turngate state"),
            unit:GetX(), unit:GetY(), goal:GetX(), goal:GetY(), unit:GetMoves(),
            tostring(unit:IsBusy()), tostring(unit:IsReadyToMove()), requests, early, late,
            table.concat({Game.ChmProbeAutoOrder()}, ","))
    end
    if text == "route select" or text == "route deliver" then
        local mover = Game.GetGameTurn() == 26 and unit or assert(player:GetUnitByID(49156))
        assert(mover:IsReadyToMove() and not target:IsUnit())
        if text == "route select" then
            local sent = ProbeNativeSends()
            assert(ProbeSelect(mover:GetID()))
            Game.SelectionListMove(target, false, false)
            assert(ProbeNativeSends() == sent + 1)
        else
            ProbeMission(mover:GetID(), GameInfoTypes.MISSION_MOVE_TO, target:GetX(), target:GetY(), owner)
        end
    elseif text:match("^route resume ") then
        local head = {Game.ChmProbeAutoOrder(owner, warrior)}
        if not head[1] or text ~= "route resume " .. table.concat(head, " ") then return "false" end
        ProbeAutoMission(owner, warrior)
    elseif text == "route skip" or text == "route deliver skip" then
        assert(unit:IsReadyToMove() and unit:CanHold(unit:GetPlot()))
        if text == "route skip" then
            local sent = ProbeNativeSends()
            assert(ProbeSelect(unit:GetID()))
            for id, action in pairs(GameInfoActions) do
                if action.MissionType == GameInfoTypes.MISSION_SKIP then
                    Game.HandleAction(id)
                    break
                end
            end
            assert(ProbeNativeSends() == sent + 1)
        else
            ProbeMission(unit:GetID(), GameInfoTypes.MISSION_SKIP, -1, -1, owner)
        end
    elseif text == "route complete" then
        -- The referee receives the last TurnComplete separately from TurnAllComplete.
        ProbeComplete(owner, true)
    else
        error(text)
    end
    return "true"
end
