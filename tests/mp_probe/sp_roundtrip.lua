-- Copyright (c) 2026 Alan Wang
-- SPDX-License-Identifier: GPL-3.0-only
-- The same private single-player DLL and original game-side packet on both cores.
local previous = ProbeRequest
local function gate()
    local phase, seq, sends, actor = Game.ChmProbeLocalState()
    return string.format('{"phase":"%s","seq":%d,"actor":%d,"native":%d,"sends":%d}',
        phase, seq, actor, ProbeNativeSends(), sends)
end

function ProbeRequest(text)
    if text == "duel view sp" then
        local u = assert(Players[0]:GetUnitByID(16385))
        return string.format('{"turn":%d,"seed":%.0f,"position":[%d,%d,%d],"human1":%s,"net":%s}',
            Game.GetGameTurn(), ProbeSeed(), u:GetX(), u:GetY(), u:GetMoves(),
            tostring(Players[1]:IsHuman()), tostring(PreGame.IsMultiplayerGame()))
    elseif text == "sp poll" then
        return gate()
    elseif text:match("^sp receipt ") then
        local fields = {}
        for n in text:gmatch("%-?%d+") do fields[#fields+1] = tonumber(n) end
        local phase, seq = Game.ChmProbeLocalState()
        local held = {Game.ChmProbeOrder(0)}
        assert(phase == "expired" and #fields == 13 and fields[1] == seq and #held == 8)
        for i = 1, 6 do assert(held[i] == fields[i+1]) end
        Game.ChmProbeReplaySteps(unpack(fields, 2))
        return gate()
    end
    if text == "duel view correction" then
        return "[" .. table.concat({Game.ChmProbeCorrection()}, ",") .. "]"
    end
    local kind, port, unit, x, y = text:match("^sp (%a+) (%d+) (%d+) (%d+) (%d+)$")
    if kind == "select" or kind == "track" then
        assert(ProbeSelect(tonumber(unit)) and Game.ChmProbeLocalMove(tonumber(port), kind == "track"))
        Game.SelectionListMove(assert(Map.GetPlot(tonumber(x), tonumber(y))), false, false, false)
        return gate()
    end
    return previous(text)
end
