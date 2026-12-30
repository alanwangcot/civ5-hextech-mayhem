-- BNW and EUI share the stock resource layer. An observer does not research
-- reveal techs. Supply only the strategic deposits missing from that layer.
CHMObserverResources={tick=function() end}
local manager=ContextPtr:LookUpControl("/InGame/ResourceIconManager")
local container=ContextPtr:LookUpControl("/InGame/ResourceIconManager/ResourceIconContainer")
if not manager or not container then return end
include("ResourceTooltipGenerator")

local seat,team,casting,temporary
local icons,dirty={},{}
local function clear()
    for _,item in pairs(icons) do container:DestroyChild(item.Anchor) end
    icons,dirty={},{}
    seat,team,casting,temporary=nil,nil,nil,nil
end
Events.GameplaySetActivePlayer.Add(clear)
Events.LoadScreenClose.Add(clear)

local function refresh(plot)
    local i,id=plot:GetPlotIndex(),plot:GetResourceType()
    local item=icons[i]
    if id<0 or Game.GetResourceUsageType(id)~=ResourceUsageTypes.RESOURCEUSAGE_STRATEGIC
        or plot:GetResourceType(team)>=0 then
        if item then container:DestroyChild(item.Anchor);icons[i]=nil end
        return
    end
    local count=plot:GetNumResource()
    if not item then
        item={}
        icons[i]=item
        manager:BuildInstanceForControl("ResourceIcon",item,container)
        local x,y,z=GridToWorld(plot:GetX(),plot:GetY())
        item.Anchor:SetWorldPositionVal(x-30,y+15,z)
    elseif item.deposit==id and item.count==count then return end
    local info=GameInfo.Resources[id]
    IconHookup(info.PortraitIndex,64,info.IconAtlas,item.ResourceIcon)
    -- The stock tooltip normally repeats the team-filtered query.
    item.ResourceIcon:SetToolTipString(GenerateResourceToolTip({
        GetResourceType=function() return id end,
        GetNumResource=function() return count end,
    }))
    item.deposit,item.count=id,count
end

local function changed(x,y)
    if not seat then return end
    local plot=Map.GetPlot(x,y)
    if plot then dirty[plot:GetPlotIndex()]=true end
end
local function resourceChanged(hx,hy)
    if seat then changed(ToGridFromHex(hx,hy)) end
end
Events.HexYieldMightHaveChanged.Add(changed)
Events.SerialEventRawResourceIconCreated.Add(resourceChanged)
Events.SerialEventRawResourceIconDestroyed.Add(resourceChanged)

-- Do not save a new map preference. If the viewer toggles resources during
-- broadcast, keep their choice even when they subsequently turn them back on.
Events.RequestYieldDisplay.Add(function(kind)
    if kind==YieldDisplayTypes.USER_ALL_RESOURCE_OFF then temporary=false end
end)

function CHMObserverResources.tick(broadcast)
    if not CHMObserverData.available() then
        if seat then clear() end
        return
    end
    if seat~=Game.GetActivePlayer() or team~=Game.GetActiveTeam() then
        clear()
        seat,team=Game.GetActivePlayer(),Game.GetActiveTeam()
        for i=0,Map.GetNumPlots()-1 do refresh(Map.GetPlotByIndex(i)) end
    end
    for i in pairs(dirty) do
        dirty[i]=nil
        refresh(Map.GetPlotByIndex(i))
    end
    if broadcast~=casting and not InStrategicView() then
        casting=broadcast
        if casting and container:IsHidden() then
            temporary=true
            UI.SetResourceVisibleMode(true)
        elseif not casting and temporary then
            temporary=false
            UI.SetResourceVisibleMode(false)
        end
    end
end
