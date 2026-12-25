-- BNW-only local history. No gameplay events are sent, no save data is
-- written, and either native provider owns its entire ledger.
CHMObserverEvents={}
local seat,since,turn,records,seen
local pending,removed,created
local checkCapture

local function native()
    return Game and (Game.ChmObserverSnapshot~=nil or Game.ChmObserverLedger~=nil)
end

local function observer()
    if not Game or native() or not Game.GetActivePlayer then return end
    local id=Game.GetActivePlayer()
    local p=id and id>=0 and Players and Players[id]
    if p and p.IsObserver and p:IsObserver() and
        (not Game.IsFinalInitialized or Game.IsFinalInitialized()) then return id end
end

function CHMObserverEvents.reset()
    seat=observer()
    since=seat and Game.GetGameTurn() or nil
    turn,records,seen=since,{},{}
    pending,removed,created={},nil,nil
end

local function tracking()
    local id=observer()
    if not id then
        if seat then CHMObserverEvents.reset() end
        return false
    end
    local now=Game.GetGameTurn()
    if seat~=id or not turn or turn>now then
        CHMObserverEvents.reset()
    else
        if created then checkCapture() end
        if turn~=now then turn,seen,pending,removed=now,{},{},nil end
    end
    return true
end

local function major(id)
    if not id or id<0 or id>=GameDefines.MAX_MAJOR_CIVS then return end
    local p=Players[id]
    if p and p:IsEverAlive() and not p:IsObserver() then return p end
end

local function record(id)
    if not records[id] then
        records[id]={kills=0,lost=0,destroyed=0,losses=0,against={},purchases={},
            goldSpent=0,faithSpent=0,upgradeGold=0,upgrades=0}
    end
    return records[id]
end

local function against(side,id)
    if not side.against[id] then
        side.against[id]={id=id,kills=0,lost=0,destroyed=0,losses=0,damage=0,received=0}
    end
    return side.against[id]
end

local function adjust(source,owner,cost,count)
    local winner,loser=record(source),record(owner)
    local attack,defense=against(winner,owner),against(loser,source)
    cost=cost*count
    winner.kills,winner.destroyed=winner.kills+count,winner.destroyed+cost
    loser.lost,loser.losses=loser.lost+count,loser.losses+cost
    attack.kills,attack.destroyed=attack.kills+count,attack.destroyed+cost
    defense.lost,defense.losses=defense.lost+count,defense.losses+cost
    if attack.kills==0 and attack.lost==0 then
        winner.against[owner],loser.against[source]=nil,nil
    end
end

-- In BNW, UnitPrekill runs before the capture decision is attached to
-- the defeated unit. During deletion, setXY for that exact ID is followed
-- immediately by the captor's initUnit on the death tile. Do not inspect
-- the deleted unit or rely on a particular off-map coordinate.
local function unitMoved(owner,uid,x,y)
    local gone=pending and pending[owner] and pending[owner][uid]
    if not (gone or removed) or not tracking() then return end
    local old=removed
    removed=nil
    if gone and pending[owner] and pending[owner][uid]==gone then
        pending[owner][uid]=nil
        removed=gone
    elseif old and owner==old.source and x==old.x and y==old.y then
        local u=Players[owner]:GetUnitByID(uid)
        if u and u:GetUnitType()==old.kind and u:GetOriginalOwner()==owner then
            old.uid=uid
            created=old
        end
    end
end

-- Only createCaptureUnit changes original owner after initUnit. Require
-- that transition on the very same replacement ID. A ship simply entering
-- the tile or a fresh purchase cannot cancel a kill. Recaptures by the
-- original owner have no observable owner transition, so leave them alone.
checkCapture=function()
    local old=created
    created=nil
    local u=Players[old.source]:GetUnitByID(old.uid)
    if u and u:GetUnitType()==old.kind and u:GetOriginalOwner()==old.original
        and u:GetGameTurnCreated()==old.turn then
        adjust(old.source,old.owner,old.cost,-1)
    end
end

-- The first call precedes delayed deletion. A second call can arrive on
-- cleanup. Exclude live removals (conversions, scrapping and upgrades) and
-- losses without a named major opponent. BNW exposes no disband reason.
local function prekill(owner,uid,kind,x,y,delay,source)
    if not tracking() then return end
    removed=nil
    local victim,killer=major(owner),major(source)
    if not victim or not killer or owner==source then return end
    local key="loss:"..owner..":"..uid
    if seen[key] or not Teams[victim:GetTeam()]:IsAtWar(killer:GetTeam()) then return end
    local u=victim:GetUnitByID(uid)
    if not u or u:GetUnitType()~=kind or u:IsDelayedDeath() or not u:IsDead() then return end
    if not (u:IsCombatUnit() or u:IsCanAttackRanged() or (u:NukeDamageLevel() or -1)>=0) then return end
    local info=GameInfo.Units[kind]
    if not info then return end
    local cost=(info.Cost or 0)>0 and victim:GetUnitProductionNeeded(kind) or 0
    seen[key]=true
    adjust(source,owner,cost,1)
    local original=u:GetOriginalOwner()
    if original and original>=0 and original~=source and x and x>=0 and y and y>=0 then
        pending[owner]=pending[owner] or {}
        pending[owner][uid]={source=source,owner=owner,original=original,kind=kind,x=x,y=y,cost=cost,turn=turn}
    end
end

