#include "../../native/heritage/CHMHeritage.h"
#include <cassert>
#include <iostream>
#include <set>

using UnitTypes=int;
using PlayerTypes=int;
using BuildingTypes=int;
using ResourceTypes=int;
enum { ORDER_TRAIN, ORDER_CONSTRUCT, NO_UNITAI, NO_DIRECTION, GAMEOPTION_NO_RELIGION, MAX_MAJOR_CIVS=3 };
struct OrderData {int eOrderType,iData1;};
struct CvPlot {
    int x=0;
    int getX() const {return x;}
    int getY() const {return 0;}
};
struct CvUnit {
    int owner,unit;
    bool finished=false;
    int getOwner() const {return owner;}
    int getUnitType() const {return unit;}
    void finishMoves() {finished=true;}
};
struct CvCivilizationInfo {
    std::map<int,int> units,buildings;
    int getCivilizationUnits(int cls) const {return units.at(cls);}
    int getCivilizationBuildings(int cls) const {return buildings.at(cls);}
};
struct CvCityBuildings {
    std::map<int,int> real,free,original,year,progress,time;
    int GetNumRealBuilding(int b) {return real[b];}
    int GetNumFreeBuilding(int b) {return free[b];}
    int GetNumBuilding(int b) {return real[b]+free[b];}
    int GetBuildingOriginalOwner(int b) {return original[b];}
    int GetBuildingOriginalTime(int b) {return year[b];}
    void SetNumRealBuilding(int b,int n) {real[b]=n;original[b]=year[b]=-1;}
    void SetNumRealBuildingTimed(int b,int n,bool first,int p,int y) {
        assert(!first);real[b]=n;original[b]=p;year[b]=y;
    }
    void SetNumFreeBuilding(int b,int n) {free[b]=n;}
    int GetBuildingProductionTimes100(int b) {return progress[b];}
    void SetBuildingProductionTimes100(int b,int n) {progress[b]=n;}
    int GetBuildingProductionTime(int b) {return time[b];}
    void SetBuildingProductionTime(int b,int n) {time[b]=n;}
};
struct CvCity {
    CvCityBuildings buildings;
    std::vector<OrderData> orders;
    std::map<int,int> progress,time;
    bool coastal=false,blocked=false;
    bool eligible=false,cleaned=false;
    int founded=0,id=0;
    int getGameTurnFounded() const {return founded;}
    int GetID() const {return id;}
    bool canConstruct(int,bool continuing) {return eligible && continuing;}
    void CleanUpQueue() {cleaned=true;}
    mutable CvPlot plot;
    CvCityBuildings* GetCityBuildings() {return &buildings;}
    OrderData* headOrderQueueNode() {return orders.empty()?nullptr:orders.data();}
    OrderData* nextOrderQueueNode(OrderData* o) {return o==&orders.back()?nullptr:o+1;}
    int getUnitProductionTimes100(int u) {return progress[u];}
    void setUnitProductionTimes100(int u,int n) {progress[u]=n;}
    int getUnitProductionTime(int u) {return time[u];}
    void setUnitProductionTime(int u,int n) {time[u]=n;}
    bool isCoastal(int) const {return coastal;}
};
struct CvPlayer {
    int id=0,civ=0,team=0,horses=0;
    CvCivilizationInfo info;
    std::set<int> techs;
    std::vector<CvCity> cities;
    std::vector<CvUnit> units;
    std::map<int,ChmEffects::Owned> cards;
    int port=-1;
    int GetID() const {return id;}
    int getCivilizationType() const {return civ;}
    int getTeam() const {return team;}
    bool isAlive() const {return true;}
    const CvCivilizationInfo& getCivilizationInfo() const {return info;}
    CvCity* firstCity(int* i) {*i=0;return cities.empty()?nullptr:&cities.front();}
    CvCity* nextCity(int* i) {return ++*i<int(cities.size())?&cities[*i]:nullptr;}
    void changeNumResourceUsed(int,int change) {horses+=change;}
    CvUnit* initUnit(int unit,int x,int,int,int,bool) {
        port=x;units.push_back({id,unit});return &units.back();
    }
} players[MAX_MAJOR_CIVS];
CvPlayer& GET_PLAYER(int id) {return players[id];}
struct Game {
    bool noReligion=false;
    int minors=1;
    Game& getGame() {return *this;}
    bool isOption(int option) const {assert(option==GAMEOPTION_NO_RELIGION);return noReligion;}
    int GetNumMinorCivsEver() const {return minors;}
    int getMIN_WATER_SIZE_FOR_OCEAN() const {return 10;}
} GC;
namespace ChmSilverGold {
    int type(const char* key) {
        static std::map<std::string,int> ids;
        return ids.emplace(key,int(ids.size()+1)).first->second;
    }
    ChmEffects::Owned* held(int id,int card) {
        auto& cards=players[id].cards;
        return cards.count(card)?&cards[card]:nullptr;
    }
    bool tech(const CvPlayer& p,const char* key) {return p.techs.count(type(key))>0;}
    CvCity* firstCity(CvPlayer& p,bool coastal) {
        for(auto& city:p.cities) if(!coastal || city.coastal) return &city;
        return nullptr;
    }
}
namespace ChmEffects {
    int rewards=0,reported=0,deliveries=0;
    void OnCapitalReady(CvPlayer&) {++deliveries;}
    std::vector<Grant> grants;
    void QueueReward(CvPlayer& p,int card,int unit,int promotion,int experience) {
        grants.push_back({p.GetID(),unit,promotion,experience,card});
    }
    CvUnit* CreateRewardUnit(CvPlayer& p,int card,int unit,const CvCity* c) {
        if(c->blocked) return nullptr;
        assert(card==548);++reported;
        return p.initUnit(unit,c->plot.x,0,NO_UNITAI,NO_DIRECTION,true);
    }
    void ReportReward(const CvPlayer&,int card,RewardKind kind,int count,int unit) {
        assert(card==548 && kind==RewardUnit && count==1 && unit==ChmSilverGold::type("UNIT_PORTUGUESE_NAU"));
        ++rewards;
    }
}
#include "Heritage.inc"
using namespace ChmHeritage;
static void choose(CvPlayer& p,int card) {
    assert(Eligible(p,card));
    auto& item=p.cards[card];
    item.player=p.id;item.card=card;
    Pick(p,item);
}
static void revoke(CvPlayer& p,int card) {p.cards.erase(card);AfterRevoke(p,card);}

