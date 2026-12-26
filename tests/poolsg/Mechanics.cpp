#include "../../native/combat/CombatPreview.h"
#include <algorithm>
#include <cassert>
#include <climits>
#include <cstdlib>
#include <iostream>
#include <map>
#include <set>
#include <string>
#include <vector>
namespace ChmPoolSG {
typedef int PlayerTypes;
typedef int BuildingTypes,UnitTypes;
typedef int TeamTypes,BuildTypes,ResourceTypes,ImprovementTypes;
typedef int TechTypes;
const int NO_BUILDING=-1,MAX_MAJOR_CIVS=3,NO_PLAYER=-1,NO_RESOURCE=-1,NO_IMPROVEMENT=-1,NO_TECH=-1;
enum {NO_ROUTE=-1, NO_FEATURE=-1, PLOT_LAND, PLOT_HILLS, PLOT_MOUNTAIN, NUM_CITY_PLOTS=37, ACTIVITY_AWAKE, CityInfo_DIRTY_BIT};
enum {RESOURCEUSAGE_BONUS,RESOURCEUSAGE_STRATEGIC,RESOURCEUSAGE_LUXURY};
enum YieldTypes {YIELD_FOOD,YIELD_PRODUCTION,YIELD_GOLD,YIELD_SCIENCE,YIELD_CULTURE,YIELD_FAITH,NUM_YIELD_TYPES};
// Map types used by the G134 chop rules. Each removal build clears the feature numbered 100 below it.
// Build POLDER (civ-specific) also improves Cows; the generic Pasture decides the technology.
enum {FOREST=101,JUNGLE,MARSH,REMOVE_FOREST=201,REMOVE_JUNGLE,REMOVE_MARSH,TRADING_POST,FARM,REMOVE_RESOURCE,POLDER_BUILD,PASTURE_BUILD,
      WHEAT=301,COW,IRON,SILK,SHEEP,BANANA,STONE,PASTURE=401,FARM_IMPROVEMENT,POLDER,QUARRY,AGRICULTURE=501,HUSBANDRY,GUILDS};
struct Owned{int charges=0,target=-1,lastTurn=-1,aux=0,card=0;std::map<int,int> cityCredits;std::vector<int> usedTargets;};
struct CvCity;
typedef int DirectionTypes;typedef int ReligionTypes;typedef int PromotionTypes;const int NUM_DIRECTION_TYPES=6,NO_DIRECTION=-1,DOMAIN_LAND=0,DOMAIN_SEA=1;
struct CvUnit;
struct Plot {int index=0,x=0,y=0,owner=0,feature=-1,resource=-1,improvement=-1;bool water=false,hidden=false,wonder=false;CvCity* city=nullptr;CvCity* working=nullptr;
    int terrain=0,kind=PLOT_LAND,route=NO_ROUTE,refreshes=0;bool worked=false,locked=false;
    bool isMountain()const{return kind==PLOT_MOUNTAIN;}bool isFlatlands()const{return kind==PLOT_LAND && !water;}
    bool pillaged=false;bool IsImprovementPillaged()const{return pillaged;}bool IsRoutePillaged()const{return pillaged;}
    int payer=NO_PLAYER;bool MustPayMaintenanceHere(int)const{return true;}
    int GetPlayerResponsibleForRoute()const{return payer;}bool isHills()const{return kind==PLOT_HILLS;}
    int getRouteType()const{return route;}bool isBeingWorked()const{return worked;}CvCity* GetAdjacentCity()const;
    void updateYield(){++refreshes;}void setPlotType(int value){kind=value;updateYield();}
    std::vector<int> revealed;bool isRevealed(int team)const{return std::find(revealed.begin(),revealed.end(),team)!=revealed.end();}
    std::vector<CvUnit*> units;int getNumUnits()const{return (int)units.size();}CvUnit* getUnitByIndex(int i)const{return units[i];}
    int extraUnits=0;int getNumLayerUnits()const{return getNumUnits()+extraUnits;}
    std::vector<int> rivers;bool isRiverCrossing(int d)const{return std::find(rivers.begin(),rivers.end(),d)!=rivers.end();}
    std::vector<std::pair<int,int>> shared;void setRevealed(int team,bool,bool,int from){revealed.push_back(team);shared.push_back({team,from});}bool IsNaturalWonder()const{return wonder;}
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
int distance(const CvPlot& a,const CvPlot& b){int dx=a.x-b.x,dy=a.y-b.y;return std::max(abs(dx+dy),std::max(abs(dx),abs(dy)));}
struct CvCity {
    int id=0,owner=0,pop=1,turn=0,acquired=0,worked=0,culture=0,food=0,production=0,price=50;CvUnit* garrison=nullptr;bool canBuy=true,capital=false,razing=false;Plot at;
    bool isCapital()const{return capital;}bool IsRazing()const{return razing;}void changePopulation(int n,bool){pop+=n;}
    int otherFollowers=0;CvCity* GetCityReligions(){return this;}int GetFollowersOtherReligions(int)const{return otherFollowers;}
    int wltkd=0;int GetWeLoveTheKingDayCounter()const{return wltkd;}void SetWeLoveTheKingDayCounter(int n){wltkd=n;}
    int GetID()const{return id;}int getOwner()const{return owner;}int getPopulation()const{return pop;}
    int getGameTurnFounded()const{return turn;}int getGameTurnAcquired()const{return acquired;}
    const Plot* plot()const{return &at;}CvUnit* GetGarrisonedUnit()const{return garrison;}
    void changeFood(int n){food+=n;}void changeFoodTimes100(int n){food+=n/100;}
    int getFood()const{return food;}int getFoodTimes100()const{return food*100;}void ChangeJONSCultureStored(int n){culture+=n;}
    bool CanBuyPlot(int,int,bool)const{return canBuy;}int GetBuyPlotCost(int,int)const{return price;}
    const CvCity* GetCityBuildings()const{return this;}int building=-1;int GetNumBuilding(int b)const{return building==b;}
    int featureProduction=0;int getX()const{return at.x;}int getY()const{return at.y;}void changeFeatureProduction(int n){featureProduction+=n;}
    int scientists=0;
    const CvCity* GetCityCitizens()const{return this;}int GetNumSpecialistsInBuilding(int)const{return scientists;}
    std::map<int,int> greatPeople;CvCity* GetCityCitizens(){return this;}void ChangeSpecialistGreatPersonProgressTimes100(int s,int n){greatPeople[s]+=n;}
    bool observatoryAnywhere=false;int reassigned=0;
    bool isValidBuildingLocation(int)const;
    bool IsCanWork(Plot* tile)const{return !tile->isMountain() && tile->getYield(YIELD_FOOD)>0;}
    void SetForcedWorkingPlot(Plot* tile,bool value){tile->locked=value;}
    void DoVerifyWorkingPlot(Plot* tile){if(tile->worked && !IsCanWork(tile)){assert(!tile->locked);tile->worked=false;++reassigned;}}
    bool IsWorkingPlot(Plot* tile)const{return tile->worked;}Plot* GetCityPlotFromIndex(int){return nullptr;}
    CvCity* GetCityBuildings(){return this;}void SetNumRealBuilding(int,int){}void SetNumFreeBuilding(int,int){}
    int getProductionBuilding()const{return building;}int getProductionUnit()const{return -1;}
    int getProductionTimes100()const{return production*100;}int getProduction()const{return production;}int getProductionNeeded()const{return 100;}
    void changeProductionTimes100(int){}void changeOverflowProductionTimes100(int){}void BuyPlot(int,int){}
    int getDamage()const{return 0;}void changeDamage(int){}
};
using CvCityCitizens=CvCity;
bool hasBuilding(const CvCity& city,const char*){return city.building==7;}
typedef int SpecialistTypes;
struct CvPlayerEspionage {int spies=0;int GetNumSpies()const{return spies;}void CreateSpy(){++spies;}};
struct CvPlayerTraits {int extraSpies=0;int GetExtraSpies()const{return extraSpies;}};
struct CvPlayer {int id=0,culture=0,gold=0,sc=0,faith=0;bool alive=true;std::vector<CvCity*> cities;
    int era=0;int GetCurrentEra()const{return era;}int getNumCities()const{return int(cities.size());}
    int GetRouteGoldMaintenanceMod()const{return 0;}const CvPlayer& getHandicapInfo()const{return *this;}
    int getRouteCostPercent()const{return 100;}
    int opened=0,research=NO_TECH,exports=0;
    const CvPlayer* GetPlayerTechs()const{return this;}int GetCurrentResearch()const{return research;}
    int getResourceExport(int r)const{return r==SILK?exports:0;}
    std::vector<CvUnit*> units;
    CvUnit* firstUnit(int* it){*it=0;return nextUnit(it);}CvUnit* nextUnit(int* it){return *it<(int)units.size()?units[(*it)++]:nullptr;}CvUnit* getUnit(int){return nullptr;}
    CvCity* getCity(int i){for(auto* c:cities)if(c->id==i)return c;return nullptr;}
    CvPlayer* GetTreasury(){return this;}int GetGold()const{return gold;}void updateYield(){}
    CvPlayer& getCivilizationInfo(){return *this;}int getCivilizationBuildings(int)const{return 0;}
    void setCapitalCity(CvCity*){}void ChangeGoldenAgeProgressMeter(int){}void changeBaseFreeUnits(int){}
    CvPlayerEspionage espionage;CvPlayerTraits traits;
    CvPlayerEspionage* GetEspionage(){return &espionage;}CvPlayerTraits* GetPlayerTraits(){return &traits;}
    int GetID()const{return id;}void changeJONSCulture(int n){culture+=n;}void ChangeFaith(int n){faith+=n;}bool isAlive()const{return alive;}
    int getTeam()const{return id;}int GetAllFeatureProduction()const{return 0;}int getFeatureProductionModifier()const{return 0;}
    CvCity* firstCity(int* i){*i=0;return nextCity(i);}CvCity* nextCity(int* i){return *i<(int)cities.size()?cities[(*i)++]:NULL;}
    CvCity* getCapitalCity(){return cities.empty()?NULL:cities[0];}int getProductionNeeded(int unit)const{return unit;}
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
    int level=1;int GetCurrHitPoints()const{return 100-damage;}int getLevel()const{return level;}void changeExtraVisibilityRange(int){}
    void testPromotionReady(){}
    void ClearMissionQueue(){}void setXY(int,int,bool,bool,bool){}void finishMoves(){}
    mutable CvUnitReligion faith;int getUnitType()const{return unitType;}CvUnitReligion* GetReligionData()const{return &faith;}
    int GetReligiousStrength()const{return 1000;}int getTeam()const{return owner;}
    CvPlot* tile=nullptr;CvPlot* plot()const{return tile;}int getDamage()const{return damage;}
    int getX()const{return tile->x;}int getY()const{return tile->y;}
    int xp=0;void changeExperience(int n){xp+=n;}
    std::set<int> promotions;bool isHasPromotion(int p)const{return promotions.count(p)>0;}void setHasPromotion(int p,bool on){if(on)promotions.insert(p);else promotions.erase(p);}
    void changeDamage(int n){damage=std::max(0,damage+n);}void SetActivityType(int a){activity=a;}bool canAirDefend()const{return canIntercept;}
    int getOwner()const{return owner;}int GetID()const{return id;}const CvUnit& getUnitInfo()const{return *this;}
    int GetUnitCombatType()const{return siege?9:-1;}int getUnitCombatType()const{return bomber?7:GetUnitCombatType();}
    int GetNukeDamageLevel()const{return -1;}bool IsCanAttackRanged()const{return ranged || siege;}
    void setMoves(int n){moves=n;}int maxMoves()const{return 60;}int getUnitClassType()const{return unitClass;}
    int getDomainType()const{return land?DOMAIN_LAND:DOMAIN_SEA;}};
int elapsed=0;int now(){return elapsed;}
bool landArmy(const CvUnit& u){return u.land && u.mil;}bool isMilitary(const CvUnit& u){return u.mil;}
bool solo(const CvUnit& u){return u.isolated;}int adjacentWorked(const CvCity& c){return c.worked;}
bool organic(const CvCity&,int b){return b<10;}
int type(const char* t){
    static const std::map<std::string,int> chop={{"FEATURE_FOREST",FOREST},{"FEATURE_FALLOUT",150},{"FEATURE_JUNGLE",JUNGLE},{"FEATURE_MARSH",MARSH},
        {"BUILD_REMOVE_FOREST",REMOVE_FOREST},{"BUILD_CHM_REMOVE_RESOURCE",REMOVE_RESOURCE},
        {"RESOURCE_SHEEP",SHEEP},{"RESOURCE_WHEAT",WHEAT},{"RESOURCE_BANANA",BANANA},{"UNIT_CHM_FOX_APOSTLE",FOX_APOSTLE},
        {"UNITCLASS_SCIENTIST",40},{"UNITCLASS_ENGINEER",41},{"UNITCLASS_MERCHANT",42},{"PROMOTION_CHM_FRONT_DESK",43},
        {"SPECIALIST_SCIENTIST",50},{"SPECIALIST_ENGINEER",51},{"SPECIALIST_MERCHANT",52}};
    auto it=chop.find(t);return it!=chop.end()?it->second:std::string(t)=="UNITCOMBAT_SIEGE"?9:7;
}
bool isWorldWonderClass(int cls){return cls==11;}bool isNationalWonderClass(int cls){return cls==10;}
int plotDistance(int x1,int y1,int x2,int y2){return std::max(abs(x1-x2),abs(y1-y2));}
std::vector<std::pair<int,int>> known;
struct CvTeamTechs {int id;bool HasTech(int t)const{return std::find(known.begin(),known.end(),std::make_pair(id,t))!=known.end();}};
const int MAX_CIV_TEAMS=6;std::vector<std::pair<int,int>> embassies;
bool atWar=false;
struct CvTeam {CvTeamTechs techs;const CvTeamTechs* GetTeamTechs()const{return &techs;}bool isMinorCiv()const{return techs.id>=MAX_MAJOR_CIVS;}bool isAlive()const{return true;}
    bool isAtWar(int team)const{return atWar && team!=techs.id;}
    bool isHasMet(int t)const{return t!=techs.id;}bool IsAllowsOpenBordersToTeam(int)const{return false;}
    bool HasEmbassyAtTeam(int t)const{return std::find(embassies.begin(),embassies.end(),std::make_pair(techs.id,t))!=embassies.end();}};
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
struct TradeConnectionPlot {int m_iX,m_iY;};
struct TradeConnection {int m_eOriginOwner=-1;std::vector<TradeConnectionPlot> m_aPlotList;};
struct CvGameTrade {std::vector<TradeConnection> m_aTradeConnections;};
struct CvUnitEntry {
    int GetCombat()const{return 0;}int GetRangedCombat()const{return 0;}
    int GetNukeDamageLevel()const{return -1;}int GetUnitClassType()const{return 0;}
};
bool singleOrder(const CvCity&,int,int){return false;}
struct Route {int cost;int GetGoldMaintenance()const{return cost;}};
struct Globals {
    Route* getRouteInfo(int i){static Route routes[]={{1},{2}};return &routes[i];}
    bool delegate=false,computer=false;bool delegatesCardActions(int)const{return delegate;}
    bool isComputerSeat(int)const{return computer;}
    int getNumBuildingInfos()const{return 0;}int getCAPITAL_BUILDINGCLASS()const{return 0;}
    int pathResets=0;void ForceReset(){++pathResets;}
    Globals& getPathFinder(){return *this;}Globals& getInterfacePathFinder(){return *this;}
    Globals& getIgnoreUnitsPathFinder(){return *this;}Globals& GetTacticalAnalysisMapFinder(){return *this;}
    Globals* GetEngineUserInterface(){return this;}void setDirty(int,bool){}
    CvUnitEntry* getUnitInfo(int){static CvUnitEntry e;return &e;}
    CvBuildingEntry* getBuildingInfo(int b){static CvBuildingEntry e[16];e[b].b=b;return &e[b];}
    bool isFinalInitialized()const{return true;}
    Globals& getGame(){return *this;}Globals& GetChmEngine(){return *this;}Globals& draft(){return *this;}int turnOf(int r){return r==2?10:130;}
    // One tile, or the tiles a test lists in map.
    Globals& getMap(){return *this;}std::vector<CvPlot*> map;CvPlot tile;
    int numPlots()const{return map.empty()?1:(int)map.size();}CvPlot* plotByIndexUnchecked(int i){return map.empty()?&tile:map[i];}
    CvPlot* plotByIndex(int i){return i>=0 && i<numPlots()?plotByIndexUnchecked(i):nullptr;}
    CvBuildInfo build;CvBuildInfo* getBuildInfo(int b){build.id=b;return &build;}int getNumBuildInfos()const{return PASTURE_BUILD+1;}
    CvImprovementEntry improvement;CvImprovementEntry* getImprovementInfo(int i){improvement.id=i;return &improvement;}
    int getNumResourceInfos()const{return SILK+1;}
    CvResourceInfo resourceInfo;CvResourceInfo* getResourceInfo(int r){resourceInfo.id=r;return &resourceInfo;}
    Globals& getGameSpeedInfo(){return *this;}int getFeatureProductionPercent()const{return 67;}   // Quick
    int getDIFFERENT_TEAM_FEATURE_PRODUCTION_PERCENT()const{return 67;}
    CvCity* nearest=nullptr;CvCity* findCity(int,int,int,int,bool){return nearest;}
    CvPlot* plot(int x,int y){for(CvPlot* p:map)if(p->x==x && p->y==y)return p;return nullptr;}
    std::vector<int> rolls;int getJonRandNum(int n,const char*){int r=rolls.front();rolls.erase(rolls.begin());assert(r<n);return r;}
    CvGameTrade trade;CvGameTrade* GetGameTrade(){return &trade;}
} GC;
// Axial hex neighbours in BNW's order: northeast, east, southeast, southwest, west, northwest.
const int hexX[]={1,1,0,-1,-1,0},hexY[]={-1,0,1,1,0,-1};
CvPlot* plotXYWithRangeCheck(int x,int y,int dx,int dy,int radius){
    return std::max(abs(dx+dy),std::max(abs(dx),abs(dy)))<=radius?GC.plot(x+dx,y+dy):nullptr;
}
CvPlot* plotDirection(int x,int y,DirectionTypes d){
    for(CvPlot* p:GC.map)if(p->x==x+hexX[d] && p->y==y+hexY[d])return p;
    return nullptr;
}
DirectionTypes directionXY(const CvPlot* a,const CvPlot* b){
    for(int d=0;d<6;++d)if(b->x==a->x+hexX[d] && b->y==a->y+hexY[d])return d;
    return NO_DIRECTION;
}
CvCity* Plot::GetAdjacentCity()const{
    for(int d=0;d<6;++d){CvPlot* p=plotDirection(x,y,d);if(p && p->city)return p->city;}
    return nullptr;
}
bool CvCity::isValidBuildingLocation(int)const{
    for(int d=0;d<6;++d){CvPlot* p=plotDirection(at.x,at.y,d);if(p && p->isMountain())return true;}
    return observatoryAnywhere;
}
int withdrawCost(const CvUnit&){return 0;}CvPlot* retreat(CvPlayer&,CvUnit&){return nullptr;}
bool markable(CvPlayer&,int){return false;}void OnCapital(CvPlayer&){}int branches(const CvPlayer& p){return p.opened;}
void TileSight(CvPlot&,int,bool){}void updateContacts(CvPlayer&){}void SpyArrived(CvPlayer&){}
namespace ChmEffects{bool HasPalace(const CvCity& c){return c.isCapital();}}
namespace ChmEffects{void QueueClass(CvPlayer&,const char*){}}
int amount(int n){return n;}void cash(CvPlayer& p,int n){p.gold+=n;}void science(CvPlayer& p,int n){p.sc+=n;}
namespace ChmCities{void GrantProduction(CvCity& c,int n){c.production+=n;}}
// The listed rolls stand in for each holder's own CHM stream.
namespace ChmEffects{int Random(int,int n,const char* label){return GC.getJonRandNum(n,label);}}
std::map<std::pair<int,int>,Owned> cards;
Owned* held(int p,int c){auto it=cards.find({p,c});return it==cards.end()?NULL:&it->second;}
bool Has(int p,int c){return held(p,c)!=NULL;}
bool seen(const std::vector<int>& v,int a){return std::find(v.begin(),v.end(),a)!=v.end();}
namespace ChmPrismatic {enum {Alpine=1000};using ChmPoolSG::Has;}
#include "actual.inc"
void movingMountains() {
    CvPlayer& p=players[0];CvCity city;CvUnit unit;
    p.cities={&city};city.at.city=&city;
    // A peak two hexes from the city can move to either of two adjacent
    // city tiles. Each has a separate neighbouring Terrace Farm.
    Plot peak,rich,poor,oldFarm,newFarm,far;
    peak.x=1;peak.y=1;peak.kind=PLOT_MOUNTAIN;peak.terrain=3;peak.working=&city;
    rich.x=1;rich.bare[YIELD_FOOD]=3;
    poor.y=1;poor.bare[YIELD_FOOD]=1;poor.terrain=1;poor.working=&city;
    oldFarm.x=2;oldFarm.y=1;oldFarm.owner=1;oldFarm.improvement=10;
    newFarm.x=-1;newFarm.y=2;newFarm.improvement=10;
    far.x=5;
    GC.map={&peak,&rich,&poor,&city.at,&oldFarm,&newFarm,&far};
    for(int i=0;i<GC.numPlots();++i)GC.map[i]->index=i;
    int from=-1,to=-1;
    assert(MountainPlan(p,from,to) && from==0 && to==2); // Useful before drafting.
    assert(!Use(p,559,0,2)); // Cannot act without the card.
    Owned& grant=cards[{0,MovingMountains}];grant.card=MovingMountains;
    Pick(p,grant,1);assert(Remaining(p,559)==3);
    auto reject=[&](int a,int b) {
        assert(!CanUse(p,559,a,b) && !Use(p,559,a,b));
        assert(Remaining(p,559)==3 && !peak.refreshes && !poor.refreshes);
    };
    for(int bad:{-1,7,INT_MIN,INT_MAX}){reject(0,bad);reject(bad,2);}
    reject(0,0);reject(0,6);reject(2,0);
    far.x=far.y=2;reject(0,6);far.x=5;far.y=0; // (1,1) is two steps in axial coordinates.
    peak.kind=PLOT_HILLS;reject(0,2);peak.kind=PLOT_MOUNTAIN;
    poor.water=true;reject(0,2);poor.water=false;
    for(int kind:{PLOT_HILLS,PLOT_MOUNTAIN}){poor.kind=kind;reject(0,2);}poor.kind=PLOT_LAND;
    for(Plot* tile:{&peak,&poor}) {
        tile->owner=1;reject(0,2);tile->owner=NO_PLAYER;reject(0,2);tile->owner=0;
        tile->city=&city;reject(0,2);tile->city=nullptr;
        tile->feature=FOREST;reject(0,2);tile->wonder=true;tile->feature=700;reject(0,2);
        tile->wonder=false;tile->feature=NO_FEATURE;
        tile->resource=IRON;reject(0,2);tile->hidden=true;reject(0,2);tile->hidden=false;tile->resource=NO_RESOURCE;
        tile->improvement=PASTURE;reject(0,2);tile->improvement=NO_IMPROVEMENT;
        tile->route=0;reject(0,2);tile->route=NO_ROUTE;
        assert(CanUse(p,559,0,2));
        tile->units={&unit};reject(0,2);tile->units.clear(); // Moved after preview.
        tile->extraUnits=1;reject(0,2);tile->extraUnits=0; // Non-default layer, e.g. a Caravan.
    }
    assert(!CanUse(players[1],559,0,2));
    poor.worked=poor.locked=true;
    assert(MountainPlan(p,from,to) && to==1); // Leave the staffed plot alone.
    OnTurn(p);assert(Remaining(p,559)==3); // No automatic action for a human.
    assert(Use(p,559,0,2) && Remaining(p,559)==2);
    assert(peak.isFlatlands() && peak.terrain==3 && poor.isMountain() && poor.terrain==1);
    assert(!poor.worked && !poor.locked && city.reassigned==1);
    assert(oldFarm.refreshes && newFarm.refreshes && GC.pathResets>0);
    assert(!MountainPlan(p,from,to) && !Use(p,559,0,2)); // Already moved.
    p.era=2;OnTurn(p);assert(Remaining(p,559)==2);
    assert(Use(p,559,2,0) && Remaining(p,559)==1); // Plot 0 as destination.
    city.observatoryAnywhere=true;assert(!MountainPlan(p,from,to));city.observatoryAnywhere=false;
    oldFarm.city=&city;assert(!MountainPlan(p,from,to));oldFarm.city=nullptr;
    GC.delegate=true;OnTurn(p);GC.delegate=false;
    assert(peak.isMountain() && Remaining(p,559)==1); // S66 regency leaves human terrain alone.
    GC.computer=true;OnTurn(p);GC.computer=false;
    assert(poor.isMountain() && peak.isFlatlands() && Remaining(p,559)==0);
    p.era=3;OnTurn(p);assert(!Use(p,559,2,0) && Remaining(p,559)==0);
    cards.erase({0,MovingMountains});GC.map.clear();p.cities.clear();p.era=0;
}
void silverCulture() {
    CvPlayer& p=players[0];
    auto grant=[&](int card){
        Owned& pick=cards[{0,card}];pick.card=card;
        p.culture=0;Pick(p,pick,4);
        return p.culture;
    };
    assert(grant(Haul)==20 && grant(Export)==10 && grant(Open)==15 && grant(Upgrade)==20);
    assert(grant(Issues)==24);
    p.opened=4;
    assert(grant(Issues)==48 && grant(Medals)==36);
    CvUnit civilian,veteran,recruit;
    civilian.mil=false;civilian.level=10;veteran.level=4;
    p.units={&civilian,&veteran,&recruit};
    assert(grant(Medals)==72);
    veteran.level=7;
    assert(grant(Medals)==108);
    CvCity city;
    assert(grant(Collection)==10);
    veteran.unitClass=41;recruit.unitClass=42;
    Trained(city,&veteran);Trained(city,&veteran);Trained(city,&recruit);
    assert(p.culture==30);
    cards[{0,FirstPromote}];
    assert(!FreePromotion(veteran,false));
    Trained(city,&recruit);assert(FreePromotion(recruit,false));
    recruit.owner=1;recruit.id=21;
    assert(FreePromotion(recruit,true) && !FreePromotion(recruit,false));
    recruit.owner=0;assert(!FreePromotion(recruit,false));
    assert(grant(News)==10);
    p.cities={&city};city.capital=true;
    // S108 requires a capital Monument. S101 counts distinct exported luxuries.
    assert(!PalaceYield(city,YIELD_GOLD));
    city.building=7;p.exports=2;
    assert(PalaceYield(city,YIELD_GOLD)==4 && PalaceYield(city,YIELD_CULTURE)==1);
    cards[{0,Table}];cards[{0,Home}];cards[{0,Relocate}];cards[{0,PalaceScientist}];
    assert(PalaceYield(city,YIELD_CULTURE)==5 && PalaceYield(city,YIELD_FOOD)==2);
    city.scientists=2;city.pop=20;atWar=true;
    assert(PalaceYield(city,YIELD_PRODUCTION)==4 && PalaceYield(city,YIELD_CULTURE)==3 && PalaceYield(city,YIELD_FOOD)==7);
    atWar=false;
    cards[{0,CatchUp}];p.research=42;known.push_back({1,42});
    assert(PalaceYield(city,YIELD_SCIENCE)==2);
    known.pop_back();
    cards[{0,Masters}].target=1;
    EndTurn(p);
    assert(city.greatPeople[type("SPECIALIST_SCIENTIST")]==300);
    cards[{0,Masters}].target=3;
    EndTurn(p);
    assert(city.greatPeople[type("SPECIALIST_MERCHANT")]==300 && city.greatPeople[type("SPECIALIST_SCIENTIST")]==300);
    cards.clear();p=CvPlayer();
}
void run(){
    for(int i=0;i<3;++i)players[i].id=i;
    {
        Plot road,rail,other,center;CvCity town;
        road.route=other.route=center.route=0;road.kind=PLOT_HILLS;other.owner=1;center.city=&town;
        rail.route=1;rail.owner=NO_PLAYER;rail.payer=0;
        GC.map={&road,&rail,&other,&center};
        // 1 Road + 2 Railroad + 1 unrelated improvement. Keep the half Gold.
        assert(RoadCost100(players[0],4)==400);
        cards[{0,ChmPrismatic::Alpine}];
        assert(RoadCost100(players[0],4)==350);
        cards[{0,RoadBuild}];
        assert(RoadCost100(players[0],4)==250);
        cards.erase({0,ChmPrismatic::Alpine});
        assert(RoadCost100(players[0],4)==250);
        cards.clear();GC.map.clear();
    }
    int count=0;for(int i=0;i<800;++i)if(Implemented(i))++count;
    assert(count==113 && Implemented(559) && !Implemented(558) && Implemented(327) && Implemented(537) && Implemented(535) && !Implemented(322) && Implemented(531) && !Implemented(487) && !Implemented(507) && !Implemented(509) && !Implemented(518));
    {
        CvCity town;town.at.city=&town;Plot east,west,north,border;
        east.x=1;west.x=-1;north.y=1;border.x=3;border.owner=NO_PLAYER;
        GC.map={&town.at,&east,&west,&north,&border};
        for(Plot* p:{&east,&west,&north}){p->route=0;p->improvement=FARM_IMPROVEMENT;}
        cards[{0,Shop}];cards[{0,Roads}];cards[{0,Quiet}];
        assert(CenterYield(town,YIELD_GOLD)==2 && CenterYield(town,YIELD_PRODUCTION)==2);
        assert(CenterYield(town,YIELD_FOOD)==1 && CenterYield(town,YIELD_CULTURE)==1);
        east.pillaged=true;west.owner=NO_PLAYER;border.owner=1;
        RefreshCenters(east,1);RefreshCenters(border,1);
        assert(town.at.refreshes==1 && !west.refreshes);
        RefreshCenters(border,3);assert(town.at.refreshes==2);
        assert(CenterYield(town,YIELD_GOLD)==1 && CenterYield(town,YIELD_PRODUCTION)==1);
        assert(!CenterYield(town,YIELD_FOOD) && !CenterYield(town,YIELD_CULTURE));
        GC.map.clear();cards.clear();
    }
    silverCulture();
    movingMountains();
    // G136: a first Spy from the card brings England's extra Spy, as BNW's first Spy does. Later grants add one.
    players[2].traits.extraSpies=1;GrantSpy(players[2]);assert(players[2].espionage.spies==2);
    GrantSpy(players[2]);assert(players[2].espionage.spies==3);
    GrantSpy(players[1]);assert(players[1].espionage.spies==1);
    CvCity a,b;a.at.index=10;b.at.index=12;b.id=1;b.turn=b.acquired=4;players[0].cities={&a,&b};
    a.at.city=&a;b.at.city=&b;
    // S69 affects world wonders, leaving national wonders and ordinary buildings alone.
    assert(BuildModifier(a,NO_UNIT,11)==0);
    cards[{0,269}];
    assert(BuildModifier(a,NO_UNIT,11)==5 && BuildModifier(a,NO_UNIT,10)==0 && BuildModifier(a,NO_UNIT,7)==0);
    cards.erase({0,269});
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
    visitor.tile=&b.at;assert(Intercept(visitor,25,false,NULL)==25 && !CanInterceptAfterRebase(visitor));visitor.tile=&a.at;
    ChmCombat::Rows interceptions;
    assert(Intercept(visitor,0,true,NULL)==0 && Intercept(visitor,12,false,&interceptions)==32);
    assert(interceptions.size()==1 && interceptions[0].card==Rebase && interceptions[0].value==20);
    assert(Intercept(visitor,12,true,NULL)==32 && Intercept(visitor,12,false,&interceptions)==12 && interceptions.size()==1);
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
    assert(newest(players[0])==&b);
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
    assert(players[0].sc==70 && players[1].culture==10 && a.food==18);
    for(int i=0;i<6;++i)Building(b,11); // S94 pays for six wonders in total.
    assert(players[1].culture==10*6);
    CvCity replacement;replacement.at.index=a.at.index;replacement.turn=50;Building(replacement,7);
    assert(players[0].culture==36 && players[0].sc==90 && replacement.food==18);
    cards[{0,Child}];Growth(a);assert(a.food==18 && !a.culture);Growth(b);assert(b.food==28 && b.culture==5);b.food=18; // G102: newest city
    cards[{0,NewCity}];a.food=20;Founded(b);assert(a.food==20 && b.food==28 && b.production==15);
    Founded(a);assert(a.food==20 && a.production==15);
    cards[{0,Shelter}];cards[{0,Defense}];cards[{0,Empty}];a.pop=50;a.worked=5;
    ChmCombat::Rows cityDefense;
    assert(CityStrength(a,1000,false,&cityDefense)==7050 && CityStrength(a,1000,true,NULL)==4700);
    assert(cityDefense.size()==3);
    assert(cityDefense[0].card==Shelter && cityDefense[0].value==25 && std::string(cityDefense[0].kind)=="flatStrength");
    assert(cityDefense[1].card==Defense && cityDefense[1].value==12 && std::string(cityDefense[1].kind)=="flatStrength");
    assert(cityDefense[2].card==Empty && cityDefense[2].value==50 && std::string(cityDefense[2].kind)=="strength");
    cityDefense.clear();
    a.garrison=&visitor;assert(CityStrength(a,1000,false,&cityDefense)==4700 && cityDefense.size()==2);
    cards[{0,Pantry}];assert(FoodDifference(a,-300)==-100 && FoodDifference(a,-70)==0 && FoodDifference(a,200)==200);
    cards[{0,DraftGold}];int gold=players[0].gold;DraftLocked(0,2,2);DraftLocked(0,2,2);
    assert(players[0].gold==gold+2*(30+10/2));
    DraftLocked(0,3,1);DraftLocked(0,4,2);DraftLocked(0,5,2); // three payouts in total
    assert(players[0].gold==gold+2*(30+10/2)+(30+130/2)+2*(30+130/2)); // the mock schedules later rounds on turn 130
    cards[{0,Assist}];cards[{0,Isolate}];cards[{1,Shield}];cards[{0,SiegeLock}];
    CvUnit one,two,enemy;one.id=4;two.id=5;enemy.id=4;enemy.owner=1;enemy.isolated=true;
    ChmCombat::Rows offense,defense;
    assert(FinalDamage(&one,&enemy,20,true,&offense,&defense)==20);
    assert(offense.size()==1 && offense[0].card==Isolate && offense[0].value==50 && std::string(offense[0].kind)=="damage");
    assert(defense.size()==1 && defense[0].card==Shield && defense[0].value==-10 && std::string(defense[0].kind)=="flatReceived");
    assert(FinalDamage(&one,&enemy,20,true,NULL,NULL)==20); // Hovering doesn't consume the shield or mark the target.
    Hit(&one,&enemy,NULL);
    offense.clear();defense.clear();
    assert(FinalDamage(&one,&enemy,20,true,NULL,NULL)==30 && FinalDamage(&two,&enemy,20,true,&offense,&defense)==36);
    assert(defense.empty() && offense.size()==2 && offense[0].card==Isolate);
    assert(offense[1].card==Assist && offense[1].value==20 && std::string(offense[1].kind)=="damage");
    Hit(&two,&enemy,NULL);assert(FinalDamage(&one,&enemy,20,true,NULL,NULL)==30 && FinalDamage(&two,&enemy,20,true,NULL,NULL)==36);
    one.siege=true;Hit(&one,&enemy,NULL);a.owner=1;Hit(&one,NULL,&a);
    assert(!BlocksHeal(enemy)&&BlocksHeal(a));FinishedHealing(players[1],false);BeginHealing(players[1]);
    assert(BlocksHeal(enemy));FinishedHealing(players[0],false);assert(BlocksHeal(enemy));
    FinishedHealing(players[1],false);assert(!BlocksHeal(enemy)&&BlocksHeal(a));
    FinishedHealing(players[1],true);assert(!BlocksHeal(a));
    // P140: any ranged unit marks its target, even a ship; melee hits do not.
    CvUnit ship,sword,target,other;ship.id=6;ship.land=false;ship.ranged=true;sword.id=7;target.id=8;other.id=9;target.owner=other.owner=1;
    Hit(&ship,NULL,&a);assert(!BlocksHeal(a));
    two.ranged=true;Hit(&two,NULL,&a);assert(!BlocksHeal(a));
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

    // G137: a two-tile wonder counts once. Tourism goes to the capital; each other major civilization
    // that finds one of your wonders pays 20 Gold once, whichever tile it sees first.
    const int REEF=901,PEAK=902;
    Plot reefA,reefB,peak;reefA.index=20;reefA.x=10;reefB.index=21;reefB.x=11;peak.index=22;peak.x=20;
    reefA.feature=reefB.feature=REEF;peak.feature=PEAK;reefA.wonder=reefB.wonder=peak.wonder=true;
    GC.map={&reefA,&reefB,&peak};
    CvCity seat;seat.capital=true;
    assert(Tourism(seat)==0);cards[{0,Tourist}];assert(Tourism(seat)==6);
    peak.owner=1;assert(Tourism(seat)==3);seat.capital=false;assert(Tourism(seat)==0);
    int purse=players[0].gold;
    reefB.revealed={1};WonderFound(reefB,1);assert(players[0].gold==purse+20);
    reefA.revealed={1};WonderFound(reefA,1);assert(players[0].gold==purse+20);
    reefA.revealed={0,2,5};WonderFound(reefA,0);WonderFound(reefA,5);assert(players[0].gold==purse+20);
    WonderFound(reefA,2);assert(players[0].gold==purse+40);
    WonderFound(peak,0);assert(players[0].gold==purse+40); // only the holder's own wonders pay
    // Offered once a found wonder is unclaimed or yours.
    assert(!wonderSite(players[1]));peak.revealed={2};assert(!wonderSite(players[2]));
    peak.owner=NO_PLAYER;assert(wonderSite(players[2]));peak.owner=2;assert(wonderSite(players[2]));
    // S126: on pick, maps are exchanged with each civilization where the holder has an Embassy,
    // and again with each new Embassy. Each side gains the other's explored tiles.
    Plot m0,m1,m2;m0.index=30;m0.revealed={0};m1.index=31;m1.revealed={1,0};m2.index=32;m2.revealed={2};
    GC.map={&m0,&m1,&m2};
    embassies={{0,1},{1,2}};EmbassyMap(0,1);atlasPicked(players[0]);assert(m0.shared.empty());
    cards[{0,Atlas}];atlasPicked(players[0]);
    const std::vector<std::pair<int,int>> toTeamOne={{1,0}};
    assert(m0.shared==toTeamOne && m1.shared.empty() && m2.shared.empty());
    EmbassyMap(1,2);EmbassyMap(0,4);EmbassyMap(0,0);assert(m2.shared.empty()); // only the holder's team, majors only
    EmbassyMap(0,2);assert(m2.isRevealed(0) && m0.isRevealed(2) && m1.isRevealed(2) && m2.shared.size()==1);
    GC.map.clear();embassies.clear();

    // S127: east from a tile, the river must run along both tiles' edges with the same shared
    // neighbour (northeast of the source, northwest of the target, or southeast and southwest).
    Plot bank,next,far2;next.x=1;far2.x=3;
    CvUnit rower;rower.owner=1;
    bank.rivers={0};next.rivers={5};assert(!RiverRoad(rower,bank,next));cards[{1,River}];
    assert(RiverRoad(rower,bank,next) && RiverRoad(rower,next,bank));
    bank.rivers={2};next.rivers={3};assert(RiverRoad(rower,bank,next));
    bank.rivers={0,1};next.rivers={5};assert(!RiverRoad(rower,bank,next)); // crossing between them
    bank.rivers={0};next.rivers={3};assert(!RiverRoad(rower,bank,next));    // different corners
    bank.rivers={0};next.rivers={};assert(!RiverRoad(rower,bank,next));     // the river ends
    bank.rivers={0};next.rivers={5};assert(!RiverRoad(rower,bank,far2));    // not adjacent
    next.water=true;assert(!RiverRoad(rower,bank,next));next.water=false;
    rower.land=false;assert(!RiverRoad(rower,bank,next));

    // S131: the levy pays 30 Production plus 5 for each Population the city had, then takes one.
    CvCity town;town.pop=3;assert(!levyable(town));town.pop=4;town.razing=true;assert(!levyable(town));
    town.razing=false;assert(levyable(town));levy(town);assert(town.production==36 && town.pop==3 && !levyable(town));

    // G140: after the city turns, each city celebrates for at least 5 turns; longer celebrations stay.
    CvCity fest,host,quiet;fest.owner=host.owner=quiet.owner=2;host.wltkd=20;quiet.wltkd=2;
    players[2].cities={&fest,&host,&quiet};
    Celebrated(host);CitiesDone(players[2]);assert(fest.wltkd==0 && quiet.wltkd==2);
    cards[{2,Festival}];CitiesDone(players[2]);assert(fest.wltkd==0);
    Celebrated(host);CitiesDone(players[2]);assert(fest.wltkd==5 && host.wltkd==20 && quiet.wltkd==5);
    fest.wltkd=quiet.wltkd=1;CitiesDone(players[2]);assert(fest.wltkd==1 && quiet.wltkd==1); // once per start
    players[2].cities.clear();

    // G141: each route from another team pays for up to 4 of your tiles outside cities.
    std::vector<Plot> road(7);for(int i=0;i<7;++i){road[i].x=40+i;road[i].owner=0;GC.map.push_back(&road[i]);}
    CvCity gate;road[0].city=&gate;road[6].owner=1;
    TradeConnection caravan;caravan.m_eOriginOwner=1;for(int i=0;i<7;++i)caravan.m_aPlotList.push_back({40+i,0});
    TradeConnection domestic=caravan;domestic.m_eOriginOwner=0;TradeConnection empty;
    GC.trade.m_aTradeConnections={caravan,domestic,empty};
    assert(!TollGold(players[0]));
    const int beforeTolls=PalaceYield(gate,YIELD_GOLD);
    cards[{0,Toll}];cards[{1,Toll}];cards[{2,Toll}];
    assert(PalaceYield(gate,YIELD_GOLD)==beforeTolls);
    assert(TollGold(players[0])==4 && TollGold(players[1])==1);
    road[2].owner=road[3].owner=road[4].owner=2;assert(TollGold(players[0])==2 && TollGold(players[2])==6); // both routes cross it
    GC.trade.m_aTradeConnections.clear();GC.map.clear();

    // S128: 150% Gold; the holder's military unit on the tile heals 30 HP and gains 10 XP.
    Plot raid;CvUnit escort,corsair,foe;escort.mil=false;escort.damage=corsair.damage=50;foe.owner=2;foe.damage=50;
    raid.units={&foe,&escort,&corsair};
    assert(Plundered(players[0],raid,150)==150 && corsair.damage==50);
    cards[{0,Privateer}];assert(Plundered(players[0],raid,150)==225);
    assert(corsair.damage==20 && corsair.xp==10 && escort.damage==50 && escort.xp==0 && foe.damage==50);
    corsair.damage=10;Plundered(players[0],raid,150);assert(corsair.damage==0 && corsair.xp==20);

    // S129: 5 Faith per follower removed; for 10 turns only the Inquisitor's religion and pantheons spread.
    const int CROSS=3,CRESCENT=4;
    CvCity abbey;abbey.owner=1;abbey.at.index=77;abbey.otherFollowers=6;CvUnit inquisitor;inquisitor.owner=1;inquisitor.faith.religion=CROSS;
    elapsed=40;int devout=players[1].faith;
    Cleansed(inquisitor,abbey);assert(players[1].faith==devout && !Guarded(abbey,CRESCENT));
    cards[{1,Heresy}];Cleansed(inquisitor,abbey);assert(players[1].faith==devout+30);
    assert(Guarded(abbey,CRESCENT) && !Guarded(abbey,CROSS) && !Guarded(abbey,RELIGION_PANTHEON) && !Guarded(abbey,NO_RELIGION));
    CvCity chapel=abbey;chapel.at.index=78;assert(!Guarded(chapel,CRESCENT));
    elapsed=49;assert(Guarded(abbey,CRESCENT));elapsed=50;assert(!Guarded(abbey,CRESCENT));
    abbey.owner=2;elapsed=45;assert(!Guarded(abbey,CRESCENT));elapsed=0;

    // G142: each lost citizen moves to a random other city that is not being razed.
    CvCity ruin,hamlet,burning,town2;ruin.razing=burning.razing=true;ruin.owner=hamlet.owner=burning.owner=town2.owner=1;
    players[1].cities={&ruin,&hamlet,&burning,&town2};
    Resettle(ruin,2);assert(hamlet.pop==1 && town2.pop==1);
    cards[{1,Exodus}];GC.rolls={1,0,1};Resettle(ruin,3);
    assert(GC.rolls.empty() && hamlet.pop==2 && town2.pop==3 && burning.pop==1 && ruin.pop==1);
    players[1].cities={&ruin};Resettle(ruin,1);assert(ruin.pop==1);players[1].cities.clear();

    // S130: scrubbing Fallout takes one turn and pays 20 Production to your own city; civilians on it take no damage.
    const int FALLOUT=150,SCRUB=250;
    Plot ash;ash.feature=FALLOUT;CvCity near,abroad;near.owner=2;abroad.owner=0;
    CvUnit crew,guard;crew.owner=guard.owner=2;crew.mil=false;crew.tile=guard.tile=&ash;
    assert(FeatureTime(ash,SCRUB,2,300)==300 && ClearProduction(ash,SCRUB,2,&near,4)==4 && !FalloutSafe(crew));
    cards[{2,Hazmat}];
    assert(FeatureTime(ash,SCRUB,2,300)==1 && FeatureTime(ash,FARM,2,0)==0 && FeatureTime(ash,SCRUB,0,300)==300);
    assert(ClearProduction(ash,SCRUB,2,&near,4)==24 && ClearProduction(ash,SCRUB,2,&abroad,4)==4);
    assert(FalloutSafe(crew) && !FalloutSafe(guard));
    crew.tile=&marsh;assert(!FalloutSafe(crew));

    // G143: a gift pays a quarter of the unit's Production cost, once for each unit.
    CvUnit loan;loan.owner=2;loan.unitType=130;int coffers=players[2].gold;
    Gifted(loan);assert(players[2].gold==coffers && loan.promotions.empty()); // without the card nothing is marked
    cards[{2,LendLease}];Gifted(loan);assert(players[2].gold==coffers+32 && !loan.promotions.empty());
    CvUnit returned=loan;returned.owner=0;cards[{0,LendLease}];int lender=players[0].gold;
    Gifted(loan);Gifted(returned);assert(players[2].gold==coffers+32 && players[0].gold==lender);
}
}
int main(){ChmPoolSG::run();std::cout<<"PoolSG production logic: pass (113 registered, Moving Mountains, spy grants, city credit, food, combat, healing, draft rewards, clearing, Fox Apostles, natural wonders, shared maps, river movement, corvée, festivals, tolls, plunder, inquisitions, resettlement, Fallout and gifts)\n";}
