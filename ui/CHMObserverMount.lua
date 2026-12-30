-- The always-present world-anchor context is shared by stock BNW and EUI.
-- Mount on InGame after its children exist, above the city and unit layers.
-- Leave the stock InGame.xml, the CHM context and any EUI InGame.lua alone.
local mounted

-- The map button gives an observer a third view: no world, only flat grey,
-- with the lobby screen open inside the running game. Keep a player's two.
-- Each screen has its own Lua thread. Take the handler back before this one
-- ends, or the button would release it on a dead thread and crash.
local button
local function twoViews()
    if button then return end
    button=ContextPtr:LookUpControl("/InGame/WorldView/MiniMapPanel/StrategicViewButton")
    if button then button:RegisterCallback(Mouse.eLClick,function() ToggleStrategicView() end) end
end
ContextPtr:SetShutdown(function()
    if button then button:ClearCallback(Mouse.eLClick) end
end)

local function attach()
    if mounted then return end
    local id=Game.GetActivePlayer()
    if not id or id<0 or not Players[id] or not Players[id]:IsObserver() then return end
    -- In a match, only the copy that the server lets watch has no seat of its own.
    local seat=Game.ChmProbeServerStatus and Game.ChmProbeServerStatus()
    if seat and seat<Game.ChmProbeSeats() then return end
    twoViews()
    local root=ContextPtr:LookUpControl("/InGame")
    if root then
        mounted=ContextPtr:LookUpControl("/InGame/CHMObserver") or root:LoadNewContext("CHMObserver")
    end
end
Events.SequenceGameInitComplete.Add(attach)
Events.GameplaySetActivePlayer.Add(attach)
Events.LoadScreenClose.Add(attach)
