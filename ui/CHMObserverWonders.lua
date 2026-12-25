-- World wonder announcements belong to the observer seat, independent of
-- the camera and the broadcast overlay. Keep only numbers and text between
-- samples, never city handles across transfers.
CHMObserverWonders={}
local seat,turn,unbuilt,buildings,work,walls,wallID
local queue={}

function CHMObserverWonders.clear()
    queue={}
end

local function major(id)
    if id<0 or id>=GameDefines.MAX_MAJOR_CIVS then return end
    local p=Players[id]
    if p and not p:IsObserver() then return p end
end

-- BNW's GetBuildingProductionTime counts idle turns for decay, not work.
-- Count turns with a real increase. Repeated samples, overflow and a rush
-- on the same turn share one entry. Switching production preserves progress.
local function invest(project)
    if project.lastTurn==turn then return end
    project.firstTurn=project.firstTurn or turn
    project.lastTurn=turn
    project.count=project.count+1
end

local function observe(owner,city,building,hammers,baseline)
    local projects=work[owner]
    local id=city:GetID()
    local byCity=projects[id]
    if not byCity then byCity={};projects[id]=byCity end
    local project=byCity[building]
    if not project then
        project={count=0,hammers=0,partial=baseline}
        byCity[building]=project
    end
    if not baseline and hammers>project.hammers then invest(project) end
    project.hammers=hammers
end

local function production(owner,city,baseline)
    local current=city:GetProductionBuilding()
    if unbuilt[buildings[current]] then
        local hammers=city:GetProductionTimes100()
        if hammers>0 then observe(owner,city,current,hammers,baseline) end
    end
    if baseline and Game.GetElapsedGameTurns()>0 then
        -- Joining mid-game can also find unfinished projects off the queue.
        for id,class in pairs(buildings) do
            if id~=current and unbuilt[class] then
                local hammers=city:GetBuildingProduction(id)
                if hammers>0 then observe(owner,city,id,100*hammers,true) end
            end
        end
    end
end

