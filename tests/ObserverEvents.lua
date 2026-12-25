local function fixed(value) return function() return value end end
local callbacks={}
local function hook(name)
    return {Add=function(fn) assert(not callbacks[name]);callbacks[name]=fn end}
end
GameEvents={UnitPrekill=hook("kill"),UnitSetXY=hook("move"),UnitUpgraded=hook("upgrade"),CityTrained=hook("unit"),
    CityConstructed=hook("building"),CityCreated=hook("project")}
local turn,seat,war=55,0,true
Game={GetGameTurn=function() return turn end,GetActivePlayer=function() return seat end,
    GetGameSpeedType=fixed(1),GetHandicapType=fixed(2),IsFinalInitialized=fixed(true)}
GameDefines={MAX_MAJOR_CIVS=4,RELIGION_MIN_FAITH_FIRST_PROPHET=200,RELIGION_FAITH_DELTA_NEXT_PROPHET=100}
GameInfo={Units={[0]={Cost=80},[1]={Cost=120},[2]={Cost=40}},GameSpeeds={[1]={TrainPercent=67}},
    HandicapInfos={[2]={AITrainPercent=85}},Beliefs={[2]={ProphetCostModifier=-25}}}
Teams={}
local function military(kind,dead)
    return {GetOriginalOwner=fixed(1),IsDelayedDeath=fixed(false),IsDead=fixed(dead),GetUnitType=fixed(kind),
        IsCombatUnit=fixed(true),UpgradePrice=function(_,target) assert(target==1);return 85 end}
end
local old,new,loss,worker=military(0,false),military(1,false),military(1,true),military(2,true)
worker.IsCombatUnit=fixed(false)
worker.IsCanAttackRanged=fixed(false)
worker.NukeDamageLevel=fixed(-1)
local cleanup=military(1,true)
cleanup.IsDelayedDeath=fixed(true)
local units={[10]=old,[11]=new,[12]=loss,[13]=worker,[14]=cleanup,[15]=loss}
local city={GetUnitPurchaseCost=fixed(200),GetUnitFaithPurchaseCost=function(_,typeID,discount)
        assert(typeID==0 and discount);return 70 end,
    GetBuildingPurchaseCost=fixed(250),GetBuildingFaithPurchaseCost=fixed(90),GetProjectPurchaseCost=fixed(310)}
Players={}
for i=0,4 do
    Teams[i]={IsAtWar=function() return war end,IsHuman=fixed(i==0)}
    Players[i]={IsObserver=fixed(i==3),IsHuman=fixed(i==0),IsEverAlive=fixed(true),GetTeam=fixed(i),
        GetUnitByID=function(_,id) return units[id] end,GetCityByID=function(_,id) if id==40 then return city end end,
        GetUnitProductionNeeded=function(_,kind) assert(kind==1);return 80 end,
        GetMinimumFaithNextGreatProphet=fixed(i==0 and 134 or 213)}
end
local function snapshot()
    local result={limited=true,turn=turn,players={{id=0,beliefs={}},{id=1,beliefs={2}}}}
    CHMObserverEvents.apply(result)
    return result,result.players[1],result.players[2]
