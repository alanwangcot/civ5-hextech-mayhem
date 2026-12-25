-- The always-present world-anchor context is shared by stock BNW and EUI.
-- Mount on InGame after its children exist, above the city and unit layers.
-- Leave the stock InGame.xml, the CHM context and any EUI InGame.lua alone.
local mounted
local function attach()
    if mounted then return end
    local id=Game.GetActivePlayer()
    if not id or id<0 or not Players[id] or not Players[id]:IsObserver() then return end
    local root=ContextPtr:LookUpControl("/InGame")
    if root then
        mounted=ContextPtr:LookUpControl("/InGame/CHMObserver") or root:LoadNewContext("CHMObserver")
    end
end
Events.SequenceGameInitComplete.Add(attach)
Events.GameplaySetActivePlayer.Add(attach)
Events.LoadScreenClose.Add(attach)
