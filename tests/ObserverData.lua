-- Stock Lua 5.1 mock. Only expose read APIs (no FireGameEvent, mutators,
-- native telemetry or EUI tables are required to render an observer snapshot).
local function value(x) return function() return x end end
local function list(rows)
    return function()
        local i=0
        return function() i=i+1;return rows[i] end
    end
end
local function db(rows)
    local t={}
    for _,row in ipairs(rows) do
        if row.ID then t[row.ID]=row end
        if row.Type then t[row.Type]=row end
    end
    return setmetatable(t,{__call=list(rows)})
end

local active,observer,ready,turn=0,false,true,55
Game={GetActivePlayer=function() return active end,GetGameTurn=function() return turn end,
    IsFinalInitialized=function() return ready end}
Players={[0]={IsObserver=value(false)},[2]={IsObserver=function() return observer end}}
dofile("ui/CHMObserverData.lua")
local data=CHMObserverData
assert(not data.available() and not data.snapshot() and #data.cityStates({})==0)
local calls=0
Game.ChmObserverSnapshot=function() calls=calls+1;return {turn=turn,players={}} end
assert(not data.available() and not data.snapshot() and calls==0)
active=-1
assert(not data.snapshot() and calls==0)
active=2
observer=true
assert(data.available() and data.snapshot().turn==turn and calls==1)
ready=false
assert(not data.snapshot() and calls==1)
ready=true
Game.ChmObserverSnapshot=nil
assert(not data.available()) -- BNW game data not initialized yet

GameDefines={MAX_MAJOR_CIVS=4,MAX_CIV_PLAYERS=5,WOUNDED_DAMAGE_MULTIPLIER=33,TRAIT_WOUNDED_DAMAGE_MOD=-33,
    MINOR_CIV_SCIENCE_BONUS_MULTIPLIER=25}
YieldTypes={YIELD_FOOD=0}
GameInfo={
    Technologies=db{{ID=0},{ID=2},{ID=9}},
    Civilizations=db{{ID=6,Type="VENICE"},{ID=1,Type="JAPAN"}},
    Units=db{{ID=0,Type="BOW",Cost=45,RangedCombat=8},{ID=1,Type="MERCHANT"},{ID=2,Type="UNIQUE"}},
    UnitClasses=db{{ID=8,Type="UNITCLASS_MERCHANT",DefaultUnit="MERCHANT"}},
    Specialists=db{{ID=0,Type="CITIZEN"},{ID=3,Type="TRADER",GreatPeopleUnitClass="UNITCLASS_MERCHANT",GreatPeopleRateChange=3}},
    BuildingClasses=db{
        {ID=0,Type="LIBRARY",MaxGlobalInstances=-1},
        {ID=1,Type="COLLEGE",MaxGlobalInstances=-1,MaxPlayerInstances=1},
        {ID=2,Type="TEMPLE",MaxGlobalInstances=1},
        {ID=3,Type="ORACLE",MaxGlobalInstances=1},
        {ID=4,Type="GARDEN",MaxGlobalInstances=1},
        {ID=5,Type="TOWER",MaxGlobalInstances=1},
    },
    Buildings=db{{ID=0,BuildingClass="LIBRARY"},{ID=1,BuildingClass="COLLEGE"},
        {ID=2,BuildingClass="TEMPLE",SpecialistType="TRADER",GreatPeopleRateChange=2},
        {ID=3,BuildingClass="ORACLE"},{ID=4,BuildingClass="GARDEN"},
        {ID=5,BuildingClass="TOWER"},{ID=6,BuildingClass="TEMPLE"}},
    Civilization_UnitClassOverrides=db{{CivilizationType="VENICE",UnitClassType="UNITCLASS_MERCHANT",UnitType="UNIQUE"}},
    Leaders=db{{ID=0,Type="A"},{ID=1,Type="B"}},Traits=db{{Type="BUSHIDO",FightWellDamaged=true}},
    Leader_Traits=db{{LeaderType="B",TraitType="BUSHIDO"}},Policies=db{{ID=2,WoundedUnitDamageMod=-25},{ID=4,MinorScienceAllies=true}},
    Religions=db{{ID=2,Description="TXT_KEY_NAME"}},
}
Teams={[0]={IsAtWar=value(false),IsHasTech=function(_,id) return id~=2 end}}
Game.GetReligionName=function(id) assert(id==2);return "Custom" end
Game.GetBeliefsInReligion=function(id) assert(id==2);return {1,4} end

local capital={GetID=value(19),GetName=value("Venice"),IsCapital=value(false),IsOriginalCapital=value(true),
    GetOriginalOwner=value(0),GetX=value(0),GetPopulation=value(13),GetYieldRateTimes100=function(_,yield,ignoreTrade)
        assert(yield==0 and ignoreTrade==false);return 3230 end,
    FoodDifferenceTimes100=function(_,bottom) assert(bottom==false);return 230 end,
    IsForcedAvoidGrowth=value(false),GetFoodTurnsLeft=value(5),GrowthThreshold=value(44),GetFoodTimes100=value(3380),
    IsProductionUnit=value(true),GetProductionUnit=value(0),GetProductionTimes100=value(1320),
    GetCurrentProductionDifferenceTimes100=function(_,food,overflow)
        assert(food==false and overflow==false);return 1425 end,GetProductionNeeded=value(30),
    GetSpecialistCount=value(1),GetNumActiveBuilding=value(1),GetSpecialistGreatPersonProgressTimes100=value(4010),
    GetGreatPeopleRateModifier=value(5),GetSpecialistUpgradeThreshold=function(_,id) assert(id==8);return 60 end}
local function copy(t)
    local result={}
    for k,v in pairs(t) do result[k]=v end
    return result
end
local replacement=copy(capital)
replacement.IsCapital=value(true)
replacement.IsOriginalCapital=value(false)
replacement.GetID=value(22)
replacement.GetX=value(9)
replacement.IsForcedAvoidGrowth=value(true)
replacement.IsProductionUnit=value(false)
replacement.IsProductionBuilding=value(false)
replacement.IsProductionProject=value(false)
replacement.IsProductionProcess=value(true)
replacement.GetProductionProcess=value(5)
replacement.GetProductionNeeded=function() error("process has no cost") end

local bow={GetID=value(7),GetUnitType=value(0),IsDead=value(false),IsDelayedDeath=value(false),
    GetPlot=value({}),IsCombatUnit=value(false),IsCanAttackRanged=value(true),GetMaxHitPoints=value(100),
    GetDamage=value(50),GetCurrHitPoints=value(50),GetMaxAttackStrength=value(500),
    GetMaxRangedCombatStrength=function(_,enemy,city,attack,ranged)
        assert(enemy==nil and city==nil and attack and ranged);return 800 end}
local settler=copy(bow)
settler.IsCanAttackRanged=value(false)
settler.NukeDamageLevel=value(-1)
local dying=copy(bow)
dying.IsDelayedDeath=value(true)

local player={IsObserver=value(false),IsAlive=value(true),IsEverAlive=value(true),GetCivilizationType=value(6),
    GetTeam=value(0),GetNickName=value("Nick"),GetName=value("Leader"),GetCurrentResearch=value(2),
    GetResearchCost=value(75),GetResearchProgress=value(45),IsAnarchy=value(false),
    GetScienceFromCitiesTimes100=value(7335),GetScienceFromHappinessTimes100=value(200),
    GetScienceFromResearchAgreementsTimes100=value(400),
    GetFaith=value(20),GetTotalFaithPerTurn=value(2),GetBeliefInPantheon=value(1),GetReligionCreatedByPlayer=value(2),
    GetGold=value(103),CalculateGrossGoldTimes100=value(770),CalculateUnitCost=value(4),
    CalculateUnitSupply=value(1),GetBuildingGoldMaintenance=value(3),GetImprovementGoldMaintenance=value(2),Cities=list{replacement},
    GetGreatPeopleRateModifier=value(10),GetGreatMerchantRateModifier=value(15),
    Units=list{bow,dying,settler},GetUnitProductionNeeded=value(30),GetLeaderType=value(0),
    HasPolicy=value(true),IsPolicyBlocked=value(false)}
local rival=copy(player)
rival.GetCivilizationType=value(1)
rival.GetLeaderType=value(1)
rival.GetNickName=value("")
rival.GetCurrentResearch=value(-1)
rival.GetResearchCost=function() error("no technology") end
rival.GetReligionCreatedByPlayer=value(0)
rival.Cities=list{capital}
Players[0],Players[1]=player,rival
Players[2].IsEverAlive=value(true)
Players[2].IsAlive=value(false)
Players[3]={IsEverAlive=value(false),IsAlive=value(false)}
Players[4]=copy(player)
Players[4].Cities=list{}
Players[4].GetCivilizationShortDescription=value("Geneva")
Players[4].IsAllies=function(_,id) return id==1 end
Players[4].GetScienceFromCitiesTimes100=value(1000)
rival.GetGold=value(0)
assert(data.available())
local snapshot=assert(data.snapshot())
assert(snapshot.limited and snapshot.turn==55 and #snapshot.players==2)
local a,b=snapshot.players[1],snapshot.players[2]
assert(a.id==0 and a.name=="Nick" and b.name=="Leader" and a.capitalX==0 and b.capitalX==-1)
assert(a.research==2 and a.researchCost==75 and a.researchProgress==45 and a.science==79.35)
assert(#a.techs==2 and a.techs[2]==9 and b.researchCost==0)
-- 79.35 base less 2.30 deficit plus 25% of the ally's 16.00.
assert(b.science==81.05)
assert(a.gold==103 and a.gpt==-2.3 and a.faith==20 and a.fpt==2)
assert(a.pantheon==1 and a.religionName=="Custom" and a.beliefs[2]==4 and #b.beliefs==0)
assert(a.prophets==nil and #a.purchases==0 and #a.opponents==0)
local c=b.cities[1]
assert(c.growthTurns==5 and c.food==32.3 and c.surplus==2.3 and c.foodStored==33.8)
assert(snapshot.currentProduction and a.militaryProduction==0 and a.otherProduction==14.25)
assert(b.militaryProduction==14.25 and b.otherProduction==0)
assert(c.kind=="unit" and c.item==0 and c.progress==13.2 and c.production==14.25)
assert(a.cities[1].growthTurns==-1 and a.cities[1].cost==0 and a.cities[1].kind=="process")
local gp=a.greatPeople[1]
assert(gp.type==2 and gp.points==40.1 and gp.rate==6.5 and gp.turns==4 and b.greatPeople[1].type==1)
assert(#a.units==1 and a.units[1].value==30 and a.units[1].hp==50)
assert(math.abs(a.units[1].ranged-7.68)<0.00001 and b.units[1].ranged==8)

-- The DLL returns cumulative history in arbitrary seat order. Apply only its
-- ledger to the correct live player, including fractional gold before rates.
local ledgerA={id=0,ruins=4,gold=103.27,prophets=0,capitalX=7,goldSpent=90,faithSpent=0,upgrades=1,upgradeGold=90,
    militaryProduction=71.5,otherProduction=159,damage=119,received=7,destroyed=30,losses=0,kills=1,lost=0,
    deficitLost=0,deficitLosses=0,opponents={{id=1,damage=119,kills=1,destroyed=30}},
    purchases={{kind="upgrade",item=0,amount=90}},name="ignore",science=0,cities={}}
local ledgerB={id=1,gold=0.57,prophets=2,capitalX=40,goldSpent=0,faithSpent=60,upgrades=0,upgradeGold=0,
    militaryProduction=0,otherProduction=0,damage=7,received=119,destroyed=0,losses=110,kills=0,lost=2,
    deficitLost=1,deficitLosses=80,opponents={{id=0,received=119,lost=1,losses=30}},purchases={}}
local ledger={turn=turn,startTurn=33,ledger=true,players={ledgerB,ledgerA}}
local reads=0
Game.ChmObserverLedger=function() reads=reads+1;return ledger end
observer=false
assert(not data.available() and not data.snapshot() and reads==0)
observer=true
local merged=assert(data.snapshot())
assert(reads==1 and merged.turn==turn and merged.startTurn==33 and merged.ledger)
assert(not merged.limited and not merged.currentProduction and #merged.players==2)
local m,n=merged.players[1],merged.players[2]
assert(m.id==0 and n.id==1 and m.capitalX==7 and n.capitalX==40)
assert(m.name=="Nick" and m.science==79.35 and #m.cities==1 and #m.units==1)
assert(n.gold==0.57 and n.science==81.62 and m.gold==103.27)
assert(m.prophets==0 and n.prophets==2 and m.upgrades==1 and m.upgradeGold==90 and m.purchases[1].amount==90)
assert(m.militaryProduction==71.5 and m.otherProduction==159 and n.militaryProduction==0)
assert(m.damage==119 and m.destroyed==30 and m.opponents[1].id==1)
assert(m.ruins==4 and n.ruins==nil)
assert(n.deficitLost==1 and n.deficitLosses==80 and n.lost==2 and n.losses==110 and n.opponents[1].losses==30)
Game.ChmObserverSnapshot=value({native=true})
assert(data.snapshot().native and reads==1)
Game.ChmObserverSnapshot=value(nil)
assert(not data.snapshot() and reads==1)
Game.ChmObserverSnapshot=nil
ledger.turn=turn-1
assert(not data.snapshot())
ledger.turn=turn
ledger.players={ledgerA}
assert(not data.snapshot())
ledger.players={ledgerA,ledgerA}
assert(not data.snapshot())
ledger.players={ledgerB,ledgerA}
ledgerA.damage=nil
assert(not data.snapshot())
ledgerA.damage=119
Game.ChmObserverLedger=function() turn=turn+1;return ledger end
assert(not data.snapshot()) -- turn changed during the read
turn=ledger.turn
Game.ChmObserverLedger=value(nil)
assert(not data.snapshot())
Game.ChmObserverLedger=false
assert(not data.available() and not data.snapshot())
Game.ChmObserverLedger=nil
assert(data.snapshot().limited)

-- Broadcast supplement is shared by pure Lua, the standalone ledger and
-- the CHM snapshot. Database row order need not equal the policy screen.
GameInfo.PolicyBranchTypes=db{
    {ID=8,Type="POLICY_BRANCH_RATIONALISM",Description="Rationalism"},
    {ID=6,Type="POLICY_BRANCH_COMMERCE",Description="Commerce"},
    {ID=1,Type="POLICY_BRANCH_LIBERTY",Description="Liberty"},
    {ID=0,Type="POLICY_BRANCH_TRADITION",Description="Tradition"},
    {ID=9,Type="POLICY_BRANCH_FREEDOM",Description="Freedom"},
}
-- One wonder was already lost to another major, another to a city-state.
-- The original builder still gets credit, including a replacement building.
local counts={[2]=1,[3]=1,[4]=1,[5]=0}
Game.GetBuildingClassCreatedCount=function(id) return assert(counts[id]) end
local function buildings(c,items)
    c.GetNumRealBuilding=function(_,id) return items[id] and 1 or 0 end
    c.GetBuildingOriginalOwner=function(_,id) return assert(items[id])[1] end
    c.GetBuildingOriginalTime=function(_,id) return assert(items[id])[2] end
end
local captured={}
local current={[0]={0,-1500},[1]={0,-900},[3]={0,-200}}
buildings(replacement,current)
buildings(capital,{[6]={0,-200}})
buildings(captured,{[4]={0,-950}})
Players[4].Cities=list{captured}
local owned={[1]=5,[6]=0,[8]=1,[9]=10}
for _,pl in ipairs({player,rival}) do
    pl.GetJONSCulture=value(42)
    pl.GetJONSCultureEverGenerated=value(1034)
    pl.GetTotalJONSCulturePerTurn=value(31)
    pl.GetTourism=value(0)
    pl.GetNumGoldenAges=function() return 2 end
    pl.GetGoldenAgeProgressMeter=function() return 45 end
    pl.GetGoldenAgeProgressThreshold=function() return 500 end
    pl.GetGoldenAgeTurns=function() return 4 end
    pl.GetExcessHappiness=value(8)
    pl.IsPolicyBranchUnlocked=function(self,id) return self==player and owned[id]~=nil end
    pl.GetNumPoliciesInBranch=function(self,id)
        assert(self==player and owned[id]~=nil)
        return owned[id]
    end
end
rival.GetTourism=value(143)
rival.GetExcessHappiness=value(-3)
observer=false
assert(data.enrichBroadcast(snapshot)==nil and a.branches==nil)
observer=true
for _,input in ipairs({snapshot,merged}) do
    assert(data.enrichBroadcast(input)==input)
    local one,two=input.players[1],input.players[2]
    assert(one.culture==42 and one.totalCulture==1034 and one.cpt==31)
    assert(one.happiness==8 and two.happiness==-3)
    assert(#one.allies==0 and two.allies[1]=="Geneva" and one.goldenAges==2)
    assert(one.goldenTurns==4 and one.goldenProgress==45 and one.goldenThreshold==500)
    assert(table.concat(one.wonders,",")=="4,3,6" and #two.wonders==0)
    assert(one.tourism==0 and two.tourism==143 and #two.branches==0)
    local list=one.branches
    assert(#list==4 and list[1].type=="POLICY_BRANCH_LIBERTY" and list[1].count==5)
    assert(list[2].description=="Commerce" and list[2].count==0)
    assert(list[3].description=="Rationalism" and list[3].count==1)
    assert(list[4].description=="Freedom" and list[4].count==10)
end
-- A razed wonder remains in the builder's list if previously seen.
-- A new completion updates the list without changing older snapshots.
Players[4].Cities=list{}
counts[5]=1
current[5]={1,1000}
player.GetExcessHappiness=value(0)
local updated=data.enrichBroadcast(data.snapshot())
assert(updated.players[1].happiness==0 and a.happiness==8)
assert(table.concat(updated.players[1].wonders,",")=="4,3,6")
assert(updated.players[2].wonders[1]==5 and #b.wonders==0)
local live={turn=turn,players={{id=0,science=99.9,fpt=2}}}
Game.ChmObserverSnapshot=value(live)
owned[6]=2
assert(data.enrichBroadcast(data.snapshot()).players[1].branches[2].count==2)
assert(a.branches[2].count==0)
assert(live.players[1].happiness==0 and table.concat(live.players[1].wonders,",")=="4,3,6")
-- On rollback, forget completions that can no longer be verified.
live.turn=turn-1
assert(table.concat(data.enrichBroadcast(live).players[1].wonders,",")=="3,6")
live.turn=turn

-- P65 uses the science value from the snapshot rather than a second
-- science/treasury calculation. City yields and golden age precede P65,
-- and G154's cultural alliance multiplier applies to the resulting total.
local totalCulture=player.GetTotalJONSCulturePerTurn
player.GetTotalJONSCulturePerTurn=function() error("P65 must not refresh treasury caches") end
player.GetJONSCulturePerTurnFromCities=value(20)
player.GetJONSCulturePerTurnFromExcessHappiness=value(1)
player.GetJONSCulturePerTurnFromTraits=value(2)
player.GetJONSCulturePerTurnForFree=value(3)
player.GetCulturePerTurnFromMinorCivs=value(4)
player.GetCulturePerTurnFromReligion=value(1)
player.GetCulturePerTurnFromBonusTurns=value(0)
player.IsGoldenAge=value(true)
player.IsGoldenAgeCultureBonusDisabled=value(false)
GameDefines.GOLDEN_AGE_CULTURE_MODIFIER=20
GameOptionTypes={GAMEOPTION_NO_POLICIES=6}
Game.IsOption=value(false)
local history={{card=665,action="bonus",player=0,turn=0},{card=473,action="deal",player=0,turn=1}}
Game.ChmGetHistory=value(history)
local function cpt() return data.enrichBroadcast(live).players[1].cpt end
assert(cpt()==41)
MinorCivTraitTypes={MINOR_CIV_TRAIT_CULTURED=2}
Players[4].GetMinorCivTrait=value(2)
Players[4].IsAllies=function(_,id) return id==0 end
Game.ChmGetDevGrants=value({{player=0,card=554,turn=2}})
assert(cpt()==43)
history[2]={card=473,action="auto",player=0,turn=40}
Game.GetElapsedGameTurns=value(55)
Game.GetGameSpeedType=value(1)
GameInfo.GameSpeeds={[1]={ResearchPercent=67}}
assert(cpt()==0)
Game.GetElapsedGameTurns=value(56)
assert(cpt()==43)
Game.ChmObserverSnapshot=nil
history[3]={card=263,action="pick",player=0,turn=5}
assert(cpt()==44) -- S63 is included natively but missing in the Lua science sample
live.players[1].science,live.players[1].fpt=3.65,109
assert(cpt()==39) -- exactly 20 Science in hundredths, gives one extra Culture
Players[0]=copy(player)
Players[0].CalculateGrossGoldTimes100=value(-10000)
live.players[1].science,live.players[1].fpt,live.players[1].gold=0,150,0
assert(cpt()==38) -- debt absorbed all of the faith-to-science bonus
Players[0]=player
player.IsAnarchy=value(true)
assert(cpt()==0)
player.IsAnarchy=value(false)
Game.IsOption=value(true)
assert(cpt()==0)
Game.IsOption=value(false)
player.GetTotalJONSCulturePerTurn=totalCulture
Game.ChmGetHistory,Game.ChmGetDevGrants=nil,nil
Players[4].GetCivilizationShortDescription=value("Geneva")
Players[4].IsAllies=function(_,id) return id==1 end

-- A quest with one recipient can still be global. Wars follow team IDs,
-- while assignments and both special requests use the individual player ID.
do
    local old=Players[4]
    local geneva=copy(old)
    Players[4]=geneva
    geneva.GetTeam=value(7)
    Teams[7]={IsAtWar=function(_,team) return team==8 end}
    player.GetTeam,rival.GetTeam=value(8),value(9)
    player.GetCivilizationShortDescription=value("Venice")
    MinorCivQuestTypes={MINOR_CIV_QUEST_KILL_CAMP=1,MINOR_CIV_QUEST_CONNECT_RESOURCE=2,
        MINOR_CIV_QUEST_GIVE_GOLD=3,MINOR_CIV_QUEST_SPREAD_RELIGION=4,MINOR_CIV_QUEST_CONTEST_FAITH=5}
    Locale={ConvertTextKey=function(key) assert(key=="TXT_KEY_SILK");return "Silk" end}
    GameInfo.Resources=db{{ID=3,Description="TXT_KEY_SILK"}}
    function geneva:GetMinorCivNumDisplayedQuestsForPlayer(id)
        assert(id==0 or id==1)
        return id==1 and 5 or 0
    end
    function geneva:IsMinorCivDisplayedQuestForPlayer(id,q) assert(id==1);return q~=nil end
    function geneva:GetQuestData1(id,q) return ({12,3,0,2})[q] end
    function geneva:GetQuestData2(id,q) assert(q==1);return 0 end
    function geneva:GetQuestTurnsRemaining(id,q,now) assert(now==turn-1);return q==5 and 4 or -1 end
    function geneva:GetMinorCivContestValueForPlayer(id,q) assert(id==1 and q==5);return 8 end
    function geneva:GetMinorCivContestValueForLeader(q) assert(q==5);return 12 end
    function geneva:IsThreateningBarbariansEventActiveForPlayer(id) return id==1 end
    function geneva:IsProxyWarActiveForMajor(id) return id==1 end
    local list={{id=1},{id=0},{id=3}}
    local state=data.cityStates(list)[1]
    assert(state.id==4 and state.name=="Geneva" and #state.wars==1 and state.wars[1]==0)
    local quests={}
    for _,q in ipairs(state.quests) do assert(q.player==1);quests[q.kind]=q end
    assert(#state.quests==7 and quests.KILL_CAMP.global and quests.KILL_CAMP.target=="(12, 0)")
    assert(quests.CONTEST_FAITH.target=="8 / 12" and quests.CONTEST_FAITH.turns==4)
    assert(quests.GIVE_GOLD.target=="Venice" and quests.GIVE_GOLD.global==false)
    assert(quests.CONNECT_RESOURCE.target=="Silk" and not quests.CONNECT_RESOURCE.turns)
    assert(quests.SPREAD_RELIGION.target=="Custom")
    assert(quests.INVADING_BARBS.event and quests.GIFT_UNIT.event)
    Teams[7].IsAtWar=value(false)
    assert(#data.cityStates(list)[1].wars==0)
    geneva.IsAlive=value(false)
    assert(#data.cityStates(list)==0)
    Players[4],player.GetTeam,rival.GetTeam=old,value(0),value(0)
end

-- Captures by city-states and hot seat changes must be reflected immediately.
rival.Cities=list{}
Players[4].Cities=list{capital}
turn=56
rival.IsAnarchy=value(true)
local fresh=data.snapshot()
assert(fresh.turn==56 and fresh.players[1].capitalX==0 and #fresh.players[2].cities==0)
assert(fresh.players[2].gpt==0 and fresh.players[2].science==0)
observer=false
assert(not data.available() and data.snapshot()==nil)
observer=true
assert(data.snapshot().limited)
Game.ChmObserverSnapshot=value(nil)
assert(data.snapshot()==nil) -- Never retry a native denial through the fallback.
Game.ChmObserverSnapshot=function() error("expected native failure") end
local report,failures=print,0
print=function(label,message)
    assert(label=="CHM observer snapshot failed" and message:find("expected native failure"))
    failures=failures+1
end
assert(data.snapshot()==nil and data.snapshot()==nil and failures==1)
print=report
Game.ChmObserverSnapshot=value({native=true})
assert(data.snapshot().native)
print("Observer snapshot adapter passed")
