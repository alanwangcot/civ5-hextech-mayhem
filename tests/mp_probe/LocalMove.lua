-- Copyright (c) 2026 Alan Wang
-- SPDX-License-Identifier: GPL-3.0-only
-- The receipt controller can confirm a move even after the first reply is lost.
if not Game.ChmProbeLocalMove or not Game.ChmProbeLocalState
        or not Game.ChmGetBuildID or not Game.ChmGetBuildID():match("%-sp%-smoke$")
        or PreGame.IsMultiplayerGame() then
    ContextPtr:SetHide(true)
    return
end
local previous
local function pending(phase)
    return phase == "armed" or phase == "held" or phase == "pending" or phase == "unknown"
end
local function update()
    local phase, seq, native = Game.ChmProbeLocalState()
    local text = string.format("#%d   %s   Native sends %d", seq, phase, native)
    if text ~= previous then
        Controls.Status:SetText(text)
        Controls.Label:SetText(phase == "pending" and "Wait" or phase == "unknown" and "Stop test" or
            pending(phase) and "Cancel" or "Arm")
        previous = text
    end
end
local function press(receipt)
    local phase = Game.ChmProbeLocalState()
    if pending(phase) then
        if receipt or phase == "pending" then return end
        Game.ChmProbeLocalMove()
    else
        local port = tonumber(Controls.Port:GetText())
        if not port or not Game.ChmProbeLocalMove(port, receipt) then
            Controls.Status:SetText("Select a ready warrior and enter the port")
            return
        end
    end
    update()
end
-- The full draft UI is absent from this private one-turn package.
Controls.Pick:RegisterCallback(Mouse.eLClick, function()
    if pending(Game.ChmProbeLocalState()) then return end
    local draft = Game.ChmGetDraft(Game.GetActivePlayer())
    if draft and draft.locked == 0 and draft.slots[2] then
        Game.ChmSubmitPick(draft.round, 2, draft.revision)
    end
end)
Controls.Arm:RegisterCallback(Mouse.eLClick, function() press(false) end)
Controls.Receipt:RegisterCallback(Mouse.eLClick, function() press(true) end)
ContextPtr:SetUpdate(update)
update()
