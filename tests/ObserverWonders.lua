-- Lua 5.1, from the repository root. No automatic camera or native hooks.
local playerTurn,built,spent
GameEvents={
    PlayerDoTurn={Add=function(fn) playerTurn=fn end},
    UnitPrekill={Add=function(fn) spent=fn end},
    CityConstructed={Add=function(fn) built=fn end}
}
local active,turn,ready,created,reads=0,30,true,{},0
Game={GetGameTurn=function() return turn end, GetElapsedGameTurns=function() return turn-20 end,
    GetTurnYear=function(t) return 100*t-4000 end,
    GetActivePlayer=function() return active end,IsFinalInitialized=function() return ready end,
    GetBuildingClassCreatedCount=function(id)
        reads=reads+1
        assert(id~=4,"national wonders cannot be global")
        return created[id] or 0
    end}
GameDefines={MAX_MAJOR_CIVS=3}
Teams={}
YieldTypes={YIELD_FOOD=0}
local function each(rows)
    local i=0
    return function() i=i+1;return rows[i] end
end
local classes={}
local buildings={}
for id,name in ipairs({"A","B","C","NATIONAL","GREAT_WALL","FORBIDDEN_PALACE","D","E","F","G","H","I","J"}) do
    local key="BUILDINGCLASS_"..name
    classes[id]={ID=id,Type=key,MaxGlobalInstances=id==4 and -1 or 1}
    local b={ID=id,Type="BUILDING_"..name,BuildingClass=key}
    buildings[id],buildings[b.Type]=b,b
end
GameInfo={BuildingClasses=function() return each(classes) end,Buildings=setmetatable(buildings,
    {__call=function() return each(buildings) end}),Technologies={},Specialists={},
    Units={[6]={Class="UNITCLASS_ENGINEER"}},UnitClasses={}}
Players={}
for i=0,3 do
    local p={cities={}}
    function p:IsObserver() return self==Players[2] end
    function p:IsAlive() return true end
    function p:Cities() reads=reads+1;return each(self.cities) end
    function p:GetCityByID(id)
        for c in self:Cities() do if c.id==id then return c end end
    end
    Players[i]=p
end

local function city(owner,id,x)
    local c={owner=owner,id=id,real={},free={},years={},current=-1,hammers={}}
    function c:GetID() return self.id end
    function c:GetName() return "Town "..x end
    function c:GetX() return x end
    function c:GetY() return 2 end
    function c:GetGameTurnFounded() return 22 end
    function c:GetNumRealBuilding(b) return self.real[b] and 1 or 0 end
    function c:GetNumFreeBuilding(b) return self.free[b] or 0 end
    function c:GetBuildingOriginalOwner(b) return self.real[b] end
    function c:GetBuildingOriginalTime(b) return self.years[b] end
    function c:GetBuildingProductionNeeded(b) return 150 end
    function c:GetProductionBuilding() return self.current end
    function c:GetProductionTimes100() return self.hammers[self.current] or 0 end
    function c:GetBuildingProduction(b) return math.floor((self.hammers[b] or 0)/100) end
    function c:finish(b,hook)
        self.real[b],created[b],self.years[b]=self.owner,1,Game.GetTurnYear(turn)
        if hook then built(self.owner,self.id,b,false,false) end
        self.current,self.hammers[b]=-1,0
    end
    table.insert(Players[owner].cities,c)
    return c
