#include <algorithm>
#include <cassert>
#include <cstdlib>
#include <iostream>
#include "../../../native/voyage/CHMVoyage.h"

typedef int DirectionTypes, UnitTypes, TechTypes;
enum { NO_IMPROVEMENT=-1, NO_UNIT=-1, NUM_DIRECTION_TYPES=6, GAMEOPTION_NO_RELIGION };
enum { YIELD_FOOD, YIELD_PRODUCTION, YIELD_GOLD, YIELD_SCIENCE, YIELD_CULTURE, YIELD_FAITH };
enum { FOREST=1, CELTS, VENICE, MAYA, THEOLOGY, SETTLER, WORKER };

// CvTraitClasses.cpp and the BNW GameSpeed_Turns rows for Quick.
const float CALENDAR_START=-3112.3973f, DAYS_IN_YEAR=365.242199f, DAYS_IN_BAKTUN=144000.0f;
struct CvGame {
    int turn=0;
    bool noReligion=false;
    int getGameTurn() const {return turn;}
    int getElapsedGameTurns() const {return turn;}
    bool isOption(int option) const {assert(option==GAMEOPTION_NO_RELIGION);return noReligion;}
    int getTurnYear(int t) const {
        const int quick[][2]={{720,50},{480,30},{360,20},{240,30},{120,25},{60,40},{24,65},{12,70}};
        int months=-4000*12;
        for(const auto& step:quick) {
            const int elapsed=std::min(t,step[1]);
            months+=elapsed*step[0];
            t-=elapsed;
        }
        return (months+12*t)/12;
    }
};
struct CvUnitEntry {
    int cls;
    int GetUnitClassType() const {return cls;}
};
struct Globals {
    CvGame game;
    CvUnitEntry units[3]={{SETTLER},{SETTLER},{WORKER}};
    CvGame& getGame() {return game;}
    CvUnitEntry* getUnitInfo(int index) {assert(index>=0 && index<3);return &units[index];}
} GC;
struct CvTeam {
    bool theology=false;
    CvTeam* GetTeamTechs() {return this;}
    bool HasTech(int tech) const {assert(tech==THEOLOGY);return theology;}
} teams[2];
CvTeam& GET_TEAM(int id) {return teams[id];}

class CvPlot {
public:
    int x,y,feature=-1,improvement=NO_IMPROVEMENT;
    int getX() const {return x;}
    int getY() const {return y;}
    int getFeatureType() const {return feature;}
    int getImprovementType() const {return improvement;}
};
static CvPlot neighbors[]={{1,0},{1,-1},{0,-1},{-1,0},{-1,1},{0,1}};
const CvPlot* plotDirection(int x,int y,int d) {return x==0 && y==0 ? &neighbors[d] : NULL;}
int plotDistance(int x,int y,int a,int b) {
    return std::max({std::abs(x-a),std::abs(y-b),std::abs(x-a+y-b)});
}
class CvCity {
public:
    int owner;
    CvPlot tile;
    int population=1;
    int getOwner() const {return owner;}
    const CvPlot* plot() const {return &tile;}
    int getX() const {return tile.x;}
    int getY() const {return tile.y;}
    bool isCapital() const;
    void changePopulation(int n,bool assign) {assert(assign);population+=n;}
};
class CvUnit {
public:
    const CvPlot* at;
    bool settler=false,dying=false,spent=false;
    int x=0,y=0;
    bool isFound() const {return settler;}
    bool isDelayedDeath() const {return dying;}
    const CvPlot* plot() const {return at;}
    void finishMoves() {spent=true;}
};
class CvPlayer {
public:
    int id=0,civ=0,founded=0,science=0,culture=0,updates=0;
    CvCity* capital=NULL;
    std::vector<CvCity*> cities;
    std::vector<CvUnit> units;
    std::map<int,ChmEffects::Owned> cards;
    int GetID() const {return id;}
    int getTeam() const {return id;}
    int getCivilizationType() const {return civ;}
    int GetNumCitiesFounded() const {return founded;}
    int getNumCities() const {return int(cities.size());}
    CvCity* getCapitalCity() const {return capital;}
    CvCity* firstCity(int* it) {*it=0;return nextCity(it);}
    CvCity* nextCity(int* it) {return *it<getNumCities() ? cities[(*it)++] : NULL;}
    CvUnit* firstUnit(int* it) {*it=0;return nextUnit(it);}
    CvUnit* nextUnit(int* it) {return *it<int(units.size()) ? &units[(*it)++] : NULL;}
    void updateYield() {++updates;}
    void changeJONSCulture(int n) {culture+=n;}
    CvUnit* initUnit(int type,int x,int y) {
        assert(type==2);
        units.push_back({NULL,false,false,false,x,y});
        return &units.back();
    }
} players[2];
CvPlayer& GET_PLAYER(int id) {return players[id];}
bool CvCity::isCapital() const {return GET_PLAYER(owner).capital==this;}
namespace ChmPoolP {
    int type(const char* key) {
        static const std::map<std::string,int> names={
            {"FEATURE_FOREST",FOREST},{"CIVILIZATION_CELTS",CELTS},{"CIVILIZATION_VENICE",VENICE},
            {"CIVILIZATION_MAYA",MAYA},{"TECH_THEOLOGY",THEOLOGY},{"UNITCLASS_SETTLER",SETTLER}};
        return names.at(key);
    }
    ChmEffects::Owned* held(int id,int card) {
        auto& cards=GET_PLAYER(id).cards;
        return cards.count(card) ? &cards.at(card) : NULL;
    }
    void science(CvPlayer& p,int amount) {p.science+=amount;}
}
namespace ChmEffects {
    int speedPercent=100;
    int SpeedAmount(int quick) {return quick*speedPercent/100;}
    int CivilizationUnit(CvPlayer&,const char* cls) {assert(std::string(cls)=="UNITCLASS_WORKER");return 2;}
    std::vector<int> markers,rewards;
    void ReportUnit(const CvUnit& unit,int card) {assert(!unit.spent);markers.push_back(card);}
    void ReportReward(const CvPlayer& p,int card,RewardKind kind,int n,int unit) {
        assert(p.GetID()==0 && kind==RewardUnit && n==1 && unit==2);
        rewards.push_back(card);
    }
}

