-- Copyright (c) 2026 Alan Wang
-- SPDX-License-Identifier: GPL-3.0-only
-- Only the local test server loads this script. Keep private state out of client views.
local duel = DuelRequest

function DuelRequest(text, state)
    if text ~= "duel view world" then return duel(text, state) end

    -- Key each object by owner and ID so a missing unit doesn't shift every subsequent comparison.
    local rows = {string.format('"turn":%d', Game.GetGameTurn())}
    for id = 0, GameDefines.MAX_PLAYERS - 1 do
        local p = Players[id]
        if p and p:IsAlive() then
            rows[#rows+1] = string.format(
                '"player %d":{"gold":%d,"rate100":%d,"unitCost":%d,"tech":%d,"culture":%d}',
                id, p:GetGold(), p:CalculateGoldRateTimes100(), p:CalculateUnitCost(), p:GetCurrentResearch(), p:GetJONSCulture())
            if not p:IsMinorCiv() and not p:IsBarbarian() then
                for _, spy in ipairs(p:GetEspionageSpies()) do
                    rows[#rows+1] = string.format(
                        '"spy %d/%d":{"x":%d,"y":%d,"state":"%s","turns":%d,"progress":%d,"diplomat":%s}',
                        id, spy.AgentID, spy.CityX, spy.CityY, spy.State, spy.TurnsLeft, spy.PercentComplete,
                        tostring(spy.IsDiplomat))
                end
            end
            for c in p:Cities() do
                rows[#rows+1] = string.format(
                    '"city %d/%d":{"x":%d,"y":%d,"population":%d,"damage":%d,"production100":%d,"food100":%d}',
                    id, c:GetID(), c:GetX(), c:GetY(), c:GetPopulation(), c:GetDamage(),
                    c:GetProductionTimes100(), c:GetFoodTimes100())
            end
            for u in p:Units() do
                rows[#rows+1] = string.format(
                    '"unit %d/%d":{"type":%d,"x":%d,"y":%d,"damage":%d,"moves":%d}',
                    id, u:GetID(), u:GetUnitType(), u:GetX(), u:GetY(), u:GetDamage(), u:GetMoves())
            end
        end
    end
    return "{" .. table.concat(rows, ",") .. "}"
end