end
local home,rival,minor=city(0,1,15),city(1,1,24),city(3,1,3)
dofile("ui/CHMObserverData.lua")
dofile("ui/CHMObserverWonderSource.lua")
dofile("ui/CHMObserverWonders.lua")
local monitor,source=CHMObserverWonders,CHMObserverWonderSource
home:finish(1,true)
playerTurn(0)
monitor.update(true)
assert(reads==0 and not monitor.take())
active,ready=2,false
assert(not monitor.sync() and reads==0)
ready=true
home.hammers[3]=6200 -- parked before load, work unknown
rival.current,rival.hammers[2]=2,1500
assert(monitor.sync() and not monitor.take())
-- Baseline prevents replay of old work and of captured wonders.
built(0,1,1,false,false)
home.real[1],rival.real[1]=nil,0
monitor.update(true)
assert(not monitor.take())
home:finish(4,true)
minor:finish(8,true)
monitor.update(true)
assert(not monitor.take())
-- A late join never invents construction durations for either active or
-- parked work. Identical city IDs in different empires do not collide.
turn=31
rival:finish(2,true)
home:finish(3,true)
local item=monitor.take()
assert(item.owner==1 and item.building==2 and item.turns==nil and item.observedTurns==1)
item=monitor.take()
assert(item.owner==0 and item.building==3 and item.turns==nil and not monitor.take())
-- A normal project. Zero-progress queue selection and switching, repeated
-- samples, a pause and two additions in one turn must not inflate the count.
home.current=7
monitor.update(true)
turn=32
home.hammers[7]=25
playerTurn(0)
home.hammers[7]=2234
monitor.update(true)
home.current=4
turn=33
monitor.update(true)
turn=34
home.current=7
monitor.update(true)
turn=35
home.hammers[7]=5400
playerTurn(0)
home:finish(7,true)
built(0,1,7,false,false)
monitor.update(true)
item=monitor.take()
assert(item.cityID==1 and item.city=="Town 15" and item.x==15 and item.y==2)
assert(item.turn==35 and item.firstTurn==32 and item.lastTurn==35 and item.pausedTurns==2)
assert(item.constructed and item.turns==2 and item.observedTurns==2 and not monitor.take())
-- Instant engineer/overflow completion with no prior progress.
home:finish(9,true)
assert(monitor.take().turns==1)
-- P11 fills the queue on turn 35. Only its next-turn completion makes
-- a toast. The direct palace and the free wall follow their own paths.
local paidCity=1
Game.ChmGetDetail=function(owner,key,building)
    assert(key==71)
    if owner==0 and building==10 then return paidCity end
end
Game.ChmGetHistory=function()
    return {{player=0,card=71,action="pick",turn=10},{player=0,card=162,action="bonus",turn=15},
        {player=1,card=152,action="pick",turn=15}}
end
home.current,home.hammers[10]=10,15000
monitor.update(true)
assert(not monitor.take())
home:finish(6,false)
turn=36 -- direct grant first observed just after rollover
home:finish(10,true)
paidCity=nil
monitor.update(true)
item=monitor.take()
assert(item.turn==36 and item.lastTurn==35 and item.turns==1 and source.card(item)==71)
item=monitor.take()
assert(not item.constructed and item.elapsed==15 and item.turn==35 and source.card(item)==162 and not monitor.take())
home:finish(5,true)
rival.free[5]=1
monitor.update(true)
item=monitor.take()
assert(item.building==5 and item.owner==0 and not item.freeCopy and not source.card(item))
item=monitor.take()
assert(item.owner==1 and item.freeCopy and source.card(item)==152)
Players[1].cities={}
rival.owner,rival.id=0,2
Players[0].cities[2]=rival
monitor.update(true)
assert(not monitor.take())
-- An engineer fills the order now. Next turn's automatic completion and
-- overflow must not inflate the duration.
home.current,home.hammers[13]=13,15000
spent(0,229,6) -- no regular HUD update before rollover
turn=37
home:finish(13,true)
item=monitor.take()
assert(item.turn==37 and item.lastTurn==36 and item.turns==1 and item.pausedTurns==0)
-- Tracking continues even with the UI hidden. Discard those notifications
-- and never replay on returning to the HUD, changing seats or rewinding.
home:finish(11,true)
monitor.update(false)
assert(not monitor.take())
home:finish(12,true)
active=0
assert(not monitor.take())
active=2
monitor.update(true)
assert(not monitor.take())
turn=30
monitor.update(true)
assert(not monitor.take())
print("Observer wonder toasts: duration, pauses, simultaneous completions, rush, P11/P32/P42, capture, reload and seat isolation passed")
