-- Copyright (c) 2026 Alan Wang
-- SPDX-License-Identifier: GPL-3.0-only
-- Record the retail controls from the staged XML. The host resolves the
-- installed InstanceManager and full CHMDraft, then dispatches the DLL events.
local cards, targets, received = {}, {}, {}
local function controls(scope, layout)
    for id, hidden in pairs(layout) do
        scope[id] = setmetatable({
            hidden=hidden, text="", disabled=false,
            ChangeParent=function(self, p) self.hidden = p.hidden end,
            SetHide=function(self, v) self.hidden = v end,
            IsHidden=function(self) return self.hidden end,
            SetDisabled=function(self, v) self.disabled = v end,
            SetText=function(self, v) self.text = v end,
            GetText=function(self) return self.text end,
            GetSizeY=function() return 18 end,
            RegisterCallback=function(self, key, f) if key == Mouse.eLClick then self.click = f end end
        }, {__index=__HHUIStub})
    end
    return scope
end
Controls = controls({}, DraftLayout.CHMDraft)
Mouse = {eLClick=1, eRClick=2, eMouseEnter=3, eMouseExit=4}
function ContextPtr:GetID() return "CHMDraft" end
function ContextPtr:BuildInstance(name, scope)
    controls(scope, assert(DraftLayout[name], name))
end
function ContextPtr:BuildInstanceForControl(name, scope)
    self:BuildInstance(name, scope)
    if name == "CHMCard" then cards[#cards+1] = scope end
    if name == "CHMTargetCard" then targets[#targets+1] = scope end
end
Locale.GetCurrentLanguage = function() return {Type="en_US"} end
Locale.LookupLanguage = function(_, key) return Locale.Lookup(key) end
include("CHMDraft")
assert(#cards == 3)
GameEvents.ChmCommandResult.Add(function(owner, command, a, b, c, d, accepted)
    received[#received+1] = string.format("[%d,%d,%d,%d,%d,%d,%s]", owner, command, a, b, c, d, tostring(accepted))
end)
local previous = DuelRequest
function DuelRequest(text, state)
    if not text:match("^duel view hud") then return previous(text, state) end
    local action, slot = text:match("^duel view hud (%a+) ?([123]?)$")
    local function click(control)
        assert(not Controls.Shade:IsHidden() and not control.hidden and not control.disabled)
        control.click()
    end
    if action == "ready" then
        -- This host ignores ICvUserInterface1::setDirty and draws no frames.
        assert(__HHFireEvent("SerialEventGameDataDirty") > 0)
        assert(not Controls.Shade:IsHidden() and cards[1].Choose.disabled)
        local update = __HHUIContextStates.InGame.update
        update(0)
        update(2)
        assert(not cards[1].Choose.disabled)
    elseif action == "pick" or action == "reroll" then
        local card = cards[tonumber(slot)]
        assert(not Controls.Cards:IsHidden() and not card.Root:IsHidden())
        click(action == "pick" and card.Choose or card.Shuffle)
    elseif action == "use" then
        local target
        for _, view in ipairs(targets) do
            if not view.TargetRow.hidden and view.Compare.text ~= "" then
                assert(not target)
                target = view.TargetRow
            end
        end
        click(assert(target, "Missing warrior boots target"))
    elseif action == "open" then
        assert(Controls.Shade:IsHidden())
        Controls.Launcher.click()
    else assert(text == "duel view hud", text) end
    local visible = not Controls.Shade:IsHidden()
    return string.format('{"visible":%s,"pending":%s,"rejected":%s,"events":[%s],"canAct":%s,"net":%s}',
        tostring(visible), tostring(visible and Controls.Status.text == CHMStrings.TXT_KEY_CHM_UI_SENDING),
        tostring(visible and Controls.Status.text == CHMStrings.TXT_KEY_CHM_UI_REJECTED), table.concat(received, ","),
        tostring(Game.ChmCanAct()), tostring(Game.IsNetworkMultiPlayer()))
end