static void rainOfBolts() {
    CvPlayer& p=players[0];CvPlayer& england=players[1];CvPlayer& china=players[2];
    china.id=2;china.civ=type("CIVILIZATION_CHINA");
    england.civ=type("CIVILIZATION_ENGLAND");
    const int cls=type("UNITCLASS_CROSSBOWMAN"),crossbow=type("UNIT_CROSSBOWMAN"),
              chu=type("UNIT_CHINESE_CHUKONU"),longbow=type("UNIT_ENGLISH_LONGBOWMAN"),machinery=type("TECH_MACHINERY");
    auto upgrade=[cls](const CvPlayer& owner) {return ReplaceUnit(owner,owner.info.getCivilizationUnits(cls));};
    auto& grants=ChmEffects::grants;
    p.info.units[cls]=crossbow;england.info.units[cls]=longbow;china.info.units[cls]=chu;
    assert(Eligible(p,Bolts) && !Eligible(china,Bolts) && !Eligible(england,Bolts));
    auto& city=p.cities.front();
    city.orders={{ORDER_TRAIN,crossbow},{ORDER_TRAIN,type("UNIT_ARCHER")}};
    city.progress[crossbow]=1945;city.time[crossbow]=3;
    assert(upgrade(p)==crossbow);
    choose(p,Bolts);Turn(p);
    assert(grants.empty() && upgrade(p)==chu && upgrade(england)==longbow);
    assert(city.orders[0].iData1==chu && city.orders[1].iData1==type("UNIT_ARCHER"));
    assert(city.progress[chu]==1945 && !city.progress[crossbow] && city.time[chu]==3);
    p.techs.insert(machinery);Tech(england.team,machinery);
    assert(grants.empty());
    Tech(p.team,machinery);Tech(p.team,machinery);Turn(p);
    assert(grants.size()==1 && grants[0].player==0 && grants[0].sourceCard==Bolts);
    assert(grants[0].unit==chu && grants[0].promotion==-1 && !grants[0].experience);
    auto& london=england.cities.front();
    london.orders={{ORDER_TRAIN,longbow}};london.progress[longbow]=907;
    england.techs.insert(machinery);Tech(england.team,machinery);Turn(england);
    assert(!Eligible(england,Bolts) && grants.size()==1);
    assert(upgrade(england)==longbow && london.orders[0].iData1==longbow && london.progress[longbow]==907);

    // Saved production and a blocked pair from the former version. A holder
    // who already collected the reward must not receive it a second time.
    city.orders[0].iData1=crossbow;city.progress[crossbow]=36;
    grants={{0,chu,99,15,Bolts},{1,chu,17,30,42},{0,chu,99,15,Bolts}};
    RestoreReplacements(grants);RestoreReplacements(grants);
    assert(city.orders[0].iData1==chu && city.progress[chu]==1981);
    assert(grants.size()==2 && grants[0].promotion==-1 && !grants[0].experience);
    assert(grants[1].sourceCard==42 && grants[1].promotion==17 && grants[1].experience==30);
    grants.clear();RestoreReplacements(grants);Turn(p);
    assert(grants.empty());
    revoke(p,Bolts);
    assert(upgrade(p)==crossbow && city.orders[0].iData1==crossbow && city.progress[crossbow]==1981);
    choose(p,Bolts);
    assert(grants.size()==1 && grants[0].player==0 && grants[0].unit==chu && grants[0].promotion==-1 && !grants[0].experience);
}

