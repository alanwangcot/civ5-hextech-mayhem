#include <cassert>
#include <algorithm>
#include <iostream>
#include <map>
#include <set>
#include <string>
#include <vector>
#include "../../native/effects/CHMEffects.h"

using CvString=std::string;
using PlayerTypes=int; using TechTypes=int; using BuildingTypes=int; using SpecialistTypes=int;
using BuildingClassTypes=int; using GreatWorkType=int; using ResourceTypes=int;
using PromotionTypes=int; using MinorCivTypes=int; using YieldTypes=int;
enum { NO_FEATURE=-1,NO_RESOURCE=-1,NO_PLAYER=-1,NO_IMPROVEMENT=-1,DOMAIN_SEA=1,RESOURCEUSAGE_LUXURY=2,
       MAX_MAJOR_CIVS=6,MAX_CIV_PLAYERS=8,YIELD_FOOD=0,YIELD_PRODUCTION,YIELD_FAITH,YIELD_SCIENCE,YIELD_GOLD,YIELD_CULTURE };
static int key(const std::string& name) {
    static std::map<std::string,int> keys;
    auto i=keys.find(name);
    if(i==keys.end()) i=keys.emplace(name,int(keys.size())+1).first;
    return i->second;
}
class FDataStream {
public:
    std::vector<int> words;size_t offset=0;
    FDataStream& operator<<(int n) {words.push_back(n);return *this;}
    FDataStream& operator>>(int& n) {n=words.at(offset++);return *this;}
};
namespace ChmEffects {
    Owned* State::Find(int p,int c) {for(auto& x:owned) if(x.player==p && x.card==c)return &x;return nullptr;}
    int SpeedAmount(int n){return n;}
    std::vector<std::string> queued;
    void QueueClass(CvPlayer&,const char* unitClass,const char*){queued.push_back(unitClass);}
}
namespace ChmPoolCiv {int FriendshipYield100(const CvCity&,int);}
struct CvPlot {
    int index=0,terrain=0,feature=-1,resource=-1,builder=-1,improvement=-1,owner=-1;
    bool river=false,city=false,mountain=false,blocked=false,pillaged=false;
    int GetPlotIndex()const{return index;} int getOwner()const{return owner;}
    int getFeatureType()const{return feature;} int getTerrainType()const{return terrain;} int getResourceType(int=-1)const{return resource;}
    bool isCity()const{return city;} bool isMountain()const{return mountain;} bool isImpassable()const{return blocked;}
    bool isRiver()const{return river;} bool IsImprovementPillaged()const{return pillaged;}
    int getImprovementType()const{return improvement;} int GetPlayerThatBuiltImprovement()const{return builder;}
};
struct Buildings {int slot=-1;std::set<int> built;int GetNumBuilding(int b)const{return int(built.count(b));}
    int GetBuildingGreatWork(int,int)const{return slot;}void SetBuildingGreatWork(int,int,int work){slot=work;}};
