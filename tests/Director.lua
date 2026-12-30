-- Run from the repository root using the same Lua 5.1 runner as Observer.lua.
dofile("ui/CHMDirector.lua")
local turn,wrap,scans,distances=0,true,0,0
GameDefines={MAX_MAJOR_CIVS=4}
Game={GetGameTurn=function() return turn end,GetElapsedGameTurns=function() return turn end}
GameInfo={Units={
    {Class="UNITCLASS_SETTLER",Found=1},{CombatClass="UNITCOMBAT_RECON"},
    {CombatClass="UNITCOMBAT_MELEE"},{DefaultUnitAI="UNITAI_EXPLORE_SEA"},
    {Class="UNITCLASS_WORKER",Found=0}
}}
Map={
    GetNumPlots=function() return 0 end,
    GetGridSize=function() return 80,48 end,IsWrapX=function() return wrap end,IsWrapY=function() return false end,
    PlotDistance=function(ax,ay,bx,by)
        distances=distances+1
        local dx=math.abs(ax-bx)
        if wrap then dx=math.min(dx,80-dx) end
        return math.max(dx,math.abs(ay-by))
    end
}
local function plot(x,y)
    local p={visible={}}
    function p:GetX() return x end
    function p:GetY() return y end
    function p:GetPlotIndex() return y*80+x end
    function p:IsVisible(team,debug)
        assert(debug==false)
        return self.visible[team]
    end
    return p
end
function Map.PlotXYWithRangeCheck(x,y,dx,dy,r)
    local col,row=x+dx,y+dy
    if wrap then col=col%80 end
    if col>=0 and col<80 and row>=0 and row<48 and Map.PlotDistance(x,y,col,row)<=r then
        return plot(col,row)
    end
end
local function iterate(rows)
    local i=0
    return function() i=i+1; return rows[i] end
end
local built={[1]=1}
local classes={
    {ID=1,MaxGlobalInstances=1,DefaultBuilding="OLD"},
    {ID=2,MaxGlobalInstances=1,DefaultBuilding="A"},
    {ID=3,MaxGlobalInstances=1,DefaultBuilding="B"},
    {ID=4,MaxGlobalInstances=-1,MaxPlayerInstances=1,DefaultBuilding="NATIONAL"},
    {ID=5,MaxGlobalInstances=1,DefaultBuilding="C"},
}
GameInfo.Buildings={OLD={ID=11},A={ID=12},B={ID=13},NATIONAL={ID=14},C={ID=15}}
GameInfo.BuildingClasses=function() return iterate(classes) end
Game.GetBuildingClassCreatedCount=function(id)
    assert(id~=4,"national wonders are not world wonders")
    return built[id] or 0
end
local function player(id,team)
    local p={cities={},units={}}
    function p:IsAlive() return not self.dead end
    function p:IsObserver() return self.observer end
    function p:GetID() return id end
    function p:GetTeam() return team end
    function p:Cities() return iterate(self.cities) end
    function p:Units() scans=scans+1; return iterate(self.units) end
    function p:GetUnitByID(id) return self.units[id] end
    Players[id]=p
    Teams[team]={IsAtWar=function(t,enemy) assert(team~=enemy); return t[enemy] end}
    return p
