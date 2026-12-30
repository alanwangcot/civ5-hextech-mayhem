-- Run with Civ V Lua. The user database outlives the UI and the raw ledger.
local saved,reads,writes={},0,0
local observing=true
CHMObserverData={available=function() return observing end}
Modding={OpenUserData=function(name,version)
    assert(name=="CHM Observer Ruins" and version==1)
    return {GetValue=function(k) return saved[k] end,SetValue=function(k,v)
        writes=writes+1
        saved[k]=v
    end}
end}
local function major(civ,x,y)
    return {GetCivilizationType=function() return civ end,GetStartingPlot=function()
        return {GetX=function() return x end,GetY=function() return y end}
    end}
end
Players={[0]=major(5,23,24),[1]=major(25,23,15)}
local function report(start,turn,a,b)
    return {turn=turn,startTurn=start,players={{id=0,ruins=a},{id=1,ruins=b}}}
end
local raw
local function read()
    reads=reads+1
    return raw
end
Game={ChmObserverSnapshot=read}
dofile("ui/CHMObserverRuins.lua")
local function finish(...)
    raw=report(...)
    CHMObserverRuins.advance()
end
local function check(start,turn,a,b,totalA,totalB,since)
    local data=report(start,turn,a,b)
    CHMObserverRuins.apply(data)
    CHMObserverRuins.apply(data)
    assert(data.startTurn==start and data.players[1].ruins==a)
    assert(data.players[1].ruinTotal==totalA and data.players[2].ruinTotal==totalB)
    assert(data.players[1].ruinsSince==since)
end
observing=false
finish(0,1,0,0)
assert(reads==0 and writes==0)
observing=true
-- A full session with the panel closed. Two pickups in one turn.
finish(0,1,0,0)
finish(0,2,2,1)
finish(0,3,2,3)
local old=writes
finish(0,4,2,3)
assert(writes==old)
assert(saved["0,5,23,24/1,25,23,15"]=="0|1,0|1,0|1,1|2,1|2,1|")
-- Both cores supply the same per-load counters. Rewind to the start of T2.
Game={ChmObserverLedger=read}
dofile("ui/CHMObserverRuins.lua")
check(2,2,0,0,2,1,0)
check(2,2,1,0,3,1,0)
finish(2,3,1,0)
CHMObserverRuins.reset()
check(3,3,0,0,3,1,0)
finish(3,4,0,1)
CHMObserverRuins.reset()
check(3,3,0,0,3,1,0)
CHMObserverRuins.reset()
check(17,17,0,0,3,1,0)
-- Same roster on a different map. Keep the partial-count marker on later loads.
Players[1]=major(25,30,15)
CHMObserverRuins.reset()
check(17,17,0,0,0,0,17)
finish(17,18,1,1)
CHMObserverRuins.reset()
check(18,18,0,0,1,1,17)
CHMObserverRuins.reset()
check(0,0,0,0,0,0,0)
local legacy=report(0,0,nil,nil)
CHMObserverRuins.apply(legacy)
assert(legacy.players[1].ruinTotal==nil)
print("Observer ruin history, closed panel, rollback, map identity and partial counts passed")
