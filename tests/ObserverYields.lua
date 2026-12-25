-- Exercise the installed BNW yield renderer and its real icon cache.
local game=assert(os.getenv("CHM_UI_TEST_GAME"))
local eui=os.getenv("CHM_UI_TEST_EUI")
local plot={amount=1}
function plot:IsRevealed() return true end
function plot:GetX() return 7 end
function plot:GetY() return 2 end
function plot:GetPlotIndex() return 27 end
function plot:HasYield() return self.amount>0 end
function plot:CalculateYield(i,display)
    assert(display)
    return i==1 and self.amount or 0
end
Map={GetPlot=function(x,y) assert(x==7 and y==2) return plot end,
     GetPlotByIndex=function(i) assert(i==27) return plot end}
local player,initialized=1,false
Game={GetActivePlayer=function() return player end,GetActiveTeam=function() return player end,
      IsFinalInitialized=function() return initialized end}
CHMObserverData={available=function() return player==1 end}
local function event()
    local handlers={}
    return {Add=function(fn) table.insert(handlers,fn) end,
        CallImmediate=function(...) for _,fn in ipairs(handlers) do fn(...) end end}
end
local show,change=event(),event()
Events={ShowHexYield=show,HexYieldMightHaveChanged=change,GameplaySetActivePlayer=event()}
local refreshes,events=0,0
UI={RefreshYieldVisibleMode=function()
    refreshes=refreshes+1
    show.CallImmediate(7,2,true)
end}
show.Add(function() events=events+1 end)
local anchors={}
Controls={Scrap={},YieldStore={}}
local function node()
    local c={}
    function c:SetHide(hidden) self.hidden=hidden end
    function c:ChangeParent(parent) self.parent=parent end
    function c:SetHexPosition(x,y) assert(x==7 and y==2) end
    function c:SetTexture() end
    function c:SetTextureOffsetVal() end
    function c:CalculateSize() end
    function c:ReprocessAnchoring() end
    return c
end
ContextPtr={}
function ContextPtr:BuildInstanceForControl(kind,c)
    if kind=="AnchorInstance" then
        c.Anchor,c.Stack=node(),node()
        table.insert(anchors,c.Anchor)
    else
        assert(kind=="ImageInstance")
        c.Image=node()
    end
end
local xml=assert(io.open(eui and eui.."/YieldIconManager/YieldIconManager.xml"
    or game.."/Assets/UI/InGame/YieldIconManager.xml","rb"))
local markup=xml:read("*a")
xml:close()
function ContextPtr:LookUpControl(path)
    assert(path=="/InGame/YieldIconManager/CityAnchor")
    return markup:find('ID="CityAnchor"')
end
function include(name)
    if name=="InstanceManager" then dofile(game.."/Assets/UI/InstanceManager.lua") end
end
if not eui then dofile(game.."/Assets/DLC/Expansion2/UI/InGame/YieldIconManager.lua") end
dofile("ui/CHMObserverYields.lua")
local tick=CHMObserverYields.tick
refreshes,events=0,0
tick()
assert(refreshes==0)
initialized=true
tick()
local function amount(n)
    plot.amount=n
    change.CallImmediate(7,2)
    tick()
end
if eui then
    show.CallImmediate(7,2,true)
    amount(0)
    amount(1)
    assert(refreshes==0 and events==1)
    print("EUI yield renderer left untouched")
    return
end
local function shown()
    assert(#anchors==1)
    return not anchors[1].hidden and anchors[1].parent==Controls.YieldStore
end
assert(refreshes==1 and shown())
amount(2)
assert(shown() and events==1)
amount(0)
assert(not shown())
-- Panning out and back must not resurrect the stock cache.
show.CallImmediate(7,2,false)
show.CallImmediate(7,2,true)
tick()
assert(not shown())
amount(1)
assert(shown())
-- Do not override a player hiding yields between the event and next frame.
amount(0)
plot.amount=2
change.CallImmediate(7,2)
show.CallImmediate(7,2,false)
tick()
assert(not shown())
show.CallImmediate(7,2,true)
tick()
assert(shown())
player=0
tick()
events=0
amount(0)
amount(1)
assert(refreshes==1 and events==0)
print("BNW observer desert mine, pillage, pan, repair, hide and seat switch passed")
