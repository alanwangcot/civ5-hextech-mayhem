#include <algorithm>
#include <cassert>
#include <climits>
#include <cstdlib>
#include <cstring>
#include <iostream>
#include <set>
#include "../../native/engineering/CHMEngineering.h"

using PlayerTypes=int; using BuildTypes=int; using ImprovementTypes=int;
using TechTypes=int; using TeamTypes=int; using DirectionTypes=int; using RouteTypes=int;
using TerrainTypes=int; using FeatureTypes=int; using PlotTypes=int;
enum { NO_TERRAIN=-1, PLOT_HILLS=1, FEATURE_FOREST=11, FEATURE_JUNGLE=12, ROUTE_ROAD=1, ROUTE_RAILROAD=2, TRUE=1, FALSE=0 };
using DomainTypes=int; using UnitTypes=int; using byte=unsigned char;
enum { UNITAI_TRADE_UNIT=1 };
enum { NO_ROUTE=-1, NO_IMPROVEMENT=-1, NO_PLAYER=-1, NO_TEAM=-1, NO_FEATURE=-1, NO_TECH=-1,
       NO_DIRECTION=-1, NO_DOMAIN=-1, DOMAIN_SEA=0, DOMAIN_LAND, DOMAIN_AIR, DOMAIN_IMMOBILE,
       NUM_DIRECTION_TYPES=6, MAX_MAJOR_CIVS=3, MAX_PLAYERS=3, BARBARIAN_TEAM=2 };
