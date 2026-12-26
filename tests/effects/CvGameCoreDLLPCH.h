// Small, deterministic fixture for the BNW calls exercised by EffectsTest.cpp.
// All augment selection, mutation, validation and serialization run from production sources.
#pragma once
#include <algorithm>
#include <cassert>
#include <climits>
#include <cmath>
#include <cstdlib>
#include <cstring>
#include <map>
#include <set>
#include <string>
#include <vector>
int rewardClass(const char* name);
#include "CHMEffects.h"
#include "../../native/expansion/ChmSilverGold.h"
#include "../../native/prismatic/CHMPrismatic.h"
#include "../../native/poolp/CHMPoolP.h"
#include "../../native/poolsg/ChmPoolSG.h"
#include "../../native/poolciv/ChmPoolCiv.h"
#include "../../native/pool/ChmConcept.h"
#include "CHMCities.h"
#include "ChmDraft.h"
#include "CHMUnits.h"
#include "CHMTerrain.h"
#include "../../native/atlantis/Atlantis.h"

typedef int BuildingTypes, UnitTypes, PromotionTypes, ImprovementTypes, TechTypes, ReligionTypes, BuildTypes,
    PlayerTypes, TeamTypes;
enum {
    NO_BUILDING = -1,
    NO_UNIT = -1,
    NO_PROMOTION = -1,
    NO_UNITAI = -1,
    NO_DIRECTION = -1,
    RELIGION_PANTHEON = 0,
    YIELD_FOOD,
    YIELD_PRODUCTION,
    DOMAIN_LAND,
    MAX_MAJOR_CIVS = 4,
    YIELD_SCIENCE,
    YIELD_CULTURE,
    YIELD_FAITH,
    ORDER_CONSTRUCT, ORDER_TRAIN
};
enum { NO_IMPROVEMENT = -1, NO_TECH = -1, NO_PLAYER = -1, NO_TEAM = -1, NO_INVISIBLE = -1, NUM_DIRECTION_TYPES = 2 };
typedef int DirectionTypes;
typedef int ResourceTypes, UnitClassTypes, BuildingClassTypes;
typedef int YieldTypes;
typedef int FeatureTypes;
typedef int TerrainTypes;
typedef int RouteTypes;
enum {NO_FEATURE=-1,NO_ROUTE=-1,NO_TERRAIN=-1,NO_CIVILIZATION=-1,YIELD_GOLD=3};
enum {NO_AUTOMATE=-1,ACTIVITY_AWAKE=0};
typedef int DomainTypes, UnitCombatTypes;
enum {DOMAIN_SEA=10, NO_DOMAIN=-1, POLICYMOD_EMBARKED_EXTRA_MOVES=1};
enum {UNITAI_TRADE_UNIT=50, UNITAI_DEFENSE=51};
typedef int TradeConnectionType;
enum { NUM_YIELD_TYPES = 8 };
enum { MAX_CIV_PLAYERS = 8, BARBARIAN_PLAYER = MAX_CIV_PLAYERS-1, NO_RESOURCE = -1,
       RESOURCEUSAGE_STRATEGIC = 1, RESOURCEUSAGE_LUXURY = 2, RESOURCEUSAGE_BONUS = 3 };
enum { GAMEOPTION_NO_BARBARIANS, GAMEOPTION_ONE_CITY_CHALLENGE };
struct OrderData {
    int eOrderType, iData1;
};
struct CvPlot;
typedef int SpecialistTypes;
enum { NUM_CITY_PLOTS = 37 };
struct Citizens {
    int count = 0;
    int GetTotalSpecialistCount() const { return count; }
    CvPlot* plots[NUM_CITY_PLOTS] = {};
    CvPlot* GetCityPlotFromIndex(int index) const {return plots[index];}
    std::set<const CvPlot*> working;
    bool IsWorkingPlot(const CvPlot* plot) const {return working.count(plot)>0;}
    std::map<int,int> specialists;
    int GetSpecialistCount(int type) const {auto it=specialists.find(type);return it==specialists.end()?0:it->second;}
};

struct FDataStream {
    std::vector<int> data;
    size_t cursor = 0;
    FDataStream &operator<<(int i) {
        data.push_back(i);
        return *this;
    }
    FDataStream &operator>>(int &i) {
        i = data.at(cursor++);
        return *this;
    }
};

struct Row {
    int id;
    const char *key;
    int stages[9];
};
#include "ParamRows.h" // generated from the shipping SQL
namespace Database {
struct Results {
    int i = -1;
    bool Step() { return ++i < int(sizeof(rows) / sizeof(rows[0])); }
    const char *GetText(int col) const {
        assert(col == 1);
        return rows[i].key;
    }
    int GetInt(int col) const { return col == 0 ? rows[i].id : rows[i].stages[col - 2]; }
};
struct Connection {
    bool Execute(Results &, const char *sql) {
        return !std::strcmp(sql, "SELECT CardID,Name,R1,R2,R3,R4,R5,R6,R7,R8,SpeedScaled FROM CHM_RoundValues");
    }
};
} // namespace Database

