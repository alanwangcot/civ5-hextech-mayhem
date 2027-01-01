-- A dev build can drive a separate browser camera even while the local
-- player is playing. This context has no input handler or visible controls.
if not Game.ChmWorldFrame then return end
include("CHMWebDirector")
include("CHMWebData")
include("CHMWebPeople")
include("CHMWebWonderSource")
include("CHMWebWonders")
include("CHMWebDiplomacy")
include("CHMWebAlerts")

-- These are isolated copies of the HUD readers. The in-game observer's
-- seat check is unchanged. No web shot calls LookAt or changes visibility.
local function ready()
    return Game.IsFinalInitialized() and Game.GetActivePlayer()>=0 and Map.GetNumPlots()>0
end
CHMObserverData.available=ready
local director=CHMDirector.new()
-- A match server spreads one refresh over several short calls, so an order
-- never waits for all of it. Keep no engine handles across a pause.
local pause=ChmPause or function() end
CHMObserverData.pause=pause
local started,turn,age,synced,elapsed,clock=false,nil,0,false,0,0
local nextRoster,nextNews=0,0
local tiles,cursor,units,cities={},0,{},{}
local cards,cityList,groups
local sight
local news,hits={},{}

-- Object keys are fixed field names. Values may include user names, city
-- names, tabs and embedded line breaks. Empty collections always mean [].
local function escape(c)
    return string.format("\\u%04x",string.byte(c))
