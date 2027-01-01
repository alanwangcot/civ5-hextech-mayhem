#pragma once
#include <cassert>
#include <cstring>
#include <stdexcept>
#include <string>
#include <vector>
#include <lua.hpp>
#include "ChmEngine.h"

// Two independent vanilla-world fixtures. All draft handling, message decoding,
// response routing, revision checks and CHM save methods are production code.
typedef int BuildingClassTypes;
typedef int PlayerTypes;
typedef int UnitTypes;
enum { MAX_MAJOR_CIVS=22, NO_UNIT=-1, GAMEOPTION_NO_BARBARIANS, GameData_DIRTY_BIT };
enum ControlTypes {CONTROL_ENDTURN, CONTROL_ENDTURN_ALT, CONTROL_FORCEENDTURN, CONTROL_CENTERONSELECTION};
enum {GAMEOPTION_END_TURN_TIMER_ENABLED=10,GAMEOPTION_NEW_RANDOM_SEED=11,GAMESTATE_ON=1,NO_PLAYER=-1};
struct ICvUserInterface2 {
    void setDirty(int,bool) {}
    void updateEndTurnTimer(float) {}
};
namespace CvPreGame {
inline void setEndTurnTimerLength(float) {}
extern unsigned int syncSeed;
inline unsigned int syncRandomSeed() {return syncSeed;}
}
struct TestClock {float seconds;TestClock():seconds(0) {}float Peek() const {return seconds;}};
typedef unsigned int uint;
enum { MAX_UNSIGNED_SHORT=65535,RAND_LOGGING_ASYNCHRONOUS_FLAG=1,RAND_LOGGING_PREGAME_FLAG=2 };
class FDataStream {
public:
    FDataStream():cursor(0) {}
    std::vector<int> words;
    size_t cursor;
    FDataStream& operator<<(int value) { words.push_back(value); return *this; }
    FDataStream& operator<<(const std::string& value) {
        *this << int(value.size());
        for(size_t i=0;i<value.size();++i)*this << int(value[i]);
        return *this;
    }
    FDataStream& operator>>(int& value) { value=words.at(cursor++); return *this; }
    FDataStream& operator>>(unsigned int& value) { value=(unsigned int)words.at(cursor++); return *this; }
    FDataStream& operator>>(unsigned long& value) { value=(unsigned long)words.at(cursor++); return *this; }
    FDataStream& operator>>(bool& value) { value=words.at(cursor++)!=0; return *this; }
    FDataStream& operator>>(std::string& value) {
        int count=0;*this >> count;value.clear();
        for(int i=0;i<count;++i)value+=(char)words.at(cursor++);
        return *this;
    }
    unsigned GetSizeLeft() const { return unsigned((words.size()-cursor)*sizeof(int)); }
    void RaiseException(const std::runtime_error& message) { throw message; }
};
#include "CvRandom.h"
struct FILogFile {
    enum {kDontTimeStamp=0};
    void Msg(const char*) {}
};
struct LogManager {FILogFile* GetLog(const char*,int,const char*) {return NULL;}};
extern LogManager LOGFILEMGR;

namespace Database {
struct Results {
    Results():index(0),amounts(false) {}
    int index;
    bool amounts;
    bool Step();
    int GetInt(int n) const;
    const char* GetText(int n) const;
};
struct Database {
    bool Execute(Results& result,const char* sql) {
        result.amounts=std::strstr(sql,"FROM CHM_RoundValues") != NULL;
        return result.amounts || std::strstr(sql,"FROM CHM_Augments") != NULL;
    }
};
}

