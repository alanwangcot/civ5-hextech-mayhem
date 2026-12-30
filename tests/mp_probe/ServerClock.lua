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

local chmWait = 0
ContextPtr:SetUpdate(function(elapsed)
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
