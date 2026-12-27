#include <algorithm>
#include <cassert>
#include <cstdlib>
#include <iostream>
#include <set>
#include "../../native/relations/CHMRelations.h"

typedef unsigned int uint;
typedef int PlayerTypes, UnitTypes, MinorCivTraitTypes, TraitTypes;
enum { DOMAIN_LAND, DOMAIN_SEA, DOMAIN_AIR };
enum { MAX_MAJOR_CIVS=3, MAX_CIV_PLAYERS=9, NO_PLAYER=-1, NO_TEAM=-1, NO_INVISIBLE=-1, NO_DIRECTION=-1 };
enum { GAMEOPTION_NO_ESPIONAGE, YIELD_FOOD, YIELD_GOLD, YIELD_PRODUCTION, YIELD_CULTURE, YIELD_FAITH };
enum { MINOR_CIV_TRAIT_MARITIME, MINOR_CIV_TRAIT_MERCANTILE, MINOR_CIV_TRAIT_CULTURED,
       MINOR_CIV_TRAIT_RELIGIOUS, MINOR_CIV_TRAIT_MILITARISTIC };
struct CvTeam {
    std::set<int> contacts;
    bool isHasMet(int team) const {return contacts.count(team)!=0;}
} teams[MAX_CIV_PLAYERS];
struct CvMinorCivAI {
    int ally=-1,trait=0;
    int influence[MAX_MAJOR_CIVS]={};
    void ChangeFriendshipWithMajor(int id,int n) {influence[id]+=n;}
    int GetAlly() const {return ally;}
    int GetTrait() const {return trait;}
};
struct CvTreasury {
    int cash=0;
    int GetGoldTimes100() const {return cash;}
    void ChangeGoldTimes100(int n) {cash+=n;assert(cash>=0);}
};
struct TradeConnection {int m_eOriginOwner,m_eDestOwner;};
struct CvPlayerTrade {int updates=0;void UpdateTradeConnectionValues() {++updates;}};
struct CvUnitEntry {
    int combat=0,ranged=0,nuke=-1;
    int GetCombat() const {return combat;}
    int GetRangedCombat() const {return ranged;}
    int GetNukeDamageLevel() const {return nuke;}
};
class CvUnit {
public:
    int owner,domain=DOMAIN_LAND,ranged=0;
    bool support=false;
    int getOwner() const {return owner;}
    int getDomainType() const {return domain;}
    int GetBaseRangedCombatStrength() const {return ranged;}
    bool isRangedSupportFire() const {return support;}
    bool IsLargerCivThan(const CvUnit* other) const;
};
class CvPlot {
public:
    int x=0;
    std::map<int,int> sight;
    void changeAdjacentSight(int team,int radius,bool add,int,int,bool) {
        assert(team==0);
        sight[radius]+=add?1:-1;
        assert(sight[radius]>=0);
    }
};
class CvCity {
public:
    int owner=0,income=0;
    CvPlot tile;
    std::set<std::string> buildings;
    int getOwner() const {return owner;}
    int getTeam() const {return owner;}
    const CvPlot* plot() const {return &tile;}
    CvPlot* plot() {return &tile;}
    int getYieldRateTimes100(int y,bool ignoreTrade) const {assert(y==YIELD_GOLD && !ignoreTrade);return income;}
};
struct CvPlayerEspionage {
    struct Spy {CvCity* city;bool m_bIsDiplomat,established;};
    std::vector<Spy> m_aSpyList;
    CvCity* GetCityWithSpy(uint i) {return m_aSpyList[i].city;}
    bool HasEstablishedSurveillance(uint i) {return m_aSpyList[i].established;}
    int GetSpyIndexInCity(CvCity* city) {
        for(uint i=0;i<m_aSpyList.size();++i) if(GetCityWithSpy(i)==city) return i;
        return -1;
    }
};
class CvPlayer {
public:
    int id,era=0,happinessUpdates=0;
    bool alive=false,ever=false;
    std::vector<CvCity> cities;
    mutable CvPlayerEspionage spies;
    mutable CvMinorCivAI minor;
    CvTreasury treasury;
    CvPlayerTrade trade;
    int GetID() const {return id;}
    int getTeam() const {return id;}
    int GetCurrentEra() const {return era;}
    bool isEverAlive() const {return ever;}
    bool isAlive() const {return alive;}
    int getNumCities() const {return int(cities.size());}
    const CvCity* firstCity(int* it) const {*it=0;return nextCity(it);}
    const CvCity* nextCity(int* it) const {return *it<getNumCities()?&cities[(*it)++]:NULL;}
    CvMinorCivAI* GetMinorCivAI() const {return &minor;}
    CvPlayerEspionage* GetEspionage() const {return &spies;}
    CvTreasury* GetTreasury() {return &treasury;}
    CvPlayerTrade* GetTrade() {return &trade;}
    void DoUpdateHappiness() {++happinessUpdates;}
} players[MAX_CIV_PLAYERS];
CvPlayer& GET_PLAYER(int i) {return players[i];}
CvTeam& GET_TEAM(int i) {return teams[i];}
bool CvUnit::IsLargerCivThan(const CvUnit* other) const {
    return GET_PLAYER(owner).getNumCities()>GET_PLAYER(other->owner).getNumCities();
}
struct Globals {
    struct Trait {int GetCombatBonusVsLargerCiv() const {return 20;}} adwa;
    Trait* getTraitInfo(int trait) {assert(trait==4);return &adwa;}
    bool noSpies=false;
    int turn=40;
    CvUnitEntry units[4]={{8,0},{0,10},{0,0,1},{0,0}};
    Globals& getGame() {return *this;}
    int getElapsedGameTurns() const {return turn;}
    bool isOption(int k) const {assert(k==GAMEOPTION_NO_ESPIONAGE);return noSpies;}
    int getESPIONAGE_SURVEILLANCE_SIGHT_RANGE() const {return 2;}
    CvUnitEntry* getUnitInfo(int i) {return &units[i];}
} GC;
int ChmEffects::SpeedAmount(int n) {return n*3/2;}
namespace ChmSilverGold {
    std::map<int,ChmEffects::Owned> cards;
    ChmEffects::Owned* held(int player,int card) {return player==0 && cards.count(card)?&cards[card]:NULL;}
    int type(const char* key) {
        if(std::string(key)=="TRAIT_BONUS_AGAINST_TECH") return 4;
        assert(std::string(key)=="ERA_RENAISSANCE");return 3;
    }
    int distance(const CvPlot& a,const CvPlot& b) {return std::abs(a.x-b.x);}
    bool hasBuilding(const CvCity& c,const char* key) {return c.buildings.count(key)!=0;}
}