#define VALIDATE_OBJECT
#define CvAssertMsg(c,m)
#define CvAssert assert
#define FAssert assert
#define MAX_INT INT_MAX
struct IDInfo { int eOwner=0,iID=0; };
static int key(const std::string& name) {
    static std::map<std::string,int> ids;
    return ids.emplace(name,int(ids.size())+1).first->second;
}
struct CvUnit : IDInfo {
    int type=0,owner=0,combat=0,m_iExtraRange=0,domain=DOMAIN_LAND;
    bool dead=false,embarked=false,military=false,jumped=false,m_bImmobile=false,trade=false;
    int m_iCanMoveImpassableCount=0;
    enum {MOVEFLAG_PRETEND_CORRECT_EMBARK_STATE=1,MOVEFLAG_PRETEND_UNEMBARKED=2,
          MOVEFLAG_PRETEND_EMBARKED=4,MOVEFLAG_STAY_ON_LAND=8,MOVEFLAG_DECLARE_WAR=16};
    struct Promotions {
        bool GetAllowFeaturePassable(int) const {return false;}
        bool GetAllowTerrainPassable(int) const {return false;}
    } m_Promotions;
    struct Info {int GetRange() const {return 2;}} info, *m_pUnitInfo=&info;
    CvPlot* where=nullptr;
    int getUnitType() const {return type;} int getOwner() const {return owner;}
    int getUnitCombatType() const {return combat;} int getDomainType() const {return domain;}
    int getX() const {return 0;} int getY() const {return 0;} CvPlot* plot() const {return where;}
    bool isDelayedDeath() const {return dead;} bool isEmbarked() const {return embarked;}
    bool isCargo() const {return false;} bool canLoad(const CvPlot&) const {return false;}
    int GetID() const {return iID;} int getTeam() const {return owner;}
    bool IsCombatUnit() const {return military;} int GetBaseCombatStrength() const {return military?20:0;}
    bool canMoveAllTerrain() const {return false;} bool IsHoveringUnit() const {return false;}
    bool isHuman() const {return true;} bool IsIgnoreZOC() const {return false;}
    bool IsEmbarkAllWater() const {return false;} bool CanEverEmbark() const {return domain==DOMAIN_LAND;}
    bool canEmbarkOnto(const CvPlot&,const CvPlot&) const {return CanEverEmbark();}
    bool isTrade() const {return trade;} bool isInvisible(int,bool) const {return false;}
    bool canMakeTradeRoute(const CvPlot*) const;
    bool canChangeTradeUnitHomeCity(const CvPlot*) const;
    bool canChangeTradeUnitHomeCityAt(const CvPlot*,int,int) const;
    bool AreUnitsOfSameType(const CvUnit& u,bool) const {return domain==u.domain && military==u.military;}
    bool IsImmobile() const {return m_bImmobile;} bool flatMovementCost() const {return false;}
    bool ignoreTerrainCost() const {return false;} int getExtraMoveDiscount() const {return 0;}
    bool IsRoughTerrainEndsTurn() const {return false;} bool isHillsDoubleMove() const {return false;}
    bool isTerrainDoubleMove(int) const {return false;} bool isFeatureDoubleMove(int) const {return false;}
    bool canEnterTerritory(int,bool,bool,int) const {return true;}
    bool isFeatureImpassable(int) const {return false;} bool isTerrainImpassable(int) const {return false;}
    bool isNoRevealMap() const {return false;} bool willRevealByMove(const CvPlot&) const {return false;}
    int getArea() const {return 0;} int baseMoves(int=NO_DOMAIN) const {return 4;} int maxMoves() const {return 240;}
    bool jumpToNearestValidPlot() {jumped=true;return true;} void kill(bool) {dead=true;}
    bool canEnterTerrain(const CvPlot&,byte=0) const;
    bool PlotValid(CvPlot*) const;
    bool IsCanDefend(const CvPlot*) const;
    int SearchRange(int) const;
    int cityAttackModifier() const {return 0;}
    int GetRange() const;
    int cityBonus(bool attack=true,bool ranged=true) const;
};
struct CvCity {
    bool revealed=true;
    const CvPlot* where=nullptr;
    const CvPlot* plot() const {return where;}
    int getOwner() const;
    bool isCoastal(int=-1) const;
    int getTeam() const {return 0;}
    bool isRevealed(int,bool debug) const {return revealed || debug;}
};
struct CvPlot {
    int id=0,owner=0,route=-1,improvement=-1;
    int terrain=0,feature=NO_FEATURE;
    bool lake=false,dirty=false,visible=true;
    mutable CvCity town;
    bool water=false,hill=false,city=false,blocked=false,pillaged=false,mountain=false,routePillaged=false,revealed=true;
    std::set<int> rivers;
    std::vector<CvUnit*> units;
    int getX() const {return id;} int getY() const {return 0;} int getOwner() const {return owner;}
    int getNumUnits() const {return int(units.size());} CvUnit* getUnitByIndex(int i) const {return units.at(i);}
    bool isCity() const {return city;} bool isWater() const {return water;} bool isMountain() const {return mountain;}
    bool isRiverCrossing(int d) const {return rivers.count(d)!=0;}
    bool canTrain(int,bool=false,bool=false) const;
    const CvPlot* area() const {return this;}
    int getNumTiles() const {return 20;} int getNumTotalResources() const {return 0;}
    bool isAdjacentToLand_Cached() const {return true;}
    bool isRiver() const {return !rivers.empty();} bool isLake() const {return lake;}
    bool isHills() const {return hill;} bool isCoastalLand(int=-1) const;
    int getLandmass() const {return lake?1:0;} int getPlotType() const {return hill;}
    bool IsRoutePillaged() const {return routePillaged;} bool isRoughGround() const {return hill;}
    bool isValidRoute(const CvUnit*) const {return route!=NO_ROUTE && !routePillaged;}
    bool IsAllowsWalkWater(int) const {return false;} bool isRevealed(int,bool debug=false) const {return revealed || debug;}
    bool isVisible(int,bool debug=false) const {return (visible && revealed) || debug;}
    int getRevealedImprovementType(int team,bool debug=false) const {return isRevealed(team,debug)?improvement:NO_IMPROVEMENT;}
    int getRevealedRouteType(int team,bool debug=false) const {return isRevealed(team,debug)?route:NO_ROUTE;}
    void setLayoutDirty(bool value) {dirty=value;}
    int getTeam() const {return owner;} int getArea() const {return water?1:0;}
    CvCity* getPlotCity() const {town.where=this;return city?&town:nullptr;}
    bool isEnemyCity(const CvUnit& u) const {return city && owner!=u.owner;}
    bool isFriendlyCity(const CvUnit& u,bool) const {return city && owner==u.owner;}
    bool isVisibleEnemyUnit(const CvUnit*) const {return false;}
    IDInfo* headUnitNode() const {return units.empty()?nullptr:units[0];}
    IDInfo* nextUnitNode(const IDInfo*) const {assert(units.size()==1);return nullptr;}
    int getNumFriendlyUnitsOfType(const CvUnit*,bool=false) const;
    int movementCost(const CvUnit*, const CvPlot*, int=0) const;
    bool isImpassable() const {return blocked;} bool isFlatlands() const {return !water && !hill;}
    int getImprovementType() const {return improvement;} int getRouteType() const {return route;}
    int getTerrainType() const {return terrain;} int getFeatureType() const {return feature;}
    bool IsImprovementPillaged() const {return pillaged;} bool canHaveImprovement(int,int,bool) const {return !blocked;}
    bool canBuild(int b,int p,bool,bool) const {return ChmEngineering::AllowsBuild(*this,p,b);}
    bool isValidDomainForAction(const CvUnit&) const;
    bool isValidDomainForLocation(const CvUnit&) const;
    int getBuildTime(int,int) const;
    void changeBuildProgress(int b,int work,int p) {
        assert(b==key("BUILD_ROAD") && work>=getBuildTime(b,p)); route=1;
    }
} tiles[14];
int CvCity::getOwner() const {return plot()->getOwner();}
CvPlot* plotXYWithRangeCheck(int x,int,int dx,int dy,int radius) {
    // Straight line of plots for the distance checks.
    return !dy && abs(dx)<=radius && x+dx>=0 && x+dx<14 ? tiles+x+dx : nullptr;
}
CvPlot* plotDirection(int x,int,int d) {
    if(x==0) return tiles+1+d;
    if(x<=6 && (x+2)%6==d) return tiles;
    if(x<=6 && (x+1)%6==d) return tiles+1+x%6;
    return nullptr;
}
int directionXY(const CvPlot* a,const CvPlot* b) {
    for(int d=0;d<6;++d) if(plotDirection(a->id,0,d)==b) return d;
    return NO_DIRECTION;
}
const CvUnit* GetPlayerUnit(const IDInfo& info) {return static_cast<const CvUnit*>(&info);}
struct CvPlayer {
    int id=0,team=0,deployments=0;
    bool minor=false;
    int friendOf=NO_PLAYER;
    bool isMinorCiv() const {return minor;}
    CvPlayer* GetMinorCivAI() {return this;}
    bool IsFriends(int player) const {return friendOf==player;}
    std::vector<std::string> grants;
    unsigned tradeLimit=4;
    bool fasterInHills=false;
    const CvPlayer* GetTrade() const {return this;}
    unsigned GetNumTradeRoutesPossible() const {return tradeLimit;}
    std::vector<CvUnit> returnedTraders;
    void initUnit(int type,int x,int y,int ai) {
        assert((type==key("UNIT_CARGO_SHIP") || type==key("UNIT_CARAVAN")) && ai==UNITAI_TRADE_UNIT && y==0);
        returnedTraders.emplace_back();
        CvUnit& unit=returnedTraders.back();
        unit.where=&tiles[x]; unit.domain=type==key("UNIT_CARGO_SHIP")?DOMAIN_SEA:DOMAIN_LAND;
        unit.trade=true; unit.owner=id;
    }
    std::vector<CvUnit*> units;
    CvUnit* firstUnit(int* i) {*i=-1;return nextUnit(i);}
    CvUnit* nextUnit(int* i) {return ++*i<int(units.size())?units[*i]:nullptr;}
    CvUnit* getUnit(int id) {return units.at(id);}
    int getImprovementCount(int type) const {
        return std::count_if(tiles,tiles+14,[&](const CvPlot& t){return t.owner==id && t.improvement==type;});
    }
    int GetRouteGoldMaintenanceMod() const {return 0;} int getRouteCostPercent() const {return 100;}
    const CvPlayer& getHandicapInfo() const {return *this;}
    bool IsRiverTradeRoad() const {return false;}
    bool IsFasterAlongRiver() const {return false;} bool IsFasterInHills() const {return fasterInHills;}
    bool IsMoveFriendlyWoodsAsRoad() const {return false;} bool isBorderObstacle() const {return false;}
    CvPlayer* GetPlayerTraits() {return this;}
    bool IsAbleToCrossMountains() const {return false;} bool IsEmbarkedToLandFlatCost() const {return false;}
    int GetID() const {return id;} int getTeam() const {return team;}
    int GetCurrentEra() const {return 0;} bool isAlive() const {return true;}
    bool canBuild(const CvPlot*,int,bool=false,bool=false,bool=true,bool=true) const;
} players[MAX_MAJOR_CIVS];
using CvPlayerAI=CvPlayer; using CvPlayerTraits=CvPlayer;
struct CvTreasury {
    CvPlayer* m_pPlayer;
    int m_iBaseImprovementGoldMaintenance;
    int GetImprovementGoldMaintenance() const;
};
struct CvTeamTechs {
    bool isBridgeBuilding() const {return true;} int getRouteChange(int) const {return 0;}
    int openTo=NO_TEAM,enemy=1;
    bool isBorderObstacle() const {return false;} bool IsAllowsOpenBordersToTeam(int other) const {return openTo==other;}
    std::set<int> known;
    bool HasTech(int tech) const {return known.count(tech)!=0;}
    bool canEmbarkAllWaterPassage() const {return false;}
    bool isAtWar(int other) const {return other==enemy;}
    int getBuildTimeChange(int) const {return 0;} CvTeamTechs* GetTeamTechs() {return this;}
} teams[MAX_MAJOR_CIVS];
using CvTeam=CvTeamTechs;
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
    int m_iOriginX=0,m_iOriginY=0,m_iID=0;
    int m_iDestX=m_aPlotList.empty()?0:m_aPlotList.back().m_iX,m_iDestY=0;
    int m_eDestOwner=tiles[m_iDestX].owner;
};
using TradeConnectionList=std::vector<TradeConnection>;
struct CvPlayerTrade {
    static int GetTradeUnit(int domain) {
        assert(domain==DOMAIN_SEA || domain==DOMAIN_LAND);
        return key(domain==DOMAIN_SEA?"UNIT_CARGO_SHIP":"UNIT_CARAVAN");
    }
};
struct CvLandmass {int size; int getNumTiles() const {return size;}};
struct CvUnitEntry {
    bool trade;
    int GetDomainType() const {return DOMAIN_SEA;}
    bool IsTrade() const {return trade;}
    bool IsPrereqResources() const {return false;}
    int GetMinAreaSize() const {return 10;}
};
struct Game {
    CvUnitEntry shipTypes[2]={{false},{true}};
    CvUnitEntry* getUnitInfo(int type) {return &shipTypes[type];}
    int getMIN_WATER_SIZE_FOR_OCEAN() const {return 10;}
    CvLandmass waterBodies[2]={{20},{1}};
    CvLandmass* getLandmass(int i) {return &waterBodies[i];} CvPlot* plotUnchecked(int x,int) {return tiles+x;}
    int getRIVER_EXTRA_MOVEMENT() const {return 10;} int getHILLS_EXTRA_MOVEMENT() const {return 1;}
    struct Feature {int cost; int getMovementCost() const {return cost;}} woods{2},other{1};
    Feature* getFeatureInfo(int f) {return f==FEATURE_FOREST || f==FEATURE_JUNGLE ? &woods : &other;}
    int getMovementCost() const {return 1;}
    struct Road {int getMovementCost() const {return 30;} int getFlatMovementCost() const {return 30;}} road;
    Road* getRouteInfo(int) {return &road;}
    int getMOVE_DENOMINATOR() const {return 60;} int getDEEP_WATER_TERRAIN() const {return 2;}
    int getSHALLOW_WATER_TERRAIN() const {return 1;}
    int getZONE_OF_CONTROL_ENABLED() const {return 1;} int getPLOT_UNIT_LIMIT() const {return 1;}
    struct Speed {int percent; int getBuildPercent() const {return percent;}} quick,era;
    int terrain; int getBuildModifier() const {return terrain;} int GetEra() const {return 0;}
    bool IsPermanent() const {return false;} Game* getImprovementInfo(int) {return this;}
    int getInfoTypeForString(const char* s,bool=false) {return key(s);}
    const char* GetType() const {return "IMPROVEMENT_CHM_CANAL";}
    const char* GetArtDefineTag() const {return "ART_DEF_IMPROVEMENT_CHM_CANAL";}
    std::map<int,CvBuildInfo> builds; CvBuildInfo* getBuildInfo(int b) {return &builds.at(b);}
    int getNumBuildInfos() const {return 0;}
    int improvementCount=2;
    int getNumImprovementInfos() const {return improvementCount;}
    Game* getTerrainInfo(int) {return this;} Game* getTechInfo(int) {return this;}
    Speed& getGameSpeedInfo() {return quick;} Speed& getStartEraInfo() {return era;}
    ChmEffects::State state; ChmEffects::State& GetChmEffects() {return state;}
    TradeConnectionList m_aTradeConnections;
    bool EmptyTradeRoute(int i) {
        assert(m_aTradeConnections.at(i).m_eOriginOwner!=NO_PLAYER);
        m_aTradeConnections[i]={NO_PLAYER,NO_DOMAIN,{}};
        return true;
    }
    Game* GetGameTrade() {return this;} Game& getGame() {return *this;} Game& getMap() {return *this;}
    int numPlots() const {return 14;} CvPlot* plotByIndexUnchecked(int i) {return tiles+i;}
    CvPlot* plot(int x,int) {return tiles+x;}
} GC;
using CvMap=Game; using CvGameTrade=Game; using CvTerrainInfo=Game; using CvFeatureInfo=Game::Feature; using CvRouteInfo=Game::Road;
struct CvAStarNode {int m_iX,m_iY=0;};
#include "trade_cache.inc"
struct CvAStar {
    int player=0;
    TradePathCacheData data{};
    void* GetScratchBuffer() {return &data;} int GetInfo() const {return player;}
};
namespace CvUnitMovement {
    void GetCostsForMove(const CvUnit*,const CvPlot*,const CvPlot*,int,int&,int&,int&);
    bool ConsumesAllMoves(const CvUnit*,const CvPlot*,const CvPlot*);
    bool CostsOnlyOne(const CvUnit*,const CvPlot*,const CvPlot*);
    bool IsSlowedByZOC(const CvUnit*,const CvPlot*,const CvPlot*);
    int MovementCost(const CvUnit*,const CvPlot*,const CvPlot*,int,int,int=0);
    int MovementCostNoZOC(const CvUnit*,const CvPlot*,const CvPlot*,int,int,int=0);
}
namespace ChmSilverGold {
    bool CrossMountains(const CvPlayer&) {return false;}
    int MovementCost(const CvUnit&,const CvPlot&,const CvPlot&,int base) {return base;}
}
namespace ChmEffects {
    Owned* State::Find(int p,int c) {for (auto& x:owned) if(x.player==p && x.card==c) return &x;return nullptr;}
    void QueueReward(CvPlayer& p,int card,const char* name) {assert(card==556);p.grants.push_back(name);}
    void OnCapitalReady(CvPlayer& p) {++p.deployments;}
}
namespace ChmPrismatic {enum {Alpine=153}; bool Has(int p,int c) {return GC.state.Find(p,c)!=nullptr;}}
namespace ChmConcept {bool Shield(const CvUnit&) {return false;}}
namespace ChmPoolCiv {enum {Rivers}; bool Has(int,int) {return false;} bool EarlierBuild(const CvPlayer&,int) {return false;}}
namespace ChmPoolSG {
    bool RiverRoad(const CvUnit&,const CvPlot&,const CvPlot&) {return false;}
    int RoadCost100(const CvPlayer&,int base) {return 100*base;}
    bool Has(int p,int c) {return GC.state.Find(p,c)!=nullptr;}
    int FeatureTime(const CvPlot&,int,int,int n) {return n;}
}
namespace ChmPoolP {enum {Forts=1,Immunity};bool has(int,int) {return false;}}
enum {NUM_YIELD_TYPES=6};
namespace Firaxis {
    template<class T, int N> struct Array {
        T data[N];
        Array() {std::fill(data,data+N,99);}
        T& operator[](int i) {return data[i];}
    };
}
using YieldTable=std::vector<Firaxis::Array<int,NUM_YIELD_TYPES>>;
using CvImprovementEntry=Game;
struct CvDllImprovementInfo {
    unsigned int m_uiRefCount;
    CvImprovementEntry* m_pImprovementInfo;
    const char* m_canalArt;
    CvDllImprovementInfo(CvImprovementEntry*,const char* art=nullptr);
    const char* GetType() const;
    const char* GetArtDefineTag() const;
};
using ICvImprovementInfo1=CvDllImprovementInfo;
struct CvDllGameContext {
    int GetNumImprovementInfos();
    ICvImprovementInfo1* GetImprovementInfo(ImprovementTypes);
};
#include "actual.inc"

