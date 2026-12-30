-- Copyright (c) 2026 Alan Wang
-- SPDX-License-Identifier: GPL-3.0-only
-- Only the starting positions are scripted. Each step comes from a player's selection.
local warriors = {}

local function place(seat, x, y)
    for unit in Players[seat]:Units() do
        if unit:GetUnitType() == GameInfoTypes.UNIT_WARRIOR then
            unit:SetXY(x, y)
            unit:SetMoves(unit:MaxMoves())
            warriors[seat] = unit:GetID()
            return
        end
    end
    error("No starting warrior")
end

local previousRequest = ProbeRequest
function ProbeRequest(text)
    local sequence = text:match("^march begin (%d+)$")
    if sequence then
        Game.ChmProbeBegin(tonumber(sequence))
        return ContestRequest("contest state")
    end
    if text:match("^march decide ") then
        local fields = {}
        for n in text:gmatch("%-?%d+") do fields[#fields+1] = tonumber(n) end
        assert(#fields == 9)
        local applied = Game.ChmProbeAdjudicate(unpack(fields))
        return '{"applied":' .. tostring(applied) .. ',"state":' .. ContestRequest("contest state") .. '}'
    end
    return previousRequest(text)
end

function ContestRequest(text)
    if text == "contest setup" then
        place(0, 7, 6)
        place(1, 6, 7)
    else
        assert(text == "contest state")
    end
    local units = {}
    for seat = 0, 1 do
        local u = assert(Players[seat]:GetUnitByID(warriors[seat]))
        units[seat+1] = string.format('{"owner":%d,"id":%d,"x":%d,"y":%d,"moves":%d}',
            seat, u:GetID(), u:GetX(), u:GetY(), u:GetMoves())
    end
    return string.format('{"turn":%d,"units":[%s]}', Game.GetGameTurn(), table.concat(units, ","))
end
