-- Copyright (c) 2026 Alan Wang
-- SPDX-License-Identifier: GPL-3.0-only
local function cityState(city)
    return string.format('{"turn":%d,"id":%d,"owner":%d,"unit":%d,"building":%d,"queue":%d,"needed":%d,"production100":%d,"population":%d}',
        Game.GetGameTurn(), city:GetID(), city:GetOwner(), city:GetProductionUnit(), city:GetProductionBuilding(),
        city:GetOrderQueueLength(), city:GetProductionNeeded(), city:GetProductionTimes100(), city:GetPopulation())
end

function CityRequest(text)
    local player = Players[Game.GetActivePlayer()]
    if text == "city setup" then
        assert(player:GetNumCities() == 0)
        for unit in player:Units() do
            if unit:GetUnitType() == GameInfoTypes.UNIT_SETTLER then
                ProbeMission(unit:GetID(), GameInfoTypes.MISSION_FOUND, -1, -1)
                break
            end
        end
        local capital = assert(player:GetCapitalCity(), "Settler could not found")
        local warrior = GameInfoTypes.UNIT_WARRIOR
        assert(capital:CanTrain(warrior))
        ProbeTrain(capital:GetID(), warrior)
        assert(capital:GetProductionUnit() == warrior)
        player:PushResearch(GameInfoTypes.TECH_POTTERY, true)
    end
    local turn, owner, id, unit, building, previous, amount =
        text:match("^city repair (%d+) (%d+) (%d+) (%-?%d+) (%-?%d+) (%d+) (%d+)$")
    local target = text:match("^city fault (%d+)$")
    local city
    if id or target then
        city = player:GetCityByID(tonumber(id or target))
        if not city or city:GetID() ~= tonumber(id or target) then return "false" end
    else
        city = assert(player:GetCapitalCity())
    end
    if text == "city fault" or target then
        city:ChangeProduction(1)
    elseif text ~= "city state" and text ~= "city setup" then
        if not turn then error("Unknown city action") end
        Game.ChmProbeProduction(tonumber(turn), tonumber(owner), tonumber(id), tonumber(unit), tonumber(building),
            tonumber(previous), tonumber(amount))
    end
    return cityState(city)
end
