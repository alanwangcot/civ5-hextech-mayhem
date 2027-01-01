-- Use the same readers and director as the packaged web context. No UI,
-- network, game controls or RNG are exposed by this fixture.
local function event()
    local f={}
    return {Add=function(handler) f[#f+1]=handler end,
        fire=function(...) for _,fn in ipairs(f) do fn(...) end end}
end
local function iterate(list)
    local i=0
    return function() i=i+1;return list[i] end
end
local function rows(t)
    return setmetatable(t,{__call=function() return iterate(t) end})
end
function include(name)
    if name=="CHMWebDirector" then return dofile("ui/CHMDirector.lua") end
    return dofile("ui/"..name:gsub("CHMWeb","CHMObserver")..".lua")
end

local function run(seat,log)
local running,turn,active,war=false,0,seat,false
local outputs,shots={},{}
local lastAge
local blocked=false
Game={
    Rand=function() error("unexpected synchronized RNG") end,
    GetReligionName=function(id) assert(id==1);return "Moon" end,
    GetBeliefsInReligion=function(id) assert(id==1);return {7,9} end,
    GetGameTurn=function() return turn end,
    GetElapsedGameTurns=function() return turn end,
    GetActivePlayer=function() return active end,
    IsPaused=function() return false end,
    IsFinalInitialized=function() return running end,
    GetBuildingClassCreatedCount=function() return 0 end,
    ChmWorldStats=function(id) return 31,id==0 and 0 or 10,3 end,
    ChmGetHistory=function() return {{player=1,action="deal",card=666},{player=1,action="pick",card=664}} end,
    ChmGetDevGrants=function() return {} end,
    ChmGetRemaining=function() return 0 end,
    ChmGetIronCurtain=function() return {shielded={1,2}} end
}
ContextPtr={SetUpdate=function(self,tick) self.tick=tick end}
-- The code is dormant with a nondeveloper DLL.
dofile("ui/CHMWorld.lua")
assert(not ContextPtr.tick)
Game.ChmWorldFrame=function(raw,initial)
    assert(not raw:find("[\n\r]") and raw:match("^%{.+%}$"))
    assert(initial==not not raw:find('"initial":true'))
    outputs[#outputs+1]=raw
    if log and not blocked then log:write(raw,"\n") end
    return not blocked
end
GameDefines={MAX_MAJOR_CIVS=3,MAX_CIV_PLAYERS=4,RELIGION_MISSIONARY_PRESSURE_MULTIPLIER=10}
Events={SerialEventUnitSetDamage=event(),SerialEventCitySetDamage=event(),SerialEventCityCreated=event(),
    SerialEventCityCaptured=event(),SerialEventCityDestroyed=event(),EndTurnTimerUpdate=event()}
GameEvents={PlayerDoTurn=event(),CityConstructed=event(),UnitSetXY=event(),UnitPrekill=event(),
    ChmAugmentActivated=event(),DeclareWar=event(),MakePeace=event()}
GameInfo={Religions=rows({{ID=0},{ID=1},{ID=2}}),BuildingClasses=rows({}),Buildings=rows({}),Features={},
    Units={{Class="UNITCLASS_SETTLER",Found=1},{Class="UNITCLASS_WARRIOR",CombatClass="UNITCOMBAT_MELEE"},
        {Class="UNITCLASS_SCIENTIST"}},
    UnitClasses={UNITCLASS_SCIENTIST={ID=9}},
    PolicyBranchTypes=rows({{ID=2,Type="LIBERTY"},LIBERTY={ID=2}})}
PreGame={GetGameOption=function() return 1 end}
function getEndTurnTimerLength() return 90 end

local tiles={}
for i=0,11 do
    local p={owner=i<5 and 0 or 1,improvement=-1}
    function p:GetX() return i end
    function p:GetY() return 0 end
    function p:GetPlotIndex() return i end
    function p:GetTerrainType() return 2 end
    function p:GetPlotType() return 1 end
    function p:GetResourceType() return -1 end
    function p:GetFeatureType() return -1 end
    function p:GetImprovementType() return self.improvement end
    function p:GetOwner() return self.owner end
    function p:GetRouteType() return -1 end
    function p:IsWOfRiver() return i==0 end
    function p:IsNWOfRiver() return false end
    function p:IsNEOfRiver() return i==0 end
    function p:IsImprovementPillaged() return false end
    function p:IsRoutePillaged() return false end
    function p:GetYield(kind) return kind==0 and (self.improvement==-1 and 2 or 3) or 0 end
    function p:IsVisible() return true end
    function p:GetRevealedOwner() return self.owner end
    tiles[i]=p
end
Map={GetNumPlots=function() return 12 end,GetGridSize=function() return 12,1 end,
    GetPlotByIndex=function(i) return assert(tiles[i]) end,
    IsWrapX=function() return false end,IsWrapY=function() return false end,
    PlotXYWithRangeCheck=function(x,y,dx,dy,r) return dy==0 and math.abs(dx)<=r and tiles[x+dx] or nil end,
    PlotDistance=function(x,y,a,b) return math.abs(x-a) end}

Players,Teams={},{}
for id=0,4 do
    local p={units={},cities={}}
    function p:IsAllies(major) return major==0 end
    function p:GetBeliefInPantheon() return 6 end
    function p:GetTeam() return id end
    function p:GetID() return id end
    function p:IsObserver() return id==2 end
    function p:IsHuman() return id==0 end
    function p:IsEverAlive() return true end
    function p:IsAlive() return id~=2 end
    function p:GetCivilizationType() return id end
    function p:GetNickName() return id==0 and 'Kai"\\名字\n' or "" end
    function p:GetName() return "Player"..id end
    function p:GetCivilizationShortDescription() return "Minor"..id end
    function p:GetPlayerColors() return {x=1,y=0,z=0.5},{x=0,y=0.5,z=1} end
    p.GetNumGoldenAges=function() return 2 end
    p.GetGoldenAgeProgressMeter=function() return 45 end
    p.GetGoldenAgeProgressThreshold=function() return 500 end
    p.GetGoldenAgeTurns=function() return 4 end
    function p:GetExcessHappiness() return -3 end
    function p:GetJONSCulture() return 2 end
    function p:GetJONSCultureEverGenerated() return 222 end
    function p:GetTotalJONSCulturePerTurn() return 21 end
    function p:GetTourism() return 9 end
    function p:IsPolicyBranchUnlocked() return true end
    function p:GetNumPoliciesInBranch() return 3 end
    function p:IsDoF() return false end
    function p:IsDenouncedPlayer() return false end
    function p:Units() return iterate(self.units) end
    function p:Cities() return iterate(self.cities) end
    function p:GetUnitByID(i) return self.units[i] end
    Players[id]=p
    Teams[id]={GetLeaderID=function() return id end,IsAtWar=function() return war end,
        IsHasResearchAgreement=function() return false end,IsDefensivePact=function() return false end}
end

MinorCivQuestTypes={MINOR_CIV_QUEST_ROUTE=0}
local minor=Players[3]
function minor:GetMinorCivNumDisplayedQuestsForPlayer(id) return id==1 and not war and 1 or 0 end
function minor:IsMinorCivDisplayedQuestForPlayer(id,q) return id==1 and q==0 end
function minor:GetQuestData1() return -1 end
function minor:GetQuestTurnsRemaining() return -1 end
function minor:IsThreateningBarbariansEventActiveForPlayer() return false end
function minor:IsProxyWarActiveForMajor() return false end
Teams[3].IsAtWar=function(_,team) return war and team==1 end

DomainTypes={DOMAIN_AIR=1,DOMAIN_LAND=2}
local function unit(owner,kind,x)
    local list=Players[owner].units
    local u={id=#list+1,t=kind,x=x,hurt=0}
    function u:GetID() return self.id end
    function u:GetPlot() return tiles[self.x] end
    function u:GetUnitType() return self.t end
    function u:IsCombatUnit() return self.t==2 end
    function u:IsCanAttackRanged() return false end
    function u:GetMaxHitPoints() return 100 end
    function u:GetDamage() return self.hurt end
    function u:IsGreatPerson() return self.t==3 end
    function u:GetDomainType() return self.air and DomainTypes.DOMAIN_AIR or DomainTypes.DOMAIN_LAND end
    function u:GetOwner() return owner end
    function u:IsCargo() return self.ship~=nil end
    function u:GetTransportUnit() return self.ship end
    function u:IsDead() return self.hurt>=100 end
    function u:IsDelayedDeath() return false end
    function u:IsInvisible() return false end
    function u:IsEmbarked() return false end
    list[#list+1]=u
    return u
end
local function city(owner,x)
    local c={hurt=0}
    function c:GetID() return 1 end
    function c:Plot() return tiles[x] end
    function c:GetX() return x end
    function c:GetY() return 0 end
    function c:GetName() return "Capital" end
    function c:GetNameKey() return "TXT_KEY_CAPITAL" end
    function c:GetDamage() return self.hurt end
    function c:GetPopulation() return 16 end
    function c:FoodDifferenceTimes100(bottom) assert(bottom==false);return owner==1 and 0 or 425 end
    function c:GetFoodTimes100() return 1775+owner*100 end
    function c:GrowthThreshold() return 40 end
    function c:IsForcedAvoidGrowth() return self.locked end
    function c:GetFoodTurnsLeft() assert(owner~=1 and not self.locked);return 6-owner end
    function c:GetMaxHitPoints() return 200 end
    function c:IsCapital() return true end
    function c:GetReligiousMajority() return owner==0 and 1 or 0 end
    function c:GetNumFollowers(id) return id==self:GetReligiousMajority() and 10 or id==0 and 3 or 0 end
    function c:IsHolyCityForReligion(id) return owner==0 and id==1 end
    function c:GetPressurePerTurn(id) return id==1 and 125 or 0,0 end
    function c:IsProductionUnit() return not self.process end
    function c:GetProductionUnit() return 2 end
    function c:IsProductionBuilding() return false end
    function c:GetProductionBuilding() return -1 end
    function c:IsProductionProject() return false end
    function c:IsProductionProcess() return self.process end
    function c:GetProductionProcess() return 1 end
    function c:GetCurrentProductionDifferenceTimes100(food,overflow)
        assert(not self.process and not food)
        return owner==1 and 0 or (overflow and 935 or 810)
    end
    function c:GetProductionTurnsLeft() assert(owner~=1 and not self.process);return 4+owner end
    function c:GetProductionTimes100() return 2450+owner*100 end
    function c:GetProductionNeeded() assert(not self.process);return 50 end
    function c:GetStrengthValue() return 1987 end
    Players[owner].cities[1]=c
    return c
end

local settler=unit(0,1,2)
local guard=unit(1,2,7)
unit(4,2,11)
dofile("ui/CHMWorld.lua")
-- Record the inputs and decisions of the real director. Don't give the
-- fixture a camera or any API for applying those decisions to the game.
local update=CHMDirector.update
function CHMDirector:update(dt,age)
    lastAge=age
    local plot,reason,owner,item=update(self,dt,age)
    if plot then
        shots[#shots+1]=table.concat({turn,age,plot:GetPlotIndex(),reason,owner,item or -1},"/")
    end
    return plot,reason,owner,item
end
local function tick(dt)
    ContextPtr.tick(dt or .25)
    return outputs[#outputs]
end
tick()
assert(#outputs==0)
running=true
local first=tick()
assert(first:find('"ms":0') and first:find('"cities":%[%]') and first:find('"reason":"settler"'))
assert(first:find('"barbarian":true') and first:find('"owner":4'))
assert(first:find('"color":"#ff0080"') and first:find('"currentCulture":2') and first:find('"culture":222'))
assert(first:find('"augments":%[664%]') and not first:find('666'))
assert(first:find('"rivers":5') and first:find('"yields":%[2,0,0,0,0,0%]'))
assert(first:find('"wars":%[%]') and first:find('"kind":"ROUTE"') and first:find('"global":false'))
assert(first:find('"ruins":3') and first:find('"allies":%["Minor3"%]') and first:find('"goldenAges":2'))
assert(first:find('Kai\\u0022\\u005c名字\\u000a',1,true))
tick()
assert(#outputs==1,"don't write an unchanged world")
settler.x=3
tiles[1].improvement=2
local delta=tick()
assert(delta:find('"unitChanges"') and not delta:find('"units"') and delta:find('"x":3'))
assert(delta:find('"plots"') and delta:find('"yields":%[3,0,0,0,0,0%]'))
local scientist=unit(1,3,6)
GameEvents.UnitSetXY.fire(1,scientist.id,6,0)
Players[1].units[2]=nil
Players[0].units={}
-- Human, computer and city-state cities all use local city ID 1.
local west=city(0,0)
city(1,9)
city(3,11)
Events.SerialEventCityCreated.fire()
local founded=tick()
assert(founded:find('"unitRemoved"') and founded:find('"cities"') and founded:find('"strength":19'))
assert(founded:find('"majority":0') and founded:find('"majority":1') and founded:find('"pressure":12'))
assert(founded:find('"holy":true') and founded:find('"holy":false') and founded:find('"followers":0'))
assert(founded:find('"beliefs":%[6%]') and founded:find('"beliefs":%[7,9%]') and founded:find('"name":"Moon"'))
assert(founded:find('"kind":"unit"') and founded:find('"cost":50'))
local towns=assert(founded:match('"cities":(%b[])'))
local progress,turns,growth={},{},{}
for record in towns:gmatch("%b{}") do
    local owner=tonumber(record:match('"owner":(%d+)'))
    progress[owner]=tonumber(record:match('"progress":([%d.]+)'))
    turns[owner]=tonumber(record:match('"productionTurns":(%d+)'))
    growth[owner]=tonumber(record:match('"growthTurns":(%-?%d+)'))
    assert(tonumber(record:match('"foodStored":([%d.]+)'))==17.75+owner)
    assert(record:find('"foodNeeded":40'))
end
assert(turns[0]==4 and turns[1]==0 and turns[3]==7)
assert(select(2,towns:gsub('"productionBonus":1%.25',""))==2)
assert(progress[0]==24.5 and progress[1]==25.5 and progress[3]==27.5)
assert(growth[0]==6 and growth[1]==-1 and growth[3]==3)
west.locked=true
local locked=assert(tick():match('"cities":(%b[])'))
assert(select(2,locked:gsub('"growthTurns":%-1',""))==2)
west.process=true
local changed=tick()
assert(changed:find('"kind":"process"') and changed:find('"cost":0'))
assert(founded:find('"class":9') and founded:find('"total":1') and founded:find('"held":0'))
war=true
GameEvents.DeclareWar.fire(1,0)
GameEvents.ChmAugmentActivated.fire(1,664,-1)
guard.hurt=17
Events.SerialEventUnitSetDamage.fire(1,1,17,0)
local fight=tick()
assert(fight:find('"hits"') and fight:find('"amount":17') and fight:find('"hp":83'))
assert(fight:find('"kind":"war"') and fight:find('"kind":"augment"') and fight:find('"protected":2'))
guard.hurt=100
GameEvents.UnitPrekill.fire(1,1,2,7,0,false,0)
local killed=tick()
assert(killed:find('"unitRemoved"') and killed:find('"reason":"battle"'))
west.hurt=14
Events.SerialEventCitySetDamage.fire(0,1,14,0)
local attacked=tick()
assert(attacked:find('"city":true') and attacked:find('"amount":14'))
active=seat==2 and 0 or 2
turn=10
Events.EndTurnTimerUpdate.fire(.5)
local t=tick()
assert(t:find('"turn":10') and not t:find('"initial"'))
assert(t:find('"wars":%[1%]') and t:find('"quests":%[%]') and not t:find('"kind":"ROUTE"'))
assert(lastAge==45,"mid-turn timer must not grant a second 15-second hold")
turn=7
local reset=tick()
assert(reset:find('"initial":true') and reset:find('"ms":0') and reset:find('"peopleStartTurn":7'))
assert(not reset:find('"hits"') and not reset:find('"news"'))
blocked=true
turn=8
tick()
local writes=#outputs
for i=1,7 do tick() end
assert(#outputs==writes,"failed writer should not busy-loop")
blocked=false
local fixed=tick()
assert(#outputs==writes+1 and fixed:find('"initial":true') and fixed:find('"units"'))
-- Aircraft can switch bases without changing plots. Other cargo stays hidden.
local ship=unit(0,2,0)
local plane=unit(0,2,0)
plane.air=true
local cargo=unit(0,555,0)
cargo.ship=ship
local parked=tick()
assert(not parked:find('"type":555'))
assert(parked:find('"air":true') and not parked:find('"carrier"'))
plane.ship=ship
local loaded=tick()
assert(loaded:find('"carrier":"0/'..ship.id..'"',1,true) and loaded:find('"air":true'))
plane.ship=nil
local unloaded=tick()
assert(unloaded:find('"unitChanges"') and unloaded:find('"air":true') and not unloaded:find('"carrier"'))
return table.concat(shots,"|")
end

local path=os.getenv("CHM_WORLD_FIXTURE")
local log=path and assert(io.open(path,"wb"))
local oldRandom=math.random
math.random=function() error("unexpected RNG") end
local player=run(0,log)
if log then log:close() end
local observer=run(2)
math.random=oldRandom
assert(player==observer,player.." vs "..observer)
print("World feed passed with player and observer seats, sparse map, unit deltas, notices, director, reload and recovery")