struct Specialists {int jobs=0,merchants=0;int GetTotalSpecialistCount()const{return jobs;}int GetSpecialistCount(int)const{return merchants;}};
struct CvCity {
    int owner=0,founding=0;int base[6]={};CvPlot tile;Buildings buildings;Specialists jobs;bool coast=false,puppet=false;CvString name;
    int getOwner()const{return owner;} const CvPlot* plot()const{return &tile;}int getGameTurnFounded()const{return founding;}
    bool isCoastal(int)const{return coast;}const Buildings* GetCityBuildings()const{return &buildings;} Buildings* GetCityBuildings(){return &buildings;}
    const Specialists* GetCityCitizens()const{return &jobs;} bool IsPuppet()const{return puppet;}
    void DoCreatePuppet(){puppet=true;}const char* getNameKey()const{return name.c_str();}void setName(const char* n){name=n;}void updateYield(){}
    bool isCapital()const;
    int getYieldRateTimes100(int y,bool)const{return base[y]+ChmPoolCiv::FriendshipYield100(*this,y);}
    int getRawProductionDifferenceTimes100(bool,bool)const{return getYieldRateTimes100(YIELD_PRODUCTION,false);}
    int GetFaithPerTurn()const{return getYieldRateTimes100(YIELD_FAITH,false)/100;}
};
struct Diplomacy {std::set<int> friends;bool IsDoFAccepted(int p)const{return friends.count(p)!=0;}};
struct Minor {int id=-1;int GetMinorCivType()const{return id;}};
struct CvPlayer {
    int id=0,civ=0,points=0,siphon=0,updates=0;bool alive=false,ever=false,minor=false;std::vector<CvCity*> cities;
    std::map<int,int> totals,exports;Diplomacy diplomacy;Minor minorType;int GetID()const{return id;}int getTeam()const{return id;}int getCivilizationType()const{return civ;}
    bool isAlive()const{return alive;}bool isEverAlive()const{return ever;}bool isMinorCiv()const{return minor;}
    CvCity* firstCity(int* i)const{*i=0;return cities.empty()?nullptr:cities[0];}CvCity* nextCity(int* i)const{return ++*i<int(cities.size())?cities[*i]:nullptr;}
    const CvCity* getCapitalCity()const{return cities.empty()?nullptr:cities[0];}const Diplomacy* GetDiplomacyAI()const{return &diplomacy;}
    Minor* GetMinorCivAI(){return &minorType;}int GetCurrentEra()const{return 2;}void updateYield(){}void recomputeGreatPeopleModifiers(){++updates;}
    void changeCombatExperience(int n){points+=n;}void UpdateResourcesSiphoned(){++updates;}
    int getNumResourceTotal(int r,bool)const{auto x=totals.find(r);return x==totals.end()?0:x->second;}
    int getResourceExport(int r)const{auto x=exports.find(r);return x==exports.end()?0:x->second;}
    int getSiphonLuxuryCount(int)const{return siphon;}
};
struct CvUnit{int owner=0,type=0,domain=0,moves=0;bool ranged=false,fast=false;int getOwner()const{return owner;}
    int getUnitType()const{return type;}int getDomainType()const{return domain;}bool IsCanAttackRanged()const{return ranged;}
    int maxMoves()const{return fast?4:2;}void setMoves(int n){moves=n;}void setHasPromotion(int,bool on){fast=on;}};
struct Team {std::set<int> tech;Team* GetTeamTechs(){return this;}bool HasTech(int t){return tech.count(t)!=0;}};
struct CvGameCulture {std::vector<int> works;int GetNumGreatWorks()const{return int(works.size());}int GetGreatWorkType(int i)const{return works.at(i);}
    int CreateGreatWork(int work,int,int,int,const CvString&){works.push_back(work);return int(works.size()-1);}};
namespace CultureHelpers {int GetGreatWorkClass(int){return 0;}}
struct CvGame {ChmEffects::State effects;CvGameCulture culture;ChmEffects::State& GetChmEffects(){return effects;}CvGameCulture* GetGameCulture(){return &culture;}};
struct TerrainMap {std::map<int,CvPlot*> plots;CvPlot* plotByIndex(int i){return plots.at(i);}void updateYield(){}};
struct Entry{int usage=0;bool no=false;int GetBuildingClassType()const{return 1;}int getResourceUsage()const{return usage;}bool isNoImprovement()const{return no;}};
struct CvMinorCivInfo {CvString name;int getNumCityNames()const{return 1;}const char* getCityNames(int)const{return name.c_str();}};
struct Globals {CvGame game;TerrainMap map;Entry building;std::map<int,Entry> resources,features;std::vector<CvMinorCivInfo> minors;
    CvGame& getGame(){return game;}TerrainMap& getMap(){return map;}int getInfoTypeForString(const char* s){return key(s);}
    int getMIN_WATER_SIZE_FOR_OCEAN()const{return 10;}Entry* getBuildingInfo(int){return &building;}
    Entry* getResourceInfo(int r){return &resources[r];}Entry* getFeatureInfo(int f){return &features[f];}
    int getNumResourceInfos()const{return 8;}int getNumMinorCivInfos()const{return int(minors.size());}CvMinorCivInfo* getMinorCivInfo(int n){return &minors.at(n);}
}GC;
static CvPlayer players[MAX_CIV_PLAYERS];static Team teams[MAX_CIV_PLAYERS];
#define GET_PLAYER(p) players[(p)]
bool CvCity::isCapital()const{return players[owner].getCapitalCity()==this;}
#define GET_TEAM(t) teams[(t)]
namespace ChmTerrain {
    bool virtualRiver=false;
    bool RiverCity(const CvCity& c) {return virtualRiver || c.plot()->isRiver();}
}
#include "Rules.inc"

