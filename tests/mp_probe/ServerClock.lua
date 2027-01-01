-- Copyright (c) 2026 Alan Wang
-- The stock timer shows the server's clock. The engine's own timer stays off,
-- because it would end a turn on one PC before the server agreed.
local chmLength, chmShown = 0, nil
local chmNativeLength, chmNativeShow = getEndTurnTimerLength, showEndTurnTimer
function getEndTurnTimerLength()
    return chmLength > 0 and chmLength or chmNativeLength()
end
function showEndTurnTimer()
    return chmShown or chmNativeShow()
end

-- The administrator has no active turn. Refresh the flags for moved units
-- on the next UI frame, even when the engine sends no animation callbacks.
-- Keep IDs only. A single order can cross several tiles or remove a unit.
local moved = {}
Events.LoadScreenClose.Add(function()
    if Game.ChmProbeServerStatus() ~= 8 then return end
    GameEvents.UnitSetXY.Add(function(owner, id, x, y)
        if x < 0 or y < 0 then return end
        if not moved[owner] then moved[owner] = {} end
        moved[owner][id] = true
    end)
end)

local function refreshFlags()
    for owner, ids in pairs(moved) do
        moved[owner] = nil
        for id in pairs(ids) do
            local unit = Players[owner]:GetUnitByID(id)
            if unit and not unit:IsDelayedDeath() and unit:GetPlot() then
                local x, y, z = GridToWorld(unit:GetX(), unit:GetY())
                Events.LocalMachineUnitPositionChanged(owner, id, {x=x, y=y, z=z})
                Events.UnitMoveQueueChanged(owner, id, false)
            end
        end
    end
end

local chmWait = 0
ContextPtr:SetUpdate(function(elapsed)
    if next(moved) then refreshFlags() end
    chmWait = chmWait - elapsed
    if chmWait > 0 then return end
    chmWait = 0.2
    local paused, left, length = Game.ChmProbeTurnClock()
    if paused == nil then return end
    local shown = paused or length ~= nil
    if shown ~= chmShown then
        chmShown = shown
        Controls.TurnTimeRoot:SetHide(not shown)
    end
    if not shown then return end
    chmLength = (length or 0) / 1000
    OnEndTurnTimerUpdate(length and 1 - left / length or 0)
    if paused then
        local zh = Locale.GetCurrentLanguage().Type:upper() == "ZH_HANT_HK"
        Controls.TimerCountDown:SetText(zh and "已暫停" or "Paused")
    end
end)