// The real coastal building transitions run separately in CanalCities.cpp.
void ChmEngineering::LandAhoyPorts(CvPlayer& player,ChmEffects::Owned* item) {
    if (item) item->aux=1;
    else RecheckSeaTrade(&player);
}

using namespace ChmEngineering;
static void give(CvPlayer& p,int card) {
    GC.state.owned.push_back({p.id,card});
    Pick(p,GC.state.owned.back());
}

static void checkAlpine(CvPlayer& p) {
    CvPlot& from=tiles[0];
    CvPlot& to=tiles[2];
    CvUnit unit;
    unit.where=&from;
    auto cost=[&](int expected) {
        assert(to.movementCost(&unit,&from)==expected);
        assert(CvUnitMovement::MovementCost(&unit,&from,&to,4,240)==expected);
        assert(CvUnitMovement::MovementCostNoZOC(&unit,&from,&to,4,240)==expected);
    };
    auto compare=[&](int ordinary,int inca) {
        cost(ordinary);
        p.fasterInHills=true;
        cost(inca);
        p.fasterInHills=false;
        GC.state.owned.push_back({p.id,ChmPrismatic::Alpine});
        cost(inca);
        GC.state.owned.pop_back();
    };
    to.hill=true;
    compare(120,60);
    to.feature=FEATURE_FOREST;
    compare(180,60); // A civilian also ignores the feature cost on Hills.
    unit.military=true;
    to.feature=FEATURE_JUNGLE;
    compare(180,60);
    from.rivers={directionXY(&from,&to)};
    compare(240,240);
    from.route=to.route=ROUTE_ROAD;
    compare(30,30); // Bridged roads still use the cheaper route.
    from.route=to.route=NO_ROUTE;
    from.rivers.clear();
    to.hill=false;
    compare(120,120);
    to.feature=NO_FEATURE;
}

