#include <algorithm>
#include <cassert>
#include <cstdlib>
#include <cstring>
#include <iostream>
#include <set>
#include "../../native/engineering/CHMEngineering.h"

using PlayerTypes=int; using BuildTypes=int; using ImprovementTypes=int;
using TechTypes=int; using TeamTypes=int; using DirectionTypes=int; using RouteTypes=int;
enum { NO_ROUTE=-1, NO_IMPROVEMENT=-1, NO_PLAYER=-1, NO_TEAM=-1, NO_FEATURE=-1, NO_TECH=-1,
       DOMAIN_LAND=0, DOMAIN_SEA, DOMAIN_AIR, NUM_DIRECTION_TYPES=6, MAX_MAJOR_CIVS=3 };
#define VALIDATE_OBJECT
#define CvAssertMsg(c,m)
static int key(const std::string& name) {
    static std::map<std::string,int> ids;
    return ids.emplace(name,int(ids.size())+1).first->second;
}
struct CvUnit {
    int type=0,owner=0,combat=0,m_iExtraRange=0,domain=DOMAIN_LAND;
    bool dead=false,embarked=false;
    struct Info {int GetRange() const {return 2;}} info, *m_pUnitInfo=&info;
    CvPlot* where=nullptr;
    int getUnitType() const {return type;} int getOwner() const {return owner;}
    int getUnitCombatType() const {return combat;} int getDomainType() const {return domain;}
    int getX() const {return 0;} int getY() const {return 0;} CvPlot* plot() const {return where;}
    bool isDelayedDeath() const {return dead;} bool isEmbarked() const {return embarked;}
    bool isCargo() const {return false;} bool canLoad(const CvPlot&) const {return false;}
    int cityAttackModifier() const {return 0;}
    int GetRange() const;
    int cityBonus(bool attack=true,bool ranged=true) const;
};
struct CvPlot {
    int id=0,owner=0,route=-1,improvement=-1;
    bool water=false,hill=false,city=false,blocked=false,pillaged=false;
    std::vector<CvUnit*> units;
    int getX() const {return id;} int getY() const {return 0;} int getOwner() const {return owner;}
    int getNumUnits() const {return int(units.size());} CvUnit* getUnitByIndex(int i) const {return units.at(i);}
    bool isCity() const {return city;} bool isWater() const {return water;} bool isMountain() const {return false;}
    bool isImpassable() const {return blocked;} bool isFlatlands() const {return !water && !hill;}
    int getImprovementType() const {return improvement;} int getRouteType() const {return route;}
    int getTerrainType() const {return 0;} int getFeatureType() const {return NO_FEATURE;}
    bool IsImprovementPillaged() const {return pillaged;} bool canHaveImprovement(int,int,bool) const {return !blocked;}
    bool canBuild(int b,int p,bool,bool) const {return ChmEngineering::AllowsBuild(*this,p,b);}
    bool isValidDomainForAction(const CvUnit& u) const {return water && u.domain==DOMAIN_SEA;}
    bool isValidDomainForLocation(const CvUnit&) const;
    int getBuildTime(int,int) const;
    void changeBuildProgress(int b,int work,int p) {
        assert(b==key("BUILD_ROAD") && work>=getBuildTime(b,p)); route=1;
    }
} tiles[14];
CvPlot* plotDirection(int x,int,int d) {return x==0 ? tiles+1+d : nullptr;}
struct CvPlayer {
    int id=0,team=0,deployments=0;
    std::vector<std::string> grants;
    int GetID() const {return id;} int getTeam() const {return team;}
    int GetCurrentEra() const {return 0;} bool isAlive() const {return true;}
    bool canBuild(const CvPlot*,int,bool=false,bool=false,bool=true,bool=true) const;
} players[MAX_MAJOR_CIVS];
struct CvTeamTechs {
    std::set<int> known;
    bool HasTech(int tech) const {return known.count(tech)!=0;}
    int getBuildTimeChange(int) const {return 0;} CvTeamTechs* GetTeamTechs() {return this;}
} teams[MAX_MAJOR_CIVS];
#define GET_TEAM(x) teams[x]
#define GET_PLAYER(x) players[x]
struct CvBuildInfo {
    int time,tech;
    int getTime() const {return time;} int getTechPrereq() const {return tech;}
    int getFeatureTime(int) const {return 0;} int getRoute() const {return NO_ROUTE;}
    bool isRepair() const {return false;}
};
struct TradeConnection {
    struct Tile {int m_iX,m_iY=0;};
    int m_eOriginOwner,m_eDomain; std::vector<Tile> m_aPlotList;
};
using TradeConnectionList=std::vector<TradeConnection>;
struct Game {
    struct Speed {int percent; int getBuildPercent() const {return percent;}} quick,era;
    int terrain; int getBuildModifier() const {return terrain;} int GetEra() const {return 0;}
    bool IsPermanent() const {return false;} Game* getImprovementInfo(int) {return this;}
    int getInfoTypeForString(const char* s) {return key(s);}
    std::map<int,CvBuildInfo> builds; CvBuildInfo* getBuildInfo(int b) {return &builds.at(b);}
    int getNumBuildInfos() const {return 0;}
    int getNumImprovementInfos() const {return 2;}
    Game* getTerrainInfo(int) {return this;} Game* getTechInfo(int) {return this;}
    Speed& getGameSpeedInfo() {return quick;} Speed& getStartEraInfo() {return era;}
    ChmEffects::State state; ChmEffects::State& GetChmEffects() {return state;}
    TradeConnectionList m_aTradeConnections;
    Game* GetGameTrade() {return this;} Game& getGame() {return *this;} Game& getMap() {return *this;}
    int numPlots() const {return 14;} CvPlot* plotByIndexUnchecked(int i) {return tiles+i;}
    CvPlot* plot(int x,int) {return tiles+x;}
} GC;
namespace ChmEffects {
    Owned* State::Find(int p,int c) {for (auto& x:owned) if(x.player==p && x.card==c) return &x;return nullptr;}
    void QueueReward(CvPlayer& p,int card,const char* name) {assert(card==556);p.grants.push_back(name);}
    void OnCapitalReady(CvPlayer& p) {++p.deployments;}
}
namespace ChmPoolCiv {bool EarlierBuild(const CvPlayer&,int) {return false;}}
namespace ChmPoolSG {
    bool Has(int p,int c) {return GC.state.Find(p,c)!=nullptr;}
    int FeatureTime(const CvPlot&,int,int,int n) {return n;}
}
namespace ChmPoolP {enum {Forts=1};bool has(int,int) {return false;}}
enum {NUM_YIELD_TYPES=6};
namespace Firaxis {
    template<class T, int N> struct Array {
        T data[N];
        Array() {std::fill(data,data+N,99);}
        T& operator[](int i) {return data[i];}
    };
}
using YieldTable=std::vector<Firaxis::Array<int,NUM_YIELD_TYPES>>;
#include "actual.inc"