local function complete(owner,city,building,constructed,freeCopy,gold,faith)
    if not major(owner) then return end
    local cid=city:GetID()
    local event={owner=owner,city=city:GetName(),cityID=cid,x=city:GetX(),y=city:GetY(),
        building=building,turn=turn,elapsed=Game.GetElapsedGameTurns(),constructed=constructed,
        freeCopy=freeCopy,gold=gold,faith=faith,observedTurns=0}
    if constructed then
        if not gold and not faith then
            local projects=work[owner][cid]
            local project=projects and projects[building] or {count=0}
            -- An engineer can fill the order immediately but leave it in
            -- the queue until doProduction resolves it on the next turn.
            if not project.hammers or project.hammers<city:GetBuildingProductionNeeded(building)*100 then
                invest(project)
            end
            event.observedTurns=project.count
            event.firstTurn,event.lastTurn=project.firstTurn,project.lastTurn
            if not project.partial then
                event.turns=project.count
                event.pausedTurns=project.lastTurn-project.firstTurn+1-project.count
            end
        end
        if CHMObserverWonderSource then CHMObserverWonderSource.constructed(event) end
    elseif not freeCopy and event.elapsed>0 then
        -- A direct grant just before rollover can first be seen on the next
        -- HUD tick. Real buildings store the calendar year of construction.
        local year=city:GetBuildingOriginalTime(building)
        if year~=Game.GetTurnYear(turn) and year==Game.GetTurnYear(turn-1) then
            event.turn,event.elapsed=turn-1,event.elapsed-1
        end
    end
    queue[#queue+1]=event
end

-- P32 gives a free Great Wall without changing the world's real class
-- count. Its plot and founding turn survive captures, unlike a city ID.
local function wall(owner,city,baseline)
    if not wallID or city:GetNumFreeBuilding(wallID)==0 then return end
    local key=city:GetX().."/"..city:GetY().."/"..city:GetGameTurnFounded()
    if walls[key] then return end
    walls[key]=true
    if not baseline then complete(owner,city,wallID,false,true) end
end

function CHMObserverWonders.sync()
    local id=CHMObserverData.available() and Game.GetActivePlayer() or nil
    local now=id and Game.GetGameTurn()
    if seat==id and (not id or now>=turn) then
        turn=now
        return id~=nil
    end
    seat,turn=id,now
    queue,unbuilt,buildings,work,walls={},{},{},{},{}
    if CHMObserverWonderSource then CHMObserverWonderSource.reset() end
    if not seat then return false end
    local classes={}
    for class in GameInfo.BuildingClasses() do
        if class.MaxGlobalInstances>0 and Game.GetBuildingClassCreatedCount(class.ID)==0 then
            classes[class.Type]=class.ID
            unbuilt[class.ID]=true
        end
    end
    for b in GameInfo.Buildings() do buildings[b.ID]=classes[b.BuildingClass] end
    local wallInfo=GameInfo.Buildings.BUILDING_GREAT_WALL
    wallID=wallInfo and wallInfo.ID
    for owner=0,GameDefines.MAX_MAJOR_CIVS-1 do
        work[owner]={}
        local p=major(owner)
        if p and p:IsAlive() then
            for city in p:Cities() do
                production(owner,city,true)
                wall(owner,city,true)
            end
        end
    end
    if CHMObserverWonderSource then CHMObserverWonderSource.sample() end
    return true
end

-- Multiplayer BNW dispatches PlayerDoTurn after the player's cities finish
-- production. Sample before a player can switch orders or a fast turn ends.
local function worked(owner)
    if not CHMObserverWonders.sync() then return end
    local p=major(owner)
    if p and p:IsAlive() then
        for city in p:Cities() do production(owner,city,false) end
    end
end

-- CityConstructed follows CreateBuilding and precedes the hammer reset.
-- Read the original builder and any synchronous rush evidence immediately.
local function constructed(owner,cid,building,gold,faith)
    if not CHMObserverWonders.sync() then return end
    local class=buildings[building]
    if not unbuilt[class] then return end
    local p=major(owner)
    local city=p and p:GetCityByID(cid)
    if not city or city:GetNumRealBuilding(building)==0 or city:GetBuildingOriginalOwner(building)~=owner then return end
    unbuilt[class]=nil
    complete(owner,city,building,true,false,gold,faith)
end

if GameEvents and GameEvents.PlayerDoTurn then GameEvents.PlayerDoTurn.Add(worked) end
if GameEvents and GameEvents.CityConstructed then GameEvents.CityConstructed.Add(constructed) end
if GameEvents and GameEvents.UnitPrekill then
    -- CvUnit::hurry applies production before spending the engineer. A
    -- last-second rush can otherwise be missed between two HUD samples.
    GameEvents.UnitPrekill.Add(function(owner,uid,kind)
        local info=seat and GameInfo.Units[kind]
        if info and info.Class=="UNITCLASS_ENGINEER" then worked(owner) end
    end)
end

function CHMObserverWonders.update(visible)
    if not CHMObserverWonders.sync() then return end
    -- P42 calls CreateBuilding directly, bypassing CityConstructed. Only
    -- newly exhausted world classes need a search. Old conquests never do.
    local pending={}
    for class in pairs(unbuilt) do
        if Game.GetBuildingClassCreatedCount(class)>0 then
            unbuilt[class]=nil
            for id,c in pairs(buildings) do
                if c==class then pending[#pending+1]=id end
            end
        end
    end
    for owner=0,GameDefines.MAX_MAJOR_CIVS-1 do
        local p=major(owner)
        if p and p:IsAlive() then
            for city in p:Cities() do
                production(owner,city,false)
                wall(owner,city,false)
                for i=#pending,1,-1 do
                    local id=pending[i]
                    if city:GetNumRealBuilding(id)>0 then
                        complete(city:GetBuildingOriginalOwner(id),city,id,false,false)
                        table.remove(pending,i)
                    end
                end
            end
        end
    end
    if CHMObserverWonderSource then CHMObserverWonderSource.sample() end
    if visible==false then CHMObserverWonders.clear() end
end

function CHMObserverWonders.take()
    if CHMObserverWonders.sync() then return table.remove(queue,1) end
end