end
local function unit(p,kind,x,y,visible)
    local u={tile=plot(x,y),id=#p.units+1}
    if visible then u.tile.visible[visible]=true end
    function u:GetID() return self.id end
    function u:GetDamage() return self.damage or 0 end
    function u:GetUnitType() return kind end
    function u:GetPlot() return self.tile end
    function u:IsCargo() return self.cargo end
    function u:IsDead() return self.dead end
    function u:IsDelayedDeath() return self.dying end
    function u:IsCombatUnit() return kind>1 and kind<5 end
    function u:IsCanAttackRanged() return self.range~=nil end
    function u:Range() return assert(self.range) end
    function u:IsInvisible(team,debug,cargo)
        assert(self.tile.visible[team] and debug==false and cargo==1)
        return self.hidden
    end
    p.units[#p.units+1]=u
    return u
end
-- Sustained field battles need more than a pair of sentries. Keep each
-- supporting unit on its own tile so the usual density scoring applies.
local function reinforce(p,x,y,visible)
    unit(p,3,x-1,y,visible)
    unit(p,3,x,y-1,visible)
    unit(p,3,x,y+1,visible)
end
local function city(p,x,y,damage)
    local c={tile=plot(x,y),damage=damage or 0}
    function c:Plot() return self.tile end
    function c:GetDamage() return self.damage end
    function c:GetMaxHitPoints() return 200 end
    c.wonders={}
    function c:GetNumRealBuilding(id) return self.wonders[id] and 1 or 0 end
    function c:GetBuildingOriginalOwner(id) return self.wonders[id] end
    function c:IsCapital() return p.cities[1]==self end
    function c:GetPopulation() return 5 end
    p.cities[#p.cities+1]=c
    return c
end

Players,Teams={},{}
local d=CHMDirector.new()
assert(d:update(0)==nil and not d:hotspot(false))
local a,b=player(0,7),player(1,5)
local settler,scout=unit(a,1,2,4),unit(b,2,17,4)
local p,r,id=d:update(1)
assert(p==settler.tile and r=="settler" and id==0)
-- Without a war, plain Space also advances, including from the auto shot.
assert(d:hotspot(false)==scout.tile and d:hotspot(true)==settler.tile)
local prior=scans
for i=1,3 do assert(not d:update(.25)) end
assert(prior==scans)
settler.tile=plot(4,4)
assert(not d:update(.25) and not d:update(1))
assert(d:update(1)==settler.tile)
a.units={}
local capital=city(a,4,4)
assert(not d:update(1))
assert(d:update(8)==scout.tile)
b.units={}
local inland=city(b,70,15,140)
local coast=city(a,60,20)
d:reset()
p,r=d:update(0)
assert(p==capital.tile and r=="city") -- old wounds don't trigger a siege
inland.damage=105
assert(not d:update(3))
inland.damage=164
p,r,id=d:update(1)
assert(p==inland.tile and r=="siege" and id==1)
b.cities={}
a.cities[3]=inland
inland.damage=80
assert(not d:update(1)) -- capture at current focus, no repeated camera jolt
a.cities[2],a.cities[3],b.cities[1]=inland,nil,coast
assert(not d:update(1))
p,r,id=d:update(1)
assert(p==coast.tile and r=="capture" and id==1)
b.cities={}
assert(d:update(9)~=coast.tile)

-- The third player shares a team with A. An observer and a city-state
-- cannot attract the director to their own troops.
local ally,observer,minor=player(2,7),player(3,8),player(4,9)
observer.observer=true
unit(observer,1,10,22)
unit(minor,1,10,22)
turn=80
d:reset()
unit(a,3,4,19,5)
unit(b,3,5,19,7)
unit(a,3,38,7,5)
unit(ally,3,39,7,5)
unit(b,3,40,7,7)
unit(b,3,41,7,7)
reinforce(a,4,19,5)
unit(a,3,38,8,5)
unit(ally,3,41,8,5)
p,r=d:update(0)
assert(r=="city")
-- At peace the two cities rotate. Military stacks are not front lines.
p,r=d:hotspot(false)
assert(r=="city" and p==inland.tile)
assert(d:hotspot(false)==capital.tile and d:hotspot(true)==inland.tile)
Teams[7][5],Teams[5][7]=true,true
-- Manual mode samples on demand, without changing the current auto shot.
local jump=CHMDirector.new()
local busy,reason=jump:hotspot(false)
assert(reason=="battle" and busy:GetY()==7)
local quiet=jump:hotspot(true)
assert(quiet:GetY()==19 and jump:hotspot(true)==busy)
assert(jump:hotspot(true)==quiet and jump:hotspot(false)==busy)
assert(not jump.last and not jump.turn and next(jump.units)==nil)
assert(not d:update(1))
p,r=d:update(2)
assert(r=="battle" and p:GetX()>=38 and p:GetX()<=41)
assert(d:hotspot(true)==quiet) -- advance from the auto camera's current front
assert(not d:update(5))
assert(d:update(1)==quiet)
assert(d:update(6)==busy)
-- Concealed units, one-way contact, civilians and delayed removal cannot
-- outweigh a real fight elsewhere.
b.units[2].hidden=true
b.units[3].tile.visible[7]=false
unit(b,3,42,7,7).dying=true
unit(b,3,43,7,7).dead=true
unit(b,3,39,8,7).cargo=true
unit(b,5,39,6,7)
p,r=d:update(1)
assert(r=="battle" and p:GetY()==19)
assert(jump:hotspot(true)==quiet) -- stale busy front disappeared
capital.damage=65
assert(not d:update(1))
p,r=d:update(2)
assert(p==capital.tile and r=="siege")

-- Wrapped contacts, loss of a target and reload.
a.units,b.units,ally.units={},{},{}
unit(a,3,0,8,5)
unit(b,3,79,8,7)
d:reset()
assert(select(2,d:update(0))=="city")
a.units[1].damage=15
p,r=d:update(3)
assert(r=="battle")
-- Both ends of the wrapped map are a single front. Unrelated old city
-- damage does not steal focus. A real siege across the seam ranks first.
local target=city(a,1,8,85)
local elsewhere=unit(a,3,35,21,5)
unit(b,3,36,21,7)
assert(d:hotspot(true)==elsewhere.tile)
assert(d:hotspot(true):GetY()==8)
target.tile.visible[5]=true
p,r,id=d:hotspot(false)
assert(p==target.tile and r=="siege" and id==a:GetID())
assert(d:hotspot(true)==elsewhere.tile and d:hotspot(true)==target.tile)
a.units[1].dying=true
assert(d:hotspot(false)==target.tile) -- a city can be undefended
b.units[1].hidden=true
assert(d:hotspot(false)==elsewhere.tile)
b.units[2].dying=true
p,r=d:hotspot(true)
assert(r=="city" and d.front==nil)
-- A full-health city can shoot even with no garrison, but only in range.
target.damage=0
b.units[1].hidden=false
p,r=d:hotspot(false)
assert(p==target.tile and r=="battle")
target.tile.visible[5]=false
p,r=d:hotspot(false)
assert(r=="city")
a.cities[#a.cities]=nil
a.units[2],b.units[2]=nil,nil
a.units[1].dying,b.units[1].hidden=false,false
wrap=false
turn=10
p,r=d:hotspot(false)
assert(r=="city" and d.front==nil)
p,r=d:update(1)
assert(r=="city")
a.units,b.units={},{}
unit(b,4,45,1)
d:reset()
p,r=d:update(0)
assert(r=="scout" and p:GetX()==45)
local planted=city(a,18,8)
assert(not d:update(2))
p,r=d:update(7)
assert(p==planted.tile and r=="city")

-- At turn 50 both recon units and exploration ships fall behind any city,
-- even when moving. Manual Space and actual combat retain those units.
do
    local shot=CHMDirector.new()
    local ship=b.units[1]
    turn=49
    assert(shot:update(0)==ship.tile)
    turn=50
    ship.tile=plot(47,1)
    p,r=shot:update(9)
    assert(r=="city")
    ship.tile=plot(48,1)
    local recon=unit(a,2,61,2)
    p,r=shot:update(9)
    assert(r=="city")
    recon.tile=plot(62,2)
    p,r=shot:update(9)
    assert(r=="city")
    for i=1,5 do
        p,r=shot:hotspot(false)
        if r=="scout" then break end
    end
    assert(r=="scout")
    recon.tile.visible[5]=true
    ship.tile=plot(63,2);ship.tile.visible[7]=true
    assert(not shot:update(1))
    recon.damage=10
    p,r=shot:update(3)
    assert(r=="battle")
    a.units,b.units={},{}
end

-- A new world wonder interrupts a battle, even during its normal hold.
-- Keep each shot for 3 seconds and resume the live front, not an old plot.
do
    local newcomer=city(b,43,22)
    local old=city(b,44,24)
    local shot=CHMDirector.new()
    a.units,b.units={},{}
    local army=unit(a,3,35,18,5)
    unit(b,3,36,18,7)
    reinforce(a,35,18,5)
    old.wonders[11]=b:GetID()
    shot:reset(true)
    assert(shot:update(0)==army.tile)
    old.wonders[14]=b:GetID()
    built[4]=1
    assert(not shot:update(1))
    built[2],newcomer.wonders[12]=1,b:GetID()
    local building
    p,r,id,building=shot:update(1)
    assert(p==newcomer.tile and r=="wonder" and id==b:GetID() and building==12)
    assert(not shot:update(2.75))
    army.tile=plot(37,18);army.tile.visible[5]=true
    p,r=shot:update(.25)
    assert(r=="battle" and p:GetX()==36)
    -- A captured wonder retains its builder and cannot trigger a new shot.
    old.wonders[11],capital.wonders[11]=nil,b:GetID()
    assert(not shot:update(1))
    built[3],built[5]=1,1
    capital.wonders[13],newcomer.wonders[15]=a:GetID(),b:GetID()
    assert(not shot:update(4.75))
    local first,why=shot:update(.25)
    assert(why=="wonder")
    assert(not shot:update(2.9))
    local second
    second,why=shot:update(.1)
    assert(why=="battle")
    assert(not shot:update(5.75))
    second,why=shot:update(.25)
    assert(why=="wonder" and second~=first)
    assert(not shot:update(2.9))
    p,r=shot:update(.1)
    assert(r=="battle")
    shot:reset(true)
    p,r=shot:update(0)
    assert(r=="battle") -- no replays when re-enabling
    built[5],newcomer.wonders[15]=nil,nil
    turn=turn-1
    p,r=shot:update(1)
    assert(r=="battle")
    -- Completion and capture between two samples. Do not credit the conqueror.
    built[5],capital.wonders[15]=1,b:GetID()
    assert(not shot:update(1))
end

-- Establish the game's shared terrain and border knowledge at activation.
-- Each simulated sweep passes the owner already read by the minimap.
do
    local tiles={}
    local shot=CHMDirector.new()
    local function tile(i,owner,feature)
        local t=plot(i,0)
        t.known,t.revealed,t.owner,t.feature={},{},owner,feature or -1
        function t:GetOwner() return self.owner end
        function t:GetFeatureType() return self.feature end
        function t:GetRevealedOwner(team,debug)
            assert((team==5 or team==7) and debug==false)
            return self.known[team] or -1
        end
        function t:IsRevealed(team,debug)
            assert((team==5 or team==7) and debug==false)
            return self.revealed[team]
        end
        tiles[i]=t
        return t
    end
    local old,border,more=tile(0,0),tile(1,1),tile(2,1)
    local reef,reef2=tile(3,-1,10),tile(4,-1,10)
    local fuji,other,minorLand=tile(5,-1,8),tile(6,2),tile(7,4)
    old.known[5]=0
    fuji.revealed[7]=true
    GameInfo.Features={[10]={NaturalWonder=true},[8]={NaturalWonder=1}}
    Map.GetNumPlots=function() return 8 end
    Map.GetPlotByIndex=function(i) return tiles[i] end
    Map.PlotDirection=function(x,y,dir) if dir==0 then return tiles[x-1] end end
    local enemy=true
    local function scan()
        for i=0,7 do
            local t=tiles[i]
            shot:observe(t,i,t.owner,function() return enemy end)
        end
    end
    shot:reset(true)
    scan()
    assert(#shot.discoveries==0)
    local _,normal=shot:update(0)
    assert(normal=="battle")
    -- The terrain may be known well before a border appears.
    border.revealed[7]=true
    scan()
    assert(#shot.discoveries==0)
    border.known[7],more.known[7],minorLand.known[7]=1,1,4
    scan()
    assert(#shot.discoveries==1)
    local t,kind,viewer,target=shot:update(1)
    assert(t==border and kind=="border" and viewer==0 and target==1)
    scan()
    assert(not shot:update(2.75))
    t,kind=shot:update(.25)
    assert(kind=="battle")
    -- One discovery per real team for both halves of the reef. A different
    -- team may discover the same wonder later, even after another saw it.
    reef2.revealed[7]=true
    scan()
    reef.revealed[7]=true
    scan()
    t,kind,viewer,target=shot:update(6)
    assert(t==reef2 and kind=="natural" and viewer==0 and target==10)
    assert(#shot.discoveries==0)
    reef.revealed[5],reef2.revealed[5]=true,true
    scan()
    assert(not shot:update(2.75))
    t,kind=shot:update(.25)
    assert(kind=="battle")
    t,kind,viewer,target=shot:update(6)
    assert(t==reef and kind=="natural" and viewer==1 and target==10)
    enemy=false;other.known[5]=2;scan()
    enemy=true;scan()
    assert(#shot.discoveries==0) -- a later war is not a new discovery
    fuji.revealed[5]=true
    scan()
    assert(#shot.discoveries==1)
    shot:reset(false);shot:reset(true);scan()
    assert(#shot.discoveries==0) -- never replay before a reload or manual pan
    -- The first 15 seconds belong to an active front. Live contacts take
    -- precedence over a peaceful shot and follow a relocating fight.
    for _,t in pairs(tiles) do t.known,t.revealed={},{} end
    a.cities,b.cities,a.units,b.units={},{},{},{}
    local home=city(a,4,4)
    local builder=city(b,72,9)
    built[2],built[3]=nil,nil
    shot:reset(true)
    t,kind=shot:update(0,40)
    assert(kind=="city")
    local left,right=unit(a,3,30,5,5),unit(b,3,31,5,7)
    reinforce(b,30,5,7)
    turn=turn+1
    t,kind=shot:update(.25,0)
    assert(t==left.tile and kind=="battle")
    border.known[7]=1;scan()
    assert(not shot:update(1,1))
    built[2],builder.wonders[12]=1,b:GetID()
    left.hidden=true
    assert(not shot:update(1,2)) -- contact gap cannot release a queued shot
    left.hidden=false
    reef.revealed[7]=true;scan()
    left.tile,right.tile=plot(55,11),plot(56,11)
    left.tile.visible[5],right.tile.visible[7]=true,true
    b.units={right}
    reinforce(b,55,11,7)
    t,kind=shot:update(1,3)
    assert(t==left.tile and kind=="battle")
    assert(#shot.discoveries==3)
    assert(not shot:update(11.75,14.75))
    -- Release at 15.00 even though the ordinary one-second sampler isn't due.
    t,kind=shot:update(.25,15)
    assert(t==border and kind=="border")
    assert(not shot:update(2.75,17.75))
    t,kind=shot:update(.25,18)
    assert(t==left.tile and kind=="battle")
    assert(not shot:update(5.75,23.75))
    t,kind,viewer,target=shot:update(.25,24)
    assert(t==builder.tile and kind=="wonder" and target==12)
    assert(not shot:update(2.75,26.75))
    t,kind=shot:update(.25,27)
    assert(t==left.tile and kind=="battle")
    assert(not shot:update(5.75,32.75))
    t,kind=shot:update(.25,33)
    assert(t==reef and kind=="natural")
    assert(#shot.discoveries==0)
    -- Turn rollover interrupts a highlight even if the next sample is far off.
    turn=turn+1
    t,kind=shot:update(.25,0)
    assert(t==left.tile and kind=="battle")

    -- A declaration without contact does not reserve the camera. A live city
    -- bombardment is enough even before the city's first damage or garrison.
    a.units,b.units={},{}
    shot:reset(true)
    old.known[5]=0;scan()
    t,kind=shot:update(0,1)
    assert(t==old and kind=="border")
    home.tile.visible[5]=true
    local attacker=unit(b,3,6,4,7)
    t,kind=shot:update(1,2)
    assert(t==home.tile and kind=="battle")
    home.damage=20
    attacker.tile=plot(7,4);attacker.tile.visible[7]=true
    shot:reset(true)
    t,kind=shot:update(0,3)
    assert(t==home.tile and kind=="siege")
    other.known[5]=2;scan()
    built[3],builder.wonders[13]=1,b:GetID()
    assert(not shot:update(1,4))
    assert(#shot.discoveries==2)
    -- Recheck queued shots on playback. Ownership changed while waiting.
    other.owner,builder.wonders[13]=0,nil
    home.wonders[13]=b:GetID()
    fuji.revealed[5]=true;scan()
    assert(not shot:update(1,5))
    assert(#shot.discoveries==3)
    attacker.dead=true
    assert(not shot:update(1,6) and not shot:update(8.75,14.75))
    t,kind=shot:update(.25,15)
    assert(t==fuji and kind=="natural" and #shot.discoveries==0)

    -- Enabling auto after the opening doesn't buy another 15 seconds.
    attacker.dead=false
    shot:reset(true)
    fuji.revealed[7]=true;scan()
    t,kind=shot:update(0,21)
    assert(t==fuji and kind=="natural")

    -- The same tile gets a fresh battle caption. A turn with no front
    -- cannot inherit a previous opening hold, even on very short turns.
    home.damage=0
    attacker.tile=plot(6,4);attacker.tile.visible[7]=true
    attacker.dead=true
    shot:reset(true)
    t,kind=shot:update(0,20)
    assert(t==home.tile and kind=="city")
    attacker.dead=false
    turn=turn+1
    t,kind=shot:update(.25,0)
    assert(t==home.tile and kind=="battle")
    attacker.dead=true
    reef.revealed[5]=true;scan()
    assert(not shot:update(1,1))
    turn=turn+1
    t,kind=shot:update(.25,0)
    assert(t==reef and kind=="natural")
    attacker.dead=false
    t,kind=shot:update(1,1)
    assert(t==home.tile and kind=="battle")
    assert(shot:hotspot(false)==home.tile)
    shot:reset(false,true)
    assert(not shot.holding and #shot.discoveries==0 and shot.front.x==home.tile:GetX())
    Map.GetNumPlots=function() return 0 end
end

-- A fresh attack blocks the first cutaway, and interrupts an active
-- one on the next HUD tick. Further damage keeps the camera there even
-- after the normal six-second interval. A capture wins simultaneous hits.
do
    a.cities,b.cities,a.units,b.units={},{},{},{}
    local home=city(a,10,6,50)
    local port=city(a,25,6)
    local builder=city(b,65,30)
    home.tile.visible[5]=true
    unit(b,3,12,6,7)
    local shot=CHMDirector.new()
    built[2],built[3],built[5]=nil,nil,nil
    shot:reset(true)
    assert(shot:update(0,14)==home.tile)
    home.damage=75
    built[2],builder.wonders[12]=1,b:GetID()
    assert(not shot:update(1,15))
    assert(#shot.discoveries==1)
    assert(not shot:update(3,18))
    local t,kind,viewer,target=shot:update(1,19)
    assert(kind=="wonder" and target==12)
    built[3],builder.wonders[13]=1,b:GetID()
    home.damage=90
    shot:combatChanged()
    t,kind=shot:update(.25,19.25)
    assert(t==home.tile and kind=="siege" and #shot.discoveries==1)
    assert(not shot:update(4.75,24))
    home.damage=140
    assert(not shot:update(1,25))
    assert(not shot:update(.25,25.25))
    t,kind,viewer,target=shot:update(3.75,29)
    assert(kind=="wonder" and target==13)
    built[5],builder.wonders[15]=1,b:GetID()
    a.cities[2],b.cities[2]=nil,port
    home.damage=160
    shot:combatChanged()
    t,kind,viewer=shot:update(.25,29.25)
    assert(t==port.tile and kind=="capture" and viewer==1)
    assert(#shot.discoveries==1)
    t,kind=shot:update(3,32.25)
    assert(t==home.tile and kind=="siege")
    assert(not shot:update(2.75,35))
    t,kind,viewer,target=shot:update(.25,35.25)
    assert(t==builder.tile and kind=="wonder" and target==15)
    assert(#shot.discoveries==0)
    -- No fighting: a queue can run normally without six seconds of empty map.
    b.units={}
    shot:reset()
    shot.discoveries={{kind="wonder",item=12},{kind="wonder",item=13}}
    assert(shot:update(0,36)==builder.tile)
    t,kind,viewer,target=shot:update(3,39)
    assert(kind=="wonder" and target==13)
end

-- A siege outlasts the opening and the four-second damage event. Even
-- fast-moving settlers cannot take over between volleys or on a heal.
do
    a.cities,b.cities,a.units,b.units={},{},{},{}
    local town=city(a,12,3,60)
    town.tile.visible[5]=true
    local invader=unit(b,3,15,3,7)
    local moving=unit(a,1,48,7)
    local shot=CHMDirector.new()
    local target,reason=shot:update(0,14)
    assert(target==town.tile and reason=="siege")
    for age=15,29 do
        moving.tile=plot(48+age,7)
        if age==16 then town.damage=90 end
        assert(not shot:update(1,age))
    end
    -- A long-range attacker can still reach a fully healed town.
    town.damage=0
    invader.range=3
    shot:reset()
    target,reason=shot:update(0,30)
    assert(target==town.tile and reason=="battle")
    invader.range=nil
    assert(shot:update(9,39)==moving.tile)
    invader.tile=plot(14,3);invader.tile.visible[7]=true
    target,reason=shot:update(3,42)
    assert(target==town.tile and reason=="battle")
    for age=43,53 do
        moving.tile=plot(age,7)
        assert(not shot:update(1,age))
    end
    invader.hidden=true
    assert(shot:update(1,54)==moving.tile)
    invader.hidden=false
    town.tile.visible[5]=false
    shot:reset()
    assert(shot:update(0,55)==moving.tile)
end

-- Two parts of one line used to trade shots every six seconds. Hold
-- the original frame through damage, movement and a new turn.
do
    a.cities,b.cities,a.units,b.units={},{},{},{}
    local left=unit(a,3,32,17,5)
    unit(b,3,33,17,7)
    reinforce(a,32,17,5)
    local right=unit(a,3,37,18,5)
    unit(b,3,38,18,7)
    reinforce(a,37,18,5)
    local shot=CHMDirector.new()
    assert(select(2,shot:update(0,0))=="battle")
    for i=1,31 do
        if i%10==0 then turn=turn+1 end
        right.damage=i
        left.tile=plot(32,17+i%2)
        left.tile.visible[5]=true
        assert(not shot:update(6,i%10*6))
    end
    -- Once the entire battle has moved out of frame, follow it.
    a.units,b.units={},{}
    unit(a,3,55,12,5)
    unit(b,3,56,12,7)
    reinforce(a,55,12,5)
    assert(shot:update(1,7):GetX()>=54)
end

-- Undamaged city tiles on a single front share one automatic view.
-- Manual jumps still reach both, and a real hit gets its own shot.
do
    a.cities,b.cities,a.units,b.units={},{},{},{}
    local north,south=city(a,49,23),city(a,47,28)
    north.tile.visible[5],south.tile.visible[5]=true,true
    unit(b,3,49,24,7)
    unit(b,3,47,27,7)
    local shot=CHMDirector.new()
    assert(shot:update(0,15)==north.tile)
    assert(not shot:update(6,21))
    assert(not shot:update(6,27))
    assert(shot:hotspot(true)==south.tile)
    south.damage=20
    local target,reason=shot:update(1,28)
    assert(target==south.tile and reason=="siege")
end

-- Two adjacent cities under attack get distinct shots. A field battle
-- still gets a turn even with a more heavily damaged city on screen.
do
    a.cities,b.cities,a.units,b.units={},{},{},{}
    local first=city(a,10,10,150)
    local second=city(a,14,10,40)
    local centre=unit(b,3,12,10,7)
    first.tile.visible[5],second.tile.visible[5]=true,true
    local line=unit(a,3,40,10,5)
    local foe=unit(b,3,41,10,7)
    reinforce(a,40,10,5)
    local moving=unit(b,1,30,3)
    local shot=CHMDirector.new()
    assert(shot:hotspot(false)==first.tile)
    assert(shot:hotspot(true)==second.tile)
    assert(shot:hotspot(true)==line.tile)
    assert(shot:hotspot(true)==first.tile)
    shot:reset(true)
    assert(shot:update(0,0)==first.tile)
    for age=1,24 do
        moving.tile=plot(age,3)
        local focus=shot:update(1,age)
        if age==6 or age==24 then assert(focus==second.tile)
        elseif age==12 then assert(focus==line.tile)
        elseif age==18 then assert(focus==first.tile)
        else assert(not focus) end
    end
    -- Withdrawals remove a target without waiting for a stale rotation.
    centre.dead=true
    assert(shot:update(1,25)==line.tile)
    assert(not shot:update(6,31))
    foe.dead=true
    assert(shot:update(3,34)==moving.tile)
    centre.dead=false
    -- A new attack interrupts a normal hold after 3s. A second hit on
    -- the same city does not bounce the camera between adjacent units.
    shot:reset(true)
    assert(shot:update(0,23)==first.tile)
    second.damage=55
    assert(not shot:update(1,24))
    assert(not shot:update(1,25))
    local focus,why=shot:update(1,26)
    assert(focus==second.tile and why=="siege")
    second.damage=100
    assert(not shot:update(1,27))
    assert(not shot:update(2,29))
    assert(shot:update(3,32)==first.tile)
    -- Both targets may come under fresh attack together.
    centre.dead=true
    foe.dead=false
    shot:reset()
    assert(shot:update(0,23)==line.tile)
    first.damage,second.damage=155,110
    centre.dead=false
    assert(not shot:update(1,24))
    assert(shot:update(2,26)==first.tile)
    assert(shot:update(3,29)==second.tile)
    -- Newly captured cities that have lost their attacker get a shot too.
    a.cities[1],a.cities[2],b.cities[1]=second,nil,first
    first.damage=50
    assert(shot:update(3,32)==first.tile)
end

-- Approaching a pair of cities creates two new targets even if a unit
-- between them was just shown. The adjacent fighting gets no third slot.
do
    a.cities,b.cities,a.units,b.units={},{},{},{}
    local left,right=city(a,7,9),city(a,11,9)
    unit(a,3,9,10,5)
    unit(b,3,9,9,7)
    reinforce(a,8,10,5)
    local shot=CHMDirector.new()
    assert(select(2,shot:update(0,0))=="battle")
    left.tile.visible[5],right.tile.visible[5]=true,true
    left.damage,right.damage=20,30
    assert(shot:update(3,3)==right.tile)
    assert(shot:update(3,6)==left.tile)
    assert(shot:update(6,12)==right.tile)
    -- Capturing a city already seen jumps ahead of an unseen skirmish.
    unit(a,3,38,31,5)
    unit(b,3,39,31,7)
    reinforce(a,38,31,5)
    a.cities[1],a.cities[2],b.cities[1]=right,nil,left
    local target,reason,owner=shot:update(3,15)
    assert(target==left.tile and reason=="capture" and owner==1)
    assert(shot:update(6,21):GetY()==31)
end

-- Two sentries apiece can see the other side of a pass. A wounded
-- veteran, healing, a patrol and a distant hit are not a fight here.
do
    a.units,b.units,a.cities,b.cities={},{},{},{}
    local capital,port=city(a,5,6),city(b,70,6)
    local guard=unit(a,3,31,15,5)
    local patrol=unit(a,2,30,16,5)
    local enemy=unit(b,3,33,15,7)
    unit(b,3,33,16,7)
    local distant=unit(b,3,50,15,7)
    guard.damage=47
    local shot=CHMDirector.new()
    turn=42
    local focus,why=shot:update(0,0)
    assert(focus==capital.tile and why=="city" and not shot.holding)
    assert(select(2,shot:hotspot(false))=="battle")
    guard.damage,distant.damage=37,20
    assert(not shot:update(1,1) and not shot.holding)
    patrol.tile=plot(30,15);patrol.tile.visible[5]=true
    assert(shot:update(9,10)==port.tile and not shot.holding)
    -- First damage wakes the camera on a HUD tick, even during a city shot.
    guard.damage=40
    shot:combatChanged()
    focus,why=shot:update(.25,10.25)
    assert(why=="battle" and focus==guard.tile and shot.holding)
    assert(not shot:update(4.75,15) and not shot.holding)
    -- A return volley extends this front. A stationary wounded soldier
    -- cannot hold the lens past six seconds from that last volley.
    enemy.damage=23
    shot:combatChanged()
    assert(not shot:update(.25,15.25))
    assert(not shot:update(5.75,21))
    focus,why=shot:update(.25,21.25)
    assert(why=="city" and focus==capital.tile)
    enemy.damage=34
    shot:combatChanged()
    assert(shot:update(.25,21.5)==enemy.tile)
    turn=turn+1
    assert(select(2,shot:update(.25,0))=="city" and not shot.holding)
    shot:reset(true)
    assert(select(2,shot:update(0,0))=="city")
    guard.damage=55
    assert(shot:update(1,1)==guard.tile)
    assert(not shot:update(8,9) and shot.holding)
    assert(select(2,shot:update(6,15))=="city")
    -- Tracks damage after turn 50, but does not replay hits that happened
    -- with one-way vision. Opening fire on a new declaration still counts.
    turn=88
    enemy.hidden,b.units[2].hidden=true,true
    guard.damage=67
    assert(select(2,shot:update(9,24))=="city")
    enemy.hidden,b.units[2].hidden=false,false
    assert(not shot:update(1,25))
    Teams[5][7],Teams[7][5]=false,false
    assert(not shot:update(1,26))
    Teams[5][7],Teams[7][5]=true,true
    guard.damage=71
    assert(shot:update(1,27)==guard.tile)
    -- Do not carry a recent hit to another pass with a fast unit.
    guard.tile=plot(51,15);guard.tile.visible[5]=true
    assert(select(2,shot:update(1,28))=="city")
    shot:unitDamageChanged(0,guard.id,71,0)
    assert(not shot:update(.25,28.25)) -- graphics initialized, no real hit
    guard.damage=65
    shot:unitDamageChanged(0,guard.id,50,71)
    shot:unitDamageChanged(0,guard.id,65,50)
    assert(shot:update(.25,28.5)==guard.tile)
end

-- Only the pass that actually took fire gets a shot. Simultaneous
-- skirmishes can both be shown before their short windows expire.
do
    a.units,b.units,a.cities,b.cities={},{},{},{}
    local home=city(a,4,4)
    local left=unit(a,3,11,5,5)
    unit(b,3,12,5,7)
    local right=unit(a,3,50,8,5)
    unit(b,3,51,8,7)
    local shot=CHMDirector.new()
    assert(shot:update(0,16)==home.tile)
    right.damage=10
    assert(shot:update(1,17)==right.tile)
    assert(not shot:update(3,20))
    assert(shot:update(3,23)==home.tile)
    left.damage,right.damage=8,20
    assert(shot:update(1,24)==left.tile)
    assert(shot:update(3,27)==right.tile)
    assert(shot:update(3,30)==home.tile)
end

-- Fast combat may delete the victim between samples. Exclude scrapping,
-- delayed cleanup, non-major kills and duplicate callbacks.
do
    a.units,b.units,a.cities,b.cities={},{},{},{}
    local home=city(a,4,4)
    local guard=unit(a,3,20,7,5)
    unit(b,3,21,7,7)
    local shot=CHMDirector.new()
    local oldPlot=Map.GetPlotByIndex
    Map.GetPlotByIndex=function(index)
        assert(index==guard.tile:GetPlotIndex())
        return guard.tile
    end
    assert(shot:update(0,21)==home.tile)
    local function lost(source) shot:unitKilled(0,guard.id,3,20,7,true,source) end
    lost(1)
    guard.dead=true
    lost(-1);lost(2);lost(4)
    assert(not next(shot.losses))
    lost(1)
    guard.dying=true
    a.units={}
    assert(shot:update(.25,21.25)==guard.tile)
    a.units[1]=guard
    assert(not shot:update(3,24.25))
    lost(1)
    assert(shot:update(3,27.25)==home.tile)
    Map.GetPlotByIndex=oldPlot
end

-- No pairwise sweep over distant stacks.
a.units,b.units,a.cities,b.cities={},{},{},{}
for row=1,40,3 do
    for x=1,72,3 do
        unit(a,3,x,row,5)
        unit(b,3,x+1,row,7)
    end
end
d:reset()
distances=0
p,r=d:update(0)
assert(r=="battle" and distances<25*(#a.units+#b.units))
for i=1,15 do
    distances=0
    assert(d:update(6))
    assert(distances<25*(#a.units+#b.units))
end
print("Observer camera: movement, hold, siege, capture, hostile visibility, manual fronts, quiet passes, unit damage, lethal hits, turn protection, persistent sieges, simultaneous attacks, front rotation, queued highlights, density, map seam and reload passed.")