static void checkCityCanalArt(CvDllGameContext& dll) {
    const int canal=key("IMPROVEMENT_CHM_CANAL");
    const int firstQuay=GC.getNumImprovementInfos()+575;
    assert(dll.GetNumImprovementInfos()==firstQuay+63 && !dll.GetImprovementInfo(firstQuay+63));
    CvPlot& center=tiles[0];
    center.city=true;
    auto art=[&](bool debug=false) {return CanalArt(center,NO_IMPROVEMENT,ROUTE_ROAD,0,debug);};
    for(int mask=0;mask<64;++mask) {
        for(int d=0;d<6;++d) {
            CvPlot& side=tiles[d+1];
            side.water=!(mask & (1<<d)); // coast alone never creates a city quay
            side.improvement=side.water ? NO_IMPROVEMENT : canal;
        }
        assert(art()==(mask ? firstQuay+mask-1 : NO_IMPROVEMENT));
        if(mask) {
            auto info=dll.GetImprovementInfo(art());
            std::string type="IMPROVEMENT_CHM_CANAL_"+std::to_string(575+mask);
            assert(info && type==info->GetType() && "ART_DEF_"+type==info->GetArtDefineTag());
            delete info;
        }
    }
    assert(center.improvement==NO_IMPROVEMENT && !IsCanal(center));
    for(int i=2;i<=6;++i) tiles[i].improvement=NO_IMPROVEMENT;
    CvPlot& side=tiles[1];
    auto exitArt=[&](bool debug=false) {return CanalArt(side,canal,NO_ROUTE,0,debug);};
    const int toCity=GC.getNumImprovementInfos()+(1<<3)-1;
    assert(art()==firstQuay && exitArt()==toCity);
    side.revealed=false;
    assert(art()==NO_IMPROVEMENT && art(true)==firstQuay);
    side.revealed=true;
    side.pillaged=true;
    assert(art()==NO_IMPROVEMENT);
    side.visible=false; // don't disclose pillaging through fog
    assert(art()==firstQuay);
    side.pillaged=false;
    center.visible=false;
    RefreshCanalNeighbours(side,0);
    assert(center.dirty && exitArt()==toCity);
    center.dirty=false;
    center.town.revealed=false; // explored land with an undiscovered city
    RefreshCanalNeighbours(side,0);
    assert(!center.dirty && art()==NO_IMPROVEMENT && exitArt()==canal);
    assert(art(true)==firstQuay && exitArt(true)==toCity);
    center.town.revealed=true;
    center.revealed=false;
    RefreshCanalNeighbours(side,0);
    assert(!center.dirty && art()==NO_IMPROVEMENT && exitArt()==canal);
    center.revealed=true;
    center.city=false;
    assert(art()==NO_IMPROVEMENT && exitArt()==canal);
}

static void checkCanalShorelines() {
    const int canal=key("IMPROVEMENT_CHM_CANAL");
    auto exits=[&](int water,int canals,int cities=0,int hidden=0) {
        for(int d=0;d<6;++d) {
            CvPlot& side=tiles[d+1];
            side.water=(water & (1<<d))!=0;
            side.improvement=(canals & (1<<d)) ? canal : NO_IMPROVEMENT;
            side.city=(cities & (1<<d))!=0;
            side.revealed=!(hidden & (1<<d));
        }
        int art=CanalArt(tiles[0],canal,NO_ROUTE,0,false);
        return art==canal ? 0 : art-GC.getNumImprovementInfos()+1;
    };
    for(int rotation=0;rotation<6;++rotation) {
        auto bit=[&](int d) {return 1<<((d+rotation)%6);};
        const int ne=bit(0),e=bit(1),se=bit(2),sw=bit(3),nw=bit(5);
        // City east and Canal southwest. The northern shore wraps across bit zero.
        assert(exits(nw|ne,sw,e)==(nw|sw|e));
        assert(exits(nw|ne,sw,e,nw)==(ne|sw|e)); // hidden northwest
        assert(exits(nw|ne,sw|se,e)==(nw|sw|se|e));
        assert(exits(nw|ne|se|sw,e)==(nw|sw|e)); // two separate shores
        assert(exits(nw|ne|e,0)==ne); // center a lone outlet
    }
    const int ring=exits(63,0);
    assert(ring && !(ring & (ring-1)));
}

static void checkCanalArt() {
    const int canal=key("IMPROVEMENT_CHM_CANAL");
    CvPlot& center=tiles[0];
    center.improvement=canal;
    auto art=[&](int route) {return CanalArt(center,canal,route,0,false);};
    assert(art(NO_ROUTE)==canal);
    assert(CanalArt(center,NO_IMPROVEMENT,ROUTE_ROAD,0,false)==NO_IMPROVEMENT);
    CvDllGameContext dll;
    GC.improvementCount=32;
    for(int d=0;d<6;d++) {
        CvPlot& neighbor=tiles[1+d];
        neighbor.improvement=canal;
        assert(art(NO_ROUTE)==32+(1<<d)-1);
        assert(CanalArt(neighbor,canal,NO_ROUTE,0,false)==32+(1<<((d+3)%6))-1);
        neighbor.improvement=NO_IMPROVEMENT;
    }
    const int terrain[]={key("TERRAIN_GRASS"),key("TERRAIN_DESERT"),key("TERRAIN_TUNDRA"),key("TERRAIN_SNOW")};
    const int routes[]={NO_ROUTE,ROUTE_ROAD,ROUTE_RAILROAD};
    for(int mask=0;mask<64;mask++) {
        for(int d=0;d<6;d++) {
            bool joins=(mask & (1<<d))!=0;
            tiles[d+1].improvement=joins && d%2 ? canal : NO_IMPROVEMENT;
            tiles[d+1].water=joins && !(d%2);
        }
        for(int material=0;material<4;material++) {
            center.terrain=terrain[material];
            for(int span=0;span<3;span++) {
                center.route=routes[span];
                int index=mask+64*span+192*std::min(material,2);
                int id=art(center.route);
                assert(id==(index ? 32+index-1 : canal));
                auto info=dll.GetImprovementInfo(id);
                std::string type="IMPROVEMENT_CHM_CANAL";
                if(index) type+="_"+std::to_string(index);
                assert(info && type==info->GetType() && "ART_DEF_"+type==info->GetArtDefineTag());
                delete info;
                center.routePillaged=true;
                assert(art(center.route)==art(NO_ROUTE));
                center.routePillaged=false;
            }
        }
    }
    center.terrain=terrain[0];
    tiles[1].revealed=false; tiles[6].revealed=false;
    assert(art(NO_ROUTE)==32+30-1); // unseen water, Canal and bridge
    assert(CanalArt(center,canal,NO_ROUTE,0,true)==32+63-1);
    RefreshCanalNeighbours(center,0);
    assert(tiles[2].dirty && !tiles[1].dirty && !tiles[6].dirty);
    assert(center.improvement==canal && IsCanal(center));
    checkCanalShorelines();
    for (int i=0;i<7;++i) {tiles[i]=CvPlot(); tiles[i].id=i;}
    checkCityCanalArt(dll);
    GC.improvementCount=2;
    for (int i=0;i<7;++i) {tiles[i]=CvPlot(); tiles[i].id=i;}
}

