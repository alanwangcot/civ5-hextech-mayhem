-- Use the installed resource layer and tooltip generator with stock or EUI pooling.
local game=assert(os.getenv("CHM_UI_TEST_GAME")).."/Assets/UI/"
local eui=os.getenv("CHM_UI_TEST_EUI")
local function event()
    local handlers={}
    return {Add=function(f) table.insert(handlers,f) end,
        fire=function(...) for _,f in ipairs(handlers) do f(...) end end}
end
Events={SerialEventRawResourceIconCreated=event(),SerialEventRawResourceIconDestroyed=event(),
        RequestYieldDisplay=event(),StrategicViewStateChanged=event(),HexYieldMightHaveChanged=event(),
        GameplaySetActivePlayer=event(),LoadScreenClose=event()}
YieldDisplayTypes={USER_ALL_RESOURCE_ON=1,USER_ALL_RESOURCE_OFF=2}
ResourceUsageTypes={RESOURCEUSAGE_STRATEGIC=1}
OptionsManager={GetResourceOn=function() return false end}
PreGame={IsHotSeatGame=function() return false end}
Mouse={eLClick=1}
local player,team,ready,strategic=0,3,false,false
Game={GetActivePlayer=function() return player end,GetActiveTeam=function() return team end,
      GetResourceUsageType=function(id) return id<7 and 1 or 2 end}
CHMObserverData={available=function() return ready and player==0 end}
function InStrategicView() return strategic end
function ToGridFromHex(x,y) return x,y end
function GridToWorld(x,y) return x*100,y*100,4 end
local toggles=0
UI={SetResourceVisibleMode=function(on)
    toggles=toggles+1
    Events.RequestYieldDisplay.fire(on and 1 or 2)
end}
Locale={ConvertTextKey=function(key) return key end,ToUpper=string.upper}
GameInfo={Resources={},Resource_YieldChanges=function() return function() end end}
local plots={}
for i=0,8 do
    local plot={resource=i==8 and -1 or i,known=i==6,amount=i+1,city=i==1,improved=i==2}
    plots[i]=plot
    GameInfo.Resources[i]={PortraitIndex=i,IconAtlas="Resources",Description="R"..i,Type="RESOURCE_"..i}
    function plot:GetPlotIndex() return i end
    function plot:GetX() return i end
    function plot:GetY() return 0 end
    function plot:GetResourceType(t)
        if t==nil then assert(player==0 and ready);return self.resource end
        assert(t==team)
        return self.known and self.resource or -1
    end
    function plot:GetNumResource() return self.amount end
    function plot:IsRevealed() return true end
end
Map={GetGridSize=function() return 9,1 end,GetNumPlots=function() return 9 end,
     GetPlot=function(x,y) assert(y==0);return plots[x] end,GetPlotByIndex=function(i) return plots[i] end}
local function node()
    return {SetHide=function(c,h) c.hidden=h end,IsHidden=function(c) return c.hidden end,
            ChangeParent=function(c,parent) c.parent=parent end,SetToolTipString=function(c,t) c.tip=t end,
            SetWorldPositionVal=function(c,x,y,z) assert(y==15 and z==4);c.index=(x+30)/100 end}
end
local layer,anchors=node(),{}
function layer:DestroyChild(anchor) assert(anchors[anchor]);anchors[anchor]=nil end
Controls={ResourceIconContainer=layer,Scrap=node()}
ContextPtr={GetID=function() return "ResourceIconManager" end}
function ContextPtr:LookUpControl(path)
    if path=="/InGame/ResourceIconManager" then return self end
    assert(path=="/InGame/ResourceIconManager/ResourceIconContainer")
    return layer
end
function ContextPtr:BuildInstanceForControl(kind,item,parent)
    assert(kind=="ResourceIcon" and parent==layer)
    item.ResourceIcon,item.Anchor=node(),node()
    item.Anchor:ChangeParent(parent)
    anchors[item.Anchor]=item.ResourceIcon
end
function IconHookup(id,size,atlas,icon)
    assert(size==64 and atlas=="Resources")
    icon.id=id
end
function include(name)
    if name=="ResourceTooltipGenerator" then dofile(game.."InGame/"..name..".lua")
    elseif name~="IconSupport" then dofile((eui and eui.."/zEUI/" or game)..name..".lua") end
end
dofile(game.."InGame/ResourceIconManager.lua")
dofile("ui/CHMObserverResources.lua")
local tick=CHMObserverResources.tick
local function icons()
    local result={}
    for anchor,icon in pairs(anchors) do
        if anchor.parent==layer and not anchor.hidden then
            assert(not result[anchor.index],"Duplicate resource icon")
            result[anchor.index]=icon
        end
    end
    return result
end
UI.SetResourceVisibleMode(false)
tick(false)
assert(not next(icons()))
ready=true
Events.SerialEventRawResourceIconCreated.fire(6,0,-1,6)
tick(false)
local initial=icons()
for i=0,6 do assert(initial[i].id==i) end
assert(not initial[7] and not initial[8] and layer:IsHidden())
assert(initial[1].tip:find("2 R1") and initial[2].tip:find("3 R2"))
tick(true)
assert(not layer:IsHidden() and toggles==2)
tick(false)
assert(layer:IsHidden() and toggles==3)
tick(true)
UI.SetResourceVisibleMode(false)
tick(true)
assert(layer:IsHidden())
UI.SetResourceVisibleMode(true)
tick(false)
assert(not layer:IsHidden() and toggles==6)
strategic=true
Events.StrategicViewStateChanged.fire(true)
tick(true)
assert(layer:IsHidden())
strategic=false
Events.StrategicViewStateChanged.fire(false)
tick(true)
assert(not layer:IsHidden() and toggles==6)
plots[2].known=true
Events.SerialEventRawResourceIconCreated.fire(2,0,-1,2)
plots[3].amount=9
plots[4].resource=-1
Events.HexYieldMightHaveChanged.fire(3,0)
Events.HexYieldMightHaveChanged.fire(4,0)
tick(true)
local changed=icons()
assert(changed[2]~=initial[2] and changed[2].id==2 and changed[3].tip:find("9 R3") and not changed[4])
team=5
tick(true)
assert(icons()[1]~=initial[1])
plots[1].amount=5
Events.LoadScreenClose.fire()
tick(false)
assert(icons()[1].tip:find("5 R1"))
player=1
Events.GameplaySetActivePlayer.fire(player,0)
tick(false)
assert(not next(icons()))
print("Observer strategic deposits, stock tooltips, visibility, reload and seat isolation passed")