using namespace ChmEngineering;
static void give(CvPlayer& p,int card) {
    GC.state.owned.push_back({p.id,card});
    Pick(p,GC.state.owned.back());
}
int main(int argc,char** argv) {
    assert(argc==7);
    for (auto load:{loadCvPlayer,loadCvTraitClasses}) {
        YieldTable yields(1);
        load(yields);
        for (int i=0;i<NUM_YIELD_TYPES;++i) assert(yields[0][i]==99 && yields[1][i]==0);
        yields[1][0]=5;
        load(yields); assert(yields[1][0]==5);
    }
    int canal=key("BUILD_CHM_CANAL"),road=key("BUILD_ROAD");
    GC.builds[canal]={atoi(argv[1]),key("TECH_MACHINERY")};
    GC.builds[road]={atoi(argv[2]),key("TECH_THE_WHEEL")};
    GC.quick.percent=atoi(argv[3]); GC.era.percent=atoi(argv[4]); GC.terrain=atoi(argv[5]);
    int rate=atoi(argv[6]);
    for (int i=0;i<14;++i) tiles[i].id=i;
    CvPlayer& p=players[0];
    players[1].id=players[1].team=1; players[2].id=2;
    CvPlot& center=tiles[0];
    tiles[1].water=tiles[6].water=true;
    assert(!Eligible(p,Canals)); // consecutive water across the wrap
    tiles[3].water=true;
    assert(Eligible(p,Canals) && !AllowsBuild(center,0,canal));
    give(p,Canals);
    assert(!p.canBuild(&center,canal));
    teams[0].known.insert(key("TECH_MACHINERY"));
    assert(p.canBuild(&center,canal));
    assert((center.getBuildTime(canal,0)+rate-1)/rate==6);
    center.hill=true; assert(!Eligible(p,Canals)); center.hill=false;
    tiles[3].blocked=true; assert(!Eligible(p,Canals)); tiles[3].blocked=false;
    center.owner=1; assert(!AllowsBuild(center,0,canal)); center.owner=0;
    CvUnit ship; ship.domain=DOMAIN_SEA;
    assert(!center.isValidDomainForLocation(ship));
    center.improvement=key("IMPROVEMENT_CHM_CANAL");
    assert(center.isValidDomainForLocation(ship) && !Eligible(p,Canals));
    center.pillaged=true; assert(!center.isValidDomainForLocation(ship));

    give(p,CaravanRoads);
    tiles[7].city=true; tiles[8].owner=1; tiles[9].route=2;
    TradeConnection route={0,DOMAIN_LAND,{{7},{8},{9},{10},{11},{12},{13}}};
    GC.m_aTradeConnections={route,route,{1,DOMAIN_LAND,{{12}}},{0,DOMAIN_SEA,{{13}}}};
    Turn(p); assert(tiles[10].route==-1);
    give(p,494); // G94 bypasses the Wheel
    Turn(p); assert(tiles[10].route==1 && tiles[11].route==1 && tiles[12].route==-1 && tiles[13].route==-1);
    assert(tiles[7].route==-1 && tiles[8].route==-1 && tiles[9].route==2);
    GC.state.owned.pop_back(); teams[0].known.insert(key("TECH_THE_WHEEL"));
    Turn(p); assert(tiles[12].route==1 && tiles[13].route==1);

    const int science=key("TECH_MILITARY_SCIENCE"),radar=key("TECH_RADAR");
    give(p,Spotters); give(players[1],Spotters);
    assert(p.grants.empty());
    teams[0].known.insert(science); OnTech(0,science);
    assert(p.deployments==1 && p.grants.at(0)=="UNITCLASS_CHM_OBSERVATION_BALLOON" && players[1].grants.empty());
    teams[0].known.insert(radar); OnTech(0,radar);
    assert(p.grants.size()==1);
    give(players[2],Spotters); assert(players[2].grants.at(0)=="UNITCLASS_CHM_DRONE");
    CvUnit siege,balloon,drone;
    siege.where=&center; siege.combat=key("UNITCOMBAT_SIEGE");
    balloon.type=key("UNIT_CHM_OBSERVATION_BALLOON"); drone.type=key("UNIT_CHM_DRONE");
    center.units={&siege,&balloon};
    assert(siege.GetRange()==3 && siege.cityBonus()==0);
    tiles[2].units={&drone};
    assert(siege.GetRange()==3 && siege.cityBonus()==10 && siege.cityBonus(false)==0);
    siege.m_iExtraRange=1; assert(siege.GetRange()==3 && siege.cityBonus()==10);
    center.units.pop_back(); siege.m_iExtraRange=0;
    drone.owner=1; assert(siege.GetRange()==2 && siege.cityBonus()==0);
    drone.owner=0; drone.dead=true; assert(siege.GetRange()==2);
    drone.dead=false; siege.combat=key("UNITCOMBAT_ARCHER"); assert(siege.GetRange()==2);
    std::cout<<"Passed Canal, Quick build time, G94 and Wheel, Caravan, Balloon and Drone cases.\n";
}
