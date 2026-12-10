#include <algorithm>
#include <cassert>
#include <climits>
#include <cstdlib>
#include <iostream>
#include <map>
#include <string>
#include <vector>
namespace ChmPoolSG {
typedef int PlayerTypes;
typedef int BuildingTypes;
typedef int TeamTypes,BuildTypes,ResourceTypes,ImprovementTypes;
typedef int TechTypes;
const int NO_BUILDING=-1,MAX_MAJOR_CIVS=3,NO_PLAYER=-1,NO_RESOURCE=-1,NO_IMPROVEMENT=-1,NO_TECH=-1;
enum {RESOURCEUSAGE_BONUS,RESOURCEUSAGE_STRATEGIC,RESOURCEUSAGE_LUXURY};
enum YieldTypes {YIELD_FOOD,YIELD_PRODUCTION,YIELD_GOLD,YIELD_SCIENCE,YIELD_CULTURE,YIELD_FAITH,NUM_YIELD_TYPES};
// Map types used by the G134 chop rules. Each removal build clears the feature numbered 100 below it.
// Build POLDER (civ-specific) also improves Cows; the generic Pasture decides the technology.
enum {FOREST=101,JUNGLE,MARSH,REMOVE_FOREST=201,REMOVE_JUNGLE,REMOVE_MARSH,TRADING_POST,FARM,REMOVE_RESOURCE,POLDER_BUILD,PASTURE_BUILD,
      WHEAT=301,COW,IRON,SILK,SHEEP,BANANA,STONE,PASTURE=401,FARM_IMPROVEMENT,POLDER,QUARRY,AGRICULTURE=501,HUSBANDRY,GUILDS};
struct Owned{int charges=0,target=-1,lastTurn=-1,aux=0;std::map<int,int> cityCredits;std::vector<int> usedTargets;};
struct CvCity;
struct Plot {int index=0,x=0,y=0,owner=0,feature=-1,resource=-1,improvement=-1;bool water=false,hidden=false;CvCity* city=nullptr;CvCity* working=nullptr;
    int GetPlotIndex()const{return index;}int getX()const{return x;}int getY()const{return y;}
    int getOwner()const{return owner;}CvCity* getPlotCity()const{return city;}bool isCity()const{return city!=nullptr;}
    bool isOwned()const{return owner!=NO_PLAYER;}int getTeam()const{return owner;}bool isWater()const{return water;}
    int getFeatureType()const{return feature;}int getResourceType(int team=-1)const{return hidden && team!=-1?NO_RESOURCE:resource;}
    const CvCity* linked=nullptr;int unlinked=NO_RESOURCE;void SetResourceLinkedCity(const CvCity* c){if(!c && linked)unlinked=resource;linked=c;}
    void setResourceType(int r,int){resource=r;}int getImprovementType()const{return improvement;}void setImprovementType(int i){improvement=i;}
    bool canHaveImprovement(int i,int)const{return (i!=PASTURE && i!=QUARRY) || resource!=NO_RESOURCE;}
    // Yields of the bare plot, and those that come with the resource or the improvement.
    int bare[NUM_YIELD_TYPES]={},withResource[NUM_YIELD_TYPES]={},withImprovement[NUM_YIELD_TYPES]={};
    int getYield(int y)const{return bare[y]+(resource!=NO_RESOURCE?withResource[y]:0)+(improvement!=NO_IMPROVEMENT?withImprovement[y]:0);}CvCity* getWorkingCity()const{return working;}};
typedef Plot CvPlot;
int distance(const CvPlot& a,const CvPlot& b){return std::max(abs(a.x-b.x),abs(a.y-b.y));}
struct CvCity {
    int id=0,owner=0,pop=1,turn=0,acquired=0,worked=0,culture=0,food=0,production=0,price=50;bool garrison=false,canBuy=true;Plot at;
    int GetID()const{return id;}int getOwner()const{return owner;}int getPopulation()const{return pop;}
    int getGameTurnFounded()const{return turn;}int getGameTurnAcquired()const{return acquired;}
    const Plot* plot()const{return &at;}bool GetGarrisonedUnit()const{return garrison;}
    void changeFood(int n){food+=n;}void changeFoodTimes100(int n){food+=n/100;}
    int getFoodTimes100()const{return food*100;}void ChangeJONSCultureStored(int n){culture+=n;}
    bool CanBuyPlot(int,int,bool)const{return canBuy;}int GetBuyPlotCost(int,int)const{return price;}
    const CvCity* GetCityBuildings()const{return this;}int building=-1;int GetNumBuilding(int b)const{return building==b;}
    int featureProduction=0;int getX()const{return at.x;}int getY()const{return at.y;}void changeFeatureProduction(int n){featureProduction+=n;}
    std::map<int,int> greatPeople;CvCity* GetCityCitizens(){return this;}void ChangeSpecialistGreatPersonProgressTimes100(int s,int n){greatPeople[s]+=n;}
};
typedef int SpecialistTypes;
struct CvPlayer {int id=0,culture=0,gold=0,sc=0,faith=0;bool alive=true;std::vector<CvCity*> cities;
    int GetID()const{return id;}void changeJONSCulture(int n){culture+=n;}void ChangeFaith(int n){faith+=n;}bool isAlive()const{return alive;}
    int getTeam()const{return id;}int GetAllFeatureProduction()const{return 0;}int getFeatureProductionModifier()const{return 0;}
    CvCity* firstCity(int* i){*i=0;return nextCity(i);}CvCity* nextCity(int* i){return *i<(int)cities.size()?cities[(*i)++]:NULL;}
    CvCity* getCapitalCity(){return cities.empty()?NULL:cities[0];}
} players[3];CvPlayer& GET_PLAYER(int n){return players[n];}
struct CvBuildingEntry {int b;int GetBuildingClassInfo()const{return b;}int GetBuildingClassType()const{return b;}
    int GetPrereqNumOfBuildingClass(int cls)const{return b==10 && cls==7?-1:0;}};
bool CapitalPrerequisite(const CvCity& c,int b){return b==7 && c.building==3;}
const int ACTIVITY_INTERCEPT=9;
// S123 religion data on units; RELIGION_PANTHEON is BNW's 0.
const int NO_UNIT=-1,NO_TEAM=-1,NO_RELIGION=-1,RELIGION_PANTHEON=0,FOX_APOSTLE=601;
struct CvUnitReligion {int religion=NO_RELIGION,strength=0,spreads=0;
    int GetReligion()const{return religion;}int GetReligiousStrength()const{return strength;}
    void SetReligion(int r){religion=r;}void SetReligiousStrength(int n){strength=n;}void SetSpreadsLeft(int n){spreads=n;}};
struct CvUnit {int owner=0,id=0,damage=0,activity=0,unitType=0,moves=0,unitClass=-1;bool land=true,mil=true,siege=false,ranged=false,bomber=false,isolated=false,canIntercept=true;
    mutable CvUnitReligion faith;int getUnitType()const{return unitType;}CvUnitReligion* GetReligionData()const{return &faith;}
    int GetReligiousStrength()const{return 1000;}int getTeam()const{return owner;}
    CvPlot* tile=nullptr;CvPlot* plot()const{return tile;}int getDamage()const{return damage;}
    void changeDamage(int n){damage=std::max(0,damage+n);}void SetActivityType(int a){activity=a;}bool canAirDefend()const{return canIntercept;}
    int getOwner()const{return owner;}int GetID()const{return id;}const CvUnit& getUnitInfo()const{return *this;}
    int GetUnitCombatType()const{return siege?9:-1;}int getUnitCombatType()const{return bomber?7:GetUnitCombatType();}
    int GetNukeDamageLevel()const{return -1;}bool IsCanAttackRanged()const{return ranged || siege;}
    void setMoves(int n){moves=n;}int maxMoves()const{return 60;}int getUnitClassType()const{return unitClass;}};
int elapsed=0;int now(){return elapsed;}
bool landArmy(const CvUnit& u){return u.land && u.mil;}bool isMilitary(const CvUnit& u){return u.mil;}
bool solo(const CvUnit& u){return u.isolated;}int adjacentWorked(const CvCity& c){return c.worked;}
bool organic(const CvCity&,int b){return b<10;}
int type(const char* t){
    static const std::map<std::string,int> chop={{"FEATURE_FOREST",FOREST},{"FEATURE_JUNGLE",JUNGLE},{"FEATURE_MARSH",MARSH},
        {"BUILD_REMOVE_FOREST",REMOVE_FOREST},{"BUILD_CHM_REMOVE_RESOURCE",REMOVE_RESOURCE},
        {"RESOURCE_SHEEP",SHEEP},{"RESOURCE_WHEAT",WHEAT},{"RESOURCE_BANANA",BANANA},{"UNIT_CHM_FOX_APOSTLE",FOX_APOSTLE},
        {"UNITCLASS_SCIENTIST",40},{"UNITCLASS_ENGINEER",41},{"UNITCLASS_MERCHANT",42},
        {"SPECIALIST_SCIENTIST",50},{"SPECIALIST_ENGINEER",51},{"SPECIALIST_MERCHANT",52}};
    auto it=chop.find(t);return it!=chop.end()?it->second:std::string(t)=="UNITCOMBAT_SIEGE"?9:7;
}
bool isWorldWonderClass(int cls){return cls==11;}bool isNationalWonderClass(int cls){return cls==10;}
int plotDistance(int x1,int y1,int x2,int y2){return std::max(abs(x1-x2),abs(y1-y2));}
std::vector<std::pair<int,int>> known;
struct CvTeamTechs {int id;bool HasTech(int t)const{return std::find(known.begin(),known.end(),std::make_pair(id,t))!=known.end();}};
struct CvTeam {CvTeamTechs techs;const CvTeamTechs* GetTeamTechs()const{return &techs;}};
CvTeam GET_TEAM(int t){return CvTeam{{t}};}
// BNW's rows: Forest 400 time and 20 Production, Jungle 700, Marsh 600. A Farm clears all three.
struct CvBuildInfo {int id;
    bool isFeatureRemove(int f)const{return id==FARM ? f>=FOREST && f<=MARSH : id==f+100;}
    int getFeatureTime(int f)const{return f==FOREST?400:f==JUNGLE?700:f==MARSH?600:0;}
    int getFeatureProduction(int f)const{return f==FOREST && isFeatureRemove(f)?20:0;}
    int getImprovement()const{return id==FARM?FARM_IMPROVEMENT:id==POLDER_BUILD?POLDER:id==PASTURE_BUILD?PASTURE:NO_IMPROVEMENT;}
    int getTechPrereq()const{return id==FARM?AGRICULTURE:id==POLDER_BUILD?GUILDS:id==PASTURE_BUILD?HUSBANDRY:NO_TECH;}};
struct CvImprovementEntry {int id;bool IsSpecificCivRequired()const{return id==POLDER;}
    bool IsImprovementResourceTrade(int r)const{return id==FARM_IMPROVEMENT?r==WHEAT:id==PASTURE?r==COW||r==SHEEP:id==POLDER&&r==COW;}};
struct CvResourceInfo {int id;int getResourceUsage()const{return id==IRON?RESOURCEUSAGE_STRATEGIC:id==SILK?RESOURCEUSAGE_LUXURY:RESOURCEUSAGE_BONUS;}};
struct Globals {CvBuildingEntry* getBuildingInfo(int b){static CvBuildingEntry e[16];e[b].b=b;return &e[b];}
    Globals& getGame(){return *this;}Globals& GetChmEngine(){return *this;}Globals& draft(){return *this;}int turnOf(int r){return r==2?10:130;}
    Globals& getMap(){return *this;}int numPlots()const{return 1;}CvPlot tile;CvPlot* plotByIndexUnchecked(int){return &tile;}
    CvBuildInfo build;CvBuildInfo* getBuildInfo(int b){build.id=b;return &build;}int getNumBuildInfos()const{return PASTURE_BUILD+1;}
    CvImprovementEntry improvement;CvImprovementEntry* getImprovementInfo(int i){improvement.id=i;return &improvement;}
    CvResourceInfo resourceInfo;CvResourceInfo* getResourceInfo(int r){resourceInfo.id=r;return &resourceInfo;}
    Globals& getGameSpeedInfo(){return *this;}int getFeatureProductionPercent()const{return 67;}   // Quick
    int getDIFFERENT_TEAM_FEATURE_PRODUCTION_PERCENT()const{return 67;}
    CvCity* nearest=nullptr;CvCity* findCity(int,int,int,int,bool){return nearest;}
} GC;
int amount(int n){return n;}void cash(CvPlayer& p,int n){p.gold+=n;}void science(CvPlayer& p,int n){p.sc+=n;}
namespace ChmCities{void GrantProduction(CvCity& c,int n){c.production+=n;}}
std::map<std::pair<int,int>,Owned> cards;
Owned* held(int p,int c){auto it=cards.find({p,c});return it==cards.end()?NULL:&it->second;}
bool Has(int p,int c){return held(p,c)!=NULL;}
bool seen(const std::vector<int>& v,int a){return std::find(v.begin(),v.end(),a)!=v.end();}
#include "actual.inc"
void run(){
    for(int i=0;i<3;++i)players[i].id=i;
    int count=0;for(int i=0;i<800;++i)if(Implemented(i))++count;
    assert(count==99 && Implemented(321) && Implemented(529) && !Implemented(487) && !Implemented(507) && !Implemented(509) && !Implemented(518));
    CvCity a,b;a.at.index=10;b.at.index=12;b.id=1;b.turn=b.acquired=4;players[0].cities={&a,&b};
    a.at.city=&a;b.at.city=&b;
    cards[{0,National}];assert(!CapitalAllowsLocal(b,10,7));b.building=7;assert(!CapitalAllowsLocal(b,10,7));
    a.building=7;assert(CapitalAllowsLocal(b,10,7));
    assert(!CapitalAllowsLocal(b,10,8) && !CapitalAllowsLocal(b,9,7));
    a.building=3;assert(CapitalAllowsLocal(b,10,7));
    // G92 heals a unit that enters your territory from outside it, once per unit each turn.
    cards[{0,CityHeal}];CvPlot outside;outside.owner=1;CvUnit visitor;visitor.tile=&a.at;visitor.damage=0;Moved(visitor,outside);
    visitor.damage=60;Moved(visitor,b.at);assert(visitor.damage==60);
    Moved(visitor,outside);assert(visitor.damage==25);Moved(visitor,outside);assert(visitor.damage==25);
    visitor.tile=&outside;Moved(visitor,a.at);assert(visitor.damage==25);
    elapsed=1;visitor.tile=&b.at;Moved(visitor,outside);assert(!visitor.damage);elapsed=0;
    // G123 counts natural and free Great People; outside your cities the capital gains the points.
    cards[{0,Joint}];CvUnit engineer;engineer.unitClass=41;engineer.tile=&b.at;JointGreat(engineer);
    assert(b.greatPeople[50]==3000 && b.greatPeople[52]==3000 && !b.greatPeople[51] && a.greatPeople.empty());
    engineer.tile=&outside;JointGreat(engineer);assert(a.greatPeople[50]==3000 && a.greatPeople[52]==3000);
    engineer.unitClass=7;JointGreat(engineer);assert(a.greatPeople[50]==3000);
    cards[{0,Rebase}];visitor.tile=&a.at;Rebased(visitor);assert(visitor.activity==ACTIVITY_INTERCEPT && CanInterceptAfterRebase(visitor));
    visitor.tile=&b.at;assert(Intercept(visitor,25,false)==25 && !CanInterceptAfterRebase(visitor));visitor.tile=&a.at;
    assert(Intercept(visitor,0,true)==0 && Intercept(visitor,12,false)==32 && Intercept(visitor,12,true)==32 && Intercept(visitor,12,true)==12);
    assert(CanInterceptAfterRebase(visitor));
    cards[{0,Rebase}].cityCredits.clear();assert(!CanInterceptAfterRebase(visitor));
    // G119 bombers can attack after rebasing to a city, but cannot rebase again that turn.
    CvUnit bomber;bomber.id=8;bomber.bomber=true;bomber.canIntercept=false;bomber.tile=&a.at;
    assert(CanRebaseAgain(bomber));Rebased(bomber);assert(bomber.moves==60 && !CanRebaseAgain(bomber) && bomber.activity!=ACTIVITY_INTERCEPT);
    elapsed=1;assert(CanRebaseAgain(bomber));elapsed=0;
    CvUnit fighter;fighter.id=9;fighter.tile=&a.at;Rebased(fighter);assert(!fighter.moves && CanRebaseAgain(fighter));
    a.at.x=4;b.at.x=-4;b.price=45;assert(buyer(players[0],0)==&b);
    b.price=50;assert(buyer(players[0],0)==&a);a.at.x=3;assert(buyer(players[0],0)==&b);
    b.canBuy=false;assert(!buyer(players[0],0)&&!buyer(players[0],-1));
    assert(smallest(players[0],true)==&b && smallest(players[0],false)==&a);
    CvPlot marked;marked.index=7;
    assert(!SwapsFoodProduction(marked));
    cards[{0,Swap}].usedTargets.push_back(marked.index);
    assert(SwapsFoodProduction(marked)); // No city or citizen is assigned to the marked tile.
    marked.owner=1;assert(!SwapsFoodProduction(marked));marked.owner=0;
    marked.city=&a;assert(!SwapsFoodProduction(marked));
    for(int c:{Ribbon,Welcome,Banquet,Library,Archive})cards[{0,c}];cards[{0,Archive}].charges=1;
    Building(a,7);Building(a,7);Building(b,7);
    assert(players[0].gold==39 && players[0].culture==24 && a.food==18 && b.food==18 && players[0].sc==40);
    cards[{1,News}];Building(a,10);Building(b,10);Building(a,11);
    assert(players[0].sc==70 && players[1].culture==25 && a.food==18);
    for(int i=0;i<6;++i)Building(b,11); // S94 pays for six wonders in total.
    assert(players[1].culture==25*6);
    players[1].culture=25;
    CvCity replacement;replacement.at.index=a.at.index;replacement.turn=50;Building(replacement,7);
    assert(players[0].culture==36 && players[0].sc==90 && replacement.food==18);
    cards[{0,Child}];Growth(b);assert(b.food==18);Growth(a);assert(a.food==28 && a.culture==5);
    cards[{0,NewCity}];a.food=20;Founded(b);assert(a.food==20 && b.food==28 && b.production==15);
    Founded(a);assert(a.food==20 && a.production==15);
    cards[{0,Shelter}];cards[{0,Defense}];cards[{0,Empty}];a.pop=50;a.worked=5;
    assert(CityStrength(a,1000,false)==9400 && CityStrength(a,1000,true)==4700);
    a.garrison=true;assert(CityStrength(a,1000,false)==4700);
    cards[{0,Pantry}];assert(FoodDifference(a,-300)==-100 && FoodDifference(a,-70)==0 && FoodDifference(a,200)==200);
    cards[{0,DraftGold}];int gold=players[0].gold;DraftLocked(0,2,2);DraftLocked(0,2,2);
    assert(players[0].gold==gold+2*(30+10/2));
    DraftLocked(0,3,1);DraftLocked(0,4,2);DraftLocked(0,5,2); // three payouts in total
    assert(players[0].gold==gold+2*(30+10/2)+(30+130/2)+2*(30+130/2)); // the mock schedules later rounds on turn 130
    cards[{0,Assist}];cards[{0,Isolate}];cards[{1,Shield}];cards[{0,SiegeLock}];
    CvUnit one,two,enemy;one.id=4;two.id=5;enemy.id=4;enemy.owner=1;enemy.isolated=true;
    assert(FinalDamage(&one,&enemy,20,true)==20);Hit(&one,&enemy,NULL);
    assert(FinalDamage(&one,&enemy,20,true)==30 && FinalDamage(&two,&enemy,20,true)==39);
    Hit(&two,&enemy,NULL);assert(FinalDamage(&one,&enemy,20,true)==30);
    one.siege=true;Hit(&one,&enemy,NULL);a.owner=1;Hit(&one,NULL,&a);
    assert(!BlocksHeal(enemy)&&BlocksHeal(a));FinishedHealing(players[1],false);BeginHealing(players[1]);
    assert(BlocksHeal(enemy));FinishedHealing(players[0],false);assert(BlocksHeal(enemy));
    FinishedHealing(players[1],false);assert(!BlocksHeal(enemy)&&BlocksHeal(a));
    FinishedHealing(players[1],true);assert(!BlocksHeal(a));
    // P140: any ranged unit marks its target, even a ship; melee hits do not.
    CvUnit ship,sword,target,other;ship.id=6;ship.land=false;ship.ranged=true;sword.id=7;target.id=8;other.id=9;target.owner=other.owner=1;
    Hit(&ship,&target,NULL);Hit(&sword,&other,NULL);BeginHealing(players[1]);assert(BlocksHeal(target) && !BlocksHeal(other));
    FinishedHealing(players[1],false);assert(!BlocksHeal(target));
    // G134 at Quick: BNW's Forest chop here is 20*67% = 13 Production, so a clearing is worth 19.
    CvCity home,rival;rival.owner=1;
    Plot wood;wood.x=2;wood.feature=FOREST;wood.working=&home;
    assert(ClearProduction(wood,REMOVE_FOREST,0,&home,13)==13);
    cards[{0,Chop}];
    assert(ClearProduction(wood,REMOVE_FOREST,0,&home,13)==19 && ClearProduction(wood,FARM,0,&home,13)==19);
    assert(ClearProduction(wood,REMOVE_FOREST,0,&rival,13)==13);
    ClearFood(wood,0,&home);assert(home.food==0);
    wood.x=4;assert(ClearProduction(wood,REMOVE_FOREST,0,&home,6)==9);
    wood.x=2;wood.owner=NO_PLAYER;assert(ClearProduction(wood,REMOVE_FOREST,0,&home,8)==12);
    Plot jungle;jungle.x=2;jungle.feature=JUNGLE;
    assert(ClearProduction(jungle,REMOVE_JUNGLE,0,&home,0)==9 && ClearProduction(jungle,TRADING_POST,0,&home,0)==0);
    ClearFood(jungle,0,&home);assert(home.food==10);
    Plot marsh;marsh.x=2;marsh.feature=MARSH;
    assert(ClearProduction(marsh,REMOVE_MARSH,0,&home,0)==0);ClearFood(marsh,0,&home);assert(home.food==29);
    assert(FeatureTime(marsh,REMOVE_MARSH,0,600)==400 && FeatureTime(marsh,FARM,0,600)==400 && FeatureTime(marsh,REMOVE_MARSH,1,600)==600);
    assert(FeatureTime(jungle,REMOVE_JUNGLE,0,700)==400 && FeatureTime(jungle,FARM,0,700)==400);
    assert(FeatureTime(jungle,TRADING_POST,0,700)==700 && FeatureTime(jungle,REMOVE_JUNGLE,1,700)==700 &&
           FeatureTime(jungle,REMOVE_JUNGLE,NO_PLAYER,700)==700 && FeatureTime(wood,REMOVE_FOREST,0,400)==400);
    Plot cow;cow.x=1;cow.resource=COW;cow.improvement=PASTURE;cow.working=&home;cow.linked=&home;
    assert(ResourceBuild(REMOVE_RESOURCE) && !ResourceBuild(REMOVE_FOREST));
    assert(!CanRemoveResource(cow,0));
    known.push_back({0,HUSBANDRY});known.push_back({0,AGRICULTURE});known.push_back({1,HUSBANDRY});
    assert(CanRemoveResource(cow,0) && !CanRemoveResource(cow,1));
    Plot site=cow;
    for(int r:{(int)IRON,(int)SILK,NO_RESOURCE}){site.resource=r;assert(!CanRemoveResource(site,0));}
    site.resource=BANANA;assert(CanRemoveResource(site,0));
    site.resource=WHEAT;site.water=true;assert(!CanRemoveResource(site,0));
    site.water=false;site.city=&home;assert(!CanRemoveResource(site,0));
    site.city=nullptr;site.hidden=true;assert(!CanRemoveResource(site,0));
    site.hidden=false;site.owner=2;assert(!CanRemoveResource(site,0));
    site.owner=NO_PLAYER;assert(CanRemoveResource(site,0));
    // Removal at Quick pays 20 Food or Production plus 10 turns of each yield the plot loses.
    // Cattle: the resource's Food and Stable Production, the Pasture's Production and Open Sky Culture.
    const CvPlayer& me=players[0];const int culture=me.culture,coins=me.gold,sc=me.sc;
    cow.bare[YIELD_FOOD]=2;cow.withResource[YIELD_FOOD]=1;cow.withResource[YIELD_PRODUCTION]=1;
    cow.withImprovement[YIELD_PRODUCTION]=1;cow.withImprovement[YIELD_CULTURE]=1;
    RemoveResource(cow,REMOVE_FOREST,0);assert(cow.resource==COW && !home.featureProduction);
    RemoveResource(cow,REMOVE_RESOURCE,0);
    assert(cow.resource==NO_RESOURCE && cow.improvement==NO_IMPROVEMENT && !cow.linked && cow.unlinked==COW &&
           home.featureProduction==20+20 && home.food==29+10 && me.culture==culture+10);
    // Wheat pays Food; the Farm stays, so only the Wheat and Granary Food is lost. No working city: the nearest one.
    Plot wheat;wheat.x=3;wheat.resource=WHEAT;wheat.improvement=FARM_IMPROVEMENT;GC.nearest=&home;
    wheat.bare[YIELD_FOOD]=1;wheat.bare[YIELD_PRODUCTION]=1;wheat.withResource[YIELD_FOOD]=2;wheat.withImprovement[YIELD_FOOD]=1;
    RemoveResource(wheat,REMOVE_RESOURCE,0);
    assert(wheat.resource==NO_RESOURCE && wheat.improvement==FARM_IMPROVEMENT && home.featureProduction==40 && home.food==39+40);
    // Every yield is paid in kind. Gold and Science stand in for yields that other cards put on the plot.
    Plot stone;stone.resource=STONE;stone.improvement=QUARRY;stone.working=&home;
    stone.withResource[YIELD_PRODUCTION]=1;stone.withImprovement[YIELD_PRODUCTION]=1;stone.withImprovement[YIELD_FAITH]=2;
    stone.withImprovement[YIELD_GOLD]=1;stone.withImprovement[YIELD_SCIENCE]=1;
    RemoveResource(stone,REMOVE_RESOURCE,0);
    assert(stone.improvement==NO_IMPROVEMENT && home.featureProduction==40+40 && home.food==79 &&
           me.faith==20 && me.gold==coins+10 && me.sc==sc+10);
    // Unclaimed land pays half. A city of another player receives nothing.
    Plot wild;wild.owner=NO_PLAYER;wild.x=2;wild.resource=COW;wild.bare[YIELD_FOOD]=2;wild.withResource[YIELD_FOOD]=1;
    RemoveResource(wild,REMOVE_RESOURCE,0);assert(wild.resource==NO_RESOURCE && home.featureProduction==80+10 && home.food==79+5);
    Plot gift;gift.resource=WHEAT;gift.working=&rival;gift.withResource[YIELD_FOOD]=1;
    RemoveResource(gift,REMOVE_RESOURCE,0);assert(gift.resource==NO_RESOURCE && !rival.food && !rival.featureProduction);
    GC.nearest=nullptr;Plot far;far.owner=NO_PLAYER;far.resource=SHEEP;
    RemoveResource(far,REMOVE_RESOURCE,0);assert(far.resource==NO_RESOURCE && home.featureProduction==90 && home.food==84);

    // S123: a Fox Apostle loses 25% of its 1000 strength per turn in enemy territory and keeps
    // fighting without a religion once the strength or its charges run out. Missionaries are BNW's.
    CvUnit apostle;apostle.unitType=FOX_APOSTLE;CvUnit missionary;missionary.unitType=7;
    assert(!ApostleAttrition(missionary,25) && !ApostleSpent(missionary));
    assert(ApostleAttrition(apostle,25) && apostle.faith.religion==NO_RELIGION && apostle.faith.strength==0);
    apostle.faith={1,1000,2};
    for(int left:{750,500,250}){assert(ApostleAttrition(apostle,25) && apostle.faith.strength==left && apostle.faith.religion==1);}
    assert(ApostleAttrition(apostle,25) && apostle.faith.religion==NO_RELIGION && !apostle.faith.strength && !apostle.faith.spreads);
    apostle.faith={1,1000,0};assert(ApostleSpent(apostle) && apostle.faith.religion==NO_RELIGION);
    // It may enter any territory, except the two warring teams' land while war breaks out.
    assert(ApostleEntry(apostle,1) && ApostleEntry(apostle,2) && !ApostleEntry(missionary,1));
    WarBump(0,1);assert(!ApostleEntry(apostle,1) && ApostleEntry(apostle,2));
    WarBump(1,0);assert(!ApostleEntry(apostle,1));
    WarBump(2,1);assert(ApostleEntry(apostle,1) && ApostleEntry(apostle,2));
    WarBump(NO_TEAM,NO_TEAM);assert(ApostleEntry(apostle,1));
}
}
int main(){ChmPoolSG::run();std::cout<<"PoolSG production logic: pass (99 registered, city credit, food, combat, healing, draft rewards, clearing and Fox Apostles)\n";}