#include "Rules.inc"
using namespace ChmRelations;
static CvPlayer& owner=players[0];
static void pick(int k) {
    assert(Implemented(k));
    auto& card=ChmSilverGold::cards[k];
    card.card=k;
    Pick(owner,card);
}
static void revoke(int k) {
    ChmSilverGold::cards.erase(k);
    AfterRevoke(owner,k);
}

int main() {
    for(int i=0;i<MAX_CIV_PLAYERS;++i) {
        players[i].id=i;
        players[i].alive=players[i].ever=i<=MAX_MAJOR_CIVS;
    }
    auto& minor=players[3];
    assert(Eligible(owner,334));
    pick(334);
    teams[3].contacts.insert(0);
    FirstContact(minor,0);
    assert(minor.minor.influence[0]==30 && !Eligible(owner,334));
    teams[3].contacts={2};
    players[2].alive=false;
    FirstContact(minor,0);
    assert(minor.minor.influence[0]==30 && !Eligible(owner,334));
    teams[3].contacts.clear();
    FirstContact(minor,0);
    assert(minor.minor.influence[0]==60);

    owner.cities.resize(2);
    players[1].cities.resize(3);
    CvUnit us{0},them{1},cityState{3};
    CvCity a{1,1999},b{1,40000},diplomat{2,40000},traveler{2,40000};
    auto adwa=[](const CvUnit& unit,const CvUnit* other,bool attacking,bool ranged) {
        ChmCombat::Rows rows;
        PreviewAdwa(unit,other,attacking,ranged,rows);
        if(rows.empty()) return 0;
        assert(rows.size()==1 && rows[0].card==Adwa);
        return rows[0].value;
    };
    assert(AdwaStrength(0)==0 && !adwa(us,&them,true,false));
    pick(547);
    assert(AdwaStrength(0)==20 && AdwaStrength(1)==0);
    assert(adwa(us,&them,true,false)==20 && adwa(us,&them,false,false)==20);
    assert(!adwa(us,NULL,true,false) && !adwa(us,NULL,false,true));
    assert(!adwa(us,&them,true,true) && adwa(us,&them,false,true)==20);
    CvUnit bow{0,DOMAIN_LAND,12},ship{0,DOMAIN_SEA,12},impi{0,DOMAIN_LAND,0,true},plane{1,DOMAIN_AIR,20};
    assert(!adwa(bow,&them,false,true) && adwa(bow,&them,false,false)==20);
    assert(adwa(ship,&them,false,true)==20 && adwa(impi,&them,false,true)==20 && !adwa(impi,&plane,false,true));
    players[1].cities.resize(2);
    assert(!adwa(us,&them,true,false));
    players[1].cities.resize(1);
    assert(!adwa(us,&them,false,false));
    players[1].cities.resize(4);
    assert(adwa(us,&them,true,false)==20 && !adwa(us,&cityState,true,false));
    // The native trait tests city counts, even for a city-state facing a cityless player.
    owner.cities.clear();minor.cities.resize(1);
    assert(adwa(us,&cityState,true,false)==20);
    owner.cities.resize(2);
    assert(!Combat(us,&them,NULL) && !Combat(us,NULL,&a));

    assert(Eligible(owner,550) && !Eligible(owner,552) && !Eligible(owner,553));
    players[1].era=3;
    assert(Eligible(owner,552) && Eligible(owner,553));
    GC.noSpies=true;
    assert(!Eligible(owner,550) && !Eligible(owner,552) && !Eligible(owner,553));
    GC.noSpies=false;
    auto& spies=owner.spies.m_aSpyList;
    spies={{&a,false,true},{&b,false,true},{&diplomat,true,true},{&traveler,false,false}};
    pick(550);
    ChmCombat::Rows rows;
    PreviewAdwa(us,&them,true,false,rows);
    assert(Combat(us,&them,NULL,&rows)==15 && Combat(us,NULL,&a)==15);
    assert(rows.size()==2 && rows[0].card==Adwa && rows[0].value==20 &&
           rows[1].card==SpyCombat && rows[1].value==15);
    assert(Combat(us,NULL,&diplomat)==0);
    players[1].treasury.cash=1105;
    players[2].treasury.cash=2000;
    pick(552);
    Turn(owner);
    assert(owner.treasury.cash==0);
    ++GC.turn;
    Turn(owner);
    Turn(owner);
    assert(owner.treasury.cash==1099 && players[1].treasury.cash==6 && players[2].treasury.cash==2000);
    ++GC.turn;
    Turn(owner);
    assert(owner.treasury.cash==1105 && players[1].treasury.cash==0);

    a.tile.sight[2]=b.tile.sight[2]=diplomat.tile.sight[2]=1;
    pick(553);
    assert(SpyRange(owner,&a)==5 && SpyRange(owner,&diplomat)==2);
    assert(a.tile.sight[5]==1 && a.tile.sight[2]==0 && diplomat.tile.sight[2]==1 && traveler.tile.sight.empty());
    a.tile.changeAdjacentSight(0,SpyRange(owner,spies[0].m_bIsDiplomat),false,-1,-1,false);
    spies[0]={NULL,false,false};
    revoke(553);
    assert(SpyRange(owner,&b)==2 && a.tile.sight[5]==0 && a.tile.sight[2]==0);
    assert(b.tile.sight[5]==0 && b.tile.sight[2]==1);
    spies.clear();
    assert(adwa(us,&them,true,false)==20 && !Combat(us,&them,NULL) && !Combat(us,NULL,&a));
    revoke(547);
    assert(!AdwaStrength(0) && !adwa(us,&them,true,false));

    owner.cities.resize(3);
    owner.cities[0].buildings={"BUILDINGCLASS_COLOSSEUM","BUILDINGCLASS_THEATRE","BUILDINGCLASS_STADIUM"};
    owner.cities[1].tile.x=6;
    owner.cities[2].tile.x=12;
    pick(551);
    assert(Happiness(owner)==3);
    owner.cities[2].buildings=owner.cities[0].buildings;
    assert(Happiness(owner)==3);
    owner.cities[1].buildings={"BUILDINGCLASS_COLOSSEUM"};
    assert(Happiness(owner)==5);
    revoke(551);
    assert(Happiness(owner)==0 && owner.happinessUpdates==2);

    pick(554);
    auto& city=owner.cities[0];
    assert(CityModifier(city,YIELD_FOOD)==0);
    for(int i=3;i<9;++i) {
        players[i].alive=true;
        players[i].minor.ally=0;
        players[i].minor.trait=(i-3)%5;
    }
    assert(CityModifier(city,YIELD_FOOD)==5 && CityModifier(city,YIELD_GOLD)==5);
    assert(EmpireBonus(owner,YIELD_CULTURE,119)==5 && EmpireBonus(owner,YIELD_FAITH,119)==11);
    assert(ProductionModifier(city,0)==10 && ProductionModifier(city,1)==10);
    assert(ProductionModifier(city,2)==10 && ProductionModifier(city,3)==0);
    players[3].minor.ally=1;
    players[8].alive=false;
    assert(CityModifier(city,YIELD_FOOD)==0);

    owner.cities.resize(1);
    assert(!Eligible(owner,555));
    owner.cities.resize(2);
    assert(Eligible(owner,555));
    pick(555);
    assert(Closed(owner) && owner.trade.updates==1);
    assert(DomesticTrade100({0,0},false,YIELD_FOOD)==300 && DomesticTrade100({0,0},false,YIELD_PRODUCTION)==300);
    assert(DomesticTrade100({0,0},true,YIELD_FOOD)==0 && DomesticTrade100({0,1},false,YIELD_FOOD)==0);
    GC.turn+=29;
    assert(Closed(owner));
    ++GC.turn;
    assert(!Closed(owner) && DomesticTrade100({0,0},false,YIELD_PRODUCTION)==300);
    revoke(555);
    assert(owner.trade.updates==2 && DomesticTrade100({0,0},false,YIELD_FOOD)==0);
    std::cout<<"Diplomacy, spies, city bonuses and founding checks passed\n";
}