local function payment(owner,city,kind,item,amount,faith)
    if not amount or amount<=0 then return end
    local p=record(owner)
    local account=faith and "faithSpent" or "goldSpent"
    p[account]=p[account]+amount
    if kind=="upgrade" then p.upgrades,p.upgradeGold=p.upgrades+1,p.upgradeGold+amount end
    p.purchases[#p.purchases+1]={turn=turn,event=faith and "faith" or "gold",
        amount=amount,kind=kind,item=item,city=city,label=""}
end

-- DoUpgrade debits the treasury, creates the new unit, then calls this
-- hook before converting the old unit. The old unit still owns its discount.
local function upgraded(owner,oldID,newID,goody)
    if not tracking() or goody~=false then return end
    local p=major(owner)
    if not p then return end
    local key="upgrade:"..owner..":"..oldID
    if seen[key] then return end
    local old,new=p:GetUnitByID(oldID),p:GetUnitByID(newID)
    if not old or not new then return end
    local kind=new:GetUnitType()
    local price=old:UpgradePrice(kind)
    seen[key]=true
    payment(owner,-1,"upgrade",kind,price,false)
end

-- Only explicit purchase flags count. The faith hook runs before the
-- next great-person cost is incremented. Stock price getters are available
-- for these purchases, not for unrelated treasury transactions.
local function purchased(kind)
    return function(owner,cid,item,gold,faith)
        if not tracking() or (gold~=true and faith~=true) then return end
        local p=major(owner)
        local city=p and p:GetCityByID(cid)
        if not city then return end
        local amount
        if kind=="unit" then
            local u=p:GetUnitByID(item)
            if not u then return end
            item=u:GetUnitType()
            if faith then
                amount=city:GetUnitFaithPurchaseCost(item,true)
            else
                -- A modded per-instance surcharge may have changed after creation.
                local info=GameInfo.Units[item]
                local class=info and info.Class and GameInfo.UnitClasses[info.Class]
                if class and (class.InstanceCostModifier or 0)~=0 then return end
                amount=city:GetUnitPurchaseCost(item)
            end
        elseif kind=="building" then
            if faith then amount=city:GetBuildingFaithPurchaseCost(item)
            else amount=city:GetBuildingPurchaseCost(item) end
        elseif gold then amount=city:GetProjectPurchaseCost(item) end
        payment(owner,cid,kind,item,amount,faith)
    end
end

local function listen(name,fn)
    if native() then return false end
    local event=GameEvents and GameEvents[name]
    if not event or not event.Add then return false end
    event.Add(fn)
    return true
end
local combat=listen("UnitPrekill",prekill)
if combat then listen("UnitSetXY",unitMoved) end
local upgrades=listen("UnitUpgraded",upgraded)
local trained=listen("CityTrained",purchased("unit"))
local constructed=listen("CityConstructed",purchased("building"))
listen("CityCreated",purchased("project"))

-- CvPlayerReligions::GetCostNextProphet is public through the Lua threshold.
-- Invert its strictly increasing stock sequence, with integer truncation
-- after each modifier. Reject nonmatching or ambiguous custom rules.
local function prophets(p)
    local player=Players[p.id]
    local base,delta=GameDefines.RELIGION_MIN_FAITH_FIRST_PROPHET,GameDefines.RELIGION_FAITH_DELTA_NEXT_PROPHET
    if not (base and delta and base>0 and delta>0 and player.GetMinimumFaithNextGreatProphet) then return end
    local target=player:GetMinimumFaithNextGreatProphet()
    local speed=GameInfo.GameSpeeds[Game.GetGameSpeedType()]
    if not target or target<=0 or not speed or not speed.TrainPercent or speed.TrainPercent<=0 then return end
    local mod,handicap=100,100
    for _,id in ipairs(p.beliefs) do
        local belief=GameInfo.Beliefs[id]
        if not belief then return end
        mod=mod+(belief.ProphetCostModifier or 0)
    end
    if not player:IsHuman() and not Teams[player:GetTeam()]:IsHuman() then
        local info=GameInfo.HandicapInfos[Game.GetHandicapType()]
        handicap=info and info.AITrainPercent
    end
    if mod<=0 or not handicap or handicap<=0 then return end
    local function threshold(n)
        local cost=base+delta*n*(n+1)/2
        cost=math.floor(cost*mod/100)
        cost=math.floor(cost*speed.TrainPercent/100)
        return math.floor(cost*handicap/100)
    end
    local n=0
    while threshold(n)<target do n=n+1 end
    if threshold(n)==target and threshold(n+1)>target then return n end
end

function CHMObserverEvents.apply(data)
    if not data or not data.limited or not tracking() then return end
    data.since,data.startTurn=since,since
    data.combat,data.upgrades,data.purchases=combat,upgrades,trained and constructed
    data.prophets=true
    for _,p in ipairs(data.players) do
        local r=record(p.id)
        p.kills,p.lost,p.destroyed,p.losses=r.kills,r.lost,r.destroyed,r.losses
        p.goldSpent,p.faithSpent,p.upgrades,p.upgradeGold=r.goldSpent,r.faithSpent,r.upgrades,r.upgradeGold
        p.purchases,p.opponents={},{}
        for _,buy in ipairs(r.purchases) do p.purchases[#p.purchases+1]=buy end
        for _,other in ipairs(data.players) do
            local entry=r.against[other.id]
            if entry then
                local copy={}
                for key,value in pairs(entry) do copy[key]=value end
                p.opponents[#p.opponents+1]=copy
            end
        end
        p.prophets=prophets(p)
        if p.prophets==nil then data.prophets=false end
    end
end
