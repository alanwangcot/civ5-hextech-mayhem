#include "../../native/expansion/ChmSilverGold.h"
#include "../../native/combat/CombatPreview.h"
#include <algorithm>
#include <cassert>
#include <climits>
#include <cstdlib>
#include <iostream>
#include <set>
#include <string>
#include <vector>
namespace ChmEffects { int SpeedAmount(int quick) {return quick;} }
typedef int FeatureTypes;
typedef int ImprovementTypes;
const int PLOT_HILLS=1;
typedef int ResourceTypes;
typedef int PromotionTypes;
typedef int PlayerTypes;
enum { DOMAIN_SEA=1, NO_OWNER=-1,NO_PLAYER=-1,NO_TEAM=-1,NO_FEATURE=-1,NO_RESOURCE=-1,NO_IMPROVEMENT=-1,NO_ROUTE=-1,NO_TERRAIN=-1,
       MAX_MAJOR_CIVS=8,NUM_DIRECTION_TYPES=6,DOMAIN_LAND=0,RELIGION_PANTHEON=0,YIELD_FOOD=0,YIELD_GOLD,YIELD_PRODUCTION,YIELD_CULTURE,YIELD_FAITH,YIELD_SCIENCE };
using DirectionTypes=int;using PolicyTypes=int;using SpecialistTypes=int;using ReligionTypes=int;using BuildingTypes=int;
const int GAMEOPTION_NO_BARBARIANS=9,GAMEOPTION_NO_RELIGION=10,NO_UNIT=-1,NO_PROMOTION=-1;
const int NUM_CITY_PLOTS=37;
struct CvTypes {static int getGREAT_WORK_SLOT_LITERATURE(){return 1;}static int getGREAT_WORK_SLOT_MUSIC(){return 2;}};
struct Religion {int majority=2,followers=0,religions=1;int GetReligiousMajority()const{return majority;}int GetNumFollowers(int)const{return followers;}int GetNumReligionsWithFollowers()const{return religions;}};
struct Citizens {
    std::map<int,int> guild, jobs;std::set<const CvPlot*> worked;
    int GetNumSpecialistsInBuilding(int b)const{auto i=guild.find(b);return i==guild.end()?0:i->second;}
    int GetSpecialistCount(int b)const{auto i=jobs.find(b);return i==jobs.end()?0:i->second;}
    bool IsWorkingPlot(const CvPlot* p)const{return worked.count(p)!=0;}
};
struct Buildings {int literature=0,music=0;std::set<int> present;int GetNumBuilding(int b)const{return present.count(b);}int GetNumGreatWorks(int slot)const{return slot==2?music:literature;}};
struct Policies {std::set<int> policies;bool HasPolicy(int n)const{return policies.count(n)!=0;}};
struct Diplomacy {std::set<int> friends;bool IsDoFAccepted(int n)const{return friends.count(n)!=0;}};
struct CvCity {
    int id,owner,position,pop=3,production=0,food=0;
    int getDamage() const {return 0;}
    void changeDamage(int) {assert(false);}
    Religion religion;bool light=false,capital=false,coastal=false;
    CvPlot* center=nullptr;CvUnit* garrison=nullptr;std::set<std::string> buildings;Buildings data;Citizens citizens;
    std::map<int,int> adjacency,unimproved;int lakeNeighbors=0;int relMajority=0;
    const Buildings* GetCityBuildings()const{return &data;}const Citizens* GetCityCitizens()const{return &citizens;}
    bool IsHasResourceLocal(int,bool)const{return false;}
    bool isCapital()const{return capital;}bool isCoastal(int)const{return coastal;}CvPlot* plot()const{return center;}
    CvUnit* GetGarrisonedUnit()const{return garrison;}
    int GetID()const{return id;}int getOwner()const{return owner;}int getX()const{return position;}int getY()const{return 0;}
    int getPopulation()const{return pop;}void changeFood(int n){food+=n;}
    const Religion* GetCityReligions()const{return &religion;}
};
struct Entry {int ranged=0;int GetRangedCombat()const{return ranged;}int GetReligiousStrength()const{return 0;}};
struct CvPlayer {
    int id=0;bool civil=false,edu=false,oasis=false,alive=true;std::vector<CvCity*> cities;int era=1,happy=1;
    std::vector<CvUnit*> units;
    CvUnit* firstUnit(int* i) const {*i=0;return units.empty()?nullptr:units[0];}
    CvUnit* nextUnit(int* i) const {return ++(*i)<(int)units.size()?units[*i]:nullptr;}
    Policies policy;Diplomacy diplomacy;std::set<int> roads;
    const Policies* GetPlayerPolicies()const{return &policy;}const Diplomacy* GetDiplomacyAI()const{return &diplomacy;}
    int GetExcessHappiness()const{return happy;}int GetCurrentEra()const{return era;}bool isAlive()const{return alive;}
    CvCity* getCity(int id)const{for(auto c:cities)if(c->id==id)return c;return nullptr;}
    int GetID()const{return id;}int getTeam()const{return id;}
    void changeNumResourceTotal(int,int){assert(false);}
    CvCity* getCapitalCity()const {for(auto c:cities) if(c->capital)return c;return nullptr;}
    CvCity* firstCity(int* i) const {*i=0;return cities.empty()?nullptr:cities[0];}
    CvCity* nextCity(int* i) const {return ++(*i)<(int)cities.size()?cities[*i]:nullptr;}
} players[8];
CvPlayer& GET_PLAYER(int id){return players[id];}
namespace ChmEffects {
    int CivilizationUnit(CvPlayer&,const char*){return 1;}
    CvPlot* FindGrantPlot(CvPlayer& p,int,const CvCity*){return p.getCapitalCity()->plot();}
    std::vector<int> arrivals;
    void ReportReward(const CvPlayer& p,int card,RewardKind kind,int amount,int unit){
        assert(!p.GetID() && card==ChmSilverGold::CoastGuard && kind==RewardUnit && unit==1);
        arrivals.push_back(amount);
    }
    void QueueReward(CvPlayer&,int,int,int,int){assert(false);}
    void QueueReward(CvPlayer&,int,const char*){assert(false);}
}
struct CvPlot {
    int id=0,owner=0,feat=-1,imp=-1,res=-1,terrain=0,route=-1;bool hill=false,water=false,lake=false,coast=false,mountain=false,city=false,
    impassable=false,pillaged=false,resourceLegal=true,featureLegal=true;CvCity* working=nullptr;std::vector<CvUnit*> units;
    int GetPlotIndex()const{return id;}
    void setResourceType(int r,int n){assert(n==1 && res==NO_RESOURCE && resourceLegal);res=r;}
    void setImprovementType(int improvement,int player){assert(player==0);imp=improvement;}
    void setPlotType(int t){assert(t==PLOT_HILLS);hill=true;}
    void setFeatureType(int f){feat=f;}
    bool isOwned()const{return owner>=0;}
    bool isCity()const{return city;}bool isImpassable()const{return impassable;}bool isMountain()const{return mountain;}
    bool isHills()const{return hill;}bool isWater()const{return water;}bool isLake()const{return lake;}bool isCoastalLand()const{return coast;}
    int getOwner()const{return owner;}int getTeam()const{return owner;}int getRouteType()const{return route;}bool IsRoutePillaged()const{return pillaged;}
    int getImprovementType()const{return imp;}int getFeatureType()const{return feat;}int getResourceType(int)const{return res;}
    int getTerrainType()const{return terrain;}bool canHaveResource(int)const{return resourceLegal;}bool canHaveFeature(int)const{return featureLegal;}
    int getX()const{return id;}int getY()const{return 0;}
    int purchaseOwner=-1,purchaseID=-1;
    int GetCityPurchaseOwner(){return purchaseOwner;}int GetCityPurchaseID(){return purchaseID;}
    CvCity* getPlotCity()const{return city?working:nullptr;}
    CvCity* getWorkingCity()const{return working;}
    int getNumUnits()const{return (int)units.size();}CvUnit* getUnitByIndex(int i)const{return units[i];}
};
struct CvUnit {
    int id=1,owner=0;CvPlot* location=nullptr;bool dead=false,military=true;Entry info;
    int GetID()const{return id;}int getOwner()const{return owner;}int getTeam()const{return owner;}
    int getX()const{return location->id;}int getY()const{return 0;}int getDomainType()const{return domain;}
    int domain=DOMAIN_LAND,damage=0;
    bool moved=false;
    bool hasMoved() const {return moved;}
    int getDamage() const {return damage;}
    void changeDamage(int amount) {damage=std::max(0,damage+amount);}
    CvPlot* plot()const{return location;}bool isDelayedDeath()const{return dead;}
    const Entry& getUnitInfo()const{return info;}
    int getUnitType()const{return 1;}void testPromotionReady(){}
    std::set<int> promotions;
    bool isHasPromotion(int id)const{return promotions.count(id)>0;}
    void setHasPromotion(int id,bool on){if(on)promotions.insert(id);else promotions.erase(id);}
    CvUnit* GetReligionData(){return this;}void SetReligion(int){}void SetReligiousStrength(int){}void SetSpreadsLeft(int){}
};
struct CvGameTrade {
    struct Route {int m_eOriginOwner,m_eDestOwner,m_iOriginX,m_iOriginY,m_iDestX,m_iDestY,m_eDomain=0;};
    std::vector<Route> m_aTradeConnections;
};
typedef CvGameTrade::Route TradeConnection;
struct Map {std::vector<CvPlot*> tile;int numPlots()const{return (int)tile.size();}CvPlot* plotByIndexUnchecked(int i){return tile[i];}
    CvPlot* plot(int x,int){for(auto p:tile) if(p->id==x) return p;return nullptr;}};