#include "Settlement.inc"

using namespace ChmVoyage;
static CvPlayer& p=players[0];
static ChmEffects::Owned& pick(int id) {
    assert(Implemented(id) && Eligible(p,id));
    auto& item=p.cards[id];
    item.card=id;
    item.lastTurn=-1;
    Pick(p,item);
    return item;
}

static void forests() {
    CvCity home{0,{0,0}},distant{0,{7,0}},foreign{1,{0,0}};
    p.units={{home.plot(),false},{home.plot(),true,true},{NULL,true}};
    neighbors[0].feature=FOREST;
    assert(!Eligible(p,332));
    p.units.back().at=home.plot();
    assert(Eligible(p,332));
    p.civ=CELTS;
    assert(!Eligible(p,332));
    p.civ=0;
    GC.game.noReligion=true;
    assert(!Eligible(p,332));
    GC.game.noReligion=false;
    neighbors[0].improvement=3;
    assert(!Eligible(p,332));
    neighbors[0].improvement=NO_IMPROVEMENT;
    p.founded=1;
    assert(!Eligible(p,332));
    p.cities={&distant};
    assert(!Eligible(p,332));
    p.cities.push_back(&home);
    assert(CenterYield(home,YIELD_FAITH)==0);
    pick(332);
    assert(p.updates==1 && CenterYield(home,YIELD_FAITH)==1);
    assert(!CenterYield(foreign,YIELD_FAITH) && !CenterYield(home,YIELD_CULTURE));
    neighbors[1].feature=FOREST;
    assert(CenterYield(home,YIELD_FAITH)==1);
    neighbors[2].feature=FOREST;
    assert(CenterYield(home,YIELD_FAITH)==2);
    for(auto& tile:neighbors) tile.feature=FOREST;
    assert(CenterYield(home,YIELD_FAITH)==2);
    for(auto& tile:neighbors) tile.improvement=5;
    assert(!CenterYield(home,YIELD_FAITH));
}

