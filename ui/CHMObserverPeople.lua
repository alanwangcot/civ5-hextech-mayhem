-- The game's birth counters drive costs. They omit some free people and
-- do not identify all nine classes per civilization. Count actual units
-- instead, whether the host uses BNW, the observer core or CHM.
CHMObserverPeople={}
local seat,turn,since,records

-- IDs include the generation of a recycled unit slot. The first UnitSetXY
-- arrives before BNW sets the creation turn or the original owner of a gift.
local function record(owner,unit)
    local r=records[owner]
    local id=unit:GetID()
    if r and r.seen[id] then return r.seen[id] end
    if not unit:IsGreatPerson() then return end
    local class=GameInfo.Units[unit:GetUnitType()].Class
    if not r then
        r={seen={},totals={}}
        records[owner]=r
    end
    r.seen[id]=class
    r.totals[class]=(r.totals[class] or 0)+1
    return class
end

local function roster(owner)
    local player=Players[owner]
    local live={}
    if player and player:IsAlive() and not player:IsObserver() then
        for unit in player:Units() do
            if not unit:IsDelayedDeath() and not unit:IsDead() then
                local class=record(owner,unit)
                if class then live[class]=(live[class] or 0)+1 end
            end
        end
    end
    return live
end

-- Seed the roster when the observer joins, not when they first open the
-- overlay. Previously expended people are unknowable when joining late.
function CHMObserverPeople.sync()
    if not CHMObserverData.available() then
        seat,turn,since,records=nil,nil,nil,nil
        return false
    end
    local active,now=Game.GetActivePlayer(),Game.GetGameTurn()
    if active~=seat or now<turn then
        seat,records=active,{}
        since=Game.GetElapsedGameTurns()>0 and now or nil
        for owner=0,GameDefines.MAX_MAJOR_CIVS-1 do roster(owner) end
    end
    turn=now
    return true
end

-- A player can receive and spend a person between consecutive HUD updates.
-- BNW also calls UnitSetXY on every move and on removal (off-map).
local function placed(owner,id,x,y)
    if owner<0 or owner>=GameDefines.MAX_MAJOR_CIVS or x<0 or y<0 then return end
    if not CHMObserverPeople.sync() then return end
    local player=Players[owner]
    if not player or player:IsObserver() then return end
    local unit=player:GetUnitByID(id)
    if unit then record(owner,unit) end
end

if GameEvents and GameEvents.UnitSetXY then GameEvents.UnitSetXY.Add(placed) end

function CHMObserverPeople.apply(data)
    if not data or not CHMObserverPeople.sync() then return end
    data.peopleStartTurn=since
    for _,p in ipairs(data.players) do
        local live=roster(p.id)
        local r=records[p.id]
        p.people={}
        if r then
            for class,total in pairs(r.totals) do
                p.people[class]={acquired=total,current=live[class] or 0}
            end
        end
    end
end
