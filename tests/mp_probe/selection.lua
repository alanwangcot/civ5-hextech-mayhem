-- Copyright (c) 2026 Alan Wang
-- SPDX-License-Identifier: GPL-3.0-only
-- Appended to the contest fixture in the same Lua chunk.
local peerRequest = ProbeRequest

local function correction(index, paired)
    local seq, observed, expected, after, owner = Game.ChmProbeCorrection(index)
    if not seq then return end
    local seat = paired and string.format('"owner":%d,', owner) or ""
    return string.format('{%s"sequence":%d,"observed":%d,"expected":%d,"after":%d,"corrected":%s}',
        seat, seq, observed, expected, after, tostring(observed ~= after))
end

function ProbeRequest(text)
    if not text:match("^selection ") then return peerRequest(text) end
    if text == "selection resolved" then return tostring(Game.ChmProbeResolved()) end
    if text == "selection correction" then
        local second = correction(2, true)
        if second then return "[" .. correction(1, true) .. "," .. second .. "]" end
        return correction(1, false) or "null"
    end
    local seat = Game.GetActivePlayer()
    local scenario, sequence = text:match("^selection (%a+) (%d+)$")
    local step, x, y = text:match("^selection step (%d+) (%d+) (%d+)$")
    if not step then x, y = text:match("^selection move (%d+) (%d+)$") end
    if x then
        if step then Game.ChmProbeBegin(tonumber(step), false, true) end
        assert(ProbeSelect(warriors[seat]))
        Game.SelectionListMove(assert(Map.GetPlot(tonumber(x), tonumber(y))), false, false)
    elseif scenario == "watch" then
        Game.ChmProbeBegin(tonumber(sequence), true)
    elseif sequence then
        if tonumber(sequence) > 0 then Game.ChmProbeBegin(tonumber(sequence)) end
        if scenario == "ruin" then
            assert(ProbeSelect(warriors[seat]))
            Game.SelectionListMove(Map.GetPlot(targetX, targetY), false, false)
        else
            assert(scenario == "ranged" and ProbeSelect(archers[seat]))
            local enemy = assert(alive(1 - seat))
            Game.SelectionListGameNetMessage(GameMessageTypes.GAMEMESSAGE_PUSH_MISSION,
                GameInfoTypes.MISSION_RANGE_ATTACK, enemy:GetX(), enemy:GetY(), 0, false, false)
        end
    elseif text:match("^selection receive ") then
        -- Deliver the other core's actual selection through the SDK receive path.
        local order = {}
        for n in text:gmatch("%-?%d+") do order[#order+1] = tonumber(n) end
        assert(#order == 8 and order[1] == Game.GetGameTurn() and order[2] == 1 - seat)
        assert(order[7] == 0 and order[8] == 0)
        ProbeMission(order[3], order[4], order[5], order[6], order[2])
    else
        assert(text == "selection state")
    end
    local orders = {}
    for owner = 0, 1 do
        orders[owner+1] = "[" .. table.concat({Game.ChmProbeOrder(owner)}, ",") .. "]"
    end
    return string.format('{"seat":%d,"sent":%d,"orders":[%s],"state":%s}',
        seat, ProbeNativeSends(), table.concat(orders, ","), ContestRequest("contest state"))
end
