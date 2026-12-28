#include <algorithm>
#include <cassert>
#include <climits>
#include <cstdio>
#include <cstdlib>
#include <map>
#include <set>
#include <string>
#include <vector>
#include "../../native/prismatic/CHMPrismatic.h"

using ChmEffects::Owned;
typedef int BuildingClassTypes,BuildingTypes,PlayerTypes,BeliefTypes,ReligionTypes;
const int RELIGION_PANTHEON=0,DOMAIN_LAND=0,DOMAIN_SEA=1,MAX_MAJOR_CIVS=2,MAX_CIV_PLAYERS=4,NUM_DIRECTION_TYPES=6,NO_ROUTE=-1;
const int YIELD_FOOD=0,YIELD_PRODUCTION=1,YIELD_GOLD=2,YIELD_SCIENCE=3,YIELD_CULTURE=4;
typedef int DirectionTypes,ResourceTypes,ImprovementTypes,BuildTypes,UnitTypes,PromotionTypes;
const int NO_RESOURCE=-1,NO_FEATURE=-1,NO_IMPROVEMENT=-1,NO_PLAYER=-1;
typedef unsigned int uint;
struct CvPlot {
    int owner;
    CvCity* city=NULL;
    bool lake=false,hills=false,freshWater=false;
    bool isHills() const {return hills;}
    bool isFreshWater() const {return freshWater;}
    bool isWater() const {return lake;}
    int terrain=-1,resource=NO_RESOURCE,hiddenFrom=-1;
    int getTerrainType() const {return terrain;}
    int getResourceType(int team=-1) const {return team>=0 && team==hiddenFrom ? NO_RESOURCE : resource;}
    int getOwner() const {return owner;}
    int getTeam() const {return owner;}
    CvCity* getPlotCity() const {return city;}
    bool isMountain() const {return false;}
    bool isLake() const {return lake;}
    int index=0,feature=NO_FEATURE,improvement=NO_IMPROVEMENT,units=0,progress=0;
    std::set<int> allowed;
    int GetPlotIndex() const {return index;}
    int getFeatureType() const {return feature;}
    int getImprovementType() const {return improvement;}
    int getBuildProgress(int) const {return progress;}
    int getNumUnits() const {return units;}
    bool isCity() const {return city!=NULL;}
    bool IsNaturalWonder() const {return false;}
    bool isImpassable() const {return false;}
    bool canHaveResource(int r) const {return allowed.count(r)>0;}
    void setFeatureType(int f) {feature=f;}
    void setResourceType(int r,int qty) {assert(resource==NO_RESOURCE && qty==1 && canHaveResource(r));resource=r;}
    void setImprovementType(int i,int builder) {assert(improvement==NO_IMPROVEMENT && builder==0);improvement=i;}
};
static CvPlot plots[10];
static CvPlot* plotXYWithRangeCheck(int x,int,int dx,int dy,int range) {
    assert(range==3);
    return !dy && x+dx>=0 && x+dx<10 ? &plots[x+dx] : NULL;
}
static CvPlot* neighbors[6]={NULL,NULL,NULL,NULL,NULL,NULL};
static CvPlot* plotDirection(int,int,int d) {return neighbors[d];}
struct CvUnit {
    int owner,id,domain=DOMAIN_LAND,unitType=-1,x=0;
    int getOwner() const {return owner;}
    int getTeam() const {return owner;}
    int getDomainType() const {return domain;}
    int getUnitType() const {return unitType;}
    void setHasPromotion(int,bool) {assert(false);}
    int getX() const {return x;}
    int getY() const {return 0;}
    int GetID() const {return id;}
};
struct Team {
    bool war=false,met=false;
    bool isAtWar(int) const {return war;}
    bool isHasMet(int) const {return met;}
    void changeCanEmbarkCount(int) {assert(false);}
    void changeEmbarkedAllWaterPassage(int) {assert(false);}
};
static Team teams[MAX_CIV_PLAYERS];
static Team& GET_TEAM(int id) {return teams[id];}
enum {ORDER_TRAIN, ORDER_CONSTRUCT};
struct OrderData {int eOrderType,iData1;};
struct CvCityBuildings {
    std::map<int,int> invested;
    int GetBuildingProductionTimes100(int id) {return invested[id];}
    void SetBuildingProductionTimes100(int id,int value) {invested[id]=value;}
    std::set<int> founded;
    std::set<int> free;
    int GetNumFreeBuilding(int id) const {return (int)free.count(id);}
    void SetNumFreeBuilding(int id,int count) {assert(count==1);free.insert(id);}
    int GetNumBuilding(int id) const {return (int)founded.count(id);}
};
struct Majority {
    int religion=0;
    int GetReligiousMajority() const {return religion;}
};
struct CvCity {
    int index,x,owner=0,refresh=0,production=0;
    bool connected=false,coastal=true;
    CvCityBuildings buildings;
    std::vector<OrderData> orders;
    int getOrderQueueLength() const {return (int)orders.size();}
    const OrderData* getOrderFromQueue(int i) const {return &orders[i];}
    void popOrder(int i,bool finish,bool choose) {assert(!finish && choose);orders.erase(orders.begin()+i);}
    Majority majority;
    CvPlot site{0};
    CvPlot* plot() const {return const_cast<CvPlot*>(&site);}
    int GetID() const {return index;}
    int getX() const {return x;}
    int getY() const {return 0;}
    int getOwner() const {return owner;}
    bool isCapital() const;
    bool IsRouteToCapitalConnected() const {return connected;}
    const CvCityBuildings* GetCityBuildings() const {return &buildings;}
    CvCityBuildings* GetCityBuildings() {return &buildings;}
    Majority* GetCityReligions() {return &majority;}
    void UpdateReligion(int) {++refresh;}
    void CreateBuilding(int id);
};
struct Beliefs {
    std::vector<int> choices;
    bool HasBelief(int id) const {return std::find(choices.begin(),choices.end(),id)!=choices.end();}
    void AddBelief(int id) {assert(!HasBelief(id));choices.push_back(id);}
};
struct Religion {
    int m_eReligion,m_eFounder;
    Beliefs m_Beliefs;
};
typedef std::vector<Religion> ReligionList;
struct CvCityConnections {
    void Update() {}
    enum {HAS_WATER_ROUTE=2};
    struct RouteInfo {int m_cRouteState=0;};
    std::map<std::pair<int,int>,RouteInfo> routes;
    uint GetIndexFromCity(CvCity* c) {return (uint)c->GetID();}
    RouteInfo* GetRouteInfo(int a,int b) {return &routes[{a,b}];}
};
struct CvGameReligions {
    ReligionList m_CurrentReligions;
    std::vector<int> refreshed;
    bool HasCreatedPantheon(int p) const {
        for(const Religion& r:m_CurrentReligions) if(r.m_eReligion==0 && r.m_eFounder==p) return true;
        return false;
    }
    std::vector<int> GetAvailablePantheonBeliefs() const {
        std::vector<int> remaining;
        for(int i=1;i<=5;++i) {
            bool used=false;
            for(const Religion& r:m_CurrentReligions) used=used || r.m_Beliefs.HasBelief(i);
            if(!used) remaining.push_back(i);
        }
        return remaining;
    }
    void AddChmPantheon(int player,int belief);
    void UpdateAllCitiesThisReligion(int religion) {refreshed.push_back(religion);}
};
struct CvPlayer {
    int id,refresh=0,culture=0,gold100=0;
    int trait=0,cityFood=0,capitalFood=0;
    CvPlayer* GetPlayerTraits() {return this;}
    int GetCityStateBonusModifier() const {return trait;}
    int GetCurrentCapitalFoodBonus(int) const {return capitalFood+cityFood;}
    int GetCurrentOtherCityFoodBonus(int) const {return cityFood;}
    int GetCityYieldChange(int y) const {assert(y==YIELD_FOOD);return cityFood;}
    int GetCapitalYieldChange(int y) const {assert(y==YIELD_FOOD);return capitalFood;}
    void ChangeCapitalYieldChange(int y,int n) {assert(y==YIELD_FOOD);capitalFood+=n;}
    void ChangeCityYieldChange(int y,int n) {assert(y==YIELD_FOOD);cityFood+=n;}
    CvPlayer* GetTreasury() {return this;}
    void ChangeGoldTimes100(int n) {gold100+=n;}
    void changeJONSCulture(int n) {culture+=n;}
    std::vector<CvCity*> cities;
    std::map<int,int> influence;
    bool alive=true,minor=false;int friendship=0;
    bool isMinorCiv() const {return minor;}
    CvPlayer* GetMinorCivAI() {return this;}
    void ChangeFriendshipWithMajor(int,int n) {friendship+=n;}
    CvCityConnections connections;
    std::set<int> connectedByRoad;
    int getTeam() const {return id;}
    bool isAlive() const {return alive;}
    CvPlayer* GetCulture() {return this;}
    void ChangeInfluenceOn(int p,int n) {influence[p]+=n;}
    int GetID() const {return id;}
    CvCity* firstCity(int* it) { *it=0;return cities.empty() ? NULL:cities[0]; }
    const CvCity* getCapitalCity() const {return cities.empty() ? NULL:cities[0];}
    CvCity* getCapitalCity() {return cities.empty() ? NULL:cities[0];}
    CvCityConnections* GetCityConnections() {return &connections;}
    bool IsCityConnectedToCity(CvCity*,CvCity* target,int,bool ignoreHarbors) {
        assert(ignoreHarbors);return connectedByRoad.count(target->GetID())!=0;
    }
    CvCity* nextCity(int* it) {return ++*it<(int)cities.size() ? cities[*it]:NULL;}
    const CvCity* firstCity(int* it) const { *it=0;return cities.empty() ? NULL:cities[0]; }
    const CvCity* nextCity(int* it) const {return ++*it<(int)cities.size() ? cities[*it]:NULL;}
    CvUnit* firstUnit(int*) {return NULL;}
    CvUnit* nextUnit(int*) {return NULL;}
    int getCivilizationType() const {return -1;}
    int GetEmbarkationPromotion() const {return -1;}
    void updateYield() {}
    CvPlayer* GetTrade() {return this;}
    void UpdateTradeConnectionValues() {}
    void changeNumResourceTotal(int,int) {assert(false);}
    void UpdateReligion() {++refresh;}
};
static CvPlayer players[MAX_CIV_PLAYERS]={{0},{1},{2},{3}};
static CvPlayer& GET_PLAYER(int p) {return players[p];}
bool CvCity::isCapital() const {return GET_PLAYER(owner).getCapitalCity()==this;}
static int plotDistance(int x,int,int a,int) {return std::abs(x-a);}
enum { BUTTONPOPUP_WONDER_COMPLETED_ACTIVE_PLAYER=1 };
struct CvPopupInfo {
    int building;
    CvPopupInfo(int kind,int b):building(b) {assert(kind==BUTTONPOPUP_WONDER_COMPLETED_ACTIVE_PLAYER);}
};
struct World {
    std::vector<int> popups;
    World* GetEngineUserInterface() {return this;}
    void AddPopup(const CvPopupInfo& popup) {popups.push_back(popup.building);}
    int getActivePlayer() const {return 0;}
    std::map<std::pair<int,int>,Owned> items;
    bool palace=false;int elapsed=25;
    int getElapsedGameTurns() const {return elapsed;}
    CvGameReligions religions;
    World& getGame() {return *this;}
    World& GetChmEffects() {return *this;}
    CvGameReligions* GetGameReligions() {return &religions;}
    Owned* Find(int p,int card) {
        auto found=items.find(std::make_pair(p,card));return found==items.end() ? NULL : &found->second;
    }
    int getARTIFACT_RESOURCE() const {return 23;}
    int getHIDDEN_ARTIFACT_RESOURCE() const {return 24;}
    int getPROMOTION_OCEAN_IMPASSABLE() const {return -1;}
    int getPROMOTION_OCEAN_IMPASSABLE_UNTIL_ASTRONOMY() const {return -1;}
    World& getMap() {return *this;}
    CvPlot* plotByIndexUnchecked(int i) {return &plots[i];}
    World* getFeatureInfo(int) {return this;}
    bool isNoImprovement() const {return false;}
    int getNumBuildInfos() const {return 1;}
    int getInfoTypeForString(const std::string& key) {
        static const std::map<std::string,int> types={{"BUILDING_GREAT_WALL",10},{"BUILDING_HYDRO_PLANT",11},{"BUILDING_SOLAR_PLANT",12},
            {"BUILDING_NUCLEAR_PLANT",13},{"BUILDING_FORBIDDEN_PALACE",14},{"BUILDINGCLASS_FORBIDDEN_PALACE",15},{"FEATURE_OASIS",16},
            {"PROCESS_CHM_ENTERTAINMENT",17},{"UNIT_KOREAN_TURTLE_SHIP",18},{"BUILDING_CIRCUS",19},{"BUILDING_COLOSSEUM",20},{"IMPROVEMENT_FARM",21},
            {"TERRAIN_DESERT",22},{"FEATURE_ICE",38},{"RESOURCE_SALT",25},{"RESOURCE_WHEAT",26},{"RESOURCE_OIL",27},
            {"RESOURCE_BANANA",28},{"RESOURCE_BISON",29},{"RESOURCE_COW",30},{"RESOURCE_PEARLS",31},
            {"IMPROVEMENT_PLANTATION",32},{"IMPROVEMENT_CAMP",33},{"IMPROVEMENT_PASTURE",34},
            {"IMPROVEMENT_FISHING_BOATS",35},{"FEATURE_JUNGLE",36},{"BUILDING_CARAVANSARY",37},{"RESOURCE_CRAB",39},{"RESOURCE_WHALE",40}};
        return types.at(key);
    }
    bool isBuildingClassMaxedOut(int id) const {assert(id==15);return palace;}
} GC;
namespace ChmEffects {
#include "WonderRefund.inc"
}
CvUnit* ChmEffects::CreateRewardUnit(CvPlayer&,int,int,const CvCity*) {assert(false);return nullptr;}
int ChmEffects::SpeedAmount(int n) {return n;}
static int roll=0,draws=0;
int ChmEffects::Random(int who,int limit,const char*) {assert(who==0 && limit>0);++draws;return roll%limit;}
// Neither Desert Caravan nor Breadbasket should queue or directly spawn a unit.
void ChmEffects::QueueType(CvPlayer&,int,int,int) {assert(false);}
void ChmEffects::QueueClass(CvPlayer&,const char*,const char*) {assert(false);}
void ChmEffects::QueueReward(CvPlayer&,int,int,int,int) {assert(false);}
static bool archaeology=false;
static int archaeologists=0;
void ChmEffects::QueueReward(CvPlayer& p,int card,const char* cls) {
    assert(p.GetID()==0 && card==ChmPrismatic::Dig && std::string(cls)=="UNITCLASS_ARCHAEOLOGIST");
    ++archaeologists;
}
int ChmEffects::CivilizationUnit(CvPlayer&,const char*) {assert(false);return -1;}
void ChmEffects::ReportReward(const CvPlayer&,int,RewardKind,int,int) {assert(false);}
namespace ChmCities { void GrantProduction(CvCity& c,int n) {c.production+=n;} }
void CvCity::CreateBuilding(int id) {assert(id==14 && !GC.palace);GC.palace=true;buildings.founded.insert(id);}
namespace ChmPrismatic {
static bool coast(const CvCity& c) {return c.coastal;}
static bool older(const CvCity& a,const CvCity& b) {return a.GetID()<b.GetID();}
static bool tech(const CvPlayer&,const char* name) {return archaeology && std::string(name)=="TECH_ARCHAEOLOGY";}
static int followers(const CvCity&,bool) {assert(false);return 0;}
#include "PrismaticRules.inc"
}
#include "PantheonHook.inc"
static Religion inheritPantheon(int ePlayer,int eBelief,int eBelief1) {
    Religion kReligion={3,ePlayer};
#include "InheritBelief.inc"
    return kReligion;
}
static Owned& give(int p,int card) {
    Owned& item=GC.items[std::make_pair(p,card)];item.player=p;item.card=card;item.target=-1;item.lastTurn=-1;return item;
}
static void improvedResources() {
    using namespace ChmPrismatic;
    CvPlayer p{0};CvCity cap{1,4},other{2,8};
    assert(Caravan==158 && Bread==159 && resourcesAvailable(p,Bread));
    Pick(p,give(0,Caravan));
    Pick(p,give(0,Bread));
    assert(held(0,Bread)->aux==1); // The capital can be founded after the pick.
    cap.site.terrain=type("TERRAIN_DESERT");
    p.cities={&cap,&other};
    const int wheat=type("RESOURCE_WHEAT"),banana=type("RESOURCE_BANANA"),bison=type("RESOURCE_BISON"),cow=type("RESOURCE_COW");
    auto reset=[&](){
        for(int i=0;i<10;++i) {plots[i]=CvPlot{0};plots[i].index=i;}
        plots[4].city=&cap;plots[8].city=&other;draws=0;roll=0;
    };
    reset();
    for(int i:{1,2,3,5}) plots[i].allowed={wheat,bison};
    plots[6].allowed={cow,bison};
    assert(resourcesAvailable(p,Bread) && draws==0);
    Refresh(p);Refresh(p);
    const int inn=type("BUILDING_CARAVANSARY");
    assert(cap.buildings.GetNumFreeBuilding(inn) && !other.buildings.GetNumFreeBuilding(inn));
    assert(!held(0,Bread)->aux && draws==3);
    int farms=0;
    for(auto& tile:plots) if(tile.resource!=NO_RESOURCE) {
        assert(tile.resource==wheat && tile.improvement==type("IMPROVEMENT_FARM"));++farms;
    }
    assert(farms==3);
    for(int i=0;i<2;++i) {
        reset();roll=i;
        plots[1].allowed={bison,cow};plots[2].allowed={banana};plots[2].feature=type("FEATURE_JUNGLE");
        plots[3].allowed={wheat,bison};
        Pick(p,give(0,Bread));
        assert(plots[3].resource==wheat && plots[3].improvement==type("IMPROVEMENT_FARM"));
        assert(plots[2].resource==banana && plots[2].improvement==type("IMPROVEMENT_PLANTATION") && plots[2].feature==NO_FEATURE);
        assert(plots[1].resource==(i?cow:bison) && plots[1].improvement==type(i?"IMPROVEMENT_PASTURE":"IMPROVEMENT_CAMP"));
    }
    reset();
    // An empty site four away is out of range. Foreign tiles, units, work,
    // improvements and hidden resources must all survive the grant.
    for(auto& tile:plots) tile.allowed={bison};
    plots[1].owner=plots[2].owner=1;plots[3].units=1;
    plots[5].improvement=99;plots[6].resource=type("RESOURCE_OIL");plots[6].hiddenFrom=0;plots[7].progress=1;
    plots[9].units=1;
    assert(!resourcesAvailable(p,Bread));
    plots[9].units=0;plots[9].owner=NO_PLAYER;
    assert(resourcesAvailable(p,Bread) && draws==0); // Only the second city has a site.
    Owned& bread=give(0,Bread);
    Pick(p,bread);
    assert(plots[9].resource==bison && plots[9].owner==NO_PLAYER && draws==1 && bread.aux==-2);
    plots[7].progress=0;
    Refresh(p); // More callbacks during this turn cannot trigger a second attempt.
    assert(plots[7].resource==NO_RESOURCE && draws==1);
    ++GC.elapsed;Refresh(p);
    assert(plots[7].resource==bison && draws==2 && bread.aux==-1);
    ++GC.elapsed;Refresh(p);
    assert(draws==2 && bread.aux==-1);
    plots[3].units=0;plots[1].owner=NO_PLAYER;
    ++GC.elapsed;Refresh(p);
    assert(plots[3].resource==bison && draws==3 && !bread.aux);
    ++GC.elapsed;Refresh(p);
    assert(plots[1].resource==NO_RESOURCE && plots[2].resource==NO_RESOURCE && plots[0].resource==NO_RESOURCE);
    assert(plots[6].resource==type("RESOURCE_OIL") && draws==3);
    reset();
    for(int i:{1,2,3}) {plots[i].allowed={cow};plots[i].owner=NO_PLAYER;}
    plots[9].allowed={wheat};
    Pick(p,give(0,Bread));
    assert(plots[9].resource==NO_RESOURCE && draws==3); // Exhaust the capital before other cities.
    reset();
    const int pearls=type("RESOURCE_PEARLS");
    for(int i:{1,2,3,5,6,9}) {
        plots[i].lake=true;plots[i].allowed={pearls};plots[i].owner=(i==5 || i==9) ? 0 : NO_PLAYER;
    }
    Owned& pearl=give(0,Pearls);
    Pick(p,pearl);
    assert(plots[5].improvement==type("IMPROVEMENT_FISHING_BOATS") && draws==4 && !pearl.aux);
    assert(plots[9].resource==NO_RESOURCE);
    reset();
    cap.coastal=false;
    for(int i:{1,5,6,7,9}) {plots[i].lake=true;plots[i].allowed={pearls};}
    plots[5].units=1;plots[6].progress=1;plots[7].owner=1;plots[9].units=1;
    assert(!resourcesAvailable(p,Pearls)); // Only an inland city is near tile 1.
    plots[9].units=0;plots[9].owner=NO_PLAYER;
    assert(resourcesAvailable(p,Pearls));
    Pick(p,give(0,Pearls));
    assert(plots[9].resource==pearls && pearl.aux==-3 && draws==1);
    plots[5].units=0;plots[6].progress=0;
    ++GC.elapsed;Refresh(p);
    assert(plots[5].resource==pearls && plots[6].resource==pearls && plots[7].resource==NO_RESOURCE);
    assert(plots[1].resource==NO_RESOURCE && pearl.aux==-1 && draws==3);
    cap.coastal=true;
    ++GC.elapsed;Refresh(p);
    assert(plots[1].resource==pearls && !pearl.aux && draws==4);
    ++GC.elapsed;Refresh(p);
    assert(plots[7].resource==NO_RESOURCE && draws==4);
    for(const char* name:{"RESOURCE_PEARLS","RESOURCE_CRAB","RESOURCE_WHALE"}) {
        plots[5].resource=type(name);
        assert(PlotYield(plots[5],0,-1,plots[5].improvement,YIELD_FOOD)==1);
        assert(PlotYield(plots[5],0,-1,plots[5].improvement,YIELD_PRODUCTION)==1);
        assert(PlotYield(plots[5],0,-1,plots[5].improvement,YIELD_GOLD)==2);
        assert(!PlotYield(plots[5],0,-1,-1,YIELD_GOLD));
    }
}
int main() {
    using namespace ChmPrismatic;
    improvedResources();
    CvCity west{20,0}, middle{10,2}, east{30,4}, distant{6,12},foreign{4,1,1};
    players[0].cities={&west,&middle,&east,&distant};players[1].cities={&foreign};
    CvPlot ice{0};ice.lake=true;ice.feature=type("FEATURE_ICE");
    assert(!IceWork(west,ice));
    give(0,Ice);
    assert(IceWork(west,ice) && !IceWork(foreign,ice));
    assert(PlotYield(ice,0,ice.feature,-1,YIELD_FOOD)==3);
    assert(PlotYield(ice,0,ice.feature,-1,YIELD_PRODUCTION)==2);
    assert(PlotYield(ice,0,ice.feature,-1,YIELD_CULTURE)==1 && PlotYield(ice,0,ice.feature,-1,YIELD_SCIENCE)==1);
    assert(!PlotYield(ice,0,ice.feature,-1,YIELD_GOLD) && !PlotYield(ice,1,ice.feature,-1,YIELD_FOOD));
    assert(!PlotYield(ice,0,NO_FEATURE,-1,YIELD_FOOD));
    Pick(players[0],give(0,Dig));
    assert(archaeologists==0);
    archaeology=true;
    Refresh(players[0]);Refresh(players[0]);
    assert(archaeologists==2);
    west.buildings.founded={11,12};east.buildings.founded={13};
    assert(ProductionModifier(middle)==0);
    give(0,Grid);
    assert(ProductionModifier(middle)==60 && ProductionModifier(west)==0 && ProductionModifier(foreign)==0);
    middle.buildings.founded={11};
    assert(ProductionModifier(west)==30 && ProductionModifier(east)==0);
    west.buildings.founded.clear();
    assert(ProductionModifier(middle)==30);
    players[0].cities={&west};west.buildings.founded={11};assert(ProductionModifier(west)==0);
    players[0].cities={&west,&middle};
    Owned& first=give(0,Palace);Owned& late=give(1,Palace);first.aux=late.aux=1;
    players[1].cities.clear();
    assert(mayClaimPalace(players[0]) && !mayClaimPalace(players[1]));
    grantPalace(west,first);players[1].cities={&foreign};
    assert(!mayClaimPalace(players[1]));
    assert(!palaceAvailable() && west.buildings.GetNumBuilding(14)==1);
    grantPalace(foreign,late);grantPalace(west,first);
    assert(!late.aux && !first.aux && !foreign.buildings.GetNumBuilding(14));

    // P32 refunds active and banked Great Wall production once, for its owner only.
    const int wall=type("BUILDING_GREAT_WALL");
    foreign.orders={{ORDER_CONSTRUCT,wall}};
    foreign.buildings.invested[wall]=725;
    west.orders={{ORDER_CONSTRUCT,11},{ORDER_CONSTRUCT,wall},{ORDER_TRAIN,wall}};
    west.buildings.invested[wall]=1325;
    middle.buildings.invested[wall]=750;
    Owned& remoteWall=give(1,Border);remoteWall.aux=1;
    grantWall(foreign,remoteWall);
    assert(!remoteWall.aux && foreign.buildings.GetNumFreeBuilding(wall) && GC.popups.empty());
    assert(players[1].gold100==725 && foreign.orders.empty() && !foreign.buildings.invested[wall]);
    assert(!players[0].gold100 && west.buildings.invested[wall]==1325);
    Owned& localWall=give(0,Border);localWall.aux=1;
    grantWall(west,localWall);
    assert(players[0].gold100==2075 && !west.buildings.invested[wall] && !middle.buildings.invested[wall]);
    assert(west.orders.size()==2 && west.orders[0].iData1==11 && west.orders[1].eOrderType==ORDER_TRAIN);
    Refresh(players[0]);
    assert(!localWall.aux && west.buildings.GetNumFreeBuilding(wall) && GC.popups==std::vector<int>{wall});
    localWall.aux=1; // Granting an already-present free copy cannot replay its card.
    grantWall(west,localWall);
    assert(!localWall.aux && GC.popups.size()==1 && players[0].gold100==2075 && players[1].gold100==725);

    Owned& echo=give(0,Pantheon);echo.charges=1;
    Owned& other=give(1,Pantheon);other.charges=1;
    assert(!CanUse(players[0],echo,2,0));
    GC.religions.m_CurrentReligions={{0,0,{{1}}},{0,1,{{3}}},{7,0,{{1,10}}}};
    west.majority.religion=0;middle.majority.religion=7;
    assert(!CanUse(players[0],echo,1,0) && !CanUse(players[0],echo,2,1));
    assert(CanUse(players[0],echo,2,0) && CanUse(players[1],other,2,0));
    assert(Use(players[0],echo,2,0) && !Use(players[1],other,2,0) && !Use(players[0],echo,4,0));
    assert(GC.religions.m_CurrentReligions[0].m_Beliefs.HasBelief(2));
    assert(!GC.religions.m_CurrentReligions[1].m_Beliefs.HasBelief(2));
    assert(GC.religions.m_CurrentReligions[2].m_Beliefs.HasBelief(2));
    assert(west.refresh==1 && middle.refresh==0 && GC.religions.refreshed==std::vector<int>({7}));
    assert(SecondBelief(0)==2 && SecondBelief(1)==-1);
    Religion inherited=inheritPantheon(0,1,11);
    assert(inherited.m_Beliefs.choices==std::vector<int>({1,2,11}));
    assert(inheritPantheon(1,3,12).m_Beliefs.choices==std::vector<int>({3,12}));

    // P53 spends its Influence on any met city-state, once.
    CvPlayer& major=players[0];CvPlayer& maritime=players[2];
    maritime.minor=true;teams[0].met=false;
    // An allied maritime state supplies +2 Food for the capital and +1 everywhere.
    major.capitalFood=maritime.capitalFood=200;
    major.cityFood=maritime.cityFood=100;
    assert(!CityYield(west,YIELD_FOOD) && !CityYield(middle,YIELD_FOOD));
    Owned& siam=give(0,Siam);Pick(major,siam);
    assert(siam.charges==1 && !siam.aux && SiamBonus(0)==50);
    assert(major.capitalFood==200 && major.cityFood==100);
    assert(CityYield(west,YIELD_FOOD)==1 && !CityYield(middle,YIELD_FOOD)); // 4.5 and 1.5 round down.
    // Half-Food from two allied city-states combines before rounding.
    CvPlayer& second=players[3];second.minor=true;
    second.capitalFood=200;second.cityFood=100;
    major.capitalFood=400;major.cityFood=200;
    assert(CityYield(west,YIELD_FOOD)==3 && CityYield(middle,YIELD_FOOD)==1);
    second.alive=false;
    major.capitalFood=200;major.cityFood=100;
    maritime.alive=false;
    assert(!CityYield(west,YIELD_FOOD));
    maritime.alive=true;
    major.trait=50;
    assert(!SiamBonus(0) && !CityYield(west,YIELD_FOOD)); // No stacking with Siam.
    major.trait=0;
    // A legacy save includes the boost in both counters. Conversion is one-time.
    siam.aux=1;major.capitalFood=300;major.cityFood=150;
    assert(!CityYield(west,YIELD_FOOD));
    MigrateSiamFood();MigrateSiamFood();
    assert(!siam.aux && major.capitalFood==200 && major.cityFood==100);
    assert(CityYield(west,YIELD_FOOD)==1 && !CityYield(middle,YIELD_FOOD));
    assert(!CanUse(players[0],siam,2,0));teams[0].met=true;
    assert(!CanUse(players[0],siam,1,0) && !CanUse(players[0],siam,2,1) && CanUse(players[0],siam,2,0));
    players[2].alive=false;assert(!CanUse(players[0],siam,2,0));players[2].alive=true;
    assert(Use(players[0],siam,2,0) && players[2].friendship==40 && !siam.charges && !CanUse(players[0],siam,2,0));
    assert(CityYield(west,YIELD_FOOD)==1); // Spending Influence does not remove the passive.
    GC.items.erase(std::make_pair(0,Siam));
    assert(!CityYield(west,YIELD_FOOD) && major.capitalFood==200 && major.cityFood==100);
    teams[0].met=false;

    give(0,Leap);give(0,FaithTour);
    FaithPurchase(west,100);assert(west.production==25 && players[0].influence[1]==0);
    teams[0].met=true;FaithPurchase(middle,207);
    assert(middle.production==35 && players[0].influence[1]==103);
    FaithPurchase(west,100);assert(west.production==25 && players[0].influence[1]==153);
    ++GC.elapsed;FaithPurchase(west,83);
    assert(west.production==45 && players[0].influence[1]==194 && players[0].influence[0]==0);

    assert(players[0].culture==47); // 35 total in the first turn and 12 in the next.

    give(0,Canal);
    CvPlot hill{0};
    hill.hills=true;
    const int farm=type("IMPROVEMENT_FARM");
    assert(!PlotYield(hill,0,NO_FEATURE,farm,YIELD_FOOD));
    hill.freshWater=true;
    for(int improvement:{NO_IMPROVEMENT,farm}) {
        assert(PlotYield(hill,0,NO_FEATURE,improvement,YIELD_FOOD)==1);
        assert(!PlotYield(hill,0,NO_FEATURE,improvement,YIELD_PRODUCTION));
    }
    assert(!PlotYield(hill,0,NO_FEATURE,farm,YIELD_GOLD));
    assert(!PlotYield(hill,1,NO_FEATURE,NO_IMPROVEMENT,YIELD_FOOD));
    hill.hills=false;
    assert(!PlotYield(hill,0,NO_FEATURE,farm,YIELD_FOOD));
    assert(!PlotYield(hill,0,NO_FEATURE,farm,YIELD_PRODUCTION));

    give(0,Caravan);
    CvPlot desert{0};
    desert.terrain=type("TERRAIN_DESERT");
    auto culture=[&](){return PlotYield(desert,0,-1,-1,YIELD_CULTURE);};
    for(int r:{NO_RESOURCE,GC.getARTIFACT_RESOURCE(),GC.getHIDDEN_ARTIFACT_RESOURCE()}) {
        desert.resource=r;assert(culture()==0);
    }
    for(int r:{type("RESOURCE_SALT"),type("RESOURCE_WHEAT"),type("RESOURCE_OIL")}) {
        desert.resource=r;assert(culture()==2);
        assert(!PlotYield(desert,1,-1,-1,YIELD_CULTURE) && !PlotYield(desert,0,-1,-1,YIELD_GOLD));
    }
    desert.hiddenFrom=0;assert(culture()==0); // Oil before Biology.
    desert.hiddenFrom=-1;desert.terrain=-1;assert(culture()==0);
    Owned& sea=give(0,Harbor);
    players[0].cities={&west,&middle,&east,&distant};
    players[0].connections.routes[{20,10}].m_cRouteState=CvCityConnections::HAS_WATER_ROUTE;
    middle.connected=east.connected=distant.connected=true;players[0].connectedByRoad={10,6};
    UpdateSeaConnections(players[0]);assert(sea.usedTargets==std::vector<int>({10,30}));
    east.connected=false;UpdateSeaConnections(players[0]);assert(sea.usedTargets==std::vector<int>({10}));
    const int circus=GC.getInfoTypeForString("BUILDING_CIRCUS"),colosseum=GC.getInfoTypeForString("BUILDING_COLOSSEUM");
    assert(!LocalResourceWaived(west,circus));
    give(0,Circus);
    assert(LocalResourceWaived(west,circus) && !LocalResourceWaived(west,colosseum));
    assert(!CanMaintain(west,GC.getInfoTypeForString("PROCESS_CHM_ENTERTAINMENT")) && CanMaintain(west,3)); // P43 no longer offers it.
    // P55: each sinking by a Turtle Ship credits the holder's nearest city; ties go to the lower city ID.
    Owned& turtle=give(0,Turtle);
    CvUnit ship{0,50,DOMAIN_SEA,18,3},galley{1,60,DOMAIN_SEA},frigate{0,51,DOMAIN_SEA,19,3},embarked{1,61};
    Killed(&ship,&galley);Killed(&frigate,&galley);Killed(&ship,&embarked);
    assert(turtle.cityCredits==(std::map<int,int>{{10,1}}));
    ship.x=12;Killed(&ship,&galley);ship.x=3;Killed(&ship,&galley);
    CvUnit foreignShip{1,62,DOMAIN_SEA,18,4};Killed(&foreignShip,&galley);
    assert(turtle.cityCredits==(std::map<int,int>{{6,1},{10,2}}));
    assert(turtleYield(middle,YIELD_PRODUCTION)==4 && turtleYield(middle,YIELD_SCIENCE)==4 && turtleYield(middle,YIELD_CULTURE)==4);
    assert(turtleYield(distant,YIELD_SCIENCE)==2 && !turtleYield(middle,YIELD_GOLD) && !turtleYield(east,YIELD_CULTURE));
    assert(!turtleYield(foreign,YIELD_PRODUCTION));
    std::puts("P32 Great Wall refund, P34 sea supply, P35 pearls, P38 desert resources, P39 food, P41 fresh water Hills, P42 wonder, P43 process, P53 Influence and maritime Food, P44/P46 faith, P45 pantheon, P55 turtle kills and P60 power passed.");
}