static void checkCanalTrade() {
    const int canal=key("IMPROVEMENT_CHM_CANAL");
    CvPlot &cut=tiles[0], &lakePort=tiles[1], &port=tiles[3], &atlantis=tiles[5];
    cut.improvement=canal;
    lakePort.city=port.city=atlantis.city=tiles[6].city=tiles[7].city=true;
    tiles[2].water=tiles[2].lake=true;
    tiles[4].water=true;
    atlantis.owner=1; atlantis.water=true;
    CvUnit idle;
    idle.domain=DOMAIN_SEA; idle.trade=true;
    assert(idle.canMakeTradeRoute(&lakePort));

    TradeConnectionList& routes=GC.m_aTradeConnections;
    routes={
        {0,DOMAIN_SEA,{{3},{0},{1}},3}, // still coastal, but route crosses the cut
        {1,DOMAIN_SEA,{{5},{0},{3}},5}, // foreign Cargo Ship
        {0,DOMAIN_SEA,{{1},{2},{3}},1}, // lake route loses its qualifying home port
        {0,DOMAIN_SEA,{{3},{4},{5}},3}, // otherwise unaffected
        {1,DOMAIN_SEA,{{5},{4},{3}},5}, // Atlantis remains a port on the ocean
        {0,DOMAIN_LAND,{{1},{0},{6}},1}
    };
    const TradeConnectionList saved=routes;
    cut.pillaged=true;
    RecheckSeaTrade();
    for(int i=0;i<3;++i) assert(routes[i].m_eOriginOwner==NO_PLAYER);
    // Both interrupted routes have already freed slots before the cap falls.
    players[0].tradeLimit=2;
    EnforceCanalCapacity(players[0]);
    players[0].tradeLimit=4;
    cut.improvement=NO_IMPROVEMENT; cut.pillaged=false;
    RecheckSeaTrade(); // removing a pillaged Canal cannot return a second Ship
    assert(routes[3].m_eOriginOwner==0 && routes[4].m_eOriginOwner==1 && routes[5].m_eOriginOwner==0);
    auto& ours=players[0].returnedTraders;
    auto& theirs=players[1].returnedTraders;
    assert(ours.size()==2 && ours[0].plot()==&port && ours[1].plot()==&lakePort);
    assert(theirs.size()==1 && theirs[0].plot()==&atlantis);
    assert(ours[0].canMakeTradeRoute(&port) && theirs[0].canMakeTradeRoute(&atlantis));
    assert(lakePort.isCoastalLand(0) && !lakePort.isCoastalLand());
    for(CvUnit* ship : {&idle,&ours[1]}) {
        assert(!ship->canMakeTradeRoute(&lakePort));
        assert(ship->canChangeTradeUnitHomeCity(&lakePort));
        assert(ship->canChangeTradeUnitHomeCityAt(&lakePort,3,0));
        assert(!ship->canChangeTradeUnitHomeCityAt(&lakePort,5,0)); // foreign
        assert(!ship->canChangeTradeUnitHomeCityAt(&lakePort,6,0)); // inland
    }
    tiles[4].water=false;
    assert(!idle.canChangeTradeUnitHomeCityAt(&lakePort,3,0)); // stale choice
    tiles[4].improvement=canal;
    assert(idle.canChangeTradeUnitHomeCityAt(&lakePort,3,0));
    cut.improvement=canal;
    assert(idle.canMakeTradeRoute(&lakePort)); // port restored
    cut.improvement=NO_IMPROVEMENT;
    idle.domain=DOMAIN_LAND;
    assert(idle.canMakeTradeRoute(&lakePort) && idle.canChangeTradeUnitHomeCityAt(&lakePort,6,0));

    // Dev 43 could save routes crossing an already pillaged Canal or a
    // replacement Farm. Keep the valid Canal on tile 4 and the Caravan.
    routes=saved;
    routes[1].m_aPlotList[1].m_iX=8;
    tiles[8].improvement=key("IMPROVEMENT_FARM");
    cut.improvement=canal; cut.pillaged=true;
    ours.clear(); theirs.clear();
    RecheckSeaTrade();
    RecheckSeaTrade();
    for(int i=0;i<3;++i) assert(routes[i].m_eOriginOwner==NO_PLAYER);
    assert(ours.size()==2 && ours[0].plot()==&port && ours[1].plot()==&lakePort);
    assert(theirs.size()==1 && theirs[0].plot()==&atlantis);
    assert(routes[3].m_eOriginOwner==0 && routes[4].m_eOriginOwner==1 && routes[5].m_eOriginOwner==0);
    routes.clear(); ours.clear(); theirs.clear();
    for(int i=0;i<14;++i) {tiles[i]=CvPlot(); tiles[i].id=i;}
}

static void checkCanalCapacity() {
    CvPlayer& owner=players[0];
    CvPlot &port=tiles[1], &town=tiles[3];
    port.city=town.city=tiles[5].city=true;
    tiles[2].water=tiles[4].water=true;
    tiles[5].owner=1;
    auto& routes=GC.m_aTradeConnections;
    routes={
        {0,DOMAIN_LAND,{{3},{1}},3,0,91}, // newest despite a reused low index
        {0,DOMAIN_SEA,{{1},{2},{3}},1,0,12},
        {1,DOMAIN_LAND,{{5},{3}},5,0,98},
        {0,DOMAIN_SEA,{{3},{4},{5}},3,0,77}
    };
    owner.tradeLimit=3;
    auto& returned=owner.returnedTraders;
    EnforceCanalCapacity(owner);
    assert(returned.empty() && !HasTradeCapacity(owner));
    owner.tradeLimit=1;
    EnforceCanalCapacity(owner);
    assert(returned.size()==2 && players[1].returnedTraders.empty());
    assert(returned[0].domain==DOMAIN_LAND && returned[0].plot()==&town);
    assert(returned[1].domain==DOMAIN_SEA && returned[1].plot()==&town);
    assert(routes[0].m_eOriginOwner==NO_PLAYER && routes[3].m_eOriginOwner==NO_PLAYER);
    assert(routes[1].m_iID==12 && routes[2].m_iID==98);
    for(CvUnit& trader : returned) {
        assert(!trader.canMakeTradeRoute(&town));
        assert(trader.canChangeTradeUnitHomeCityAt(&town,1,0));
    }
    owner.tradeLimit=2; // idle units do not consume an active slot
    assert(HasTradeCapacity(owner) && returned[0].canMakeTradeRoute(&town) && returned[1].canMakeTradeRoute(&town));
    owner.tradeLimit=1;
    GC.EmptyTradeRoute(1); // a normally expired route leaves room to renew
    assert(returned[1].canMakeTradeRoute(&town));
    owner.tradeLimit=0;
    assert(!returned[1].canMakeTradeRoute(&town));
    owner.tradeLimit=4;
    routes.clear(); returned.clear();
    for(int i=0;i<14;++i) {tiles[i]=CvPlot(); tiles[i].id=i;}
}

