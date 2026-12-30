-- Copyright (c) 2026 Alan Wang
-- SPDX-License-Identifier: GPL-3.0-only
-- Two starting Warriors compete for a single ruin in the seeded turn-zero save.
local targetX, targetY = 7, 7
local warriors = {}

local function placeWarrior(owner, x, y)
    local player = Players[owner]
    assert(not player:GetEverPoppedGoody(), "Requires an untouched turn-zero save")
    for unit in player:Units() do
        if unit:GetUnitType() == GameInfoTypes.UNIT_WARRIOR then
            unit:SetXY(x, y)
            unit:SetMoves(unit:MaxMoves())
            warriors[owner] = unit:GetID()
            return
        end
    end
    error("Missing Warrior for seat " .. owner)
end

local function canClaim(owner, target)
    local unit = Players[owner]:GetUnitByID(warriors[owner])
    return target:IsGoody(Players[owner]:GetTeam()) and target:GetNumUnits() == 0
        and unit and unit:CanMove() and unit:CanMoveThrough(target)
        and Map.PlotDistance(unit:GetX(), unit:GetY(), targetX, targetY) == 1
        and unit:CanStartMission(GameInfoTypes.MISSION_MOVE_TO, targetX, targetY)
end

function RuinRequest(text)
    local target = Map.GetPlot(targetX, targetY)
    local accepted = false
    if text == "contest setup" then
        placeWarrior(0, 7, 6)
        placeWarrior(1, 6, 7)
        target:SetImprovementType(GameInfoTypes.IMPROVEMENT_GOODY_HUT)
        assert(canClaim(0, target) and canClaim(1, target), "Both Warriors must be able to enter the ruin")
    elseif text ~= "contest state" then
        local owner = assert(tonumber(text:match("^contest ([01])$")), "Unknown claimant")
        if canClaim(owner, target) then
            ProbeMission(warriors[owner], GameInfoTypes.MISSION_MOVE_TO, targetX, targetY, owner)
            accepted = Players[owner]:GetEverPoppedGoody()
        end
    end

    local first, second = Players[0]:GetEverPoppedGoody(), Players[1]:GetEverPoppedGoody()
    assert(not (first and second), "Both players received a ruin")
    local winner = first and 0 or second and 1 or -1
    local occupant = target:GetNumUnits() > 0 and target:GetUnit(0):GetOwner() or -1
    return string.format('{"winner":%d,"accepted":%s,"ruin":%s,"occupant":%d,"legal":[%s,%s],"gold":[%d,%d]}',
        winner, tostring(accepted), tostring(target:IsGoody(-1)), occupant,
        tostring(canClaim(0, target)), tostring(canClaim(1, target)), Players[0]:GetGold(), Players[1]:GetGold())
end

ContestRequest = RuinRequest
