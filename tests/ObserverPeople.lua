-- Run with Lua 5.1 from the repository root.
local active,turn,elapsed,ready=0,37,0,true
local callback,reads=nil,0
local function fixed(n) return function() return n end end
Game={GetActivePlayer=function() return active end,GetGameTurn=function() return turn end,
    GetElapsedGameTurns=function() return elapsed end,IsFinalInitialized=function() return ready end}
GameDefines={MAX_MAJOR_CIVS=3}
YieldTypes={YIELD_FOOD=0}
GameEvents={UnitSetXY={Add=function(fn) assert(not callback);callback=fn end}}
GameInfo={Units={},UnitClasses={},Technologies={},Specialists={}}
Teams={}
Players={}
for i=0,3 do
    local p={list={},IsObserver=fixed(i==2),IsAlive=fixed(true)}
    function p:Units()
        reads=reads+1
        local key
        return function()
            key=next(self.list,key)
            return self.list[key]
        end
    end
    function p:GetUnitByID(id)
        reads=reads+1
        return self.list[id]
    end
    Players[i]=p
end
local classes={"SCIENTIST","ENGINEER","MERCHANT","ARTIST","WRITER","MUSICIAN","PROPHET",
    "GREAT_GENERAL","GREAT_ADMIRAL","GREAT_GENERAL","MERCHANT","WORKER"}
for i,class in ipairs(classes) do GameInfo.Units[i]={Class="UNITCLASS_"..class} end
local function add(owner,id,kind)
    local unit={GetID=fixed(id),GetUnitType=fixed(kind),IsGreatPerson=fixed(kind~=12),
        IsDead=fixed(false),IsDelayedDeath=fixed(false)}
    Players[owner].list[id]=unit
    callback(owner,id,1,2)
    return unit
end
local function consume(owner,id)
    Players[owner].list[id]=nil
    callback(owner,id,-1,-1)
end
local function snapshot()
    local data={players={{id=0},{id=1}}}
    CHMObserverPeople.apply(data)
    return data.peopleStartTurn,data.players[1].people,data.players[2].people
end
local function check(row,class,acquired,current)
    local item=assert(row['UNITCLASS_'..class],class)
    assert(item.acquired==acquired and item.current==current,class)
end
dofile('ui/CHMObserverData.lua')
dofile('ui/CHMObserverPeople.lua')
-- No access when playing, loading or switching seats.
add(0,1,1)
assert(not CHMObserverPeople.sync() and not select(2,snapshot()) and reads==0)
active,ready=2,false
add(1,1,2)
assert(not CHMObserverPeople.sync() and reads==0)
ready=true
assert(CHMObserverPeople.sync())
-- Existing people must still count when consumed before the first HUD draw.
consume(0,1)
local since,a,b=snapshot()
assert(not since) -- a later era start can still be a complete game
check(a,"SCIENTIST",1,0)
check(b,"ENGINEER",1,1)
-- Every source creates units through the same initial placement. Neither
-- moving, redrawing, loading the HUD nor a duplicate event inflates totals.
turn,elapsed=38,1
for kind=1,#classes do
    add(0,8192+kind,kind)
    callback(0,8192+kind,0,0)
end
add(3,99,3)
add(2,98,3)
callback(1,99,3,4)
assert(CHMObserverPeople.sync())
since,a,b=snapshot()
assert(not since and not a.UNITCLASS_WORKER and not b.UNITCLASS_MERCHANT)
for i=1,9 do
    local count=(i==3 or i==8) and 2 or 1 -- Venetian merchant and Khan
    check(a,classes[i],count+(i==1 and 1 or 0),count)
end
local original=a
-- A free grant and instant purchase/use between snapshots, then an ID in
-- a reused engine slot. Gifts create another unit for the recipient.
add(0,16385,1)
consume(0,16385)
add(0,24577,1)
consume(0,8195)
add(1,8195,11)
Players[0].list[8194].IsDead=fixed(true)
Players[0].list[8196].IsDelayedDeath=fixed(true)
Game.ChmObserverSnapshot=function() error("must not call native snapshot") end
since,a,b=snapshot()
check(a,"SCIENTIST",4,2)
check(original,"SCIENTIST",2,1)
check(a,"MERCHANT",2,1)
check(b,"MERCHANT",1,1)
check(a,"ENGINEER",1,0)
check(a,"ARTIST",1,0)
-- A missed event is reconciled from the live roster, even with a native ledger.
Game.ChmObserverSnapshot=nil
Game.ChmObserverLedger=function() error("must not call native ledger") end
Players[1].list[13]=Players[0].list[8197]
since,a,b=snapshot()
check(b,"WRITER",1,1)
Players[1].IsAlive=fixed(false)
since,a,b=snapshot()
check(b,"WRITER",1,0)
-- Late join and a rollback discard stale totals and expose the baseline turn.
active=0
local before=reads
add(0,30000,1)
consume(0,30000)
assert(not select(2,snapshot()) and reads==before)
active=2
since,a,b=snapshot()
assert(since==38)
check(a,"SCIENTIST",2,2)
consume(0,24577)
turn,elapsed=37,0
since,a,b=snapshot()
assert(not since)
check(a,"SCIENTIST",1,1)
print("Observer GP ledger: all nine classes, unique units, gifts, consumption, cleanup, seat isolation and reload passed")