struct GameReligion {int pressure=10;int GetAdjacentCityReligiousPressure(int,CvCity*,CvCity*,int&,bool){return pressure;}};
struct Game {bool noBarb=false;bool isOption(int)const{return noBarb;}GameReligion religions;GameReligion* GetGameReligions(){return &religions;}int turn=10;CvGameTrade trade;int getGameTurn()const{return turn;} CvGameTrade* GetGameTrade(){return &trade;}};
struct Globals {Map map;Map& getMap(){return map;}int getMIN_WATER_SIZE_FOR_OCEAN()const{return 10;}int getNumSpecialistInfos(){return 256;}Game game;Game& getGame(){return game;}int getMOVE_DENOMINATOR()const{return 60;}} GC;
struct Team {bool isAtWar(int other)const{return other==1;}} team;
Team& GET_TEAM(int){return team;}
CvPlot* plotXYWithRangeCheck(int x,int,int dx,int dy,int radius) {
    return !dy && std::abs(dx)<=radius ? GC.map.plot(x+dx,0) : nullptr;
}
CvPlot* ring[6]={};
CvPlot* plotDirection(int,int,int i){return ring[i];}
namespace ChmSilverGold {
    using ChmEffects::Owned;std::map<std::pair<int,int>,Owned> owned;
    Owned* held(int id,int card){auto it=owned.find({id,card});return it==owned.end()?nullptr:&it->second;}
    void pick(int id,int card){owned[{id,card}]={};}
    bool isMilitary(const CvUnit& u){return u.military;}
    bool landArmy(const CvUnit& u){return u.military;}
    int distance(const CvPlot& a,const CvPlot& b){return std::abs(a.id-b.id);}
    int type(const char* key){static std::map<std::string,int> types;auto it=types.find(key);return it==types.end()?types[key]=(int)types.size()+10:it->second;}
    bool tech(const CvPlayer& p,const char* key){return std::string(key)=="TECH_EDUCATION"?p.edu:p.civil;}
    bool hasOasisSite(const CvPlayer& p){return p.oasis;}
    CvCity* firstCity(const CvPlayer& p,bool coast){for(auto c:p.cities) if(!coast || c->coastal)return c;return nullptr;}
    CvUnit triremes[2];int berths=0,launched=0;
}
CvUnit* ChmEffects::CreateRewardUnit(CvPlayer&,int card,int unit,const CvCity* port){
    using namespace ChmSilverGold;
    assert(card==CoastGuard && unit==1 && port && port->coastal);
    if(!berths)return nullptr;
    --berths;assert(launched<2);triremes[launched].id=launched+1;
    return &triremes[launched++];
}
namespace ChmSilverGold {
    bool connected(CvPlayer& p,const CvCity& c){return !c.capital && p.roads.count(c.id)!=0;}
    int adjacent(const CvCity& c,int terrain,int feat,bool lake=false,bool bare=false){
        if(lake)return c.lakeNeighbors;
        const std::map<int,int>& m=bare?c.unimproved:c.adjacency;auto i=m.find(terrain==-1?feat:terrain);return i==m.end()?0:i->second;}
    CvPlot* plotCity(int,int,int i){return i<GC.map.numPlots()?GC.map.tile[i]:nullptr;}
    bool hasBuilding(const CvCity& c,const char* name){return (std::string(name)=="BUILDINGCLASS_LIGHTHOUSE" && c.light) || c.buildings.count(name);}
    void grantProduction(CvCity& c,int n){c.production+=n;}
    int artifacts(const CvCity& c){return c.data.present.count(type("TEST_ARTIFACT"));}
#include "Rules.inc"
}
#include "CityAndTradeCases.inc"
static void resourceCases() {
    using namespace ChmSilverGold;
    CvPlayer& p=players[0];p=CvPlayer();
    CvPlot capital{10},other{20},third{30};
    CvCity a{7,0,10},b{2,0,20},c{1,0,30};
    a.center=&capital;a.capital=true;b.center=&other;c.center=&third;
    p.cities={&c,&b,&a};
    const int jungle=type("FEATURE_JUNGLE"),banana=type("RESOURCE_BANANA");
    CvPlot near{11},far{13},otherSite{21},thirdSite{31},outside{14};
    GC.map.tile={&near,&far,&otherSite,&thirdSite,&outside};
    for(CvPlot* pl:GC.map.tile) {pl->feat=jungle;pl->owner=1;}
    outside.owner=0;
    assert(!Eligible(p,Banana));
    otherSite.owner=NO_PLAYER;
    assert(Eligible(p,Banana)); // Only an unclaimed Jungle near a non-capital city.
    otherSite.owner=1;
    Owned fruit={0,Banana,0,1,-1,0,-1};
    terrainGrant(p,fruit);
    assert(fruit.aux==1 && !fruit.charges);
    otherSite.owner=NO_PLAYER;
    terrainGrant(p,fruit);
    assert(otherSite.res==NO_RESOURCE);
    ++GC.game.turn;terrainGrant(p,fruit);
    assert(otherSite.res==banana && !fruit.aux && outside.res==NO_RESOURCE);
    near.owner=NO_PLAYER;far.owner=0;thirdSite.owner=0;
    Owned second={0,Banana,0,1,-1,0,-1};
    terrainGrant(p,second);
    assert(far.res==banana && near.res==NO_RESOURCE && thirdSite.res==NO_RESOURCE);
    Owned thirdGrant={0,Banana,0,1,-1,0,-1};
    terrainGrant(p,thirdGrant);
    assert(near.res==banana && thirdSite.res==NO_RESOURCE); // Capital first, even outside borders.

    const int fish=type("RESOURCE_FISH"),boats=type("IMPROVEMENT_FISHING_BOATS");
    CvPlot water{11,NO_PLAYER},lake{12},rival{13,1},inland{21},empty{31,NO_PLAYER},ownedSea{33};
    GC.map.tile={&water,&lake,&rival,&inland,&empty,&ownedSea};
    for(CvPlot* pl:GC.map.tile) pl->water=true;
    lake.lake=true;empty.resourceLegal=false;
    a.coastal=c.coastal=true;
    Owned grant={0,Fish,0,1,-1,0,-1};
    terrainGrant(p,grant);
    assert(water.res==fish && water.imp==boats && ownedSea.res==fish && ownedSea.imp==boats);
    assert(grant.aux==1 && !grant.charges && lake.res==NO_RESOURCE && rival.res==NO_RESOURCE && inland.res==NO_RESOURCE);
    Owned pending=grant;
    empty.resourceLegal=true;b.coastal=true;
    terrainGrant(p,pending);
    assert(pending.aux==1 && inland.res==NO_RESOURCE);
    ++GC.game.turn;terrainGrant(p,pending);
    assert(inland.res==fish && inland.imp==boats && !pending.aux && empty.res==NO_RESOURCE);
    ++GC.game.turn;terrainGrant(p,pending);
    assert(empty.res==NO_RESOURCE);
    GC.map.tile.clear();p.cities.clear();
}
int main() {
    using namespace ChmSilverGold;
    CvPlot pl;CvPlayer& p=players[0];CvCity home{7,0,1},foreign{8,1,2};
    const int plantation=type("IMPROVEMENT_PLANTATION");
    assert(Plantations==562 && Implemented(Plantations));
    pick(0,Plantations);
    assert(PlotYield(pl,0,NO_FEATURE,plantation,YIELD_FOOD)==1);
    assert(!PlotYield(pl,0,NO_FEATURE,plantation,YIELD_GOLD));
    assert(!PlotYield(pl,1,NO_FEATURE,plantation,YIELD_FOOD));
    assert(!PlotYield(pl,0,NO_FEATURE,NO_IMPROVEMENT,YIELD_FOOD));
    assert(!PlotYield(pl,0,NO_FEATURE,type("IMPROVEMENT_FARM"),YIELD_FOOD));
    pick(0,Spice);
    assert(PlotYield(pl,0,NO_FEATURE,plantation,YIELD_FOOD)==1);
    assert(PlotYield(pl,0,NO_FEATURE,plantation,YIELD_GOLD)==1);
    // G36 adds to Polders and S99 to Marshes, so a Polder on Marsh gets both.
    pick(0,Reed);pick(0,Polder);pl.feat=type("FEATURE_MARSH");const int polder=type("IMPROVEMENT_POLDER");
    assert(PlotYield(pl,0,pl.feat,-1,YIELD_FOOD)==1 && PlotYield(pl,0,pl.feat,-1,YIELD_GOLD)==1);
    assert(PlotYield(pl,0,pl.feat,polder,YIELD_FOOD)==2 && PlotYield(pl,0,pl.feat,polder,YIELD_GOLD)==2);
    assert(!PlotYield(pl,1,pl.feat,polder,YIELD_FOOD));
    pick(0,Tundra);pl.feat=-1;pl.terrain=type("TERRAIN_TUNDRA");pl.city=true;
    assert(!PlotYield(pl,0,pl.feat,-1,YIELD_FOOD) && TundraCenter(pl,0,YIELD_FOOD)==1);
    pl.hill=true;assert(TundraCenter(pl,0,YIELD_PRODUCTION)==1 && !TundraCenter(pl,0,YIELD_FOOD));
    pl.feat=type("FEATURE_FOREST");assert(!TundraCenter(pl,0,YIELD_PRODUCTION));
    // S50: water tiles improved by Work Boats, whoever works them.
    pick(0,Lighthouse);pl={};pl.terrain=type("TERRAIN_COAST");pl.water=true;pl.working=&foreign;
    assert(!PlotYield(pl,0,-1,-1,YIELD_SCIENCE) && PlotYield(pl,0,-1,type("IMPROVEMENT_FISHING_BOATS"),YIELD_SCIENCE)==1);
    assert(!PlotYield(pl,1,-1,type("IMPROVEMENT_FISHING_BOATS"),YIELD_SCIENCE));
    pl.water=false;assert(!PlotYield(pl,0,-1,type("IMPROVEMENT_FARM"),YIELD_SCIENCE));
    pl={};pl.feat=type("FEATURE_JUNGLE");assert(eligibleSite(p,pl,Banana));pl.owner=NO_PLAYER;assert(eligibleSite(p,pl,Banana));
    pl.owner=1;assert(!eligibleSite(p,pl,Banana));
    pl.owner=0;pl.res=type("RESOURCE_URANIUM");assert(!eligibleSite(p,pl,Banana));pl.res=-1;pl.imp=4;assert(!eligibleSite(p,pl,Banana));
    pl.imp=-1;pl.resourceLegal=false;assert(!eligibleSite(p,pl,Banana));
    pl={};pl.terrain=type("TERRAIN_DESERT");assert(eligibleSite(p,pl,Oasis));pl.hill=true;assert(!eligibleSite(p,pl,Oasis));
    pl.hill=false;pl.featureLegal=false;assert(!eligibleSite(p,pl,Oasis));
    pl={};pl.terrain=type("TERRAIN_GRASS");pl.owner=1;assert(!eligibleSite(p,pl,Hills));pl.owner=0;assert(eligibleSite(p,pl,Hills));
    pl.imp=4;assert(eligibleSite(p,pl,Polder) && !eligibleSite(p,pl,Hills));pl.imp=-1; // G36 replaces an improvement.
    pl.featureLegal=false;assert(!eligibleSite(p,pl,Polder));pl.city=true;assert(!eligibleSite(p,pl,Hills));
    pick(0,Shields);CvPlot adjacent;CvUnit unit,ally;unit.location=&pl;ally.location=&adjacent;ring[2]=&adjacent;adjacent.units.push_back(&ally);
    ChmCombat::Rows incoming;
    assert(RangedDamage(&unit,41,&incoming)==34);
    assert(incoming.size()==1 && incoming[0].card==Shields && incoming[0].value==-15 && std::string(incoming[0].kind)=="received");
    incoming.clear();
    ally.owner=1;assert(RangedDamage(&unit,41,&incoming)==41 && incoming.empty());
    ally.owner=0;ally.info.ranged=5;assert(RangedDamage(&unit,41,&incoming)==41 && incoming.empty());
    pick(0,Mile);pl.id=2;pl.route=1;adjacent.id=3;adjacent.owner=1;
    assert(MovementCost(unit,pl,adjacent,120)==30 && MovementCost(unit,pl,adjacent,120)==30);
    ++GC.game.turn;pl.owner=1;assert(MovementCost(unit,pl,adjacent,120)==30);pl.pillaged=true;assert(MovementCost(unit,pl,adjacent,120)==120);
    pick(0,Pilgrims);CvCity to{2,0,3};
    GC.game.trade.m_aTradeConnections.push_back({0,0,home.position,0,to.position,0});
    assert(DomesticPressure(&home,&to,2,1,10)==20 && DomesticPressure(&to,&home,2,1,10)==10 && DomesticPressure(&home,&foreign,2,1,10)==10);
    assert(DomesticPressure(&home,&to,1,1,10)==10 && DomesticPressure(&home,&to,2,0,0)==0);
    pick(0,Exams);CvCity a{9,0,1,4},b{5,0,2,2},c{4,0,3,4};
    p.cities={&a,&b,&c};Policy(p);assert(b.food==10 && c.production==10 && !a.food);
    p.cities={&a};Policy(p);assert(a.food==10 && a.production==10);
    // G57 heals damaged warships once, with a movement restriction in enemy territory.
    pick(0,Drydock);
    CvPlot bay;
    CvUnit ship,cargo;
    ship.location=&bay;ship.domain=DOMAIN_SEA;ship.damage=50;ship.moved=true;
    cargo=ship;cargo.military=false;
    p.units={&ship,&cargo};
    EndTurn(p);EndTurn(p);
    assert(ship.damage==30 && cargo.damage==50);
    ++GC.game.turn;bay.owner=1;EndTurn(p);assert(ship.damage==30);
    ++GC.game.turn;ship.moved=false;EndTurn(p);assert(ship.damage==10);
    ++GC.game.turn;bay.owner=NO_PLAYER;EndTurn(p);assert(ship.damage==10);
    p.units.clear();
    // S47 gives each of its Triremes one free promotion. G34 replaces only the ordinary Musketman.
    pick(0,CoastGuard);Owned& guard=*held(0,CoastGuard);guard.card=CoastGuard;guard.charges=1;
    a.coastal=true;berths=1;militaryGrant(p,guard);
    assert(guard.charges && ChmEffects::arrivals==std::vector<int>{1});
    CvUnit& boat=triremes[0];
    assert(FreePromotion(boat,false) && FreePromotion(boat,true) && !FreePromotion(boat,false));
    militaryGrant(p,guard); // Still blocked, no second notice.
    assert(guard.charges && ChmEffects::arrivals==std::vector<int>{1});
    berths=2;militaryGrant(p,guard);
    assert(!guard.charges && launched==2 && ChmEffects::arrivals==std::vector<int>({1,1}));
    assert(FreePromotion(triremes[1],false));
    triremes[1].owner=1;triremes[1].id=17;
    assert(FreePromotion(triremes[1],true) && !FreePromotion(triremes[1],false));
    const int musket=type("UNIT_MUSKETMAN"),musketeer=type("UNIT_FRENCH_MUSKETEER");
    assert(ReplaceUnit(p,musket)==musket);pick(0,America);
    assert(ReplaceUnit(p,musket)==type("UNIT_AMERICAN_MINUTEMAN") && ReplaceUnit(p,musketeer)==musketeer);
    resourceCases();
    cityAndTradeCases();
    std::cout<<"Passed: Banana and Fish site priorities and retries, production terrain eligibility and stacking, tundra city floor, coast assignment, shields, per-unit movement, directed domestic pressure and population tie-breaking.\n";
}