static void settlement() {
    p=CvPlayer{};
    CvCity capital{0,{0,0}},nearby{0,{4,2}},far{0,{4,3}},fourth{0,{10,2}};
    p.founded=1;
    assert(!Eligible(p,744));
    p.founded=0;
    p.cities={&capital};
    assert(!Eligible(p,744));
    p.cities.clear();
    GC.game.turn=1;
    assert(!Eligible(p,744));
    GC.game.turn=0;
    p.civ=VENICE;
    assert(!Eligible(p,745));
    p.civ=0;
    auto& voyage=pick(744);
    auto& fathers=pick(745);
    assert(voyage.charges==1 && fathers.charges==3);
    for(int t=0;t<12;++t) {
        GC.game.turn=t;
        EndTurn(p);
        EndTurn(p);
        assert(p.science==3*std::min(t+1,10) && p.culture==p.science);
    }
    assert(voyage.aux==10 && voyage.charges==1);
    p.capital=&capital;
    p.cities={&capital};
    Founded(capital);
    assert(capital.population==2 && voyage.charges==0 && fathers.charges==2);
    assert(p.units.size()==2 && !p.units[0].spent && !p.units[1].spent);
    for(auto* city:{&nearby,&far,&fourth}) {
        p.cities.push_back(city);
        Founded(*city);
        assert(city->population==1);
    }
    assert(p.units.size()==4 && !fathers.charges);
    assert(p.units[2].x==4 && p.units[2].y==2 && p.units[3].x==4 && p.units[3].y==3);
    assert(ChmEffects::markers==std::vector<int>({744,745,745,745}));
    assert(ChmEffects::rewards==ChmEffects::markers);
    assert(unitProduction(nearby,0)==30 && unitProduction(nearby,1)==30);
    assert(!unitProduction(nearby,2) && !unitProduction(nearby,NO_UNIT));
    assert(!CityModifier(far,YIELD_FOOD));
    pick(746);
    assert(p.updates==1);
    for(int y=YIELD_FOOD;y<=YIELD_FAITH;++y) {
        assert(!CityModifier(capital,y) && CityModifier(nearby,y)==15 && CityModifier(far,y)==-10);
    }
    p.capital=&far;
    assert(!CityModifier(far,YIELD_GOLD) && CityModifier(capital,YIELD_GOLD)==-10);
    p.capital=NULL;
    assert(!CityModifier(nearby,YIELD_PRODUCTION));

    p=CvPlayer{};
    GC.game.turn=0;
    pick(744);
    p.capital=&fourth;
    p.cities={&fourth};
    Founded(fourth);
    EndTurn(p);
    p.cities.clear();
    p.capital=NULL;
    GC.game.turn=1;
    EndTurn(p);
    assert(!p.culture && !p.science && fourth.population==2);
    p=CvPlayer{};
    GC.game.turn=0;
    ChmEffects::speedPercent=150;
    pick(744);
    for(int t=0;t<16;++t) {GC.game.turn=t;EndTurn(p);}
    assert(p.culture==45 && p.science==45);
    ChmEffects::speedPercent=100;
}

static void calendar() {
    p=CvPlayer{};
    assert(!Eligible(p,748));
    teams[0].theology=true;
    p.civ=MAYA;
    assert(!Eligible(p,748));
    p.civ=0;
    assert(Eligible(p,748));
    assert(Date(0,-1)==-1 && Date(0,2)==-1);
    // Ancient start, Quick, default calendar. A pick on an award turn skips it.
    const int dates[][3]={{40,42,48},{42,48,57},{60,67,77},{85,88,102},{102,122,152},{122,152,293}};
    for(const auto& pair:dates) {
        GC.game.turn=pair[0];
        assert(Date(0,0)==pair[1] && Date(0,1)==pair[2]);
    }
    assert(p.cards.empty());
    GC.game.turn=42;
    auto& card=pick(748);
    assert(!card.charges && card.lastTurn==48);
    Turn(p);
    assert(!card.charges);
    GC.game.turn=48;
    Turn(p);
    Turn(p);
    assert(card.charges==1 && Date(0,0)==57 && Date(1,0)==57);
    GC.game.turn=57;
    Turn(p);
    assert(card.charges==2 && Date(0,1)==77);
    card.usedTargets.push_back(9);
    Turn(p);
    assert(card.charges==1);
    card.usedTargets.push_back(11);
    GC.game.turn=88;
    Turn(p);
    assert(card.charges==3 && Date(0,0)==102 && Date(0,1)==122);
    card.aux=57; // old save with two fixed dates
    GC.game.turn=152;
    Turn(p);Turn(p);
    assert(card.charges==6 && Date(0,0)==293);
    // An already-spent first award stays spent if a player resumes before the next.
    p=CvPlayer{};
    GC.game.turn=85;
    auto& resumed=pick(748);
    GC.game.turn=88;
    Turn(p);
    assert(resumed.charges==1);
    resumed.usedTargets.push_back(9);
    --resumed.charges;
    GC.game.turn=101;
    Turn(p);
    assert(!resumed.charges);
    GC.game.turn=102;
    Turn(p);
    assert(resumed.charges==1);
    assert(pick(747).charges==1 && pick(752).charges==1);
}

int main() {
    players[1].id=1;
    forests();
    settlement();
    calendar();
    std::cout<<"Settlement, regional yields and Maya Long Count checks passed\n";
}