end
dofile("ui/CHMObserverEvents.lua")
CHMObserverEvents.reset()
callbacks.kill(1,12,1,4,5,true,0)
callbacks.upgrade(0,10,11,false)
assert(not snapshot().combat)
seat=3
CHMObserverEvents.reset()
local start,a,b=snapshot()
assert(start.since==55 and start.startTurn==55 and start.combat and start.upgrades and start.purchases)
assert(a.kills==0 and a.upgradeGold==0 and start.prophets and a.prophets==0 and b.prophets==2)
-- Delayed deletion, captured/nonlethal unit, civilian, minor, observer,
-- self-kill, unknown source, stale id/type, and peace must not add credit.
callbacks.kill(1,14,1,4,5,false,0)
callbacks.kill(1,10,0,4,5,true,0)
callbacks.kill(1,13,2,4,5,true,0)
callbacks.kill(4,12,1,4,5,true,0)
callbacks.kill(1,12,1,4,5,true,4)
callbacks.kill(1,12,1,4,5,true,3)
callbacks.kill(1,12,1,4,5,true,1)
callbacks.kill(1,12,1,4,5,true,-1)
callbacks.kill(1,99,1,4,5,true,0)
callbacks.kill(1,12,0,4,5,true,0)
war=false
callbacks.kill(1,12,1,4,5,true,0)
war=true
assert(snapshot().players[1].kills==0)
callbacks.kill(1,12,1,4,5,true,0)
callbacks.kill(1,12,1,4,5,false,0)
callbacks.kill(0,12,1,4,5,true,1)
local first=snapshot()
callbacks.kill(1,15,1,4,5,true,0)
assert(first.players[1].opponents[1].kills==1)
turn=56
callbacks.upgrade(0,10,11,true)
callbacks.upgrade(0,99,11,false)
callbacks.upgrade(0,10,11,false)
callbacks.upgrade(0,10,11,false)
callbacks.unit(0,40,10,false,false)
callbacks.unit(0,40,10,true,false)
callbacks.unit(0,40,10,false,true)
callbacks.building(0,40,4,false,true)
callbacks.building(0,40,5,true,false)
callbacks.project(0,40,1,true,false)
local data,w,l=snapshot()
assert(data.since==55 and w.kills==2 and w.lost==1 and w.destroyed==160 and w.losses==80)
assert(l.kills==1 and l.lost==2 and l.destroyed==80 and l.losses==160)
assert(#l.opponents==1 and l.opponents[1].id==0 and l.opponents[1].losses==160)
assert(#w.purchases==6 and w.upgrades==1 and w.upgradeGold==85 and w.goldSpent==845 and w.faithSpent==160)
assert(w.purchases[1].kind=="upgrade" and w.purchases[1].item==1 and w.purchases[1].turn==56)
assert(w.purchases[3].event=="faith" and w.purchases[3].item==0 and w.purchases[3].city==40)
assert(w.purchases[4].kind=="building" and w.purchases[4].amount==90)
Players[1].GetMinimumFaithNextGreatProphet=fixed(214)
local mismatch=snapshot()
assert(not mismatch.prophets and mismatch.players[2].prophets==nil)
Game.ChmObserverSnapshot=fixed(nil)
callbacks.kill(1,12,1,4,5,true,0)
assert(not snapshot().combat)
Game.ChmObserverSnapshot=nil
assert(snapshot().players[1].kills==0)
Game.ChmObserverLedger=fixed(nil)
callbacks.kill(1,12,1,4,5,true,0)
callbacks.upgrade(0,10,11,false)
assert(not snapshot().combat and not snapshot().upgrades)
Game.ChmObserverLedger=nil
assert(snapshot().players[1].kills==0 and snapshot().players[1].upgrades==0)
seat=0
callbacks.upgrade(0,10,11,false)
seat=3
assert(snapshot().players[1].upgradeGold==0)
-- UnitPrekill runs before captured naval units are recreated. Only the
-- actual replacement changes original owner after UnitSetXY.
local function attempt(uid,original,tile,born,match,kind)
    local ship=military(1,true)
    ship.GetOriginalOwner=fixed(original)
    units[uid]=ship
    callbacks.kill(1,uid,1,9,7,true,0)
    ship.IsDelayedDeath=fixed(true)
    callbacks.kill(1,uid,1,9,7,false,-1)
    units[uid]=nil
    callbacks.move(1,uid,nil,nil)
    local replacement=military(kind or 1,false)
    replacement.GetGameTurnCreated=fixed(0)
    replacement.GetOriginalOwner=fixed(0)
    units[uid+100]=replacement
    callbacks.move(0,uid+100,tile,7)
    replacement.GetGameTurnCreated=fixed(born)
    if match then replacement.GetOriginalOwner=fixed(original) end
end
attempt(20,1,9,turn,true)
local _,win,lose=snapshot()
assert(win.kills==0 and win.destroyed==0 and lose.lost==0 and lose.losses==0)
assert(#win.opponents==0 and #lose.opponents==0)
attempt(21,1,9,turn,false) -- ordinary kill, another ship on tile
attempt(22,1,8,turn,true) -- wrong tile
attempt(23,1,9,turn-1,true) -- wrong birth turn
attempt(24,1,9,turn,true,0) -- wrong type
attempt(25,0,9,turn,true) -- no original-owner transition
attempt(26,2,9,turn,true) -- old owner was not the original owner
attempt(27,1,9,turn,true)
local _,won,lost=snapshot()
assert(won.kills==5 and won.destroyed==400 and lost.lost==5 and lost.losses==400)
assert(won.opponents[1].kills==5 and lost.opponents[1].losses==400)
-- Normal movement only queries the local pending table. The native path
-- does not subscribe to game events at all.
Game.GetActivePlayer=function() error("unexpected move query") end
callbacks.move(0,111,8,8)
Game.GetActivePlayer=function() return seat end
Game.ChmObserverSnapshot=fixed(nil)
dofile("ui/CHMObserverEvents.lua") -- hook() rejects duplicate subscriptions
Game.ChmObserverSnapshot=nil
Game.ChmObserverLedger=fixed(nil)
dofile("ui/CHMObserverEvents.lua") -- the standalone ledger also owns all history
assert(not snapshot().combat)
Game.ChmObserverLedger=nil
GameEvents=nil
dofile("ui/CHMObserverEvents.lua")
local missing=snapshot()
assert(not missing.combat and not missing.upgrades and not missing.purchases)
print("Observer event history passed")
