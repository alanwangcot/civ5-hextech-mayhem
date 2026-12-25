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
assert(not data.available() and not data.snapshot())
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
    Buildings=db{{ID=0},{ID=2,SpecialistType="TRADER",GreatPeopleRateChange=2}},
    Civilization_UnitClassOverrides=db{{CivilizationType="VENICE",UnitClassType="UNITCLASS_MERCHANT",UnitType="UNIQUE"}},
    Leaders=db{{ID=0,Type="A"},{ID=1,Type="B"}},Traits=db{{Type="BUSHIDO",FightWellDamaged=true}},
    Leader_Traits=db{{LeaderType="B",TraitType="BUSHIDO"}},Policies=db{{ID=2,WoundedUnitDamageMod=-25},{ID=4,MinorScienceAllies=true}},
    Religions=db{{ID=2,Description="TXT_KEY_NAME"}},
}
Teams={[0]={IsHasTech=function(_,id) return id~=2 end}}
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
Players[3]={IsEverAlive=value(false)}
Players[4]=copy(player)
Players[4].Cities=list{}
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
