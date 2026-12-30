-- Copyright (c) 2026 Alan Wang
-- SPDX-License-Identifier: GPL-3.0-only
-- Only the widgets are doubled. The appended private add-in registers its own callbacks.
local panel, original = {hidden=false}, ProbeRequest
local ContextPtr = {
    SetHide = function(_, v) panel.hidden = v end,
    SetUpdate = function(_, fn) panel.update = fn end
}
local function button(name)
    return {RegisterCallback=function(_, _, fn) panel[name] = fn end}
end
local function label(name)
    return {SetText=function(_, text) panel[name] = text end}
end
local Mouse = {eLClick=1}
local Controls = {Status=label("status"), Label=label("label"), Port={GetText=function() return panel.port end},
                  Arm=button("arm"), Receipt=button("receipt"), Pick=button("pick")}
function ProbeRequest(text)
    if not text:match("^sp ") then return original(text) end
    local action, a, b = text:match("^sp (%w+) ?(%d*) ?(%d*)$")
    if action == "select" then assert(ProbeSelect(tonumber(a) or 16385))
    elseif action == "press" then panel.port = a; panel.arm()
    elseif action == "track" then panel.port = a; panel.receipt()
    elseif action == "pick" then panel.pick()
    elseif action == "force" then Game.DoControl(GameInfoTypes.CONTROL_FORCEENDTURN)
    elseif action == "cancel" then
        Game.SelectionListGameNetMessage(GameMessageTypes.GAMEMESSAGE_DO_COMMAND, CommandTypes.COMMAND_CANCEL_ALL)
    elseif action == "network" then assert(not Game.ChmProbeLocalMove(tonumber(a)))
    elseif action == "ordinary" then Game.ChmProbeBegin(101, false, true, true)
    elseif action == "click" then Game.SelectionListMove(Map.GetPlot(7, tonumber(a)), false, b=="1", false)
    else assert(action == "tick") end
    if panel.update then panel.update() end
    local phase, seq, sends, actor, guid = Game.ChmProbeLocalState()
    local u = Players[0]:GetUnitByID(16385)
    return string.format('{"phase":"%s","seq":%d,"sends":%d,"actor":%d,"guid":%.0f,"hidden":%s,' ..
        '"label":"%s","status":"%s","position":[%d,%d,%d],"native":%d,"seed":%.0f,"turn":%d,"resolved":%d}',
        phase, seq, sends, actor, guid, tostring(panel.hidden), panel.label or "", panel.status or "",
        u:GetX(), u:GetY(), u:GetMoves(), ProbeNativeSends(), ProbeSeed(), Game.GetGameTurn(), Game.ChmProbeResolved())
end