using namespace ChmPoolCiv;
static ChmEffects::Owned& give(int id,int card) {
    if(!Has(id,card)){ChmEffects::Owned item={};item.card=card;item.player=id;GC.game.effects.owned.push_back(item);}
    return *GC.game.effects.Find(id,card);
}
int main() {
    for(int i=0;i<MAX_CIV_PLAYERS;++i)players[i].id=i;
    CvPlayer& p=players[0];p.alive=true;
    CvCity home;home.tile.index=10;p.cities.push_back(&home);
    for(const Requirement& r:cards) {
        p.civ=key(r.civ);home.coast=true;assert(Implemented(r.card) && Eligible(p,r.card));p.civ=0;assert(!Eligible(p,r.card));
        p.civ=key(r.civ);home.coast=false;assert(Eligible(p,r.card)==(r.card!=Fleet && r.card!=Anglers));
    }
    assert(!Implemented(777));
    CvPlot tile;tile.river=true;tile.terrain=key("TERRAIN_DESERT");
    auto plot=[&](const char* feature,const char* improvement,int yield){return PlotYield(tile,0,feature?key(feature):-1,improvement?key(improvement):-1,yield);};
    give(0,Woods);assert(!plot("FEATURE_FOREST",nullptr,YIELD_PRODUCTION) && !plot("FEATURE_JUNGLE",nullptr,YIELD_GOLD)); // G66: improved tiles only
    assert(plot("FEATURE_FOREST","IMPROVEMENT_LUMBERMILL",YIELD_PRODUCTION)==1 && plot("FEATURE_JUNGLE","IMPROVEMENT_TRADING_POST",YIELD_PRODUCTION)==1 &&
           plot("FEATURE_FOREST","IMPROVEMENT_LUMBERMILL",YIELD_GOLD)==1 && plot("FEATURE_JUNGLE","IMPROVEMENT_TRADING_POST",YIELD_FOOD)==0);
    give(0,Brazilwood);assert(plot(nullptr,"IMPROVEMENT_BRAZILWOOD_CAMP",YIELD_CULTURE)==1 && plot(nullptr,"IMPROVEMENT_BRAZILWOOD_CAMP",YIELD_PRODUCTION)==0 &&
           plot(nullptr,"IMPROVEMENT_BRAZILWOOD_CAMP",YIELD_FOOD)==1);
    give(0,Chateau);give(0,Kasbah);assert(!EarlierBuild(p,key("BUILD_CHATEAU")));
    teams[0].tech.insert(key("TECH_CIVIL_SERVICE"));assert(EarlierBuild(p,key("BUILD_CHATEAU")) && EarlierBuild(p,key("BUILD_KASBAH")));
    assert(plot(nullptr,"IMPROVEMENT_CHATEAU",YIELD_GOLD)==2 && plot(nullptr,"IMPROVEMENT_CHATEAU",YIELD_CULTURE)==0);
    teams[0].tech.insert(key("TECH_ACOUSTICS"));teams[0].tech.insert(key("TECH_FLIGHT"));
    assert(plot(nullptr,"IMPROVEMENT_CHATEAU",YIELD_GOLD)==4 && plot(nullptr,"IMPROVEMENT_CHATEAU",YIELD_CULTURE)==2);
    teams[0].tech.insert(key("TECH_FERTILIZER"));teams[0].tech.insert(key("TECH_ECONOMICS"));
    assert(plot(nullptr,"IMPROVEMENT_KASBAH",YIELD_FOOD)==2 && plot(nullptr,"IMPROVEMENT_KASBAH",YIELD_GOLD)==3 && plot(nullptr,"IMPROVEMENT_FARM",YIELD_FOOD)==1);
    home.jobs.merchants=2;assert(CityYield(home,YIELD_FOOD)==4 && CityYield(home,YIELD_GOLD)==4 && CityYield(home,YIELD_CULTURE)==4);
    home.jobs.merchants=0;give(0,Vienna);home.jobs.jobs=3;assert(CityYield(home,YIELD_SCIENCE)==0);
    home.buildings.built.insert(key("BUILDING_COFFEE_HOUSE"));assert(CityYield(home,YIELD_SCIENCE)==6 && CityYield(home,YIELD_CULTURE)==3);
    Pick(p,give(0,Anglers));assert(ChmEffects::queued.size()==1 && ChmEffects::queued[0]=="UNITCLASS_WORKBOAT"); // S62
    assert(TrainingCost(home,key("UNIT_WORKBOAT"),41)==21 && TrainingCost(home,key("UNIT_WORKER"),41)==41);
    assert(plot(nullptr,"IMPROVEMENT_FISHING_BOATS",YIELD_CULTURE)==1);
    CvUnit u;assert(!Purchase(u));give(0,Delivery);assert(Purchase(u) && u.fast && u.moves==4);
    give(0,Polder);assert(EarlierBuild(p,key("BUILD_POLDER")) && WorkRate(u,key("BUILD_POLDER"),100)==150 && WorkRate(u,key("BUILD_FARM"),100)==100);
    assert(plot(nullptr,"IMPROVEMENT_POLDER",YIELD_FOOD)==1);
    give(0,Fleet);u.domain=DOMAIN_SEA;assert(CaptureChance(u,25)==100 && CaptureChance(u,0)==0);
    u.ranged=true;assert(CaptureChance(u,25)==25);
    // G70 grants food once per river city, including cities that count as riverside.
    home.tile.river=true;
    assert(!CityYield(home,YIELD_FOOD) && !RiverProduction(home));
    give(0,Rivers);
    assert(CityYield(home,YIELD_FOOD)==2 && RiverProduction(home)==5);
    assert(!plot(nullptr,nullptr,YIELD_FOOD) && !plot(nullptr,nullptr,YIELD_GOLD));
    assert(plot(nullptr,"IMPROVEMENT_FARM",YIELD_FOOD)==1); // Only the desert farm bonus.
    home.tile.river=false;
    assert(!CityYield(home,YIELD_FOOD) && !RiverProduction(home));
    ChmTerrain::virtualRiver=true;
    assert(CityYield(home,YIELD_FOOD)==2 && RiverProduction(home)==5);
    tile.river=false;
    ChmTerrain::virtualRiver=false;
    give(0,Nobel);assert(FriendshipModifier(p,10)==20 && FriendshipModifier(players[1],10)==10);
    assert(FriendshipCount(p,6)==4 && FriendshipCount(p,3)==3 && FriendshipCount(players[1],6)==6);
    give(0,Library);int lib=key("BUILDING_ROYAL_LIBRARY");home.buildings.built.insert(lib);
    Building(home,lib);assert(home.buildings.slot==0 && GC.game.culture.works[0]==key("GREAT_WORK_GILGAMESH") && give(0,Library).aux==1);
    home.buildings.slot=-1;Building(home,lib);assert(home.buildings.slot==-1);
    CvCity other;other.tile.index=21;other.buildings.built.insert(lib);other.buildings.slot=7;
    Building(other,lib);other.buildings.slot=-1;Building(other,lib);assert(other.buildings.slot==-1 && GC.game.culture.works.size()==1);
    give(0,Library).aux=4;CvCity fifth;fifth.tile.index=22;fifth.buildings.built.insert(lib); // G164: at most 4 manuscripts
    Building(fifth,lib);assert(fifth.buildings.slot==-1 && GC.game.culture.works.size()==1);
    give(0,Republic);u.type=key("UNIT_VENETIAN_MERCHANT");assert(MerchantFounder(u) && PuppetPrice(home,81)==81);
    GC.minors={{"ACTIVE"},{"ABSENT1"},{"ABSENT2"}};players[6].ever=players[6].minor=true;players[6].minorType.id=0;
    Puppet(p,other);assert(other.puppet && other.name=="ABSENT1" && PuppetPrice(other,81)==41);CvCity next;Puppet(p,next);assert(next.name=="ABSENT2");
    give(0,Feitoria);int build=key("BUILD_FEITORIA"),impr=key("IMPROVEMENT_FEITORIA");
    tile.resource=2;GC.resources[2].usage=RESOURCEUSAGE_LUXURY;tile.owner=1;tile.index=17;tile.builder=0;tile.improvement=impr;GC.map.plots[17]=&tile;
    assert(LuxurySite(tile,0,build) && !LuxurySite(tile,1,build));tile.city=true;assert(!LuxurySite(tile,0,build));tile.city=false;
    assert(!EarlierBuild(p,build));teams[0].tech.insert(key("TECH_COMPASS"));assert(EarlierBuild(p,build));
    u.type=key("UNIT_WORKBOAT");assert(BoatStation(u,build));FinishedImprovement(tile,0,impr);
    std::vector<int> resources;StationCopies(p,resources);assert(resources[2]==1);
    tile.pillaged=true;RefreshStation(tile);StationCopies(p,resources);assert(!resources[2]);
    tile.pillaged=false;RefreshStation(tile);StationCopies(p,resources);assert(resources[2]==1);
    tile.owner=6;players[6].totals[2]=1;p.siphon=1;StationCopies(p,resources);assert(!resources[2]);
    tile.improvement=-1;RefreshStation(tile);assert(give(0,Feitoria).cityCredits.empty());
    CvCity ally;ally.owner=1;ally.tile.index=22;players[1].cities.push_back(&ally);players[1].alive=true;
    ally.base[YIELD_FOOD]=1200;ally.base[YIELD_PRODUCTION]=800;ally.base[YIELD_FAITH]=400;ally.base[YIELD_SCIENCE]=2200;
    home.base[YIELD_FOOD]=2000;p.diplomacy.friends.insert(1);players[1].diplomacy.friends.insert(0);give(0,Letters);give(1,Letters);
    Snapshot();assert(FriendshipYield100(home,YIELD_FOOD)==180 && FriendshipYield100(home,YIELD_SCIENCE)==330 && FriendshipYield100(home,YIELD_FAITH)==60);
    // A non-capital city receives nothing.
    assert(!FriendshipYield100(other,YIELD_SCIENCE));
    assert(FriendshipYield100(ally,YIELD_FOOD)==300);Snapshot();assert(FriendshipYield100(home,YIELD_FOOD)==180);
    FDataStream out; WriteSnapshots(GC.game.effects,out);GC.game.effects.lastCapitalYields.clear();ReadSnapshots(GC.game.effects,out);assert(out.words.size()==out.offset && FriendshipYield100(home,YIELD_PRODUCTION)==120);
    ++ally.tile.index;assert(!FriendshipYield100(home,YIELD_FOOD));Snapshot();assert(FriendshipYield100(home,YIELD_FOOD)==180);
    // Four friends: only the three largest capitals count for each yield.
    CvCity friendCapitals[3];const int friendFood[3]={100,3000,500};
    for(int i=0;i<3;++i) {
        const int id=3+i;CvCity& capital=friendCapitals[i];capital.owner=id;capital.tile.index=30+i;capital.base[YIELD_FOOD]=friendFood[i];
        players[id].cities.push_back(&capital);players[id].alive=true;p.diplomacy.friends.insert(id);
    }
    Snapshot();assert(FriendshipYield100(home,YIELD_FOOD)==(3000+1200+500)*15/100);
    p.diplomacy.friends.clear();assert(!FriendshipYield100(home,YIELD_FOOD));
    std::cout<<"Passed all 15 civilization augments, private eligibility, diplomacy snapshots, station repair/replacement, and merchant cities.\n";
}