struct CvUnit;
struct CvCity;
struct CvPlayer;
struct FixturePlotArea {int getNumTiles() const {return 30;}};
namespace ChmCities { void ImprovementChanged(CvPlot& plot, int oldImprovement); }
struct CvPlot {
    int index = -1, owner = -1, terrain = 0, feature = NO_FEATURE;
    int route=NO_ROUTE;
    int workInProgress=-1;
    int getBuildProgress(int build) const {return workInProgress==build ? 1 : 0;}
    bool river=false,hills=false,lake=false,routePillaged=false,forestAllowed=true;
    bool isRiver() const {return river;}
    bool isHills() const {return hills;}
    bool isFlatlands() const {return !hills && !mountain && !water;}
    bool isLake() const {return lake;}
    bool IsRoutePillaged() const {return routePillaged;}
    int getRouteType() const {return route;}
    bool canHaveFeature(int) const {return forestAllowed && !water && !mountain && !blocked;}
    void setFeatureType(int f) {feature=f;updateYield();}
    int purchase = -1, sight = 0;
    int resource = -1, improvement = -1, quantity = 1;
    bool pillaged = false, linked = false;
    int getResourceType() const { return resource; }
    int resourceHiddenForTeam = -1;
    int getResourceType(int team) const { return team==resourceHiddenForTeam ? NO_RESOURCE : resource; }
    bool canHaveResource(ResourceTypes type,bool ignoreLatitude=false) const;
    void setResourceType(ResourceTypes type,int amount) {resource=type;quantity=amount;updateYield();}
    int getImprovementType() const { return improvement; }
    // Calls the hook patch_hooks.py adds to the start of CvPlot::setImprovementType.
    void setImprovementType(int value, int) { if(value!=improvement) ChmCities::ImprovementChanged(*this,improvement); improvement=value; }
    bool IsImprovementPillaged() const { return pillaged; }
    int getNumResourceForPlayer(int) const { return quantity; }
    CvCity *GetResourceLinkedCity() { return city; }
    void SetResourceLinkedCityActive(bool v) { linked = v; }
    void DoFindCityToLinkResourceTo() { linked = true; }
    bool water = false, blocked = false, mountain = false, revealed = true;
    bool coastal = false, openOcean = false;
    int cityRadius = 0, landmass = 0;
    int getCityRadiusCount() const {return cityRadius;}
    int getLandmass() const {return landmass;}
    int getArea() const {return landmass;}
    bool isOwned() const {return owner!=NO_PLAYER;}
    bool isCoastalLand(int=-1) const {return coastal && !water;}
    bool isFreshWater() const {return lake || river;}
    CvCity *city = nullptr;
    CvCity *working = nullptr;
    CvCity *getWorkingCity() const { return working; }
    std::vector<CvUnit *> units;
    int getX() const { return index; }
    int getY() const { return 0; }
    int getOwner() const { return owner; }
    int getTeam() const { return owner; }
    bool isWater() const { return water; }
    bool isImpassable() const { return blocked; }
    bool isMountain() const { return mountain; }
    bool IsNaturalWonder() const {return false;}
    bool isRevealed(int) const { return revealed; }
    // Last owner this player saw; -2 when it saw the current one.
    int seenOwner = -2;
    int getRevealedTeam(int) const { return seenOwner == -2 ? owner : seenOwner; }
    bool isCity() const { return city != nullptr; }
    bool IsAllowsWalkWater(PlayerTypes p) const { return isCity() || ChmAtlantis::Walks(*this,p); }
    CvCity *getPlotCity() const { return city; }
    int getFeatureType() const { return feature; }
    int getTerrainType() const { return terrain; }
    int getNumUnits() const { return int(units.size()); }
    CvUnit *getUnitByIndex(int i) const { return units.at(i); }
    int getNumFriendlyUnitsOfType(CvUnit *unit) const;
    bool isValidDomainForLocation(const CvUnit &unit) const;
    int GetPlotIndex() const { return index; }
    int GetCityPurchaseID() const { return purchase; }
    bool isAdjacentPlayer(int p) const;
    void setRevealed(int, bool v, bool=false, int=NO_TEAM, CvUnit* source=nullptr) {
        if(revealed==v) return;
        revealed=v;
        if(v && source) ChmCities::OnPlotRevealed(*source,*this);
    }
#if __has_include("StagedPlotHooks.inc")
    short m_aiYield[NUM_YIELD_TYPES] = {};
    bool IsActualEnemyUnit(int player) const;
    bool hasYield() const {for(int n:m_aiYield) if(n>0) return true;return false;}
    int symbols = 0;
    bool worked = false;
    const FixturePlotArea* area() const {static FixturePlotArea a;return &a;}
    int getLatitude() const {return 40;}
    bool isRiverSide() const {return river;}
    bool isPotentialCityWork() const;
    bool isAdjacentToLand() const {return true;}
    int getYield(int y) const { return m_aiYield[y]; }
    bool isBeingWorked() const { return worked; }
    void updateSymbols() { ++symbols; }
    void updateYield();
    int calculateYield(int y);
    int projectedTerrainBonus(int build,int yield) const;
    // The tile's own yield before improvements. Tests set it where a card depends on it.
    int nature[NUM_YIELD_TYPES] = {};
    int calculateNatureYield(int y, int) const { return nature[y]; }
    int calculateImprovementYieldChange(int improvement, int y, int player) const;
#else
    void updateYield() {}
#endif
    void changeAdjacentSight(int, int, bool add, int, int, bool) { sight += add ? 1 : -1; }
    bool trackUnitSight=false;
    std::map<int,int> sightAtRadius;
    void changeAdjacentSight(int, int radius, bool add, int, int, bool, CvUnit*) { changeAdjacentSight(0,radius,add,0,0); }
    void changeAdjacentSight(int, int radius, bool add, int, int) {
        if(!trackUnitSight) return;
        for(int ring=0;ring<=radius;++ring) {
            sightAtRadius[ring]+=add ? 1 : -1;
            assert(sightAtRadius[ring]>=0);
        }
    }
};
struct CvCityBuildings {
    std::map<std::pair<int,int>,int> works;
    int GetBuildingGreatWork(int cls,int slot) const {auto i=works.find({cls,slot});return i==works.end()?-1:i->second;}
    std::map<int,int> invested;
    void ChangeBuildingProductionTimes100(int b,int delta) {invested[b]+=delta;}
    int GetBuildingProductionTimes100(int building) const { auto i=invested.find(building);return i==invested.end()?0:i->second; }
    void SetBuildingProductionTimes100(int building,int amount) { invested[building]=amount; }
    int greatWorks=0;
    int GetNumGreatWorksInBuilding(int) const {return greatWorks;}
    std::map<int, int> real, free;
    int GetNumRealBuilding(int i) { return real[i]; }
    int GetNumFreeBuilding(int i) { return free[i]; }
    int GetNumBuilding(int i) { return real[i] + free[i]; }
    void SetNumRealBuilding(int i, int n) { real[i] = n; }
    void SetNumFreeBuilding(int i, int n) { free[i] = n; }
};
struct CvCity {
    int trainingXP=0, trainingPromotion=-1;
    void addProductionExperience(CvUnit* unit);
    mutable CvCityBuildings buildings;
    int owner = 0, id = 0, x = 0;
    int original = 0, founded = 0, population = 1, food = 0, production = 0, needed = 100, building = -1,
        unit = -1, damage = 0;
    std::map<int, int> workedYields;
    int getBaseYieldRate(int yield) const {auto it=workedYields.find(yield);return it==workedYields.end()?0:it->second;}
    void ChangeBaseYieldRateFromTerrain(int y, int n) { workedYields[y] += n; }
    bool constructible = true;
    bool seen = true;
    bool isRevealed(int, bool) const { return seen; }
    int process = -1, m_aiProductionToYieldModifier[NUM_YIELD_TYPES] = {};
    int overflowProd = 0, rate = 300, completed = 0;
    void popOrder(int i, bool finish, bool) {
        if(!finish) { if(i>=0 && i<(int)orders.size()) orders.erase(orders.begin()+i); return; }
        ++completed;
        production = 0;
        unit = building = -1;
    }
    void changeOverflowProductionTimes100(int n) { overflowProd += n; }
    int getCurrentProductionDifferenceTimes100(bool, bool) const { return rate; }
    int getYieldRateTimes100(int,bool) const {return rate;}
    bool isProductionBuilding() const { return building != -1; }
    bool isProductionUnit() const { return unit != -1; }
    std::vector<OrderData> orders;
    mutable Citizens citizens;
    bool capital = true;
    int getTeam() const { return owner; }
    int getOwner() const { return owner; }
    int GetID() const { return id; }
    bool isCapital() const { return capital; }
    bool coastal=false;
    bool isCoastal(int=-1) const {return coastal;}
    bool isValidBuildingLocation(int building) const;
    CvCityBuildings *GetCityBuildings() const { return &buildings; }
    int getX() const { return x; }
    int getY() const { return 0; }
    int getPopulation() const { return population; }
    void changePopulation(int n) { population += n; }
    void changeFood(int n) { food += n; }
    void changeDamage(int n) { damage = std::max(0, damage + n); }
    void changeProduction(int n) { production += 100 * n; }
    void changeProductionTimes100(int n) { production += n; }
    int getProductionTimes100() const { return production; }
    int getProduction() const {return production/100;}
    int getProductionNeeded(int) const {return needed;}
    int getProductionNeeded() const { return needed; }
    int getOrderQueueLength() const { return (int)orders.size(); }
    const OrderData *getOrderFromQueue(int i) const { return &orders[i]; }
    int getDamage() const { return damage; }
    int GetMaxHitPoints() const { return 200; }
    int getProductionProcess() const { return process; }
    int getProductionToYieldModifier(YieldTypes) const;
    bool isProductionProcess() const { return process != -1; }
    bool isProduction() const { return isProductionProcess() || building != -1 || unit != -1; }
    int getProductionUnit() const { return unit; }
    int culturePerTurn = 0;
    int getJONSCulturePerTurn() const { return culturePerTurn; }
    int getProductionBuilding() const { return building; }
    const OrderData *headOrderQueueNode() const { return orders.empty() ? nullptr : &orders[0]; }
    const OrderData *nextOrderQueueNode(const OrderData *o) const { return o == &orders.back() ? nullptr : o + 1; }
    int getGameTurnFounded() const { return founded; }
    int getGameTurnAcquired() const { return founded; }
    int getOriginalOwner() const { return original; }
    CvPlot *plot() const;
    void DoAcquirePlot(int x, int y);
    CvPlot* GetNextBuyablePlot();
    bool canConstruct(int, bool = false) const { return constructible; }
    std::set<int> untrainable;
    bool canTrain(int unit) const { return !untrainable.count(unit); }
    Citizens *GetCityCitizens() const { return &citizens; }
};
struct CvUnitEntry {
    bool found=false;
    bool IsFound() const {return found;}
    bool trade=false;
    bool IsTrade() const {return trade;}
    int tech=-1;
    int GetPrereqAndTech()const{return tech;}
    int cls = 0, combat = 0, ranged = 0, nuke = -1, combatType = -1, domain = DOMAIN_LAND;
    std::map<int, int> cost;
    int GetCombat() const { return combat; }
    int GetRangedCombat() const { return ranged; }
    int GetNukeDamageLevel() const { return nuke; }
    int GetUnitClassType() const { return cls; }
    int GetUnitCombatType() const { return combatType; }
    int GetDomainType() const { return domain; }
    int GetResourceQuantityRequirement(int r) const {
        auto i = cost.find(r);
        return i == cost.end() ? 0 : i->second;
    }
};
struct UnitInfo : CvUnitEntry {
    int GetBaseSightRange() const {return 2;} int GetMoves() const {return 2;}
    bool prophet = false;
    bool IsFoundReligion() const { return prophet; }
    int GetReligiousStrength() const { return 10; }
    int GetReligionSpreads() const { return 4; }
};
struct UnitReligion {
    int religion = 0, strength = 0, spreads = 0;
    void SetReligion(int n) { religion = n; }
    void SetReligiousStrength(int n) { strength = n; }
    void SetSpreadsLeft(int n) { spreads = n; }
};
struct TravelInfo {
    int movement,sight,navalMovement,embarkedSight,lostWithUpgrade;
    int GetMovesChange()const{return movement;}int GetVisibilityChange()const{return sight;}
    int GetExtraNavalMoves()const{return navalMovement;}int GetEmbarkExtraVisibility()const{return embarkedSight;}
    bool IsLostWithUpgrade()const{return lostWithUpgrade!=0;}
};
#include "TravelStats.h"
struct CvUnit {
    bool isFound() const {return getUnitInfo().IsFound();}
    int ai=NO_UNITAI;
    bool isTrade() const {return getUnitInfo().IsTrade();}
    bool canMakeTradeRoute(const CvPlot*) const;
    bool canMakeTradeRouteAt(const CvPlot*,int,int,TradeConnectionType) const;
    bool makeTradeRoute(int,int,TradeConnectionType);
    bool canChangeTradeUnitHomeCity(const CvPlot*) const;
    bool automated=false,awake=false;
    bool IsAutomated() const {return automated;}
    void SetAutomateType(int) {automated=false;ordered=false;awake=true;}
    void SetActivityType(int) {awake=true;}
    enum { MOVEFLAG_DESTINATION = 1, MOVEFLAG_PRETEND_CORRECT_EMBARK_STATE = 2 };
    std::set<int> promotions;
    int owner = 0, id = 0, type = 0, moves = 2, range = 0, domain = DOMAIN_LAND;
    bool combat = false, embarked = false, buildable = false, dying = false;
    bool fighting = false, ordered = false;
    std::set<int> forbiddenTerrain;
    bool isFighting() const {return fighting;}
    void ClearMissionQueue() {ordered=false;}
    bool canEnterTerritory(int team,bool,bool) const;
    int dmg = 0, xp = 0, level = 1, captor = -1;
    bool barbarian = false;
    int getDamage() const { return dmg; }
    int GetCurrHitPoints() const {return 100-dmg;}
    int GetMaxHitPoints() const {return 100;}
    void setDamage(int n, int=-1, float=0.0f, const char* = NULL, bool=false) { dmg = n; }
    void changeDamage(int n) { dmg = std::max(0, dmg + n); }
    int getExperience() const { return xp; }
    void changeExperience(int n) { xp += n; }
    void setExperience(int n) { xp = n; }
    int getLevel() const { return level; }
    void setLevel(int n) { level = n; }
    void testPromotionReady() {}
    void setMoves(int n) { moves = n; }
    void changeMoves(int n) { moves += n; }
    int getMoves() const { return moves; }
    int m_iExtraMoves=0,m_iExtraNavalMoves=0,m_iEmbarkExtraVisibility=0,m_iExtraVisibilityRange=0,m_iBaseCombat=10;
    int maxMoves() const;
    int visibilityRange() const;
    int baseMoves(DomainTypes intoDomain=NO_DOMAIN)const;
    int getExtraMoves()const{return m_iExtraMoves;} int getExtraNavalMoves()const{return m_iExtraNavalMoves;}
    void changeExtraMoves(int);void changeExtraNavalMoves(int);void changeExtraVisibilityRange(int);
    void ChangeEmbarkExtraVisibility(int);
    int getSeeInvisibleType()const{return -1;}int getFacingDirection(bool)const{return -1;}
    bool canChangeVisibility() const {return loc!=nullptr;}
    bool CanEverEmbark()const{return true;}bool IsGreatGeneral()const{return false;}int GetGreatGeneralStackMovement()const{return 120;}
    void applyTravelStats(int eIndex,int iChange,const TravelInfo& stats);
    void copyTravelOnUpgrade(CvUnit* pUnit);
    bool isBarbarian() const { return barbarian; }
    bool isCargo() const { return false; }
    bool IsCanAttackRanged() const { return range > 0; }
    bool isRanged() const {return range>0;}
    int getUnitCombatType() const {return info.combatType;}
    int fortifyTurns=0;
    int getFortifyTurns() const {return fortifyTurns;}
    bool isEnemy(int team, const CvPlot *) const { return owner != team; }
    int getCapturingPlayer() const { return captor; }
    int m_iAttacksMade = 0, m_iNumAttacks = 1;
    bool blitz = false;
    bool isBlitz() const { return blitz; }
    int moveAfterAttack=0;
    int getCanMoveAfterAttackingCount() const { return moveAfterAttack; }
    bool isOutOfAttacks() const;
    bool canMoveAfterAttacking() const;
    void setMadeAttack(bool);
    int getCombatDamage(int base, int, int, bool, bool, bool) const { return base; }
    void CopyChmAttackCount(const CvUnit &u) { m_iAttacksMade = u.m_iAttacksMade; }
    void convert(CvUnit *u, bool) {
        promotions=u->promotions;xp=u->xp;level=u->level;dmg=u->dmg;
        setMoves(u->getMoves());setEmbarked(u->isEmbarked());
    }
    void kill(bool) {
        dying = true;
        loc->units.erase(std::remove(loc->units.begin(), loc->units.end(), this), loc->units.end());
    }
    CvPlot *loc = nullptr;
    UnitInfo info;
    UnitReligion religion;
    int getOwner() const { return owner; }
    int getTeam() const { return owner; }
    int GetID() const { return id; }
    bool isDelayedDeath() const { return dying; }
    bool isEmbarked() const { return embarked; }
    void setEmbarked(bool v) { embarked = v; }
    void disembark(CvPlot* origin);
    int getUnitType() const { return type; }
    int getUnitClassType() const { return info.cls ? info.cls : type; }
    int getDomainType() const { return domain; }
    bool IsCombatUnit() const { return combat; }
    int GetBaseCombatStrengthTimes100(bool) const { return info.GetCombat()*100; }
    int GetBaseRangedCombatStrengthTimes100() const { return info.GetRangedCombat()*100; }
    int GetBaseRangedCombatStrength() const { return range; }
    int getX() const { return loc->index; }
    int getY() const { return 0; }
    int workRate(bool) const { return moves ? 10 : 0; }
    bool canMoveInto(const CvPlot &p, int flags) const {
        if (p.water || p.blocked || p.mountain || forbiddenTerrain.count(p.index))
            return false;
        if (embarked && !(flags & MOVEFLAG_PRETEND_CORRECT_EMBARK_STATE))
            return false;
        for (auto u : p.units)
            if (u != this && (u->owner != owner || u->combat == combat))
                return false;
        return true;
    }
    // Terrain alone: occupants and borders are separate checks in BNW.
    bool canEnterTerrain(const CvPlot &p, int flags) const {
        return !p.blocked && !p.mountain && !forbiddenTerrain.count(p.index) &&
            (!p.water || (flags & MOVEFLAG_PRETEND_CORRECT_EMBARK_STATE));
    }
    CvPlot *plot() const { return loc; }
    void setXY(int x, int, bool = false, bool = false, bool = false);
    void finishMoves() { moves = 0; }
    bool canBuild(CvPlot *, int) const { return buildable; }
    bool build(int) { return buildable; }
    void setHasPromotion(int n,bool v);
    bool isHasPromotion(int n) const { return promotions.count(n) > 0; }
    UnitInfo &getUnitInfo() { return info; }
    const UnitInfo &getUnitInfo() const { return info; }
    UnitReligion *GetReligionData() { return &religion; }
};
inline bool CvPlot::isValidDomainForLocation(const CvUnit &unit) const {
    return unit.getDomainType()==DOMAIN_SEA ? water || isCity() : !water || unit.isEmbarked();
}
#if !__has_include("StagedUnitHooks.inc")
// BNW's attack count. --sdk runs stage the actual methods.
inline void CvUnit::setMadeAttack(bool v) { m_iAttacksMade=v ? m_iAttacksMade+1 : 0; }
inline bool CvUnit::isOutOfAttacks() const { return !isBlitz() && m_iAttacksMade>=m_iNumAttacks; }
#endif
inline int CvPlot::getNumFriendlyUnitsOfType(CvUnit *unit) const {
    int n = 0;
    for (auto u : units)
        if (u->owner == unit->owner && u->combat == unit->combat)
            ++n;
    return n;
}
struct Treasury {
    int gold = 0;
    int cents = 0;
    void ChangeGoldTimes100(int n) { cents+=n; gold+=cents/100; cents%=100; }
    void ChangeGold(int n) { gold += n; }
    int GetGold() const { return gold; }
};
struct Religion {
    int id = 0;
    int GetReligionCreatedByPlayer() const { return id; }
};
struct Techs {
    std::set<int> known;
    std::map<int, int> progress;
    int current = NO_TECH;
    int GetCurrentResearch() const { return current; }
    void ChangeResearchProgress(int id, int n, int) { progress[id] += n; }
    bool CanResearch(int id) const { return !known.count(id); }
    bool HasTech(int id) const { return known.count(id) > 0; }
    int GetResearchCost(int) const { return 120; }
    void ChangeResearchProgressPercent(int id, int n, int) { progress[id] += n; }
};
struct EraTech {int era=0;int GetEra()const{return era;}};
struct UnitClassInfo {
    int defaultUnit=NO_UNIT;
    int getDefaultUnitIndex() const {return defaultUnit;}
};
struct CivInfo {
    std::map<int, int> buildings;
    std::map<int,int> unitTypes;
    int getCivilizationUnits(int id) const {auto it=unitTypes.find(id);return it==unitTypes.end()?id:it->second;}
    int getCivilizationBuildings(int id) const {
        auto i = buildings.find(id);
        return i == buildings.end() ? id : i->second;
    }
};
struct Diplomacy {
    std::set<int> friends;
    bool IsDoFAccepted(int n) const { return friends.count(n) > 0; }
};
struct Team {
    int getEmbarkedExtraMoves()const{return 0;}int getExtraMoves(int)const{return 0;}
    Techs techs;
    std::set<int> wars;
    std::set<int> met, revealed, openBorders;
    int era = 0;
    bool isHasMet(int p) const { return met.count(p) > 0; }
    int GetCurrentEra() const { return era; }
    void setForceRevealedResource(int r, bool on) {
        if (on)
            revealed.insert(r);
    }
    void setHasTech(int t, bool, int, bool, bool) { techs.known.insert(t); }
    Techs *GetTeamTechs() { return &techs; }
    bool isAtWar(int team) const { return wars.count(team) > 0; }
};
typedef Team CvTeam;
extern Team teams[MAX_CIV_PLAYERS];
struct Minor {
    int ally = -1;
    std::map<int, int> friendship;
    int GetAlly() const { return ally; }
    void ChangeFriendshipWithMajor(int p, int n) { friendship[p] += n; }
};
struct CvPlayerTraits {
    int GetExtraEmbarkMoves()const{return 0;}int GetGoldenAgeMoveChange()const{return 0;}
    int GetMovesChangeUnitCombat(int)const{return 0;}
};
struct CvPlayerPolicies {
    int GetNumericModifier(int)const{return 0;}
    int finishedBranches=0;
    int GetNumPolicyBranchesFinished()const{return finishedBranches;}
};
struct CvPlayer {
    struct Trade {
        int shipment100=0;
        int GetNumTradeRoutesPossible() const {return 3;}
        int refreshes=0;
        void UpdateTradeConnectionValues() {++refreshes;}
        int GetTradeConnectionValueTimes100(const struct TradeConnection&,int,bool) {return shipment100;}
        const CvCity* reachable=NULL;
        bool CanCreateTradeRoute(CvCity*,CvCity* dest,DomainTypes,TradeConnectionType,bool) const {
            return dest==reachable;
        }
        bool CreateTradeRoute(CvCity* origin,CvCity* dest,DomainTypes domain,TradeConnectionType connection);
    } trade;
    Trade *GetTrade(){return &trade;}
    const Trade *GetTrade() const {return &trade;}
    int currentCulture=0,currentScience100=0;
    int getProductionNeeded(int) const {assert(false);return 0;} // No P81 reserve in the combat fixture.
    int GetTotalJONSCulturePerTurn()const{return currentCulture;}
    int GetScienceTimes100()const{return currentScience100;}
    CvPlayerTraits traits;CvPlayerPolicies policiesForMove;
    CvPlayerTraits* GetPlayerTraits(){return &traits;}CvPlayerPolicies* GetPlayerPolicies(){return &policiesForMove;}
    bool isGoldenAge()const{return m_iGoldenAgeTurns>0;}
    int id = 0, culture = 0, faith = 0, capital = -1, nextID = 1;
    int m_iNumGoldenAges=0,m_iGoldenAgeTurns=0,m_iGoldenAgeProgressMeter=0;
    int m_iNumFreePolicies=0,m_iNumFreePoliciesEver=0,m_iNumFreeTenets=0;
    int m_iGreatPeopleCreated=0,m_iGreatGeneralsThresholdModifier=0,m_iScientistsFromFaith=0,m_iNumProphetsSpawned=0;
    int GetNumGoldenAges() const { return m_iNumGoldenAges; }
    int getGoldenAgeTurns() const { return m_iGoldenAgeTurns; }
    int GetNumFreePolicies() const { return m_iNumFreePolicies; }
    int GetNumFreePoliciesEver() const { return m_iNumFreePoliciesEver; }
    int GetNumFreeTenets() const { return m_iNumFreeTenets; }
    void ChangeNumGoldenAges(int n) { m_iNumGoldenAges+=n; }
    void ChangeNumFreePoliciesEver(int n) { m_iNumFreePoliciesEver+=n; }
#if __has_include("StagedRewardAccounting.inc")
#include "StagedRewardAccounting.inc"
#else
    void SetNumFreePolicies(int n) {
        m_iNumFreePoliciesEver+=std::max(0,n-m_iNumFreePolicies);
        m_iNumFreePolicies=n;
    }
    void changeGoldenAgeTurns(int n) {
        if(!isGoldenAge() && n>0) ++m_iNumGoldenAges;
        m_iGoldenAgeTurns+=n;
    }
    int getGoldenAgeLength() const { return 8*(100+gaModifier)/100; }
#endif
    bool alive = false;
    bool isHuman() const {return true;}
    Minor minor;
    bool minorCiv = false;
    std::map<int, int> resources, making;
    void changeNumResourceTotal(int r, int n) { resources[r] += n; }
    int getNumResourceAvailable(int r) { return resources[r]; }
    std::map<int,int> exports;
    int getResourceExport(int r) const {auto found=exports.find(r);return found==exports.end()?0:found->second;}
    int getNumResourceTotal(int r,bool) const {auto found=resources.find(r);return (found==resources.end()?0:found->second)-getResourceExport(r);}
    int getUnitClassMaking(int cls) const {
        auto i = making.find(cls);
        return i == making.end() ? 0 : i->second;
    }
    int GetCurrentEra() const { return teams[id].era; }
    Minor *GetMinorCivAI() { return &minor; }
    bool isMinorCiv() const { return minorCiv; }
    int overflow = 0, plotCost = 0, gaModifier = 0, historyScience = 0, historyCulture = 0,
        policyCost = 100;
    void changeOverflowResearch(int n) { overflow += n; }
    void ChangeNumFreePolicies(int n) { SetNumFreePolicies(GetNumFreePolicies()+n); }
    void ChangePlotGoldCostMod(int n) { plotCost += n; }
    void changeGoldenAgeModifier(int n) { gaModifier += n; }
    int getNextPolicyCost() const { return policyCost; }
    int getReplayDataSetIndex(const char *key) const {
        return std::string(key).find("SCIENCE") != std::string::npos ? 1 : 2;
    }
    int getReplayDataValue(int key, int) const { return key == 1 ? historyScience : historyCulture; }
    std::map<int, CvCity> cities;
    std::map<int, CvUnit> units;
    std::map<std::pair<int, int>, int> improvements;
    Treasury treasury;
    Religion religion;
    CivInfo civ;
    Diplomacy diplomacy;
    int GetID() const { return id; }
    int getTeam() const { return id; }
    bool isAlive() const { return alive; }
    CvCity *getCity(int n) {
        auto i = cities.find(n);
        return i == cities.end() ? nullptr : &i->second;
    }
    CvCity *getCapitalCity() { return getCity(capital); }
    const CvCity *getCapitalCity() const { return const_cast<CvPlayer *>(this)->getCapitalCity(); }
    int getNumCities() const { return int(cities.size()); }
    std::set<int> connectedCities;
    bool IsCapitalConnectedToCity(CvCity* city) const {return connectedCities.count(city->GetID())>0;}
    CvCity *nextCity(int *index) {
        auto i = cities.begin();
        if (*index >= int(cities.size()))
            return nullptr;
        std::advance(i, (*index)++);
        return &i->second;
    }
    CvCity *firstCity(int *index) {
        *index = 0;
        return nextCity(index);
    }
    const CvCity *firstCity(int *index) const {return const_cast<CvPlayer*>(this)->firstCity(index);}
    const CvCity *nextCity(int *index) const {return const_cast<CvPlayer*>(this)->nextCity(index);}
    CvUnit *getUnit(int n) {
        auto i = units.find(n);
        return i == units.end() ? nullptr : &i->second;
    }
    CvUnit *nextUnitIter(int *index) {
        auto i = units.begin();
        if (*index >= int(units.size()))
            return nullptr;
        std::advance(i, (*index)++);
        return &i->second;
    }
    CvUnit *firstUnit(int *index) {
        *index = 0;
        return nextUnitIter(index);
    }
    CvUnit *nextUnit(int *index) { return nextUnitIter(index); }
    CvUnit *initUnit(int type, int x, int, int, int, bool);
    void changeImprovementYieldChange(int i, int y, int n) { improvements[std::make_pair(i, y)] += n; }
    int borderObstacles = 0;
    void changeBorderObstacleCount(int n) { borderObstacles += n; }
    void changeJONSCulture(int n) { culture += n; }
    void ChangeFaith(int n) { faith += n; }
    int getBuildCost(CvPlot *, int) const { return 0; }
    void DoUpdateHappiness() {}
    void updateYield();
    CivInfo &getCivilizationInfo() { return civ; }
    Treasury *GetTreasury() { return &treasury; }
    Religion *GetReligions() { return &religion; }
    Techs *GetPlayerTechs() { return &teams[id].techs; }
    const Diplomacy *GetDiplomacyAI() const { return &diplomacy; }
};
extern CvPlayer players[MAX_CIV_PLAYERS];
#define GET_PLAYER(i) players[i]
#define GET_TEAM(i) teams[i]
inline bool CvUnit::canEnterTerritory(int team,bool,bool) const {
    return team<0 || team==owner || teams[owner].isAtWar(team) || teams[team].openBorders.count(owner);
}
struct Map {
    CvPlot plots[30];
    void updateYield() {for(CvPlot& p:plots) p.updateYield();}
    int numPlots() const { return 30; }
    CvPlot *plotByIndex(int i) { return i >= 0 && i < 30 ? plots + i : nullptr; }
    CvPlot *plotByIndexUnchecked(int i) { return plots + i; }
    CvPlot *plot(int x, int) { return plotByIndex(x); }
};
typedef Map CvMap;
struct TradeConnection {
    int m_eOriginOwner, m_iOriginX, m_iOriginY, m_iDestX, m_iDestY;
    int m_unitID=-1;
    int m_iID=0,m_eConnectionType=0,m_eDestOwner=0;
    int m_eDomain=DOMAIN_LAND;
};
enum { TRADE_CONNECTION_PRODUCTION=43,TRADE_CONNECTION_FOOD=44,TRADE_CONNECTION_INTERNATIONAL=45 };
struct CvGameTrade {
    std::vector<TradeConnection> m_aTradeConnections;
    static CvCity* GetOriginCity(const TradeConnection&);
    static CvCity* GetDestCity(const TradeConnection&);
    int GetIndexFromUnitID(int unit, int owner) const {
        for(size_t i=0;i<m_aTradeConnections.size();++i)
            if(m_aTradeConnections[i].m_unitID==unit && m_aTradeConnections[i].m_eOriginOwner==owner) return (int)i;
        return -1;
    }
};
struct Leagues {
    bool ban = false;
    bool IsNoTrainingNuclearWeapons(int) const { return ban; }
};
struct Game {
    int activePlayer=0;
    int getActivePlayer() const {return activePlayer;}
    struct Speed { int research=67; int getResearchPercent() const {return research;} } speed;
    const Speed& getGameSpeedInfo() const {return speed;}
    int worldEra=0;
    int getCurrentEra()const{return worldEra;}
    ChmEffects::State effects;
    int turn = 0;
    struct Engine {
        ChmPoolP::World poolState;
        ChmPoolP::World& poolPWorld() {return poolState;}
        chm::Draft realDraft;
        ChmUnits::State unitState;
        chm::Draft &draft() { return realDraft; }
        ChmUnits::State &units() { return unitState; }
    } engine;
    CvGameTrade trade;
    CvGameTrade *GetGameTrade() { return &trade; }
    Leagues leagues;
    Leagues *GetGameLeagues() { return &leagues; }
    bool noNukes = false;
    bool noBarbarians = false;
    int campImprovement = 123;
    bool oneCity = false;
    bool isFinalInitialized() const {return true;}
    bool isOption(int option) const {
        return (option==GAMEOPTION_NO_BARBARIANS && noBarbarians) || (option==GAMEOPTION_ONE_CITY_CHALLENGE && oneCity);
    }
    int GetBarbarianCampImprovementType() const { return campImprovement; }
    bool isNoNukes() const { return noNukes; }
    Engine &GetChmEngine() { return engine; }
    int roll = 0;
    int getJonRandNum(int n, const char *) { return roll % n; }
    int getElapsedGameTurns() const { return turn; }
    std::map<std::pair<int, int>, int> extras;
    int getGameTurn() const { return turn; }
    ChmEffects::State &GetChmEffects() { return effects; }
#if __has_include("StagedPlotHooks.inc")
    struct PlotExtraYield {
        int m_iX, m_iY;
        std::vector<int> m_aeExtraYield;
    };
    std::vector<PlotExtraYield> m_aPlotExtraYields;
    int getPlotExtraYield(int x, int y, int yield) const;
    void setPlotExtraYield(int x, int y, int yield, int n);
#else
    int getPlotExtraYield(int x, int, int y) { return extras[std::make_pair(x, y)]; }
    void setPlotExtraYield(int x, int, int y, int n) { extras[std::make_pair(x, y)] += n; }
#endif
};
typedef Game CvGame;
struct CvBuildingEntry {
    int cls = 0, limit = 0;
    bool palace=false;
    int workCount=0;
    int GetGreatWorkCount() const {return workCount;}
    bool IsCapital() const {return palace;}
    int GetProductionCost() const {return 100;}
    int GetBuildingClassType() const { return cls; }
    int GetBuildingClassInfo() const { return limit; }
    bool water=false,river=false,fresh=false,mountain=false,nearbyMountain=false;
    bool IsWater() const {return water;}
    int GetMinAreaSize() const {return 1;}
    bool IsRiver() const {return river;}
    bool IsFreshWater() const {return fresh;}
    bool IsMountain() const {return mountain;}
    bool IsNearbyMountainRequired() const {return nearbyMountain;}
    bool IsHill() const {return false;}
    bool IsFlat() const {return false;}
    int GetProhibitedCityTerrain() const {return NO_TERRAIN;}
    int GetNearbyTerrainRequired() const {return NO_TERRAIN;}
};
typedef CvBuildingEntry BuildingInfo;
inline bool isLimitedWonderClass(int kind) {
    return kind != 0;
}
inline bool isWorldWonderClass(int kind) {
    return kind == 1;
}
inline bool isNationalWonderClass(int kind) {return kind==2;}
inline bool isTeamWonderClass(int kind) {return kind==3;}
struct CvBuildInfo {
    int imp = -1;
    bool repair = false;
    int route=-1,removedFeature=-1;
    bool removesRoute=false;
    bool isFeatureRemove(int f) const {return removedFeature==f;}
    int getRoute() const {return route;}
    bool IsRemoveRoute() const {return removesRoute;}
    int getImprovement() const { return imp; }
    bool isRepair() const { return repair; }
};
struct ImprovementInfo {
    bool great = false, trade = false;
    bool IsCreatedByGreatPerson() const { return great; }
    bool IsImprovementResourceTrade(int) const { return trade; }
    int GetYieldChange(int) const { return 0; }
};
struct CvResourceInfo {
    int tech = -1;
    int usage=RESOURCEUSAGE_STRATEGIC;
    std::set<int> terrains;
    bool isTerrain(int t) const {return terrains.count(t)>0;}
    bool isFeature(int) const {return false;}
    bool isFeatureTerrain(int) const {return false;}
    bool isHills() const {return false;}
    bool isFlatlands() const {return true;}
    bool isNoRiverSide() const {return false;}
    int getMinAreaSize() const {return -1;}
    bool isOnlyMinorCivs() const {return false;}
    int GetRequiredCivilization() const {return NO_CIVILIZATION;}
    int getMinLatitude() const {return 0;}
    int getMaxLatitude() const {return 90;}
    int getResourceUsage() const { return usage; }
    int getTechCityTrade() const { return tech; }
    int getTechReveal() const {return tech;}
};
struct Globals {
    std::vector<std::pair<int,std::string> > popups;
    Globals* GetEngineUserInterface() {return this;}
    void AddPopupText(int x,int y,const char* text,float) {assert(!y);popups.emplace_back(x,text);}
    int getNAVAL_PLOT_BLOCKADE_RANGE() const {return 2;}
    struct FeatureInfo {
        bool noImprovement = false;
        bool noCity = false;
        bool isNoImprovement() const {return noImprovement;}
        bool isNoCity() const {return noCity;}
    };
    struct TerrainInfo {
        bool found = false;
        bool isFound() const {return found;}
        bool isFoundCoast() const {return false;}
        bool isFoundFreshWater() const {return false;}
    };
    std::map<int,FeatureInfo> features;
    std::map<int,TerrainInfo> terrains;
    FeatureInfo* getFeatureInfo(int id) {return &features[id];}
    TerrainInfo* getTerrainInfo(int id) {return &terrains[id];}
    int getMIN_CITY_RANGE() const {return 3;}
    std::map<int,EraTech> techInfo;
    EraTech* getTechInfo(int tech){return &techInfo[tech];}
    Game game;
    Map map;
    Database::Connection db;
    std::map<std::string, int> names;
    std::map<int, BuildingInfo> buildings;
    int missingBuilding = -1;
    std::map<int, CvUnitEntry> unitInfo;
    std::map<int, UnitClassInfo> unitClasses;
    UnitClassInfo* getUnitClassInfo(int id) {return &unitClasses[id];}
    std::map<int, CvBuildInfo> buildInfo;
    std::map<int, ImprovementInfo> impInfo;
    std::map<int, CvResourceInfo> resInfo;
    CvResourceInfo *getResourceInfo(int r) { return &resInfo[r]; }
    int getSHALLOW_WATER_TERRAIN() {return getInfoTypeForString("TERRAIN_COAST");}
    int getDEEP_WATER_TERRAIN() {return getInfoTypeForString("TERRAIN_OCEAN");}
    int getNumResourceInfos() const { return 256; }
    int getNumPromotionInfos() const { return 256; }
    int getNumUnitInfos() const { return 256; }
    int getMOVE_DENOMINATOR() const { return 60; }
    int getMAX_FORTIFY_TURNS() const {return 2;}
    int getEMBARKED_UNIT_MOVEMENT()const{return 3;}
    int getEMBARKED_VISIBILITY_RANGE()const{return 1;}
    int getMIN_CITY_STRIKE_DAMAGE() const { return 1; }
    CvUnitEntry *getUnitInfo(int i) { return &unitInfo[i]; }
    CvBuildInfo *getBuildInfo(int i) { return &buildInfo[i]; }
    ImprovementInfo *getImprovementInfo(int i) { return &impInfo[i]; }
    int getMAXIMUM_BUY_PLOT_DISTANCE() const { return 3; }
    int getNumBuildInfos() const { return 256; }
    int getNumBuildingInfos() const { return 256; }
    Map &getMap() { return map; }
    Game &getGame() { return game; }
    Database::Connection *GetGameDatabase() { return &db; }
    int getNumTechInfos() const { return 256; }
    int getPLOT_UNIT_LIMIT() const { return 1; }
    int getInfoTypeForString(const char *n) {
        auto i = names.find(n);
        if (i != names.end())
            return i->second;
        int id = int(names.size()) + 1;
        names[n] = id;
        return id;
    }
    BuildingInfo *getBuildingInfo(int id) { return id == missingBuilding ? nullptr : &buildings[id]; }
};
extern Globals GC;
struct CvBarbarians {
    static void PlaceCamp(CvPlot* plot) {plot->improvement=GC.game.GetBarbarianCampImprovementType();}
};
inline bool CvPlayer::Trade::CreateTradeRoute(CvCity* origin,CvCity* dest,DomainTypes domain,TradeConnectionType connection) {
    if(!CanCreateTradeRoute(origin,dest,domain,connection,false)) return false;
    GC.game.trade.m_aTradeConnections.push_back({origin->getOwner(),origin->getX(),origin->getY(),dest->getX(),dest->getY()});
    return true;
}
#if !__has_include("StagedPlotHooks.inc")
inline bool CvPlot::canHaveResource(ResourceTypes r,bool) const {
    return resource==NO_RESOURCE && feature==NO_FEATURE && !blocked && !hills && !mountain && !water &&
           GC.getResourceInfo(r)->isTerrain(terrain);
}
#endif
inline void CvPlayer::updateYield() {for(CvPlot& p:GC.map.plots) if(p.getOwner()==id) p.updateYield();}
inline void CvCity::addProductionExperience(CvUnit* unit) {
    unit->changeExperience(trainingXP);
    if(trainingPromotion>=0) unit->setHasPromotion(trainingPromotion,true);
    unit->testPromotionReady();
}
inline void CvUnit::setHasPromotion(int n,bool v) {
    if(isHasPromotion(n)==v)return;
    if(v)promotions.insert(n);else promotions.erase(n);
    if(n==GC.getInfoTypeForString("PROMOTION_SECOND_ATTACK") || n==GC.getInfoTypeForString("PROMOTION_LOGISTICS")) {
        m_iNumAttacks+=v?1:-1;
        moveAfterAttack+=v?1:-1;
    }
    if(n==GC.getInfoTypeForString("PROMOTION_CHM_SHOOT_AND_SCOOT"))moveAfterAttack+=v?1:-1;
    if(n==GC.getInfoTypeForString("PROMOTION_CHM_EYES_ON_THE_ROAD")) applyTravelStats(n,v?1:-1,ownerSight);
    if(n==GC.getInfoTypeForString("PROMOTION_CHM_TRAILBLAZER")) applyTravelStats(n,v?1:-1,trailblazer);
    else if(n==GC.getInfoTypeForString("PROMOTION_CHM_AGILE_WORKER")) applyTravelStats(n,v?1:-1,agileWorker);
    else if(n==GC.getInfoTypeForString("PROMOTION_CHM_SCOUT_SIGHT")) applyTravelStats(n,v?1:-1,scoutSight);
}
#if __has_include("StagedTravelHooks.inc")
#define VALIDATE_OBJECT
#define CvAssert(x) assert(x)
#define m_pUnitInfo (&info)
#include "StagedTravelHooks.inc"
#undef m_pUnitInfo
#undef CvAssert
#undef VALIDATE_OBJECT
#else
inline void CvUnit::changeExtraVisibilityRange(int delta){m_iExtraVisibilityRange+=delta;}
inline int CvUnit::maxMoves()const{return (embarked?3+m_iExtraNavalMoves:2+m_iExtraMoves)*GC.getMOVE_DENOMINATOR();}
inline int CvUnit::visibilityRange()const{return embarked?1+m_iEmbarkExtraVisibility:2+m_iExtraVisibilityRange;}
inline void CvUnit::applyTravelStats(int,int direction,const TravelInfo& promotion) {
    const int old=visibilityRange();
    m_iExtraMoves+=direction*promotion.movement;m_iExtraNavalMoves+=direction*promotion.navalMovement;
    m_iExtraVisibilityRange+=direction*promotion.sight;m_iEmbarkExtraVisibility+=direction*promotion.embarkedSight;
    loc->changeAdjacentSight(owner,old,false,-1,-1);
    loc->changeAdjacentSight(owner,visibilityRange(),true,-1,-1);
}
inline void CvUnit::disembark(CvPlot* origin) {
    origin->changeAdjacentSight(owner,visibilityRange(),false,-1,-1);
    setEmbarked(false);
    origin->changeAdjacentSight(owner,visibilityRange(),true,-1,-1);
}
inline void CvUnit::copyTravelOnUpgrade(CvUnit* previous){
    int id=GC.getInfoTypeForString("PROMOTION_CHM_TRAILBLAZER");
    setHasPromotion(id,previous->isHasPromotion(id)&&!trailblazer.IsLostWithUpgrade());
    setMoves(previous->getMoves());setEmbarked(previous->isEmbarked());finishMoves();
}
#endif
#if __has_include("StagedPlotHooks.inc")
#define CvAssertMsg(test, message) assert(test)
#include "StagedPlotHooks.inc"
inline bool CvPlot::IsActualEnemyUnit(int player) const {
    for(const CvUnit* u:units) if(u->isEnemy(player,this)) return true;
    return false;
}
#endif
inline CvPlot *plotDirection(int x, int, int direction) {
    return direction<2 ? GC.map.plotByIndex(x + (direction ? 1 : -1)) : nullptr;
}
inline CvPlot *plotXYWithRangeCheck(int x,int,int dx,int dy,int radius) {
    return dy==0 && std::abs(dx)<=radius ? GC.map.plotByIndex(x+dx) : nullptr;
}
#if __has_include("StagedAtlantis.inc")
#include "StagedAtlantis.inc"
#endif
inline bool CvPlot::isAdjacentPlayer(int p) const {
    for (int d = 0; d < 2; ++d) {
        auto n = plotDirection(index, 0, d);
        if (n && n->owner == p)
            return true;
    }
    return false;
}
inline CvPlot *CvCity::plot() const {
    return GC.map.plotByIndex(x);
}
inline CvPlot *CvCity::GetNextBuyablePlot(){
    for(CvPlot& candidate:GC.map.plots)
        if(candidate.getOwner()==NO_PLAYER && candidate.isAdjacentPlayer(owner) &&
           std::abs(candidate.getX()-getX())<=3) return &candidate;
    return nullptr;
}
inline void CvCity::DoAcquirePlot(int x, int) {
    auto t = GC.map.plotByIndex(x);
    t->owner = owner;
    t->purchase = id;
}
inline int plotDistance(int x, int y, int x2, int y2) {
    return std::abs(x - x2) + std::abs(y - y2);
}
struct CvGameQueries {
    static bool AreUnitsSameType(int a, int b) {
        auto combat = [](int t) { return t == 1000 || GC.unitInfo[t].combat > 0 || GC.unitInfo[t].ranged > 0; };
        return combat(a) == combat(b);
    }
};
inline void CvUnit::setXY(int x, int, bool, bool, bool) {
    if (loc) {
        loc->changeAdjacentSight(owner,visibilityRange(),false,-1,-1);
        loc->units.erase(std::remove(loc->units.begin(), loc->units.end(), this), loc->units.end());
    }
    loc = GC.map.plotByIndex(x);
    loc->changeAdjacentSight(owner,visibilityRange(),true,-1,-1);
    loc->units.push_back(this);
}
inline CvUnit *CvPlayer::initUnit(int type, int x, int, int ai, int, bool) {
    CvUnit &u = units[nextID++];
    u.id = nextID - 1;
    u.owner = id;
    u.type = type;
    u.ai = ai;
    static_cast<CvUnitEntry &>(u.info) = *GC.getUnitInfo(type);
    u.domain = u.info.domain;
    if (type == 1000)
        u.info.combat = 20;
    u.combat = u.info.combat > 0;
    u.range = u.info.ranged;
    u.info.prophet = type == GC.getInfoTypeForString("UNITCLASS_PROPHET");
    u.setXY(x, 0, false, false, false);
    u.setMoves(u.maxMoves());
    return &u;
}