struct CvTreasury {
    CvTreasury():gold(0),income(0) {}
    int gold,income;
    int CalculateBaseNetGoldTimes100() const {return income*100;}
    void ChangeGold(int amount) { gold+=amount; }
};
typedef int ResourceTypes;
typedef int ImprovementTypes;
typedef int BuildingTypes;
enum { GAMEOPTION_NO_RELIGION=12, NO_BUILDING=-1, NO_PROJECT=-1, NO_RESOURCE=-1, RESOURCE_SUGAR=1, NO_IMPROVEMENT=-1, YIELD_FAITH=5, RELIGION_PANTHEON=0 };
enum { RESOURCE_IVORY=2, RESOURCE_BANANA, RESOURCE_DEER, RESOURCE_ARTIFACT, RESOURCE_HIDDEN_ARTIFACT };
enum { RESOURCEUSAGE_BONUS, RESOURCEUSAGE_LUXURY };
class CvUnit;
class CvCity;
class CvPlot {
public:
    CvPlot():city(false),revealed(true),river(false),hills(false),pillaged(false),workerCity(NULL),owner(NO_PLAYER),feature(-2),improvement(NO_IMPROVEMENT),x(0),terrain(3),resource(NO_RESOURCE) {}
    bool city,revealed,river,hills;
    bool pillaged;
    CvCity* workerCity;
    bool isBeingWorked() const {return workerCity!=NULL;}
    CvCity* getWorkingCity() const {return workerCity;}
    bool IsImprovementPillaged() const {return pillaged;}
    int owner,feature,improvement,x,terrain,resource;
    std::vector<const CvUnit*> units;
    int getX() const {return x;}
    int getY() const {return 0;}
    bool isOwned() const {return owner!=NO_PLAYER;}
    int getOwner() const {return owner;}
    int getRevealedOwner(int) const {return owner;}
    int getRevealedImprovementType(int) const {return improvement;}
    bool isCoastalLand() const {return false;}
    bool isWater() const {return false;}
    bool isRiver() const {return river;}
    bool isHills() const {return hills;}
    bool isImpassable() const {return false;}
    bool isMountain() const {return false;}
    bool isLake() const {return false;}
    bool isRevealed(int,bool) const {return revealed;}
    int getTerrainType() const {return terrain;}
    int getFeatureType() const {return feature;}
    int getResourceType(int) const {return resource;}
    void updateFog() {}
    bool isCity() const {return city;}
    int getNumUnits() const {return (int)units.size();}
    const CvUnit* getUnitByIndex(int i) const {return units[i];}
};
class CvUnit {
public:
    bool isFound() const {return true;}
    CvPlot* plot() const {static CvPlot center;return &center;}
    int owner,id,damage,team;bool combat,dying;
    int getOwner() const {return owner;}
    int GetID() const {return id;}
    int getTeam() const {return team;}
    bool IsCombatUnit() const {return combat;}
    bool isDelayedDeath() const {return dying;}
    int getDamage() const {return damage;}
    int GetAirCombatDamage(const CvUnit* unit,CvCity* city,bool random) const {
        if(random || unit==this || (unit==NULL)==(city==NULL)) return 0;
        return city ? 64 : 80;
    }
    int setDamage(int value,int source=NO_PLAYER,float delay=0,const char* message=NULL,bool restore=false);
    void convertWounds(CvUnit* from,bool upgrade);
    bool retreated,blocked;
    bool jumpToNearestValidPlot() {retreated=!blocked;return retreated;}
    void kill(bool,int) {dying=true;}
};
// Opening Settler with three reachable Desert tiles for the scarce Prismatic pool.
inline CvPlot* plotXYWithRangeCheck(int x,int,int dx,int dy,int radius) {
    if(radius==10) {
        static CvPlot polar[32];
        return dy==0 && dx>=-radius && dx<=radius && x+dx>=0 && x+dx<32 ? &polar[x+dx] : NULL;
    }
    static CvPlot desert[3];
    return dy==0 && dx>=1 && dx<=radius && dx<=3 ? &desert[dx-1] : NULL;
}
struct ReligionFixture {
    bool HasCreatedReligion() const {return false;}
    int GetReligiousMajority() const {return -1;}
};
class CvCity {
public:
    CvPlot tile;CvPlot* plot() {return &tile;}
    int getOwner() const {return tile.owner;}
    ReligionFixture faith;
    ReligionFixture* GetCityReligions() {return &faith;}
    bool IsCanPurchase(bool,bool,int,int,int,int) {return false;}
};
typedef int FlavorTypes;
struct CvFlavorManager {
    int active;
    CvFlavorManager():active(-1) {}
    int GetIndividualFlavor(FlavorTypes flavor) {return flavor==active ? 15 : 5;}
};
struct CvTeam {
    bool war;
    CvTeam():war(false) {}
    int getAtWarCount(bool) const {return war ? 1 : 0;}
};
struct CvGrandStrategyAI {
    int preferred;
    CvGrandStrategyAI():preferred(-1) {}
    int GetPersonalityAndGrandStrategy(FlavorTypes flavor) {return flavor==preferred ? 9 : 5;}
};
class CvPlayer {
public:
    CvPlayer():alive(true),human(true),turnActive(true),ended(false),observer(false),happiness(0) {}
    bool alive,human,turnActive,ended,observer;
    bool isObserver() const {return observer;}
    int id;
    CvTreasury treasury;
    int happiness;
    std::vector<CvCity> cities;
    CvTeam team;
    CvFlavorManager flavors;
    CvFlavorManager* GetFlavorManager() {return &flavors;}
    bool IsEmpireUnhappy() const {return happiness<0;}
    mutable CvGrandStrategyAI strategy;
    CvGrandStrategyAI* GetGrandStrategyAI() const {return &strategy;}
    bool isAlive() const {return alive;}
    bool isHuman() const {return human;}
    bool isTurnActive() const {return turnActive;}
    bool isSimultaneousTurns() const {return true;}
    bool isEndTurn() const {return ended;}
    int GetID() const {return id;}
    int getTeam() const {return id;}
    int getNumCities() const {return (int)cities.size();}
    CvCity* firstCity(int* it) {*it=0;return cities.empty() ? NULL : &cities[0];}
    CvCity* nextCity(int* it) {return ++*it<getNumCities() ? &cities[*it] : NULL;}
    CvUnit* firstUnit(int*) {static CvUnit settler;return &settler;}
    CvUnit* nextUnit(int*) {return NULL;}
    ReligionFixture faith;
    ReligionFixture* GetReligions() {return &faith;}
    CvCity* getCapitalCity() {return cities.empty() ? NULL : &cities[0];}
    void updateYield() {}
    void DoUpdateHappiness() {}
    void DoUpdateNextPolicyCost() {}
    int getBuildingClassCount(int) const {return 0;}
    int getCivilizationType() const {return id;}
    const char* getNickName() const {return id?"East":"West";}
    const char* getName() const {return getNickName();}
    CvTreasury* GetTreasury() {return &treasury;}
};
struct Message {
    int player, city1, building1, index1, city2, building2, index2;
    bool operator==(const Message& r) const {
        return player==r.player && city1==r.city1 && building1==r.building1 && index1==r.index1 &&
               city2==r.city2 && building2==r.building2 && index2==r.index2;
    }
};
struct Culture {
    std::vector<Message> moves;
    void MoveGreatWorks(int p,int a,int b,int c,int d,int e,int f) {
        Message m={p,a,b,c,d,e,f}; moves.push_back(m);
    }
};
struct League {bool IsNoTrainingNuclearWeapons(int) const {return false;}};
struct GameSpeed {
    GameSpeed():research(67) {}
    int research;
    int getResearchPercent() const {return research;}
};
class CvGame {
public:
    CvGame():active(0),turn(0),roll(0),regular(false),smallPrismPool(false),onlyCard(0),secondCard(0),banNukes(false),infantry(NO_UNIT),turnCompleteSent(false),
        networkGame(true),hotseat(false),newSeed(false),timerEnabled(false),controlAllowed(true),finalReady(true),migrationCount(0),reviewCount(0),eightRoundCount(0),auditCount(0),pickPrompts(0),stockControls(0),s_unitMoveTurnSlice(0),m_fCurrentTurnTimerPauseDelta(0),minorCivs(0) {
        for(int i=0;i<MAX_MAJOR_CIVS;++i) {players[i].id=i;players[i].alive=i<2;}
        chm.reset();
    }
    ChmEngine chm;
    CvPlayer players[MAX_MAJOR_CIVS];
    Culture culture;
    League leagues;
    GameSpeed speed;
    std::string mapScript;
    const GameSpeed& getGameSpeedInfo() const {return speed;}
    int active, turn, roll;
    bool regular, smallPrismPool;int onlyCard,secondCard;bool banNukes; int infantry;
    bool turnCompleteSent;
    bool timerEnabled,controlAllowed,finalReady;
    int migrationCount,reviewCount,eightRoundCount,auditCount;
    int pickPrompts,stockControls,s_unitMoveTurnSlice;
    float m_fCurrentTurnTimerPauseDelta;
    TestClock m_curTurnTimer,m_timeSinceGameTurnStart;
    void doControl(ControlTypes);
    bool canDoControl(ControlTypes) const {return controlAllowed;}
    bool hasTurnTimerExpired(PlayerTypes);
    bool isPaused() const {return false;}
    int getGameState() const {return GAMESTATE_ON;}
    bool allUnitAIProcessed() const {return true;}
    void resetTurnTimer(bool) {}
    int getMaxTurnLen() const {return 70;}
    int getNumSequentialHumans(int = NO_PLAYER) const {return 0;}
    int countSeqHumanTurnsUntilPlayerTurn(int) const {return 0;}
    bool networkGame,hotseat,newSeed;
    bool isNetworkMultiPlayer() const {return networkGame;}
    bool isGameMultiPlayer() const {return networkGame || hotseat;}
    CvRandom jonRand;
    CvRandom& getJonRand() {return jonRand;}
    // A new game from one pregame seed: the reset seeds CHM's seat streams,
    // then Firaxis seeds its game RNG. Other test games use seed 1.
    void init(unsigned int seed) {
        CvPreGame::syncSeed=seed;chm.reset();CvPreGame::syncSeed=1;
        jonRand.init(seed);
    }
    std::vector<std::vector<int> > receipts;
    std::vector<std::vector<int> > activationNotices,testNotices;
    std::vector<std::vector<int> > chosenUnits;
    int getGameTurn() const {return turn;}
    int getTurnSlice() const {return 0;}
    ChmEngine& GetChmEngine() {return chm;}
    ChmEffects::State& GetChmEffects() {return chm.effects();}
    Culture* GetGameCulture() {return &culture;}
    League* GetGameLeagues() {return &leagues;}
    int getActivePlayer() const {return active;}
    bool isFinalInitialized() const {return finalReady;}
    int getElapsedGameTurns() const {return turn;}
    bool isOption(int id) const {return (id==GAMEOPTION_END_TURN_TIMER_ENABLED && timerEnabled) ||
                                       (id==GAMEOPTION_NEW_RANDOM_SEED && newSeed);}
    int minorCivs;
    int GetNumMinorCivsEver() const {return minorCivs;}
    bool isNoNukes() const {return banNukes;}
    int getJonRandNum(int limit,const char*) {
        if(smallPrismPool) return limit==100 ? 88 : limit-1;
        if(regular) return jonRand.get((unsigned short)limit,"CHM draft");
        static const int schedule[]={0,0,40,80,40,80,80,80,80};
        return limit==100 ? schedule[roll++%9] : limit-1;
    }
};
struct Globals {
    CvGame* current;
    struct UnitInfo {const char* GetType() const {return "UNIT_WARRIOR";}} unit;
    ICvUserInterface2 ui;
    Database::Database db;
    CvGame& getGame() const {return *current;}
    bool getLogging() const {return false;}
    int getRandLogging() const {return 0;}
    struct Improvement {
        bool camp;
        bool IsImprovementResourceTrade(int r) const {
            return camp ? r==RESOURCE_IVORY || r==RESOURCE_DEER : r==RESOURCE_SUGAR || r==RESOURCE_BANANA;
        }
    };
    Improvement* getImprovementInfo(int i) {
        static Improvement camp={true},plantation={false};
        return i==getInfoTypeForString("IMPROVEMENT_CAMP") ? &camp : &plantation;
    }
    struct Resource {
        int usage;
        int getResourceUsage() const {return usage;}
    };
    Resource* getResourceInfo(int r) {
        static Resource luxury={RESOURCEUSAGE_LUXURY},bonus={RESOURCEUSAGE_BONUS};
        return r==RESOURCE_IVORY || r==RESOURCE_SUGAR ? &luxury : &bonus;
    }
    int getARTIFACT_RESOURCE() const {return RESOURCE_ARTIFACT;}
    int getHIDDEN_ARTIFACT_RESOURCE() const {return RESOURCE_HIDDEN_ARTIFACT;}
    int getNumUnitInfos() const {return 0;}
    int getNumBuildingInfos() const {return 0;}
    UnitInfo* getBuildingInfo(int) {return NULL;}
    int getInfoTypeForString(const char* key) const {
        if(!std::strcmp(key,"FLAVOR_SCIENCE")) return 1;
        if(!std::strcmp(key,"FLAVOR_CULTURE")) return 2;
        if(!std::strcmp(key,"FLAVOR_PRODUCTION")) return 3;
        if(!std::strcmp(key,"FLAVOR_GOLD")) return 4;
        if(!std::strncmp(key,"FLAVOR_",7)) return 0;
        if(!std::strcmp(key,"FEATURE_MARSH")) return 10;
        if(!std::strcmp(key,"FEATURE_ICE")) return 11;
        if(!std::strcmp(key,"TERRAIN_TUNDRA")) return 12;
        if(!std::strcmp(key,"TERRAIN_SNOW")) return 13;
        const char* land[]={"FEATURE_FOREST","FEATURE_JUNGLE","IMPROVEMENT_MINE","IMPROVEMENT_QUARRY",
            "IMPROVEMENT_PASTURE","IMPROVEMENT_CAMP","IMPROVEMENT_FARM","IMPROVEMENT_LUMBERMILL"};
        for(int i=0;i<8;++i) if(!std::strcmp(key,land[i])) return i;
        return !std::strcmp(key,"TERRAIN_DESERT") ? 3 : !std::strcmp(key,"CIVILIZATION_ASSYRIA") ? 0 : !std::strcmp(key,"CIVILIZATION_GERMANY") ? 1 : -1;
    }
    Database::Database* GetGameDatabase() {return &db;}
    ICvUserInterface2* GetEngineUserInterface() {return &ui;}
    UnitInfo* getUnitInfo(int) {return &unit;}
};
extern Globals GC;
namespace CvPreGame {
inline const std::string& mapScriptName() {return GC.getGame().mapScript;}
}
#define GET_PLAYER(seat) (GC.getGame().players[(seat)])
inline CvTeam& GET_TEAM(int team) {return GET_PLAYER(team).team;}
struct ICvEngineScriptSystem1 {};
struct CvLuaArgsHandle {
    std::vector<int> fields;
    bool finalBoolean;
    CvLuaArgsHandle():finalBoolean(false) {}
    CvLuaArgsHandle* operator->() {return this;}
    void Push(int v) {fields.push_back(v);finalBoolean=false;}
    void Push(bool v) {fields.push_back(v?1:0);finalBoolean=true;}
    CvLuaArgsHandle* get() {return this;}
};
namespace LuaSupport {
inline void CallHook(ICvEngineScriptSystem1*,const char* name,CvLuaArgsHandle* args,bool&) {
    if(!std::strcmp(name,"ChmPickRequired")) ++GC.getGame().pickPrompts;
    if(!std::strcmp(name,"ChmAugmentActivated")) GC.getGame().activationNotices.push_back(args->fields);
    if(!std::strcmp(name,"ChmTestChange")) {
        assert(args->finalBoolean);
        GC.getGame().testNotices.push_back(args->fields);
    }
    if(!std::strcmp(name,"ChmCommandResult")) {
        assert(args->finalBoolean);
        GC.getGame().receipts.push_back(args->fields);
    }
}
}
struct EngineDLL {
    std::vector<Message> sent;
    void sendMoveGreatWorks(int p,int a,int b,int c,int d,int e,int f) {
        Message m={p,a,b,c,d,e,f}; sent.push_back(m);
    }
    void netMessageDebugLog(const std::string&) {}
    bool HasSentTurnComplete() const {return GC.getGame().turnCompleteSent;}
    bool HasReceivedTurnComplete(int player) const {return GC.getGame().players[player].ended;}
    bool allAICivsProcessedThisTurn() const {return true;}
    ICvEngineScriptSystem1* GetScriptSystem() {static ICvEngineScriptSystem1 scripts;return &scripts;}
};
extern EngineDLL* gDLL;
class CvDllNetMessageHandler {
public:
    void ResponseMoveGreatWorks(PlayerTypes,int,int,int,int,int,int);
};