int main() {
    CvPlayer& p=players[0];
    CvPlayer& other=players[1];
    other.id=1;other.team=1;
    int monument=type("BUILDING_MONUMENT"),stele=type("BUILDING_STELE");
    int bank=type("BUILDING_BANK"),hanse=type("BUILDING_HANSE");
    int barracks=type("BUILDING_BARRACKS"),ikanda=type("BUILDING_IKANDA");
    int archer=type("UNIT_ARCHER"),bowman=type("UNIT_BABYLONIAN_BOWMAN");
    int knight=type("UNIT_KNIGHT"),elephant=type("UNIT_SIAMESE_WARELEPHANT");
    int horse=type("UNIT_HORSEMAN"),companion=type("UNIT_GREEK_COMPANIONCAVALRY");
    int spear=type("UNIT_SPEARMAN"),pike=type("UNIT_PIKEMAN");
    p.info.buildings={{type("BUILDINGCLASS_MONUMENT"),monument},{type("BUILDINGCLASS_BANK"),bank},
                      {type("BUILDINGCLASS_BARRACKS"),barracks}};
    p.info.units={{type("UNITCLASS_ARCHER"),archer},{type("UNITCLASS_PIKEMAN"),pike},
                  {type("UNITCLASS_KNIGHT"),knight},{type("UNITCLASS_HORSEMAN"),horse},
                  {type("UNITCLASS_CROSSBOWMAN"),type("UNIT_CROSSBOWMAN")},
                  {type("UNITCLASS_SPEARMAN"),spear}};
    // Round zero is legal. Any conflicting native replacement excludes its whole card.
    for(const Swap* s=swaps();s->card;++s) {
        assert(Eligible(p,s->card));
        auto& table=s->unit?p.info.units:p.info.buildings;
        table[s->cls]=s->unique;
        assert(!Eligible(p,s->card));
        table[s->cls]=s->ordinary;
    }
    GC.noReligion=true;GC.minors=0;
    assert(!Eligible(p,Stele) && !Eligible(p,Hanse));
    GC.noReligion=false;GC.minors=1;
    p.techs.insert(type("TECH_CONSTRUCTION"));assert(!Eligible(p,Bowman));p.techs.clear();
    assert(!Eligible(p,Nau));
    choose(p,Bowman);
    assert(ReplaceUnit(p,archer)==bowman && ReplaceUnit(other,archer)==archer);
    p.cities.resize(2);
    auto& a=p.cities[0];auto& b=p.cities[1];
    a.buildings.real[monument]=1;a.buildings.original[monument]=2;a.buildings.year[monument]=-500;
    b.buildings.free[monument]=1;
    choose(p,Stele);
    assert(a.buildings.real[stele]==1 && !a.buildings.GetNumBuilding(monument));
    assert(a.buildings.original[stele]==2 && a.buildings.year[stele]==-500);
    assert(b.buildings.free[stele]==1 && !b.buildings.GetNumBuilding(monument));
    assert(ReplaceBuilding(other,monument)==monument && ReplaceBuilding(p,monument)==stele);
    revoke(p,Stele);
    assert(a.buildings.real[monument] && b.buildings.free[monument] && !a.buildings.GetNumBuilding(stele));

    a.buildings.real[bank]=1;b.buildings.progress[bank]=1147;b.buildings.time[bank]=3;
    b.orders={{ORDER_CONSTRUCT,bank},{ORDER_TRAIN,knight},{ORDER_TRAIN,horse}};
    choose(p,Hanse);
    assert(a.buildings.real[hanse] && !a.buildings.real[bank] && b.orders[0].iData1==hanse);
    assert(b.buildings.progress[hanse]==1147 && b.buildings.time[hanse]==3 && !b.buildings.progress[bank]);
    p.horses=2;b.progress[knight]=703;b.time[knight]=1;
    choose(p,Elephant);choose(p,Greece);
    assert(b.orders[1].iData1==elephant && b.orders[2].iData1==companion && p.horses==1);
    assert(!b.progress[knight] && b.progress[elephant]==703 && b.time[elephant]==1);
    assert(ReplaceUnit(p,spear)==type("UNIT_GREEK_HOPLITE") && ReplaceUnit(p,knight)==elephant);
    assert(Flanking({0,elephant})==15 && !Flanking({1,elephant}) && !Flanking({0,knight}));
    revoke(p,Elephant);
    assert(!Flanking({0,elephant}) && b.orders[1].iData1==knight && b.progress[knight]==703 && p.horses==2);
    a.buildings.real[barracks]=1;choose(p,Impi);
    assert(ReplaceUnit(p,pike)==type("UNIT_ZULU_IMPI") && a.buildings.real[ikanda] && !a.buildings.real[barracks]);

    const int service=type("TECH_CIVIL_SERVICE"),impi=type("UNIT_ZULU_IMPI");
    auto& pending=ChmEffects::grants;
    Turn(p);assert(pending.empty());
    p.techs.insert(service);Tech(other.team,service);assert(pending.empty());
    Tech(p.team,service);Tech(p.team,service);Turn(p);
    assert(ChmEffects::deliveries==1 && pending.size()==1 && pending[0].sourceCard==133);
    assert(pending[0].unit==impi && pending[0].promotion==-1 && !pending[0].experience);
    pending.clear();revoke(p,Impi);
    assert(a.buildings.real[barracks] && ReplaceUnit(p,pike)==pike);
    choose(p,LegacyImpi);
    assert(!Eligible(p,Impi) && ReplaceUnit(p,pike)==impi && pending.empty());
    revoke(p,LegacyImpi);
    choose(p,Impi);Turn(p);
    assert(pending.size()==1 && pending.front().unit==impi);
    pending.assign(3,{0,impi,99,0,Impi});
    RestoreReplacements(pending);RestoreReplacements(pending);
    assert(pending.size()==1 && pending.front().promotion==-1);
    pending.clear();RestoreReplacements(pending);Turn(p);assert(pending.empty());

    const int astronomy=type("TECH_ASTRONOMY"),nau=type("UNIT_PORTUGUESE_NAU");
    a.coastal=b.coastal=true;a.blocked=b.blocked=true;b.plot.x=12;
    p.civ=type("CIVILIZATION_PORTUGAL");assert(!Eligible(p,Nau));
    p.civ=type("CIVILIZATION_KOREA");p.techs.insert(type("TECH_STEAM_POWER"));assert(!Eligible(p,Nau));
    p.techs.clear();choose(p,Nau);
    const int turtle=type("UNIT_KOREAN_TURTLE_SHIP");
    p.info.units[type("UNITCLASS_CARAVEL")]=turtle;
    assert(ReplaceUnit(p,turtle)==turtle && AdditionalUnit(p,nau) && !AdditionalUnit(other,nau));
    assert(p.units.empty());
    p.techs.insert(astronomy);Tech(p.team,astronomy);assert(p.units.empty());
    b.blocked=false;Tech(other.team,astronomy);assert(p.units.empty());
    Turn(p);Turn(p);Tech(p.team,astronomy);
    assert(p.units.size()==1 && p.units.front().unit==nau && p.port==12);
    b.orders.push_back({ORDER_TRAIN,nau});b.progress[nau]=208;b.progress[turtle]=11;
    revoke(p,Nau);
    assert(!AdditionalUnit(p,nau) && p.units.size()==1 && b.orders.back().iData1==turtle);
    assert(!b.progress[nau] && b.progress[turtle]==219);
    other.cities.resize(1);other.cities.front().coastal=true;other.techs.insert(astronomy);
    choose(other,Nau);assert(other.units.size()==1);
    assert(ChmEffects::rewards==2 && ChmEffects::reported==2);
    const int banking=type("TECH_BANKING");
    p.techs.insert(banking);Tech(p.team,banking);
    assert(!b.buildings.GetNumBuilding(hanse) && p.cards[Hanse].aux);
    b.eligible=true;Turn(p);
    assert(b.buildings.free[hanse] && b.cleaned && !p.cards[Hanse].aux);
    other.info.buildings[type("BUILDINGCLASS_BANK")]=bank;
    other.cities.resize(5);
    for(int i=0;i<5;++i) {
        CvCity& c=other.cities[i];
        c.founded=20-i;c.id=i;c.eligible=true;
    }
    other.cities[4].buildings.real[bank]=1;
    other.cities[3].eligible=false;
    other.cities[1].founded=other.cities[2].founded;
    other.techs.insert(banking);
    choose(other,Hanse);
    assert(other.cities[1].buildings.free[hanse] && other.cities[4].buildings.real[hanse]);
    other.cities[3].eligible=true;
    Turn(other);
    for(int i=0;i<5;++i) assert(other.cities[i].buildings.free[hanse]==(i==1));
    rainOfBolts();
    std::cout<<"Heritage eligibility, production, conversions, flanking, Nau grants and Rain of Bolts upgrades passed.\n";
}
