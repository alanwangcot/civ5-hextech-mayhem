-- Copyright (c) 2026 Alan Wang
-- SPDX-License-Identifier: GPL-3.0-only
Game.SetOption("GAMEOPTION_QUICK_MOVEMENT", true)
Game.SetOption("GAMEOPTION_QUICK_COMBAT", true)

local function state(player)
    local units = {}
    for unit in player:Units() do
        local extra = ""
        if unit:GetUnitClassType() == GameInfoTypes.UNITCLASS_WORKER
            or unit:GetUnitClassType() == GameInfoTypes.UNITCLASS_ARCHAEOLOGIST then
            local build = unit:GetBuildType()
            extra = string.format(',"build":%d,"progress":%d', build,
                build >= 0 and unit:GetPlot():GetBuildProgress(build) or 0)
        elseif unit:IsMustSetUpToRangedAttack() then
            extra = ',"setup":' .. tostring(unit:IsSetUpForRangedAttack())
        end
        local faith = unit:GetReligion()
        if faith > 0 then
            extra = extra .. string.format(',"religion":%d,"spreads":%d,"strength":%d',
                faith, unit:GetSpreadsLeft(), unit:GetConversionStrength())
        end
        if unit:GetDomainType() == DomainTypes.DOMAIN_AIR then
            extra = extra .. ',"intercept":' .. tostring(unit:GetActivityType() == ActivityTypes.ACTIVITY_INTERCEPT)
                .. ',"outOfInterceptions":' .. tostring(unit:isOutOfInterceptions())
        end
        if unit:IsEmbarked() then extra = extra .. ',"embarked":true' end
        if unit:IsAutomated() then extra = extra .. ',"automated":true' end
        if unit:IsDelayedDeath() or unit:IsInCombat() then extra = extra .. ',"busy":true' end
        units[#units+1] = string.format(
            '{"owner":%d,"id":%d,"type":"%s","x":%d,"y":%d,"moves":%d,"maxMoves":%d,"hp":%d,"maxHp":%d,"xp":%d%s}',
            unit:GetOwner(), unit:GetID(), GameInfo.Units[unit:GetUnitType()].Type,
            unit:GetX(), unit:GetY(), unit:GetMoves(), unit:MaxMoves(),
            unit:GetCurrHitPoints(), unit:GetMaxHitPoints(), unit:GetExperience(), extra)
    end
    local hostiles = {}
    local seat, team = player:GetID(), player:GetTeam()
    if Game.ChmProbeSeats and seat < Game.ChmProbeSeats() then
        for owner = 0, GameDefines.BARBARIAN_PLAYER do
            local enemy = Players[owner]
            if enemy and enemy:IsAlive() and Teams[team]:IsAtWar(enemy:GetTeam()) then
                for unit in enemy:Units() do
                    if not unit:IsDead() and not unit:IsDelayedDeath() and not unit:IsInCombat()
                        and unit:GetPlot():IsVisible(team, false)
                        and not unit:IsInvisible(team, false, 1) then
                        hostiles[#hostiles+1] = string.format('"%d-%d":["%s",%d,%d,%d,%d,%d]', owner, unit:GetID(),
                            GameInfo.Units[unit:GetUnitType()].Type, unit:GetX(), unit:GetY(), unit:GetCurrHitPoints(),
                            unit:GetPlot():HasBarbarianCamp() and 1 or 0, unit:GetMaxHitPoints())
                    end
                end
            end
        end
    end
    local draft = Game.ChmGetDraft and Game.ChmGetDraft(player:GetID())
    local hand = "null"
    if draft then
        local slots = {}
        for i, slot in ipairs(draft.slots) do
            slots[i] = string.format('[%d,%s]', slot.card, tostring(slot.rerolled))
        end
        hand = string.format('{"round":%d,"revision":%d,"locked":%d,"slots":[%s]}',
            draft.round, draft.revision, draft.locked, table.concat(slots, ","))
    end
    return string.format('{"net":%s,"turn":%d,"active":%s,"build":"%s","units":[%s],"draft":%s,"gold":%d,"hostiles":{%s}}',
        tostring(Game.IsGameMultiPlayer()), Game.GetGameTurn(), tostring(player:IsTurnActive()),
        Game.ChmGetBuildID and Game.ChmGetBuildID() or "stock",
        table.concat(units, ","), hand, player:GetGold(), table.concat(hostiles, ","))
end