end
local function json(v)
    if type(v)=="string" then return '"'..v:gsub('[%z\1-\31"\\]',escape)..'"' end
    if type(v)~="table" then return tostring(v) end
    local parts={}
    if v[1]~=nil or next(v)==nil then
        for i,value in ipairs(v) do parts[i]=json(value) end
        return "["..table.concat(parts,",").."]"
    end
    for key,value in pairs(v) do parts[#parts+1]='"'..key..'":'..json(value) end
    return "{"..table.concat(parts,",").."}"
end

local function color(c)
    return string.format("#%02x%02x%02x",math.floor(c.x*255+0.5),math.floor(c.y*255+0.5),math.floor(c.z*255+0.5))
end

local function assign(majors)
    -- Use the broadcast's default physical split. No provisional sides
    -- until all first capitals have been founded.
    for _,p in ipairs(majors) do if p.capitalX<0 then return end end
    local order={}
    for i,p in ipairs(majors) do order[i]=p end
    table.sort(order,function(a,b)
        if a.capitalX==b.capitalX then return a.id<b.id end
        return a.capitalX<b.capitalX
    end)
    groups={}
    for i,p in ipairs(order) do groups[p.id]=i<=math.ceil(#order/2) and 1 or 2 end
end

local function opponents(a,b)
    if Teams[Players[a]:GetTeam()]:IsAtWar(Players[b]:GetTeam()) then return true end
    return groups and groups[a] and groups[b] and groups[a]~=groups[b]
end

local function roster(now)
    local all,majors,owned,minors={},{},{},{}
    -- MAX_CIV_PLAYERS is also the barbarians' slot.
    for id=0,GameDefines.MAX_CIV_PLAYERS do
        local player=Players[id]
        if player and player:IsEverAlive() and not player:IsObserver() then
            local barbarian=id==GameDefines.MAX_CIV_PLAYERS
            local minor=id>=GameDefines.MAX_MAJOR_CIVS
            local primary,secondary="#ffffff","#542020"
            if not barbarian then
                local a,b=player:GetPlayerColors()
                primary,secondary=color(a),color(b)
            end
            local nick=player:GetNickName()
            local p={id=id,civ=player:GetCivilizationType(),team=player:GetTeam(),
                name=nick and nick~="" and nick or (minor and player:GetCivilizationShortDescription() or player:GetName()),
                minor=minor,barbarian=barbarian,alive=player:IsAlive(),color=primary,secondary=secondary,capitalX=-1}
            if not minor then
                -- The native reader suppresses treasury cache writes when
                -- calculating the science used by the P65 culture modifier.
                p.science,p.capitalX,p.ruins=Game.ChmWorldStats(id)
                majors[#majors+1]=p
                p.augments={}
                owned[id]=p.augments
            elseif not barbarian then
                minors[id]=p
            end
            all[#all+1]=p
            pause()
        end
    end
    for _,state in ipairs(CHMObserverData.cityStates(majors)) do
        local p=minors[state.id]
        p.wars,p.quests=state.wars,state.quests
    end
    if not groups then assign(majors) end
    -- A plain Brave New World match has no cards to list.
    for _,e in ipairs(Game.ChmGetHistory and Game.ChmGetHistory() or {}) do
        local list=owned[e.player]
        if list and (e.action=="pick" or e.action=="auto" or e.action=="bonus") then
            list[#list+1]=e.card
        end
    end
    local data={players=majors,turn=now}
    CHMObserverData.enrichBroadcast(data)
    CHMObserverPeople.apply(data)
    for _,p in ipairs(majors) do
        p.currentCulture,p.culture,p.totalCulture=p.culture,p.totalCulture,nil
        p.science,p.warStates=nil,nil -- The map lists war opponents on each minor.
        p.policies={}
        for i,b in ipairs(p.branches) do
            p.policies[i]={id=GameInfo.PolicyBranchTypes[b.type].ID,count=b.count}
        end
        p.branches=nil
        local people={}
        for class,stat in pairs(p.people) do
            people[#people+1]={class=GameInfo.UnitClasses[class].ID,total=stat.acquired,held=stat.current}
        end
        table.sort(people,function(a,b) return a.class<b.class end)
        p.people=people
        for _,e in ipairs(Game.ChmGetDevGrants and Game.ChmGetDevGrants(p.id) or {}) do p.augments[#p.augments+1]=e.card end
    end
    return json(all),data.peopleStartTurn
end

-- Each tick scans one strip, matching the minimap's three-second sweep.
-- Don't build strings or allocate records for unchanged plots.
local function tile(i)
    local plot=Map.GetPlotByIndex(i)
    local owner=plot:GetOwner()
    if started then director:observe(plot,i,owner,opponents) end
    local terrain,kind,feature=plot:GetTerrainType(),plot:GetPlotType(),plot:GetFeatureType()
    local resource,improvement,route=plot:GetResourceType(),plot:GetImprovementType(),plot:GetRouteType()
    local rivers=(plot:IsWOfRiver() and 1 or 0)+(plot:IsNWOfRiver() and 2 or 0)+(plot:IsNEOfRiver() and 4 or 0)
    local pillaged,routePillaged=plot:IsImprovementPillaged(),plot:IsRoutePillaged()
    local f,p,g,s,c,r=plot:GetYield(0),plot:GetYield(1),plot:GetYield(2),plot:GetYield(3),plot:GetYield(4),plot:GetYield(5)
    local old=tiles[i]
    if old and old.owner==owner and old.terrain==terrain and old.kind==kind and old.feature==feature
        and old.resource==resource and old.improvement==improvement and old.route==route and old.rivers==rivers
        and old.pillaged==pillaged and old.routePillaged==routePillaged and old.yields[1]==f and old.yields[2]==p
        and old.yields[3]==g and old.yields[4]==s and old.yields[5]==c and old.yields[6]==r then return end
    local record={i=i,terrain=terrain,kind=kind,feature=feature,resource=resource,improvement=improvement,route=route,
        owner=owner,rivers=rivers,pillaged=pillaged,routePillaged=routePillaged,yields={f,p,g,s,c,r}}
    tiles[i]=record
    return record
end

local function terrain(delta)
    local n=Map.GetNumPlots()
    local last=started and math.min(n,cursor+math.ceil(n*delta/3)) or n
    local changed={}
    for i=cursor,last-1 do
        local t=tile(i)
        if t then changed[#changed+1]=json(t) end
        if i%32==31 then pause() end
    end
    cursor=last%n
    return #changed>0 and "["..table.concat(changed,",").."]"
end

-- Pressure scans other cities in the BNW core. Refresh it with the roster,
-- not on every unit movement. Only founded religions have a belief list.
local function religions(city,player)
    local list={}
    for religion in GameInfo.Religions() do
        local id=religion.ID
        local followers=city:GetNumFollowers(id)
        local pressure=city:GetPressurePerTurn(id)
        local holy=city:IsHolyCityForReligion(id)
        if followers>0 or pressure>0 or holy then
            local faith={id=id,followers=followers,holy=holy,
                pressure=math.floor(pressure/GameDefines.RELIGION_MISSIONARY_PRESSURE_MULTIPLIER)}
            if id==0 then
                local belief=player:GetBeliefInPantheon()
                faith.beliefs=belief>=0 and {belief} or {}
            else
                faith.beliefs=followers>0 and Game.GetBeliefsInReligion(id) or {}
                local name=Game.GetReligionName(id)
                if name~=religion.Description then faith.name=name end
            end
            list[#list+1]=faith
        end
    end
    return list
end

local function settlements(refresh)
    local nextCities,rows={},{}
    for owner=0,GameDefines.MAX_CIV_PLAYERS do
        local player=Players[owner]
        if player and player:IsAlive() and not player:IsObserver() then
            for c in player:Cities() do
                local id,maxHp=c:GetID(),c:GetMaxHitPoints()
                local row={id=id,owner=owner,x=c:GetX(),y=c:GetY(),name=c:GetName(),nameKey=c:GetNameKey(),
                    population=c:GetPopulation(),capital=c:IsCapital(),hp=maxHp-c:GetDamage(),maxHp=maxHp,
                    strength=math.floor(c:GetStrengthValue()/100)}
                CHMObserverData.cityProgress(c,row)
                if row.cost>0 then
                    local rate=c:GetCurrentProductionDifferenceTimes100(false,false)
                    row.productionTurns=rate>0 and c:GetProductionTurnsLeft() or 0
                    row.productionBonus=(c:GetCurrentProductionDifferenceTimes100(false,true)-rate)/100
                end
                local key=owner.."/"..id
                local old=cities[key]
                row.majority=c:GetReligiousMajority()
                if refresh or not old or row.majority~=old.majority or row.population~=old.population then
                    row.religions=religions(c,player)
                else
                    row.religions=old.religions
                end
                rows[#rows+1]=json(row)
                nextCities[key]=row
            end
            pause()
        end
    end
    cities=nextCities
    return "["..table.concat(rows,",").."]"
end

-- Units are keyed by owner and the full generation-bearing engine ID.
-- A change of owner naturally becomes a removal and a new record.
local function formations()
    local nextUnits,changes,removed={},{},{}
    for owner=0,GameDefines.MAX_CIV_PLAYERS do
        local player=Players[owner]
        if player and player:IsAlive() and not player:IsObserver() then
            for u in player:Units() do
                if not u:IsDelayedDeath() and not u:IsDead() then
                    local air=u:GetDomainType()==DomainTypes.DOMAIN_AIR
                    local transport=u:IsCargo() and u:GetTransportUnit()
                    local plot=u:GetPlot()
                    if plot and (not transport or air) then
                        -- A carrier can share a city tile. Track rebasing even when the plot stays the same.
                        local carrier=transport and (transport:GetOwner().."/"..transport:GetID()) or nil
                        local id,x,y=u:GetID(),plot:GetX(),plot:GetY()
                        local key=owner.."/"..id
                        local row=units[key]
                        local maxHp,kind=u:GetMaxHitPoints(),u:GetUnitType()
                        local hp,embarked=maxHp-u:GetDamage(),u:IsEmbarked()
                        if not row or row.x~=x or row.y~=y or row.hp~=hp or row.maxHp~=maxHp
                            or row.type~=kind or row.embarked~=embarked or row.carrier~=carrier then
                            row={id=id,owner=owner,x=x,y=y,type=kind,hp=hp,maxHp=maxHp,embarked=embarked,
                                air=air or nil,carrier=carrier,civilian=not (u:IsCombatUnit() or u:IsCanAttackRanged())}
                            changes[#changes+1]=row
                        end
                        nextUnits[key]=row
                    end
                end
            end
        end
    end
    for key,row in pairs(units) do
        if not nextUnits[key] then removed[#removed+1]={owner=row.owner,id=row.id} end
    end
    units=nextUnits
    return changes,removed
end

local function announce(event)
    event.turn=event.turn or Game.GetGameTurn()
    news[#news+1]=event
end
CHMObserverAlerts.listen(function() return started and ready() end,function(event)
    event.kind="augment"
    announce(event)
end)

local function notices()
    while true do
        local event=CHMObserverDiplomacy.take()
        if not event then break end
        announce(event)
    end
    while true do
        local e=CHMObserverWonders.take()
        if not e then break end
        announce({kind="wonder",turn=e.turn,owner=e.owner,building=e.building,city=e.city,
            turns=e.turns or e.observedTurns,partial=not e.turns,
            card=CHMObserverWonderSource.card(e)})
    end
end

-- The engine sends a replay of existing wounds when initializing graphics.
-- Only animate new damage to a piece already on our map. Keep its last tile
-- for lethal hits (the actual unit handle may no longer exist).
local function damageAt(row,city,damage,previous)
    if not row or damage<=previous or damage==row.maxHp-row.hp then return end
    local x,y=row.x,row.y
    if not city then
        local u=Players[row.owner]:GetUnitByID(row.id)
        local plot=u and u:GetPlot()
        if plot then x,y=plot:GetX(),plot:GetY() end
    end
    hits[#hits+1]={x=x,y=y,amount=damage-previous,owner=row.owner,city=city}
end
Events.SerialEventCitySetDamage.Add(function(owner,id,damage,previous)
    if started then
        director:combatChanged()
        damageAt(cities[owner.."/"..id],true,damage,previous)
    end
end)
Events.SerialEventUnitSetDamage.Add(function(owner,id,damage,previous)
    if started then
        director:unitDamageChanged(owner,id,damage,previous)
        damageAt(units[owner.."/"..id],false,damage,previous)
    end
end)
GameEvents.UnitPrekill.Add(function(...)
    if started then director:unitKilled(...) end
end)
local function cityChanged()
    if started then
        director:combatChanged()
        nextRoster=0
    end
end
Events.SerialEventCityCreated.Add(cityChanged)
Events.SerialEventCityCaptured.Add(cityChanged)
Events.SerialEventCityDestroyed.Add(cityChanged)

-- Keep the same synchronized 15-second opening and pause handling as the HUD.
local function checkTurn()
    local now=Game.GetGameTurn()
    if now~=turn then
        if turn and now<turn then started=false end
        turn,age,synced=now,0,false
    end
end
Events.EndTurnTimerUpdate.Add(function(fraction)
    if not ready() or PreGame.GetGameOption("GAMEOPTION_SIMULTANEOUS_TURNS")~=1 then return end
    local length=getEndTurnTimerLength()
    if length>0 then
        checkTurn()
        age,synced=length*fraction,true
    end
end)

local lastTurn,retry
local function frame(delta)
    checkTurn()
    if not synced and not Game.IsPaused() then age=age+delta end
    synced=false
    local initial=not started
    if initial then
        tiles,cursor,units,cities={},0,{},{}
        cards,cityList,groups=nil,nil,nil
        news,hits,elapsed={},{},0
        director:reset(true)
    else elapsed=elapsed+delta end
    local fields={}
    local function put(key,raw)
        fields[#fields+1]='"'..key..'":'..raw
    end
    if initial then
        local w,h=Map.GetGridSize()
        put("initial","true")
        put("width",w)
        put("height",h)
        put("wrapX",tostring(Map.IsWrapX()))
        put("wrapY",tostring(Map.IsWrapY()))
    end
    if initial or turn~=lastTurn or elapsed>=nextNews then
        CHMObserverWonders.update(not initial)
        CHMObserverDiplomacy.update(true)
        nextNews=elapsed+1
    end
    pause()
    local refresh=initial or turn~=lastTurn or elapsed>=nextRoster
    if refresh then
        nextRoster=elapsed+3
        local now,since=roster(turn)
        if since and initial then put("peopleStartTurn",since) end
        if now~=cards then put("players",now);cards=now end
    end
    pause()
    local plots=terrain(delta)
    if plots then put("plots",plots) end
    local towns=settlements(refresh)
    if towns~=cityList then put("cities",towns);cityList=towns end
    pause()
    -- No pause from here on. Units must match the sight sent with them.
    notices()
    local changes,removed=formations()
    if initial then put("units",json(changes))
    elseif #changes>0 then put("unitChanges",json(changes)) end
    if #removed>0 then put("unitRemoved",json(removed)) end
    if Game.ChmSight then
        -- Only a match server has this. The website uses it to build each
        -- team's view. Tiles are changes, hidden units are the whole list.
        local now=Game.ChmSight(initial)
        if now~=sight then put("sight",now) end
        sight=now
    end
    local plot,reason,owner,item=director:update(delta,age)
    if plot then
        put("shot",json({x=plot:GetX(),y=plot:GetY(),reason=reason,owner=owner,item=item}))
    end
    if #hits>0 then put("hits",json(hits));hits={} end
    if #news>0 then put("news",json(news));news={} end
    if #fields>0 or turn~=lastTurn then
        put("turn",turn)
        put("ms",math.floor(elapsed*1000+0.5))
        started=Game.ChmWorldFrame("{"..table.concat(fields,",").."}",initial)
        if not started then retry=2 end
        lastTurn=turn
    end
end

ContextPtr:SetUpdate(function(delta)
    clock=clock+delta
    if clock<(retry or 0.25) then return end
    retry=nil
    local dt=clock
    clock=0
    if ready() then frame(dt)
    elseif started then
        started,lastTurn,turn=false,nil,nil
        CHMObserverWonders.sync()
        CHMObserverPeople.sync()
        CHMObserverDiplomacy.update(false)
    end
end)