static void checkLandAhoyCoast(CvPlayer& p) {
    CvPlot& site=tiles[8];
    CvPlot& water=tiles[10]; // two hexes from site
    site.city=true;
    water.water=true; water.terrain=GC.getSHALLOW_WATER_TERRAIN();
    assert(!site.isCoastalLand() && !site.canTrain(0));
    give(p,LandShips);
    CvUnit ship,cargo;
    ship.domain=cargo.domain=DOMAIN_SEA;
    ship.military=cargo.trade=true;
    assert(!NearWater(site) && site.getPlotCity()->isCoastal() && site.isCoastalLand(100));
    assert(site.canTrain(0) && site.canTrain(1) && cargo.canMakeTradeRoute(&site));
    assert(TradePort(*site.getPlotCity(),0,true) && ship.PlotValid(&site));
    assert(!tiles[9].isCoastalLand()); // no new coastline for ordinary land
    site.city=false; assert(!site.isCoastalLand());
    site.city=true; site.owner=1; assert(!site.isCoastalLand() && !site.canTrain(0));
    site.owner=0;
    water.terrain=GC.getDEEP_WATER_TERRAIN(); assert(!site.isCoastalLand());
    water.lake=true; assert(site.isCoastalLand());
    tiles[7].city=true; assert(!tiles[7].isCoastalLand()); // three hexes
    GC.state.owned.pop_back();
    AfterRevoke(p,LandShips);
    assert(!site.isCoastalLand() && !site.canTrain(0) && !cargo.canMakeTradeRoute(&site));
    for(int i=0;i<14;++i) {tiles[i]=CvPlot(); tiles[i].id=i;}
}

static void checkOverlandTrade(CvPlayer& p) {
    CvPlot& river=tiles[1];
    CvPlot& lake=tiles[3];
    CvPlot& oasis=tiles[5];
    CvPlot& dry=tiles[7];
    river.city=lake.city=oasis.city=dry.city=true;
    river.rivers={1};
    tiles[4].water=tiles[4].lake=true;
    tiles[4].terrain=GC.getSHALLOW_WATER_TERRAIN();
    tiles[6].feature=key("FEATURE_OASIS");
    CvUnit cargo;
    cargo.trade=true; cargo.domain=DOMAIN_SEA;
    assert(!river.canTrain(1) && !cargo.canMakeTradeRoute(&river));
    assert(TradePort(*lake.getPlotCity(),0,true) && !cargo.canMakeTradeRoute(&lake));
    give(p,LandShips);
    assert(lake.getPlotCity()->isCoastal() && lake.canTrain(0));
    assert(lake.canTrain(1) && cargo.canMakeTradeRoute(&lake));
    tiles[4].water=false; // isolate river and oasis eligibility from the new lake ports
    for (CvPlot* home : {&river,&oasis}) {
        assert(!home->getPlotCity()->isCoastal() && !home->canTrain(0));
        assert(home->canTrain(1) && cargo.canMakeTradeRoute(home));
        assert(cargo.canChangeTradeUnitHomeCityAt(&dry,home->id,0));
        assert(TradePort(*home->getPlotCity(),0,true));
    }
    assert(!dry.canTrain(1) && !cargo.canMakeTradeRoute(&dry));
    assert(!cargo.canChangeTradeUnitHomeCityAt(&river,dry.id,0));
    assert(!TradePort(*dry.getPlotCity(),0,true));
    oasis.owner=1;
    assert(TradePort(*oasis.getPlotCity(),0,true) && !oasis.canTrain(1));
    assert(!TradePort(*river.getPlotCity(),1,true) && !cargo.canMakeTradeRoute(&oasis));
    p.tradeLimit=0; assert(!cargo.canMakeTradeRoute(&river)); p.tradeLimit=4;

    // The same finder can be reused by another player. Land has no terrain,
    // ownership or ocean-tech gate. Real ocean, ice and Harbor paths keep theirs.
    CvAStar finder;
    CvAStarNode start{1},step{8},ridge{9},exit{10};
    auto pass=[&](CvAStarNode& a,CvAStarNode& b){return TradeRouteWaterValid(&a,&b,0,nullptr,&finder);};
    auto cost=[&](CvAStarNode& a,CvAStarNode& b){return TradeRouteWaterPathCost(&a,&b,0,nullptr,&finder);};
    tiles[8].owner=NO_PLAYER;
    tiles[9].blocked=tiles[9].mountain=true;
    tiles[10].water=true; tiles[10].terrain=GC.getSHALLOW_WATER_TERRAIN();
    TradePathInitialize(nullptr,&finder);
    assert(pass(start,step) && pass(step,ridge) && pass(ridge,exit));
    assert(cost(start,step)==100 && cost(step,ridge)==100 && cost(ridge,exit)==100);
    assert(!WaterRouteValid(&start,&step,0,nullptr,&finder));
    tiles[8].owner=1;
    assert(pass(start,step) && cost(start,step)==1100); // normal enemy avoidance
    tiles[10].blocked=true; assert(!pass(ridge,exit)); tiles[10].blocked=false;
    tiles[10].terrain=GC.getDEEP_WATER_TERRAIN();
    assert(!pass(ridge,exit));
    finder.data.m_bCanEmbarkAllWaterPassage=true; assert(pass(ridge,exit));
    finder.player=1; TradePathInitialize(nullptr,&finder);
    assert(!pass(start,step) && !pass(step,ridge));

    // A closed Canal does not cut an overland route, but it can be the only
    // water access for one endpoint. Revocation returns only affected ships.
    CvPlot& port=tiles[11]; port.city=port.water=true;
    tiles[12].city=tiles[12].water=true; tiles[12].owner=1;
    CvPlot& cut=tiles[0]; cut.improvement=key("IMPROVEMENT_CHM_CANAL");
    river.rivers.clear(); // now depends on the adjacent Canal
    tiles[4].water=true; tiles[2].city=true; // second-ring lake port
    assert(TradePort(*river.getPlotCity(),0,true));
    auto& routes=GC.m_aTradeConnections;
    routes={{0,DOMAIN_SEA,{{3},{0},{5}},3}, {0,DOMAIN_SEA,{{11},{9},{3}},11},
            {0,DOMAIN_SEA,{{11},{5}},11}, {0,DOMAIN_SEA,{{11},{4},{3}},11},
            {0,DOMAIN_SEA,{{11},{1}},11}, {1,DOMAIN_SEA,{{12},{4},{3}},12},
            {1,DOMAIN_SEA,{{12},{3},{2}},12}};
    cut.pillaged=true;
    RecheckSeaTrade();
    assert(routes[4].m_eOriginOwner==NO_PLAYER && p.returnedTraders.size()==1);
    assert(routes[0].m_eOriginOwner==0 && routes[1].m_eOriginOwner==0 && routes[6].m_eOriginOwner==1);
    GC.state.owned.pop_back();
    AfterRevoke(p,LandShips);
    assert(routes[0].m_eOriginOwner==NO_PLAYER && routes[1].m_eOriginOwner==NO_PLAYER);
    assert(routes[2].m_eOriginOwner==NO_PLAYER && p.returnedTraders.size()==4);
    assert(routes[3].m_eOriginOwner==0 && routes[5].m_eOriginOwner==1);
    assert(routes[6].m_eOriginOwner==NO_PLAYER && players[1].returnedTraders.size()==1);
    players[1].returnedTraders.clear();
    assert(!cargo.canMakeTradeRoute(&river) && !river.canTrain(1));
    routes.clear(); p.returnedTraders.clear();
    for(int i=0;i<14;++i) {tiles[i]=CvPlot(); tiles[i].id=i;}
}