local function turnGate(text)
    local seat, turn = Game.GetActivePlayer(), Game.GetGameTurn()
    local applied = false
    local args = {}
    for n in text:gmatch("%-?%d+") do args[#args+1] = tonumber(n) end
    if text:match("^turngate begin %d+$") then
        Game.ChmProbeTurnBegin(args[1])
    elseif text == "turngate policy" then
        -- ActionInfoPanel's right-click when the fixture allows policy saving.
        local player = Players[seat]
        if player:GetEndTurnBlockingType() == EndTurnBlockingTypes.ENDTURN_BLOCKING_POLICY then
            applied = UI.RemoveNotification(player:GetEndTurnBlockingNotificationIndex())
        end
    elseif text == "turngate click" then
        Game.DoControl(GameInfoTypes.CONTROL_ENDTURN)
    elseif text == "turngate force" then
        -- Resolve the actual Shift+Enter key binding through ICvGame1.
        local action
        for id, info in pairs(GameInfoActions) do
            if info.ControlType == GameInfoTypes.CONTROL_FORCEENDTURN and info.ShiftDown then
                action = ProbeShiftEnter(info.HotKeyVal)
                assert(action == id, "Unexpected Shift+Enter action")
                break
            end
        end
        assert(action, "Missing Shift+Enter action")
    elseif text:match("^turngate confirm ") then
        assert(#args == 4)
        applied = Game.ChmProbeTurnConfirm(unpack(args))
    elseif text:match("^turngate remote %d+ [0-7]$") then
        if args[1] == turn and args[2] ~= seat and args[2] < Game.ChmProbeSeats() and not ProbeReady(args[2]) then
            ProbeComplete(args[2], true)
            applied = true
        end
    elseif text:match("^turngate barrier %d+$") then
        applied = args[1] == turn and ProbeTurnAllComplete()
    else
        assert(text == "turngate state")
    end
    local sent, _, _, all = ProbeTurnStatus()
    local held = table.concat({Game.ChmProbeTurnOrder()}, ",")
    local ready, active = {}, {}
    for i = 0, Game.ChmProbeSeats()-1 do
        ready[i+1], active[i+1] = tostring(ProbeReady(i)), tostring(Players[i]:IsTurnActive())
    end
    return string.format('{"seat":%d,"turn":%d,"sent":%d,"ready":[%s],"all":%s,' ..
        '"active":[%s],"canEnd":%s,"blocker":%d,"held":[%s],"applied":%s}',
        seat, turn, sent, table.concat(ready, ","), tostring(all), table.concat(active, ","),
        tostring(Game.CanDoControl(GameInfoTypes.CONTROL_ENDTURN)), Players[seat]:GetEndTurnBlockingType(),
        held, tostring(applied))
end

local function repairMoves(turn, owner, id, x, y, observed, expected)
    if turn ~= Game.GetGameTurn() or owner ~= Game.GetActivePlayer() then return false end
    local player = Players[owner]
    local unit = player:GetUnitByID(id)
    if not player:IsTurnActive() or not unit or unit:GetOwner() ~= owner or unit:GetID() ~= id
        or unit:GetX() ~= x or unit:GetY() ~= y or unit:GetMoves() ~= observed
        or unit:IsDead() or unit:IsDelayedDeath() or unit:IsInCombat() or observed == expected
        -- A unit can have more than its maximum left, as when a golden age has just ended.
        or observed > math.max(unit:MaxMoves(), expected) then return false end
    -- A terrain charge can leave negative moves. Both values must still be exhausted.
    if math.min(observed, expected) < 0 and math.max(observed, expected) > 0 then return false end
    unit:SetMoves(expected)
    return unit:GetMoves() == expected
end

local function unitRequest(text)
    local seat = Game.GetActivePlayer()
    local player = Players[seat]
    local owner, id, hp = text:match("^unit health (%d+) (%d+) (%d+)$")
    if not owner then id, hp = text:match("^unit health (%d+) (%d+)$") end
    if id then
        local unit = assert(Players[tonumber(owner) or seat]:GetUnitByID(tonumber(id)))
        unit:SetDamage(unit:GetMaxHitPoints() - tonumber(hp), -1)
        return tostring(unit:GetCurrHitPoints())
    end
    local actor, number, offset = text:match("^unit drift ([0-7]) (%d+) (%-?%d+)$")
    if actor then
        local unit = assert(Players[tonumber(actor)]:GetUnitByID(tonumber(number)))
        local before = unit:GetMoves()
        local after = before + tonumber(offset)
        assert(unit:GetOwner() == tonumber(actor) and unit:GetID() == tonumber(number))
        assert((before > 0 and after > 0 and after <= math.max(unit:MaxMoves(), before)) or (before == 0 and after == -1))
        unit:SetMoves(after)
        return string.format("[%d,%d]", before, unit:GetMoves())
    end
    local target = text:match("^unit fault (%d+)$")
    if target then
        local unit = assert(player:GetUnitByID(tonumber(target)))
        assert(unit:GetMoves() <= 0 and unit:MaxMoves() > 0)
        unit:SetMoves(unit:GetMoves() + 1)
        return state(player)
    end
    local turn, owner, id, x, y, observed, expected =
        text:match("^unit repair (%d+) (%d+) (%d+) (%d+) (%d+) (%-?%d+) (%-?%d+)$")
    return tostring(repairMoves(tonumber(turn), tonumber(owner), tonumber(id), tonumber(x), tonumber(y),
        tonumber(observed), tonumber(expected)))
end

function ProbeRequest(text)
    if text:match("^unit ") then return unitRequest(text) end
    if text == "duel view turngate" then return turnGate("turngate state") end
    if text:match("^turngate ") then return turnGate(text) end
    if text == "duel view timing" then
        local function sample(owner)
            local fields = {Game.ChmProbeTiming(owner)}
            if #fields == 0 then return "[]" end
            return string.format("[%d,%d,%d,%d,%d,%d,%.6f]", unpack(fields))
        end
        local dispatch = {}
        for seat = 0, Game.ChmProbeSeats()-1 do dispatch[seat+1] = sample(seat) end
        return string.format('{"selection":%s,"dispatch":[%s]}', sample(), table.concat(dispatch, ","))
    end
    if text:match("^duel ") then return DuelRequest(text, state) end
    if text:match("^damage ") then return DamageRequest(text) end
    if text:match("^city ") then return CityRequest(text) end
    if text:match("^gate ") then
        local seq, first = text:match("^gate queue (%d+) ([01])$")
        if seq then
            Game.ChmProbeBegin(tonumber(seq))
            -- Both messages reach ResponsePushMission. Neither may execute before confirmation.
            ContestRequest("contest " .. first)
            ContestRequest("contest " .. (1 - tonumber(first)))
            local orders = {}
            for owner = 0, 1 do
                local fields = { Game.ChmProbeOrder(owner) }
                assert(#fields == 8 and fields[2] == owner, "Missing SDK order")
                orders[owner+1] = "[" .. table.concat(fields, ",") .. "]"
            end
            return '{"orders":[' .. table.concat(orders, ",") .. '],"state":' ..
                   ContestRequest("contest state") .. '}'
        end
        local args = {}
        for n in text:gmatch("%-?%d+") do args[#args+1] = tonumber(n) end
        assert(text:match("^gate confirm ") and #args == 9, "Invalid mission response")
        local applied = Game.ChmProbeConfirm(unpack(args))
        return '{"applied":' .. tostring(applied) .. ',"state":' .. ContestRequest("contest state") .. '}'
    end
    if text:match("^contest ") then
        if text == "contest setup" then
            Game.SetOption("GAMEOPTION_SIMULTANEOUS_TURNS", true)
        end
        for i = 0, 1 do
            local p = Players[i]
            assert(p:IsHuman() and p:IsSimultaneousTurns() and p:IsTurnActive(), "Inactive seat " .. i)
        end
        return ContestRequest(text)
    end
    local player = Players[Game.GetActivePlayer()]
    local id, x, y = text:match("^move (%d+) (%d+) (%d+)$")
    if id then
        ProbeMission(tonumber(id), GameInfoTypes.MISSION_MOVE_TO, tonumber(x), tonumber(y))
    elseif text:match("^pick %d+$") or text:match("^reroll %d+$") then
        local action, index = text:match("^(%a+) (%d+)$")
        local d = Game.ChmGetDraft(player:GetID())
        local submit = action == "pick" and Game.ChmSubmitPick or Game.ChmSubmitReroll
        assert(submit(d.round, tonumber(index), d.revision), "Draft command rejected")
    elseif text:match("^draft ") then
        -- Preserve the caller's original revision when replaying or retrying an order.
        local action, round, slot, revision = text:match("^draft (%a+) (%d+) (%d+) (%d+)$")
        assert(action == "pick" or action == "reroll")
        local submit = action == "pick" and Game.ChmSubmitPick or Game.ChmSubmitReroll
        assert(submit(tonumber(round), tonumber(slot), tonumber(revision)))
    elseif text == "turn" then
        -- Process the remaining units' skip missions before issuing the end turn control.
        for unit in player:Units() do
            if unit:IsReadyToMove() then
                ProbeMission(unit:GetID(), GameInfoTypes.MISSION_SKIP, -1, -1)
            end
        end
    elseif text == "end" then
        local control = GameInfoTypes.CONTROL_ENDTURN
        if not Game.CanDoControl(control) then control = GameInfoTypes.CONTROL_FORCEENDTURN end
        Game.DoControl(control)
    elseif text ~= "state" then
        error("Unknown request " .. text)
    end
    return state(player)
end
