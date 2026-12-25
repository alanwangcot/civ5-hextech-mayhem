#pragma once
#include "../combat/CombatPreview.h"
#include "../effects/CHMEffects.h"
class CvUnit;
namespace ChmSilverGold
{
    enum Card { Reed=92, Lake, Quarry, Banana, Boats, Winds, Shrine, Granary, Arena, Writing,
        Theater, Notes, HillGuard, Shields, Night, Archers, CoastGuard, Concerts, Spice, Lighthouse,
        Markets, Repair, Neighbors, Visitor, Camp, Seats, Iron, Roads, Faiths, Scouts, Museum,
        Tundra, Alps, America, Fish, Polder, Hills, Oasis, Gardens, Bazaar, Legion, Impi, Broadside,
        Missionary, Pilgrims, Temples, Guilds, Garrison, Workshop, Mile, PrizeCrew, Jungle, Exams,
        Standard, Drydock, Business, Signals, Polar, Merchant, Plantations=562 };
    bool Implemented(int card);
    bool Eligible(const CvPlayer& player,int card);
    void Pick(CvPlayer& player,ChmEffects::Owned& item,int round);
    void OnCapital(CvPlayer& player);
    void OnTurn(CvPlayer& player);
    int PlotYield(const CvPlot& plot,int owner,int feature,int improvement,int yield);
    int PalaceYield(const CvCity& city, int yield);
    int CityYield(const CvCity& city,int yield);
    int CenterYield(const CvCity& city,int yield);
    int LocalHappiness(const CvCity& city);
    int EmpireHappiness(const CvPlayer& player);
    int Tourism(const CvCity& city);
    int TradeRange(const CvPlayer& player,int domain,int range);
    void PlotChanged(CvPlot& plot,int oldOwner);
    void TechChange(int team);
    void BuildingChanged(CvCity& city,int building);
    int TundraCenter(const CvPlot& plot,int owner,int yield);
    void ScoutFeatureSight(CvPlot& plot,bool add);
    int MovementCost(const CvUnit& unit,const CvPlot& from,const CvPlot& to,int base);
    int Defense(const CvUnit& unit,const CvPlot* plot, ChmCombat::Rows* rows=NULL);
    bool FreePromotion(CvUnit& unit,bool spend);
    int ReplaceUnit(const CvPlayer& player,int unit);
    int Attack(const CvPlot* target,const CvUnit& attacker, ChmCombat::Rows* rows=NULL);
    int RangedDamage(const CvUnit* defender,int damage, ChmCombat::Rows* rows=NULL);
    int ForestSight(const CvUnit& unit);
    void Spawned(CvUnit& unit);
    void Trained(CvUnit* unit);
    void Killed(CvUnit* winner,CvUnit* loser);
    void ClearCamp(CvPlayer& player);
    void SpecialistConcert(CvUnit& unit);
    void Spread(CvUnit& unit);
    void Policy(CvPlayer& player);
    int DomesticPressure(CvCity* from,CvCity* to,int religion,int routes,int base);
    bool CanRepair(const CvUnit& unit,int build);
    void Improved(CvPlot& plot);
    bool CrossMountains(const CvPlayer& player);
    int MountainDamage(const CvUnit& unit,int damage);
    bool IsBorrowed(const CvPlayer& player,int building);
    bool IsPolder(const CvPlayer& player,int improvement);
    bool CanConstruct(const CvCity& city,int building,bool continuing);
    bool IgnoresFreshWater(const CvCity& city,int building);
    int ReplacedBuilding(const CvCity& city,int building);
    bool BuildingPrerequisite(const CvCity& city,int building);
    int WorkshopSlots(const CvCity& city,int building);
    bool MaintenanceFree(const CvUnit& unit);
    void CityHit(CvCity& city);
    int SignalProduction(const CvCity& city,int unit);
    int CityAttack(const CvCity& city,int base, ChmCombat::Rows* rows=NULL);
    void EndTurn(CvPlayer& player);
}

