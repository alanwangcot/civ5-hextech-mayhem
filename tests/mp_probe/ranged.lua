-- Copyright (c) 2026 Alan Wang
-- SPDX-License-Identifier: GPL-3.0-only
local archers = {}

local function alive(owner)
    local unit = Players[owner]:GetUnitByID(archers[owner])
    if unit and not unit:IsDead() and not unit:IsDelayedDeath() then return unit end
end

local function canFire(source, target)
    return source and target and source:CanRangeStrikeAt(target:GetX(), target:GetY())
end

local function setup(lethal)
    local team, enemy = Teams[Players[0]:GetTeam()], Players[1]:GetTeam()
    team:Meet(enemy, true)
    team:DeclareWar(enemy, false)
    assert(team:IsAtWar(enemy))
    -- Adjacent, empty land on the probe's fixed Duel map.
    for owner = 0, 1 do
        local unit = Players[owner]:InitUnit(GameInfoTypes.UNIT_ARCHER, 6 + owner, 6)
        if lethal then unit:SetDamage(unit:GetMaxHitPoints() - 1, -1) end
        archers[owner] = unit:GetID()
    end
    assert(canFire(alive(0), alive(1)) and canFire(alive(1), alive(0)), "Both archers must be able to fire")
end

function RangedRequest(text)
    local accepted = false
    if text == "contest setup" then
        setup(true)
    elseif text == "contest threshold" or text == "contest exchange" or text == "contest shooter" then
        local hp = text == "contest threshold" and {18, 18} or text == "contest shooter" and {16, 18} or {52, 67}
        for owner = 0, 1 do
            local unit = assert(alive(owner))
            unit:SetDamage(unit:GetMaxHitPoints() - hp[owner+1], -1)
        end
    elseif text == "contest hidden" then
        -- Seat 0's warrior spots the target three tiles from the archer.
        local archer = assert(alive(0))
        archer:SetHasPromotion(GameInfoTypes.PROMOTION_RANGE, true)
        archer:SetHasPromotion(GameInfoTypes.PROMOTION_INDIRECT_FIRE, true)
        archer:SetXY(4, 6)
        archer:SetMoves(archer:MaxMoves())
        assert(canFire(archer, alive(1)) and not archer:GetPlot():IsVisible(Players[1]:GetTeam(), false))
    elseif text ~= "contest state" then
        local owner = assert(tonumber(text:match("^contest ([01])$")))
        local source, target = alive(owner), alive(1 - owner)
        if canFire(source, target) then
            ProbeMission(source:GetID(), GameInfoTypes.MISSION_RANGE_ATTACK, target:GetX(), target:GetY(), owner)
            accepted = true
        end
    end
    local a, b = alive(0), alive(1)
    assert(a or b, "Both archers died")
    local winner = a and b and -1 or a and 0 or 1
    return string.format('{"winner":%d,"accepted":%s,"hp":[%d,%d]}',
        winner, tostring(accepted), a and a:GetCurrHitPoints() or 0, b and b:GetCurrHitPoints() or 0)
end

ContestRequest = RangedRequest

function DamageRequest(text)
    if text == "damage setup" then setup(false) end
    local a, b = assert(alive(0)), assert(alive(1))
    if text == "damage fire" or text == "damage reply" then
        local source, target = b, a
        if text == "damage reply" then source, target = a, b end
        assert(canFire(source, target))
        ProbeMission(source:GetID(), GameInfoTypes.MISSION_RANGE_ATTACK,
                     target:GetX(), target:GetY(), source:GetOwner())
    elseif text == "damage fault" then
        Game.ChmProbeArcherDamage(Game.GetGameTurn(), 0, a:GetID(), a:GetUnitType(), a:GetX(), a:GetY(),
                                  a:GetDamage(), a:GetDamage() + 1)
    elseif text:match("^damage repair ") then
        local args = {}
        for n in text:gmatch("%-?%d+") do args[#args+1] = tonumber(n) end
        assert(#args == 8)
        Game.ChmProbeArcherDamage(unpack(args))
    else
        assert(text == "damage state" or text == "damage setup")
    end
    return string.format('{"turn":%d,"owner":0,"id":%d,"type":%d,"x":%d,"y":%d,"damage":%d,"max":%d,' ..
                         '"moves":%d,"xp":%d,"enemy":%d,"enemyDamage":%d,"enemyMoves":%d,"enemyXp":%d}',
        Game.GetGameTurn(), a:GetID(), a:GetUnitType(), a:GetX(), a:GetY(), a:GetDamage(), a:GetMaxHitPoints(),
        a:GetMoves(), a:GetExperience(), b:GetID(), b:GetDamage(), b:GetMoves(), b:GetExperience())
end