static void checkLandShips(CvPlayer& p) {
    assert(LandShips==754 && Implemented(LandShips) && Eligible(p,LandShips));
    CvPlot& from=tiles[0];
    CvPlot& to=tiles[2];
    CvPlot& sea=tiles[7];
    sea.water=true;
    CvUnit ship,boat,army;
    ship.domain=boat.domain=DOMAIN_SEA;
    ship.military=army.military=true;
    ship.where=boat.where=&sea;
    army.where=&from;
    assert(!ship.canEnterTerrain(from) && !ship.PlotValid(&from) && !ship.IsCanDefend(&from));
    give(p,LandShips);
    assert(ship.canEnterTerrain(sea) && ship.PlotValid(&sea));
    assert(!ship.canEnterTerrain(from) && !ship.PlotValid(&from));
    assert(!from.isValidDomainForLocation(ship) && !ship.IsCanDefend(&from));
    assert(!SailingCost(ship,from));
    from.city=true;
    assert(!ship.canEnterTerrain(from) && !ship.PlotValid(&from));
    from.rivers={2};
    assert(ship.canEnterTerrain(from) && ship.PlotValid(&from));
    from.owner=1; // an inland enemy city is not a naval target
    assert(!ship.canEnterTerrain(from));
    from.rivers.clear();
    tiles[5].water=true; tiles[5].terrain=GC.getDEEP_WATER_TERRAIN();
    assert(ship.canEnterTerrain(from)); // ordinary coastal attack
    from.owner=0;
    assert(ship.canEnterTerrain(from) && ship.PlotValid(&from) && !CanSail(ship,from));
    from.city=tiles[5].water=false;
    from.improvement=key("IMPROVEMENT_CHM_CANAL");
    assert(ship.canEnterTerrain(from) && ship.PlotValid(&from) && !CanSail(ship,from));
    from.improvement=NO_IMPROVEMENT;

    // A river must touch the destination. An oasis must be on a neighboring tile.
    from.rivers={2};
    assert(ship.PlotValid(&from) && !ship.canEnterTerrain(to));
    // Even a riverbank needs the owner's permission. Declaring war cancels
    // passage before the teams are marked at war, in either direction.
    from.owner=NO_PLAYER;
    assert(!ship.canEnterTerrain(from) && !from.isValidDomainForLocation(ship));
    from.owner=1; teams[0].enemy=NO_TEAM;
    assert(!ship.PlotValid(&from));
    teams[0].openTo=1;
    assert(!ship.canEnterTerrain(from));
    teams[0].openTo=NO_TEAM; teams[1].openTo=0;
    assert(ship.PlotValid(&from) && ship.IsCanDefend(&from));
    ChmPoolSG::WarBump(0,1);
    assert(!from.isValidDomainForLocation(ship));
    ChmPoolSG::WarBump(NO_TEAM,NO_TEAM);
    teams[0].enemy=1;
    assert(!ship.canEnterTerrain(from) && !SailingCost(ship,from));
    teams[1].openTo=NO_TEAM;

    // A neutral city-state allows ordinary trespassing, but only friends and
    // allies can land. Losing friendship displaces a ship already ashore.
    from.owner=2; players[2].minor=true;
    assert(!ship.canEnterTerrain(from));
    players[2].friendOf=0;
    assert(ship.canEnterTerrain(from) && from.isValidDomainForLocation(ship));
    ChmPoolSG::WarBump(2,0);
    assert(!ship.canEnterTerrain(from));
    ChmPoolSG::WarBump(NO_TEAM,NO_TEAM);
    CvUnit visiting=ship;
    visiting.where=&from; p.units={&visiting};
    RecheckLandShips(p); assert(!visiting.jumped);
    players[2].friendOf=NO_PLAYER;
    RecheckLandShips(p); assert(visiting.jumped);
    p.units.clear(); players[2].minor=false; from.owner=0;
    from.rivers.clear();
    from.feature=key("FEATURE_OASIS");
    assert(!ship.canEnterTerrain(from) && ship.PlotValid(&to));
    from.feature=NO_FEATURE;
    CvPlot& shore=tiles[3]; // adjacent to both from and to
    shore.water=true; shore.terrain=GC.getDEEP_WATER_TERRAIN();
    assert(!ship.canEnterTerrain(from));
    shore.lake=true; assert(ship.PlotValid(&from)); shore.lake=false;
    shore.terrain=GC.getSHALLOW_WATER_TERRAIN();
    assert(ship.canEnterTerrain(from,CvUnit::MOVEFLAG_PRETEND_CORRECT_EMBARK_STATE));
    assert(ship.PlotValid(&from) && from.isValidDomainForLocation(ship) && ship.IsCanDefend(&from));
    assert(!from.isValidDomainForAction(ship)); // Do not grant torpedoes against land targets.
    assert(ship.SearchRange(1)==4); // BNW's naval range. Land is never cheaper than water.
    assert(!boat.PlotValid(&from) && !from.isValidDomainForLocation(boat));
    assert(!LandShip(army) && !army.canEnterTerrain(sea));
    army.embarked=true;
    assert(!LandShip(army) && !army.canEnterTerrain(from));
    army.embarked=false;
    ship.owner=1; assert(!ship.PlotValid(&from)); ship.owner=0;
    from.mountain=true; assert(!ship.PlotValid(&from) && !from.isValidDomainForLocation(ship)); from.mountain=false;
    from.blocked=true; assert(!ship.PlotValid(&from) && !from.isValidDomainForLocation(ship)); from.blocked=false;

    // The plot's move and both A* cost paths must agree. Going ashore and
    // returning to water or a Canal each use all remaining Movement.
    auto cost=[&](const CvPlot& a,const CvPlot& b,int amount) {
        assert(b.movementCost(&ship,&a)==amount);
        assert(CvUnitMovement::MovementCost(&ship,&a,&b,4,240,180)==amount);
        assert(CvUnitMovement::MovementCostNoZOC(&ship,&a,&b,4,240,180)==amount);
    };
    auto ends=[&](const CvPlot& a,const CvPlot& b) {
        assert(b.movementCost(&ship,&a)==240);
        assert(CvUnitMovement::MovementCost(&ship,&a,&b,4,240,180)==180);
        assert(CvUnitMovement::MovementCostNoZOC(&ship,&a,&b,4,240,180)==180);
    };
    ends(sea,from); ends(from,sea);
    // Entering a city costs 1 from land or sea, even on Hills. Landing still ends the move.
    from.city=from.hill=true;
    cost(sea,from,60); cost(from,sea,60); ends(from,to); cost(to,from,60);
    from.city=from.hill=false;
    from.improvement=key("IMPROVEMENT_CHM_CANAL");
    cost(sea,from,60); ends(from,to); ends(to,from);
    from.pillaged=true; ends(sea,from);
    from.improvement=NO_IMPROVEMENT; from.pillaged=false;
    ship.where=&from;
    // Flat land costs 1.5 and Hills 2. Forest and Jungle add 1. Other features don't.
    cost(from,to,90);
    to.hill=true; cost(from,to,120);
    to.feature=key("FEATURE_JUNGLE"); cost(from,to,180);
    to.hill=false; cost(from,to,150);
    to.feature=key("FEATURE_FOREST"); cost(from,to,150);
    to.feature=key("FEATURE_MARSH"); cost(from,to,90);
    to.feature=NO_FEATURE;
    // A river makes a bank sailable but gives no discount.
    shore.water=false; shore.terrain=0;
    for(int d=0;d<6;++d) {
        CvPlot& bank=tiles[d+1];
        from.rivers={(d+5)%6}; bank.rivers={(d+4)%6};
        cost(from,bank,90); cost(bank,from,90);
        bank.rivers.clear(); assert(!ship.canEnterTerrain(bank));
    }
    from.rivers={0}; to.rivers={5};
    to.revealed=false; // human move into fog uses all remaining movement
    assert(to.movementCost(&ship,&from)==240 && to.movementCost(&ship,&from,180)==180);
    to.revealed=true;
    // Enemy land units slow a ship on land.
    CvUnit enemy;
    enemy.military=true; enemy.eOwner=enemy.owner=1;
    players[1].units={&enemy}; tiles[1].units={&enemy};
    assert(CvUnitMovement::MovementCost(&ship,&from,&to,4,240,180)==180);
    assert(CvUnitMovement::MovementCostNoZOC(&ship,&from,&to,4,240,180)==90);
    enemy.embarked=true; cost(from,to,90);
    // An enemy ship slows land units from the water, but not from land.
    enemy.embarked=false; enemy.domain=DOMAIN_SEA;
    assert(CvUnitMovement::MovementCost(&army,&from,&to,4,240,180)==60);
    tiles[1].water=true;
    assert(CvUnitMovement::MovementCost(&army,&from,&to,4,240,180)==180);
    tiles[1].water=false;
    players[1].units.clear(); tiles[1].units.clear();

    from.units={&ship};
    assert(from.getNumFriendlyUnitsOfType(&army)==1);
    from.units={&army};
    assert(from.getNumFriendlyUnitsOfType(&ship)==1);
    army.military=false; assert(from.getNumFriendlyUnitsOfType(&ship)==0); army.military=true;
    from.city=true; assert(from.getNumFriendlyUnitsOfType(&ship)==0); from.city=false;
    from.improvement=key("IMPROVEMENT_CHM_CANAL"); assert(from.getNumFriendlyUnitsOfType(&ship)==0);
    from.pillaged=true; assert(from.getNumFriendlyUnitsOfType(&ship)==1);
    from.units.clear(); from.pillaged=false; from.improvement=NO_IMPROVEMENT;

    CvUnit inland=ship,atSea=ship,port=ship,canal=ship;
    inland.where=&to; to.city=true;
    atSea.where=&sea;
    port.where=&tiles[3]; tiles[3].city=true; // adjacent to the Canal on tile 4
    canal.where=&tiles[4]; tiles[4].improvement=key("IMPROVEMENT_CHM_CANAL");
    p.units={&ship,&army,&inland,&atSea,&port,&canal};
    for(int i=0;i<int(p.units.size());++i) p.units[i]->iID=i;
    AfterRevoke(p,Canals); assert(!ship.jumped);
    GC.state.owned.pop_back();
    AfterRevoke(p,LandShips);
    assert(ship.jumped && inland.jumped && !army.jumped && !atSea.jumped && !port.jumped && !canal.jumped);
    assert(!ship.PlotValid(&from) && !ship.IsCanDefend(&from) && !from.isValidDomainForLocation(ship));
    p.units.clear();
    for(int i=0;i<14;++i) {tiles[i]=CvPlot(); tiles[i].id=i;}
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
    checkAlpine(p);
    checkCanalArt();
    checkCanalTrade();
    checkCanalCapacity();
    checkLandShips(p);
    checkLandAhoyCoast(p);
    checkOverlandTrade(p);
    CvPlot& center=tiles[0];
    for (int i=1;i<14;++i) tiles[i].owner=1;
    tiles[3].water=true;
    assert(!Eligible(p,Canals)); // three hexes away
    tiles[2].water=true; tiles[2].terrain=GC.getDEEP_WATER_TERRAIN();
    assert(Eligible(p,Canals) && !AllowsBuild(center,0,canal));
    give(p,Canals);
    assert(!p.canBuild(&center,canal));
    teams[0].known.insert(key("TECH_MACHINERY"));
    assert(p.canBuild(&center,canal));
    assert((center.getBuildTime(canal,0)+rate-1)/rate==6);
    tiles[2].water=false;
    tiles[1].improvement=key("IMPROVEMENT_CHM_CANAL");
    assert(!Eligible(p,Canals) && !p.canBuild(&center,canal)); // no inland chaining
    tiles[1].improvement=NO_IMPROVEMENT;
    tiles[1].water=tiles[1].lake=true;
    assert(p.canBuild(&center,canal));
    tiles[1].lake=false; tiles[1].terrain=GC.getSHALLOW_WATER_TERRAIN();
    assert(p.canBuild(&center,canal));
    center.hill=true; assert(!Eligible(p,Canals)); center.hill=false;
    center.blocked=true; assert(!Eligible(p,Canals)); center.blocked=false;
    center.city=true; assert(!Eligible(p,Canals)); center.city=false;
    center.owner=1; assert(!AllowsBuild(center,0,canal)); center.owner=0;

    CvUnit ship,army; ship.domain=DOMAIN_SEA; ship.military=true;
    assert(!center.isValidDomainForLocation(ship));
    center.improvement=key("IMPROVEMENT_CHM_CANAL");
    assert(center.isValidDomainForLocation(ship) && !Eligible(p,Canals));
    assert(ship.PlotValid(&center) && ship.IsCanDefend(&center));
    CvPlot& town=tiles[4];
    assert(!town.isCoastalLand());
    town.city=true;
    assert(town.isCoastalLand() && town.isCoastalLand(100));
    army.where=&town;
    auto crossing=[&](int amount) {
        assert(center.movementCost(&army,&town)==amount);
        assert(CvUnitMovement::MovementCost(&army,&town,&center,4,240,240)==amount);
        assert(CvUnitMovement::MovementCostNoZOC(&army,&town,&center,4,240,240)==amount);
    };
    crossing(240);
    assert(town.movementCost(&army,&center)==60);
    center.route=1; crossing(60);
    center.route=2; crossing(60);
    center.routePillaged=true; crossing(240);
    center.routePillaged=false;
    town.route=1; crossing(30);
    town.route=NO_ROUTE;
    town.rivers={directionXY(&town,&center)}; crossing(240); // real river remains
    town.rivers.clear();
    center.route=NO_ROUTE;

    CvTreasury treasury{&p,3};
    assert(treasury.GetImprovementGoldMaintenance()==8);
    CvPlot& second=tiles[2];
    second.improvement=center.improvement;
    assert(treasury.GetImprovementGoldMaintenance()==8);
    second.owner=0;
    assert(treasury.GetImprovementGoldMaintenance()==13);
    CvAStar finder;
    TradePathInitialize(nullptr,&finder);
    CvAStarNode sea{1},first{0},next{2},exit{3};
    assert(TradeRouteWaterValid(&sea,&first,0,nullptr,&finder));
    assert(TradeRouteWaterValid(&first,&next,0,nullptr,&finder));
    tiles[3].terrain=GC.getDEEP_WATER_TERRAIN();
    assert(!TradeRouteWaterValid(&next,&exit,0,nullptr,&finder));
    tiles[3].terrain=GC.getSHALLOW_WATER_TERRAIN();
    assert(TradeRouteWaterValid(&next,&exit,0,nullptr,&finder));
    assert(WaterRouteValid(&sea,&first,0,nullptr,&finder));
    ship.where=&tiles[1];
    assert(center.movementCost(&ship,&tiles[1])==60 && second.movementCost(&ship,&center)==60);
    assert(tiles[3].movementCost(&ship,&second)==60);
    center.pillaged=true;
    assert(!town.isCoastalLand() && !ship.PlotValid(&center) && !center.isValidDomainForLocation(ship));
    assert(!TradeRouteWaterValid(&sea,&first,0,nullptr,&finder));
    assert(!WaterRouteValid(&sea,&first,0,nullptr,&finder));
    crossing(60);
    second.improvement=NO_IMPROVEMENT;
    assert(treasury.GetImprovementGoldMaintenance()==8);
    for (int i=0;i<14;++i) {tiles[i]=CvPlot(); tiles[i].id=i;}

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
    std::cout<<"Passed P154 landing rights, city entry, two-hex ports, overland trade, defense, stacking, ZOC, revoke, Canal models, placement, bridges, ports, trade, upkeep, Quick build time, G94, Caravan and Spotters.\n";
}
