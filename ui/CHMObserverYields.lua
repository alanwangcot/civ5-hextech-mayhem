-- BNW caches nonempty yields. A desert mine losing its last hammer can
-- leave the old icon behind, and an empty tile has no anchor to refresh
-- when it gains its first yield. EUI already handles both transitions.
CHMObserverYields={tick=function() end}
local show,changed=Events.ShowHexYield,Events.HexYieldMightHaveChanged
if not (show and show.CallImmediate and changed) then return end
if ContextPtr:LookUpControl("/InGame/YieldIconManager/CityAnchor") then return end

-- Track only tiles the renderer wants visible. A false value means an
-- empty tile whose icons we hid, nil means the camera or user hid it.
local seat,visible,pending,redrawing
show.Add(function(x,y,enabled)
    if not visible or redrawing then return end
    local plot=Map.GetPlot(x,y)
    if plot then
        local i=plot:GetPlotIndex()
        visible[i]=enabled or nil
        pending[i]=enabled or nil
    end
end)
changed.Add(function(x,y)
    if not visible then return end
    local plot=Map.GetPlot(x,y)
    if plot and visible[plot:GetPlotIndex()]~=nil then pending[plot:GetPlotIndex()]=true end
end)

function CHMObserverYields.tick()
    local player=Game.GetActivePlayer()
    if player~=seat then
        if Game.IsFinalInitialized and not Game.IsFinalInitialized() then return end
        seat,visible,pending=player,nil,nil
        if CHMObserverData.available() then
            visible,pending={},{}
            UI.RefreshYieldVisibleMode()
        end
    end
    if not pending or not next(pending) then return end
    -- Let the stock handler finish updating its cache before re-attaching
    -- an anchor. Never toggle the player's setting or simulate a seat change.
    for i in pairs(pending) do
        pending[i]=nil
        local plot=Map.GetPlotByIndex(i)
        local has=plot:HasYield()
        if visible[i]~=has then
            visible[i]=has
            redrawing=true
            show.CallImmediate(plot:GetX(),plot:GetY(),has)
            redrawing=false
        end
    end
end
