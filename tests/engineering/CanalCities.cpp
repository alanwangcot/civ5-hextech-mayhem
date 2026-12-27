// Execute staged Canal transitions and BNW's GetNumActiveBuilding against
// two neighboring cities. Raw building ownership is independent of effects.
#include <cassert>
#include <cstdio>
#include <vector>

using BuildingTypes = int;
using BuildingClassTypes = int;
using DirectionTypes = int;
using PromotionTypes = int;
using PlayerTypes = int;
enum { NO_PROMOTION=-1, NO_PLAYER=-1, NO_BUILDING=-1, MAX_CIV_PLAYERS=3, NUM_DIRECTION_TYPES=6, Canal=10 };
enum { Lighthouse, Harbor, Seaport, GreatLight, Colossus, Sydney, Prora, Library, Count };
#define CvAssertMsg(cond, msg) assert(cond)
struct CvBuildingEntry {
    int id;
    bool IsWater() const {return id!=Library;}
    int GetMinAreaSize() const {return id==Prora ? -1 : 10;}
    int GetNumTradeRouteBonus() const {return id==Colossus;}
    int GetFreePromotion() const {return id==GreatLight ? 5 : NO_PROMOTION;}
};
struct Route {int m_eOriginOwner, m_eDestOwner;};
using TradeConnectionList=std::vector<Route>;
struct World {
    bool ready=true;
    CvBuildingEntry info[Count];
    TradeConnectionList m_aTradeConnections={{1,0},{NO_PLAYER,NO_PLAYER}};
    World() {for (int i=0;i<Count;++i) info[i].id=i;}
    World& getGame(){return *this;}
    World* GetGameTrade(){return this;}
    bool isFinalInitialized(){return ready;}
    int getInfoTypeForString(const char* t){return t[0]=='I' ? Canal : Harbor;}
    int getNumBuildingInfos(){return Count;}
    CvBuildingEntry* getBuildingInfo(int i){return &info[i];}
    World& GetWaterRouteFinder(){return *this;}
    World& getRouteFinder(){return *this;}
    void ForceReset(){}
    bool isObsoleteBuilding(int){return false;}
} GC;
#define GET_TEAM(i) GC
struct CvCity;
struct CvPlayer;
namespace ChmEffects {struct Owned {int aux=0;};}
static ChmEffects::Owned landAhoy[MAX_CIV_PLAYERS];
struct CvPlot {
    CvCity* city=nullptr;
    int type=0, evacuations=0;
    bool pillaged=false, nearCoast=false;
    CvCity* getPlotCity() const {return city;}
    int getX() const {return 0;}
    int getY() const {return 0;}
    void updateYield(){}
} tile, sides[6];
static CvPlot* plotDirection(int,int,int d){return &sides[d];}
namespace ChmEngineering {
    bool IsCanal(const CvPlot& p){return p.type==Canal && !p.pillaged;}
    bool CoastInReach(const CvPlot& p){return p.nearCoast;}
    int tradeChecks=0;
    const CvPlayer* checkedPlayer=nullptr;
    void RecheckSeaTrade(const CvPlayer* player=nullptr) {
        assert(player || !IsCanal(tile));
        checkedPlayer=player;
        ++tradeChecks;
    }
    void RelocateCanalUnits(CvPlot& p){++p.evacuations;}
}
struct CvCityBuildings {
    CvCity* m_pCity;
    int owned[Count]={};
    int GetNumBuilding(int i) const {return owned[i];}
    int GetNumActiveBuilding(int i) const;
    void SetNumFreeBuilding(int i,int count);
};
struct CvCity {
    int owner, effects[Count]={}, cleaned=0;
    bool natural=false, second=false;
    CvCityBuildings buildings{this};
    CvCity(int i):owner(i){sides[i].city=this;}
    int getOwner() const {return owner;}
    bool isCoastal(int=-1) const {
        return natural || second || ChmEngineering::IsCanal(tile) ||
            (landAhoy[owner].aux && ChmEngineering::CoastInReach(sides[owner]));
    }
    bool isValidBuildingLocation(int) const {return isCoastal();}
    CvPlot* plot(){return &sides[owner];}
    CvCityBuildings* GetCityBuildings(){return &buildings;}
    void processBuilding(int i,int delta,bool first,bool obsolete);
    void CleanUpQueue(){++cleaned;}
    void invalidateYieldRankCache(){}
};
struct CvUnit {
    bool bonus=false;
    int moves=5;
    bool isHasPromotion(int p) const {return p==5 && bonus;}
    void setHasPromotion(int p,bool active){assert(p==5);bonus=active;}
    int getMoves(){return moves;}
    int maxMoves(){return bonus ? 5 : 4;}
    void setMoves(int n){moves=n;}
};
struct CvPlayer {
    CvCity* capital=nullptr;
    CvUnit ship;
    int promos=0, capacityChecks=0, tradeUpdates=0, portUpdates=0;
    bool carthage=false;
    bool isAlive(){return capital!=nullptr;}
    CvCity* getCapitalCity(){return capital;}
    CvCity* firstCity(int*){return capital;}
    CvCity* nextCity(int*){return nullptr;}
    CvUnit* firstUnit(int*){return &ship;}
    CvUnit* nextUnit(int*){return nullptr;}
    bool IsFreePromotion(int p){return p==5 && promos>0;}
    bool isBuildingFree(int i){return carthage && i==Harbor;}
    int getBuildingClassCount(int i){return capital->buildings.owned[i];}
    CvPlayer* GetCityConnections(){return this;}
    CvPlayer* GetTreasury(){return this;}
    CvPlayer* GetTrade(){return this;}
    void Update(){++portUpdates;}
    void DoUpdateCityConnectionGold(){}
    void DoUpdateHappiness(){}
    void UpdateTradeConnectionValues(){++tradeUpdates;}
} players[MAX_CIV_PLAYERS];
#define GET_PLAYER(i) players[i]
void CvCity::processBuilding(int i,int delta,bool first,bool obsolete) {
    assert(!first && obsolete); // never award the free policy, building or Ship again
    effects[i]+=delta;
    assert(effects[i]==int(isCoastal()));
    if (i==GreatLight) {
        auto& p=players[owner];
        p.promos+=delta;
        if (p.promos==1 && delta>0) p.ship.bonus=true;
    }
}
void CvCityBuildings::SetNumFreeBuilding(int i,int count) {
    assert(!owned[i] && count==1);
    m_pCity->effects[i]=owned[i]=count;
}
namespace ChmPrismatic {void GrantHarbor(CvPlayer&,CvCity&){}}
namespace ChmEngineering {
    void EnforceCanalCapacity(CvPlayer& p) {
        assert(tradeChecks && !p.capital->effects[Colossus]);
        ++p.capacityChecks;
    }
}
#include "canal_cities.inc"
using namespace ChmEngineering;

