-- The developer DLL provides a complete snapshot. The standalone observer
-- DLL adds a ledger to BNW's live Lua state. Without either DLL, use local events.
CHMObserverData={}

function CHMObserverData.pause() end

function CHMObserverData.available()
    local id=Game and Game.GetActivePlayer and Game.GetActivePlayer()
    local seat=id and id>=0 and Players and Players[id]
    if not (seat and seat.IsObserver and seat:IsObserver()) then return false end
    if Game.IsFinalInitialized and not Game.IsFinalInitialized() then return false end
    if Game.ChmObserverSnapshot~=nil then return type(Game.ChmObserverSnapshot)=="function" end
    if Game.ChmObserverLedger~=nil and type(Game.ChmObserverLedger)~="function" then return false end
    return (Game.GetGameTurn and Teams and GameDefines and GameDefines.MAX_MAJOR_CIVS
        and YieldTypes and YieldTypes.YIELD_FOOD and GameInfo and GameInfo.Technologies
        and GameInfo.Specialists and GameInfo.UnitClasses and GameInfo.Units) and true or false
end

-- Cache only database definitions. Player objects and all game state are read
-- afresh on each call, including after a city capture or a change of seat.
local definitions
local modifiers={
    UNITCLASS_SCIENTIST="Scientist",UNITCLASS_ENGINEER="Engineer",UNITCLASS_MERCHANT="Merchant",
    UNITCLASS_WRITER="Writer",UNITCLASS_ARTIST="Artist",UNITCLASS_MUSICIAN="Musician",
}
local function catalog()
    if definitions then return definitions end
    local d={techs={},specialists={},woundPolicies={},woundTraits={},sciencePolicies={}}
    for t in GameInfo.Technologies() do d.techs[#d.techs+1]=t.ID end
    local byType,byClass={},{}
    for s in GameInfo.Specialists() do
        local key=s.GreatPeopleUnitClass
        local class=key and GameInfo.UnitClasses[key]
        local unit=class and class.DefaultUnit and GameInfo.Units[class.DefaultUnit]
        if unit then
            local def={id=s.ID,class=class.ID,base=s.GreatPeopleRateChange or 0,
                unit=unit.ID,overrides={},buildings={},modifier=modifiers[key]}
            byType[s.Type],byClass[key]=def,def
            d.specialists[#d.specialists+1]=def
        end
    end
    for b in GameInfo.Buildings() do
        local s=byType[b.SpecialistType]
        if s and (b.GreatPeopleRateChange or 0)~=0 then
            s.buildings[#s.buildings+1]={id=b.ID,rate=b.GreatPeopleRateChange}
        end
    end
    for row in GameInfo.Civilization_UnitClassOverrides() do
        local s=byClass[row.UnitClassType]
        if s then
            local unit=row.UnitType and GameInfo.Units[row.UnitType]
            s.overrides[row.CivilizationType]=unit and unit.ID or -1
        end
    end
    for row in GameInfo.Policies() do
        if row.MinorScienceAllies==true or row.MinorScienceAllies==1 then
            d.sciencePolicies[#d.sciencePolicies+1]=row.ID
        end
        if (row.WoundedUnitDamageMod or 0)~=0 then
            d.woundPolicies[row.ID]=row.WoundedUnitDamageMod
        end
    end
    for row in GameInfo.Leader_Traits() do
        local trait=GameInfo.Traits[row.TraitType]
        if trait and (trait.FightWellDamaged==true or trait.FightWellDamaged==1) then
            d.woundTraits[row.LeaderType]=true
        end
    end
    definitions=d
    return d
end

local function production(city)
    if city:IsProductionUnit() then return "unit",city:GetProductionUnit() end
    if city:IsProductionBuilding() then return "building",city:GetProductionBuilding() end
    if city:IsProductionProject() then return "project",city:GetProductionProject() end
    if city:IsProductionProcess() then return "process",city:GetProductionProcess() end
    if city:IsProductionSpecialist() then return "specialist",city:GetProductionSpecialist() end
    return "idle",-1
end

function CHMObserverData.cityProgress(c,row)
    row.surplus=c:FoodDifferenceTimes100(false)/100
    row.foodStored=c:GetFoodTimes100()/100
    row.foodNeeded=c:GrowthThreshold()
    row.growthTurns=row.surplus>0 and not c:IsForcedAvoidGrowth() and c:GetFoodTurnsLeft() or -1
    local kind,item=production(c)
    row.kind,row.item=kind,item
    row.progress=c:GetProductionTimes100()/100
    row.cost=item>=0 and kind~="process" and c:GetProductionNeeded() or 0
    return row
end

local function cityState(c)
    return CHMObserverData.cityProgress(c,{id=c:GetID(),name=c:GetName(),capital=c:IsCapital(),population=c:GetPopulation(),
        food=c:GetYieldRateTimes100(YieldTypes.YIELD_FOOD,false)/100,
        production=c:GetCurrentProductionDifferenceTimes100(false,false)/100})
end

-- Match CvCityCitizens::DoSpecialists. Policy and league modifiers are
-- included in the player's rates already. Use the actual civ unit override.
local function greatPeople(p,player,city,d)
    local civ=GameInfo.Civilizations[p.civ]
    for _,s in ipairs(d.specialists) do
        local unit=(civ and s.overrides[civ.Type]) or s.unit
        local points=city:GetSpecialistGreatPersonProgressTimes100(s.id)
        local base=city:GetSpecialistCount(s.id)*s.base
        for _,b in ipairs(s.buildings) do
            base=base+city:GetNumActiveBuilding(b.id)*b.rate
        end
        if unit>=0 and (points>0 or base>0) then
            local mod=city:GetGreatPeopleRateModifier()+player:GetGreatPeopleRateModifier()
            if s.modifier then
                local classRate=player["GetGreat"..s.modifier.."RateModifier"]
                local golden=player["GetGoldenAgeGreat"..s.modifier.."RateModifier"]
                if classRate then mod=mod+classRate(player) end
                if golden and player:IsGoldenAge() then mod=mod+golden(player) end
            end
            local rate=base*(100+mod)
            local threshold=city:GetSpecialistUpgradeThreshold(s.class)
            local turns=rate>0 and math.ceil(math.max(0,threshold*100-points)/rate) or nil
            p.greatPeople[#p.greatPeople+1]={type=unit,city=city:GetID(),
                points=points/100,rate=rate/100,threshold=threshold,turns=turns}
        end
    end
end

local function army(p,player,d)
    local injury=GameDefines.WOUNDED_DAMAGE_MULTIPLIER or 33
    local leader=GameInfo.Leaders[player:GetLeaderType()]
    if leader and d.woundTraits[leader.Type] then
        injury=injury+(GameDefines.TRAIT_WOUNDED_DAMAGE_MOD or -33)
    end
    for id,modifier in pairs(d.woundPolicies) do
        if player:HasPolicy(id) and not player:IsPolicyBlocked(id) then injury=injury+modifier end
    end
    injury=math.max(0,injury)
    for u in player:Units() do
        if not u:IsDead() and not u:IsDelayedDeath() and u:GetPlot()
            and (u:IsCombatUnit() or u:IsCanAttackRanged() or (u:NukeDamageLevel() or -1)>=0) then
            local id=u:GetUnitType()
            local info=GameInfo.Units[id]
            local max=u:GetMaxHitPoints()
            local scale=math.max(0,max-math.floor(u:GetDamage()*injury/100))/(100*max)
            p.units[#p.units+1]={id=u:GetID(),type=id,hp=u:GetCurrHitPoints(),maxHp=max,
                strength=u:GetMaxAttackStrength(nil,nil,nil)*scale,
                ranged=u:GetMaxRangedCombatStrength(nil,nil,true,true)*scale,
                value=info and (info.Cost or 0)>0 and player:GetUnitProductionNeeded(id) or 0}
        end
    end
end

local function rememberCapital(c,capitals)
    if c:IsOriginalCapital() then capitals[c:GetOriginalOwner()]=c:GetX() end
end

-- The aggregate gold and science getters update two serialized expense
-- caches. Use the individual components of CvTreasury instead. Even the
-- other-player science getter calls the aggregate on allied city-states.
local function rates(player,gold)
    if player:IsAnarchy() then return 0,0 end
    local costs=player:CalculateUnitCost()+player:CalculateUnitSupply()
        +player:GetBuildingGoldMaintenance()+player:GetImprovementGoldMaintenance()
    local income=player:CalculateGrossGoldTimes100()-100*costs
    -- BNW's Lua GetGold exposes whole coins. The ledger supplies hundredths.
    local deficit=math.min(0,math.floor(100*gold+0.5)+income)
    local science=player:GetScienceFromCitiesTimes100(false)+player:GetScienceFromHappinessTimes100()
        +player:GetScienceFromResearchAgreementsTimes100()+deficit
    return income,science
end

local function alliedScience(id,player,d)
    for _,policy in ipairs(d.sciencePolicies) do
        if player:HasPolicy(policy) and not player:IsPolicyBlocked(policy) then
            local bonus=0
            for index=GameDefines.MAX_MAJOR_CIVS,(GameDefines.MAX_CIV_PLAYERS or GameDefines.MAX_MAJOR_CIVS)-1 do
                local minor=Players[index]
                if minor and minor:IsAlive() and minor:IsAllies(id) then
                    local _,research=rates(minor,minor:GetGold())
                    bonus=bonus+math.floor(math.max(0,research)*(GameDefines.MINOR_CIV_SCIENCE_BONUS_MULTIPLIER or 25)/100)
                end
            end
            return bonus
        end
    end
    return 0
end

local function playerState(id,player,team,d,capitals,row)
    local nick=player:GetNickName()
    local gold=row and row.gold or player:GetGold()
    local income,science=rates(player,gold)
    if not player:IsAnarchy() then science=science+alliedScience(id,player,d) end
    local tech=player:GetCurrentResearch() or -1
    local religion=player:GetReligionCreatedByPlayer() or -1
    local p={id=id,civ=player:GetCivilizationType(),alive=player:IsAlive(),
        name=nick and nick~="" and nick or player:GetName(),techs={},research=tech,
        science=math.max(0,science)/100,
        researchProgress=tech>=0 and player:GetResearchProgress(tech) or 0,
        researchCost=tech>=0 and player:GetResearchCost(tech) or 0,
        cities={},units={},greatPeople={},gold=gold,gpt=income/100,
        faith=player:GetFaith(),fpt=player:GetTotalFaithPerTurn(),pantheon=player:GetBeliefInPantheon() or -1,
        religion=religion,religionName="",beliefs={},
        -- Arithmetic placeholders only. The UI hides these when limited=true.
        purchases={},opponents={},goldSpent=0,faithSpent=0,upgrades=0,upgradeGold=0,
        militaryProduction=0,otherProduction=0,damage=0,received=0,destroyed=0,losses=0,
        kills=0,lost=0,deficitLost=0,deficitLosses=0}
    for _,t in ipairs(d.techs) do
        if team:IsHasTech(t) then p.techs[#p.techs+1]=t end
    end
    -- GetBeliefsInReligion dereferences a founded religion. Do not pass
    -- NO_RELIGION or the shared pantheon ID to that binding.
    if religion>0 then
        local title=Game.GetReligionName(religion)
        local record=GameInfo.Religions[religion]
        if title and record and title~=record.Description then p.religionName=title end
        p.beliefs=Game.GetBeliefsInReligion(religion) or {}
    end
    for c in player:Cities() do
        if not row then rememberCapital(c,capitals) end
        local city=cityState(c)
        p.cities[#p.cities+1]=city
        -- BNW exposes the rate for the active order. This is a live split,
        -- not a reconstruction of hammers actually spent on previous turns.
        if not row and city.kind~="idle" and city.production>0 then
            local unit=city.kind=="unit" and GameInfo.Units[city.item]
            if unit and ((unit.Combat or 0)>0 or (unit.RangedCombat or 0)>0 or (unit.NukeDamageLevel or -1)>=0) then
                p.militaryProduction=p.militaryProduction+city.production
            else
                p.otherProduction=p.otherProduction+city.production
            end
        end
        greatPeople(p,player,c,d)
    end
    army(p,player,d)
    return p
end

-- Only merge ledger fields. City, research and army data stay live. Reject
-- partial or stale snapshots instead of presenting missing history as zeros.
local ledgerNumbers={"gold","prophets","capitalX","goldSpent","faithSpent","upgrades","upgradeGold",
    "militaryProduction","otherProduction","damage","received","destroyed","losses","kills","lost",
    "deficitLost","deficitLosses"}

local function stock()
    local turn=Game.GetGameTurn()
    local rows
    local data={turn=turn,startTurn=turn,initial=false,limited=true,currentProduction=true,players={}}
    if Game.ChmObserverLedger~=nil then
        local ledger=Game.ChmObserverLedger()
        if type(ledger)~="table" or not ledger.ledger or ledger.turn~=turn
            or type(ledger.startTurn)~="number" or ledger.startTurn<0 or ledger.startTurn>turn
            or type(ledger.players)~="table" then return nil end
        rows={}
        for _,row in ipairs(ledger.players) do
            if type(row)~="table" or type(row.id)~="number" or rows[row.id]
                or type(row.purchases)~="table" or type(row.opponents)~="table" then return nil end
            for _,key in ipairs(ledgerNumbers) do
                if type(row[key])~="number" then return nil end
            end
            rows[row.id]=row
        end
        data.ledger,data.startTurn=true,ledger.startTurn
        data.limited,data.currentProduction=false,false
    end
    local capitals,d={},catalog()
    for id=0,GameDefines.MAX_MAJOR_CIVS-1 do
        local player=Players[id]
        if player and player:IsEverAlive() and not player:IsObserver()
            and (player:GetCivilizationType() or -1)>=0 then
            local teamID=player:GetTeam() or -1
            local team=teamID>=0 and Teams[teamID]
            if team then
                local row=rows and rows[id]
                if rows and not row then return nil end
                local p=playerState(id,player,team,d,capitals,row)
                if row then
                    for _,key in ipairs(ledgerNumbers) do p[key]=row[key] end
                    p.ruins=row.ruins
                    p.purchases,p.opponents=row.purchases,row.opponents
                    rows[id]=nil
                end
                data.players[#data.players+1]=p
            end
        end
    end
    if rows then
        if next(rows) or Game.GetGameTurn()~=turn then return nil end
        return data
    end
    -- A city-state can hold a major capital. Never substitute a replacement
    -- capital or the starting settler's location for a city yet to be founded.
    for id=GameDefines.MAX_MAJOR_CIVS,(GameDefines.MAX_CIV_PLAYERS or GameDefines.MAX_MAJOR_CIVS)-1 do
        local minor=Players[id]
        if minor and minor:IsAlive() then
            for c in minor:Cities() do rememberCapital(c,capitals) end
        end
    end
    for _,p in ipairs(data.players) do p.capitalX=capitals[p.id] or -1 end
    return data
end

-- Keep the engine's policy screen order. BNW's GetPolicyBranchChosen
-- array is not an adoption log. GetNumPoliciesInBranch counts the five
-- branch policies (or ideology tenets), excluding the opener and finisher.
local branches
local function socialPolicies(player)
    if not branches then
        branches={}
        for row in GameInfo.PolicyBranchTypes() do
            branches[#branches+1]={id=row.ID,type=row.Type,description=row.Description}
        end
        table.sort(branches,function(a,b) return a.id<b.id end)
    end
    local owned={}
    for _,b in ipairs(branches) do
        if player:IsPolicyBranchUnlocked(b.id) then
            owned[#owned+1]={type=b.type,description=b.description,count=player:GetNumPoliciesInBranch(b.id)}
        end
    end
    return owned
end

-- P65's culture getter calls GetScienceTimes100 outside the native
-- spectator read guard, which writes the treasury expense caches. Only
-- for its holders, use the same component sum and already-sampled science.
local p65,g73,g154,s63=665,473,554,263
local function cultureCards(players)
    local byPlayer={}
    if not Game.ChmGetHistory then return byPlayer end
    local function record(e)
        if e.card==p65 or e.card==g73 or e.card==g154 or e.card==s63 then
            local cards=byPlayer[e.player] or {}
            cards[e.card]=e.turn
            byPlayer[e.player]=cards
        end
    end
    for _,e in ipairs(Game.ChmGetHistory()) do
        if e.action=="pick" or e.action=="auto" or e.action=="bonus" then record(e) end
    end
    if Game.ChmGetDevGrants then
        for _,p in ipairs(players) do
            for _,e in ipairs(Game.ChmGetDevGrants(p.id)) do record(e) end
        end
    end
    return byPlayer
end

local function cultureRate(p,player,cards)
    if not cards or not cards[p65] then return player:GetTotalJONSCulturePerTurn() end
    if player:IsAnarchy() or Game.IsOption(GameOptionTypes.GAMEOPTION_NO_POLICIES) then return 0 end
    if cards[g73] then
        local elapsed=Game.GetElapsedGameTurns()-cards[g73]
        local speed=GameInfo.GameSpeeds[Game.GetGameSpeedType()].ResearchPercent
        if elapsed>0 and elapsed<=math.floor((15*speed+33)/67) then return 0 end
    end
    local rate=player:GetJONSCulturePerTurnFromCities()+player:GetJONSCulturePerTurnFromExcessHappiness()
        +player:GetJONSCulturePerTurnFromTraits()+player:GetJONSCulturePerTurnForFree()
        +player:GetCulturePerTurnFromMinorCivs()+player:GetCulturePerTurnFromReligion()
        +player:GetCulturePerTurnFromBonusTurns()
    if player:IsGoldenAge() and not player:IsGoldenAgeCultureBonusDisabled() then
        rate=rate+math.floor(rate*GameDefines.GOLDEN_AGE_CULTURE_MODIFIER/100)
    end
    local science100=math.floor(p.science*100+0.5)
    if cards[s63] and not Game.ChmObserverSnapshot then
        -- S63 is applied before the deficit floor in the CHM DLL.
        if science100==0 then
            local _,base=rates(player,p.gold)
            science100=base+alliedScience(p.id,player,catalog())
        end
        science100=math.max(0,science100+15*p.fpt)
    end
    rate=rate+math.floor(science100/2000)
    if cards[g154] then
        for id=GameDefines.MAX_MAJOR_CIVS,GameDefines.MAX_CIV_PLAYERS-1 do
            local minor=Players[id]
            if minor and minor:IsAlive() and minor:IsAllies(p.id)
                and minor:GetMinorCivTrait()==MinorCivTraitTypes.MINOR_CIV_TRAIT_CULTURED then
                return rate+math.floor(rate/20)
            end
        end
    end
    return rate
end

-- A wonder's original builder and completion year survive conquest. Once
-- witnessed, keep that record even if the new owner razes the entire city.
-- A global creation count alone cannot identify a pre-observation ruin.
local wonders,wonderTurn
local function findWonders(city,pending)
    for i=#pending,1,-1 do
        local w=pending[i]
        for _,building in ipairs(w.buildings) do
            if city:GetNumRealBuilding(building)>0 then
                w.id=building
                w.owner=city:GetBuildingOriginalOwner(building)
                w.year=city:GetBuildingOriginalTime(building)
                table.remove(pending,i)
                break
            end
        end
    end
end

local function builtWonders(data)
    if not wonders or data.turn<wonderTurn then
        wonders={}
        for class in GameInfo.BuildingClasses() do
            if class.MaxGlobalInstances>0 then
                wonders[class.Type]={class=class.ID,buildings={}}
            end
        end
        for b in GameInfo.Buildings() do
            local w=wonders[b.BuildingClass]
            if w then w.buildings[#w.buildings+1]=b.ID end
        end
    end
    wonderTurn=data.turn
    local pending={}
    for _,w in pairs(wonders) do
        if Game.GetBuildingClassCreatedCount(w.class)==0 then
            w.id,w.owner,w.year=nil,nil,nil
        elseif not w.id then
            pending[#pending+1]=w
        end
    end
    -- Search only for newly completed wonders. A city-state can hold a
    -- former major city when a spectator joins a game in progress.
    for id=0,GameDefines.MAX_CIV_PLAYERS-1 do
        if #pending==0 then break end
        local player=Players[id]
        if player and player:IsAlive() and not player:IsObserver() then
            for city in player:Cities() do
                findWonders(city,pending)
                if #pending==0 then break end
            end
        end
    end
    local lists,years={},{}
    for _,p in ipairs(data.players) do
        p.wonders={}
        lists[p.id]=p.wonders
    end
    for _,w in pairs(wonders) do
        local list=lists[w.owner]
        if list then
            years[w.id]=w.year
            list[#list+1]=w.id
        end
    end
    local function earlier(a,b)
        if years[a]~=years[b] then return years[a]<years[b] end
        return a<b
    end
    for _,list in pairs(lists) do table.sort(list,earlier) end
end

-- BNW CityStateStatusHelper display order. CvMinorCivAI::IsGlobalQuest
-- classifies quests by type, not by how many players have received them.
local questKinds={
    "CONTEST_CULTURE","CONTEST_FAITH","CONTEST_TECHS","INVEST","KILL_CAMP",
    "GIVE_GOLD","PLEDGE_TO_PROTECT","DENOUNCE_MAJOR","TRADE_ROUTE","SPREAD_RELIGION",
    "BULLY_CITY_STATE","FIND_NATURAL_WONDER","FIND_PLAYER","KILL_CITY_STATE",
    "GREAT_PERSON","CONSTRUCT_WONDER","CONNECT_RESOURCE","ROUTE"
}
local globalQuest={CONTEST_CULTURE=true,CONTEST_FAITH=true,CONTEST_TECHS=true,INVEST=true,KILL_CAMP=true}
local targetCiv={GIVE_GOLD=true,PLEDGE_TO_PROTECT=true,DENOUNCE_MAJOR=true,
    BULLY_CITY_STATE=true,FIND_PLAYER=true,KILL_CITY_STATE=true}

local function questTarget(minor,id,kind,quest)
    if kind:sub(1,8)=="CONTEST_" then
        return minor:GetMinorCivContestValueForPlayer(id,quest).." / "..minor:GetMinorCivContestValueForLeader(quest)
    end
    local n=minor:GetQuestData1(id,quest)
    if kind=="KILL_CAMP" then return "("..n..", "..minor:GetQuestData2(id,quest)..")" end
    if kind=="CONNECT_RESOURCE" then return Locale.ConvertTextKey(GameInfo.Resources[n].Description) end
    if kind=="CONSTRUCT_WONDER" then return Locale.ConvertTextKey(GameInfo.Buildings[n].Description) end
    if kind=="GREAT_PERSON" then return Locale.ConvertTextKey(GameInfo.Units[n].Description) end
    if kind=="SPREAD_RELIGION" then
        local name=Game.GetReligionName(n)
        return name==GameInfo.Religions[n].Description and Locale.ConvertTextKey(name) or name
    end
    if targetCiv[kind] and n>=0 then return Players[n]:GetCivilizationShortDescription() end
end

local function playerQuests(quests,minor,id,turn)
    local count=minor:GetMinorCivNumDisplayedQuestsForPlayer(id)
    for _,kind in ipairs(questKinds) do
        if count==0 then break end
        local quest=MinorCivQuestTypes["MINOR_CIV_QUEST_"..kind]
        if minor:IsMinorCivDisplayedQuestForPlayer(id,quest) then
            -- BNW starts the quest on the city-state's previous turn.
            local left=minor:GetQuestTurnsRemaining(id,quest,turn-1)
            quests[#quests+1]={player=id,kind=kind,global=globalQuest[kind] or false,
                turns=left>0 and left or nil,target=questTarget(minor,id,kind,quest)}
            count=count-1
        end
    end
    -- BNW lists these two requests alongside quests, outside the regular list.
    if minor:IsThreateningBarbariansEventActiveForPlayer(id) then
        quests[#quests+1]={player=id,kind="INVADING_BARBS",event=true}
    end
    if minor:IsProxyWarActiveForMajor(id) then
        quests[#quests+1]={player=id,kind="GIFT_UNIT",event=true}
    end
end

function CHMObserverData.cityStates(players)
    local states={}
    if not CHMObserverData.available() then return states end
    local turn=Game.GetGameTurn()
    for id=GameDefines.MAX_MAJOR_CIVS,GameDefines.MAX_CIV_PLAYERS-1 do
        local minor=Players[id]
        if minor and minor:IsAlive() then
            local state={id=id,name=minor:GetCivilizationShortDescription(),wars={},quests={}}
            local team=Teams[minor:GetTeam()]
            for _,p in ipairs(players) do
                local major=Players[p.id]
                if major:IsAlive() then
                    if team:IsAtWar(major:GetTeam()) then state.wars[#state.wars+1]=p.id end
                    playerQuests(state.quests,minor,p.id,turn)
                end
            end
            states[#states+1]=state
            CHMObserverData.pause()
        end
    end
    return states
end

-- These live values are shared by broadcast cards, standings and player details.
function CHMObserverData.enrichPlayers(data)
    if not CHMObserverData.available() then return nil end
    for _,p in ipairs(data.players) do
        local player=Players[p.id]
        p.allies,p.warStates={},{}
        for id=GameDefines.MAX_MAJOR_CIVS,GameDefines.MAX_CIV_PLAYERS-1 do
            local minor=Players[id]
            if minor and minor:IsAlive() then
                if minor:IsAllies(p.id) then
                    p.allies[#p.allies+1]=minor:GetCivilizationShortDescription()
                end
                if player:IsAlive() and Teams[minor:GetTeam()]:IsAtWar(player:GetTeam()) then
                    p.warStates[#p.warStates+1]=minor:GetCivilizationShortDescription()
                end
            end
        end
        p.goldenAges=player:GetNumGoldenAges()
        p.goldenTurns=player:GetGoldenAgeTurns()
        p.goldenProgress=player:GetGoldenAgeProgressMeter()
        p.goldenThreshold=player:GetGoldenAgeProgressThreshold()
        CHMObserverData.pause()
    end
    return data
end

function CHMObserverData.enrichBroadcast(data)
    if not CHMObserverData.enrichPlayers(data) then return nil end
    builtWonders(data)
    local cards=cultureCards(data.players)
    for _,p in ipairs(data.players) do
        local player=Players[p.id]
        p.happiness=player:GetExcessHappiness()
        p.culture=player:GetJONSCulture()
        p.totalCulture=player:GetJONSCultureEverGenerated()
        p.cpt=cultureRate(p,player,cards[p.id])
        -- Same base tourism as the BNW/EUI top panel, before bilateral modifiers.
        p.tourism=player:GetTourism()
        p.branches=socialPolicies(player)
        CHMObserverData.pause()
    end
    return data
end

local lastError
function CHMObserverData.snapshot()
    if not CHMObserverData.available() then return nil end
    -- A native refusal or error must never be retried through the Lua path.
    local ok,result=pcall(Game.ChmObserverSnapshot or stock)
    if ok then lastError=nil;return result end
    if result~=lastError then print("CHM observer snapshot failed",result);lastError=result end
    return nil
end