static void change(int type,bool pillaged) {
    int before=CanalPortsBefore(tile,type,pillaged);
    tile.type=type;tile.pillaged=pillaged;
    if (before>=0) CanalChanged(tile,before);
}
static void checkPort(CvCity& city,bool active) {
    for (int i=0;i<Count;++i) {
        assert(city.buildings.GetNumBuilding(i)==1);
        assert(city.effects[i]==(active || i==Library));
        assert(city.buildings.GetNumActiveBuilding(i)==city.effects[i]);
    }
    assert(players[0].ship.bonus==active);
}
static void checkLandAhoyPorts(CvCity& town,CvCity& coast) {
    // Picking before settling enables the bonus for future cities.
    LandAhoyPorts(players[2],&landAhoy[2]);
    assert(landAhoy[2].aux && !players[2].portUpdates);

    auto& owner=players[0];
    auto& card=landAhoy[0];
    town.plot()->nearCoast=coast.plot()->nearCoast=true;
    int partnerUpdates=players[1].tradeUpdates;
    int updates=owner.portUpdates;
    int cleaned=town.cleaned;
    int capacity=owner.capacityChecks;
    LandAhoyPorts(owner,&card); // old save with suspended buildings
    checkPort(town,true);
    assert(card.aux && owner.portUpdates==updates+1 && players[1].tradeUpdates==partnerUpdates+1);
    LandAhoyPorts(owner,&card); // loading again keeps cached effects
    checkPort(town,true);
    assert(owner.portUpdates==updates+1 && owner.promos==1);
    change(Canal,false);
    change(Canal,true);
    checkPort(town,true);
    assert(town.cleaned==cleaned && owner.capacityChecks==capacity);
    tradeChecks=0;
    card.aux=0;
    LandAhoyPorts(owner,nullptr);
    checkPort(town,false);
    assert(tradeChecks==1 && checkedPlayer==&owner && owner.capacityChecks==capacity+1);
    assert(town.cleaned==cleaned+1 && owner.promos==0 && owner.ship.moves==4);

    // Natural ports stay open, but overland routes still need revalidation.
    updates=players[1].portUpdates;
    LandAhoyPorts(players[1],&landAhoy[1]);
    landAhoy[1].aux=0;
    LandAhoyPorts(players[1],nullptr);
    assert(tradeChecks==2 && checkedPlayer==&players[1]);
    assert(players[1].portUpdates==updates && !coast.cleaned && coast.effects[Lighthouse]==1);
}
int main() {
    CvCity town(0), coast(1);
    auto& owner=players[0];
    owner.capital=&town;
    players[1].capital=&coast;
    coast.natural=true;
    coast.buildings.SetNumFreeBuilding(Lighthouse,1);
    GC.ready=false;
    assert(CanalPortsBefore(tile,Canal,false)==-1);
    GC.ready=true;
    owner.carthage=true;
    change(Canal,false);
    assert(town.buildings.owned[Harbor]==1);
    for(int i=0;i<Count;++i) if(i!=Harbor) town.buildings.SetNumFreeBuilding(i,1);
    owner.promos=1;owner.ship.bonus=true;
    town.second=true;
    change(Canal,true);
    checkPort(town,true);
    assert(!town.cleaned && !owner.capacityChecks && tile.evacuations==1);
    change(Canal,false);
    town.second=false;
    int partnerUpdates=players[1].tradeUpdates;
    change(Canal,true);
    checkPort(town,false);
    assert(owner.ship.moves==4 && town.cleaned==1 && town.plot()->evacuations==1);
    assert(owner.capacityChecks==1 && players[1].tradeUpdates==partnerUpdates+1);
    assert(!coast.cleaned && coast.effects[Lighthouse]==1 && !coast.plot()->evacuations);
    change(0,false); // remove an already pillaged Canal
    assert(town.cleaned==1 && tile.evacuations==2);
    change(Canal,false);
    checkPort(town,true);
    assert(owner.ship.moves==4); // no free movement from repeated repairs
    change(3,false); // replace directly
    checkPort(town,false);
    change(Canal,true); // replacing a pillaged improvement opens via the inner repair
    checkPort(town,false);
    change(Canal,false);
    checkPort(town,true);
    tile.type=0; // rules 16 save with active buildings on an inland tile
    int before=tradeChecks;
    RefreshLegacyPorts();
    checkPort(town,false);
    assert(tradeChecks==before+1 && owner.capacityChecks==3 && players[2].tradeUpdates==0);
    checkLandAhoyPorts(town,coast);
    std::puts("Canal and Land Ahoy ports, alternate coasts, suspended buildings and Wonders, repairs and legacy reconciliation passed.");
}
