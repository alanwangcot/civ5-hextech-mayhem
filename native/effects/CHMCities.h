#pragma once
#include "CHMEffects.h"

class CvPlot;
class CvUnit;

namespace ChmCities
{
    bool Implemented(int card);
    void MigrateSilverReviews();
    void GrantProduction(CvCity& city,int production);
    void Pick(CvPlayer& player, ChmEffects::Owned& item,int prize);
    bool CanUse(CvPlayer& player, const ChmEffects::Owned& item, int target, int option);
    bool Use(CvPlayer& player, ChmEffects::Owned& item, int target, int option);
    void OnCapital(CvPlayer& player);
    void OnFounded(CvCity& city);
    void OnGrowth(CvCity& city);
    int GrowthFoodKept(const CvCity& city, int threshold, int stock);
    void OnPlotRevealed(CvUnit& unit, const CvPlot& tile);
    bool MilitaryDrill(const CvCity& city);
    void FinishDrillTurn(const CvCity& city);
    bool MayProduce(const CvCity& city, int order, int item);
    int DrillModifier(const CvCity& city, int unit);
    void OnTurn(CvPlayer& player);
    int Assignment(int player,int card,int field);
    void OnEra(int team);
    void MigrateGoldReviews();
    void MigratePrismaticReviews();
    bool FoundingDiscount(const CvCity& city);
    void OnResearchCompleted(CvPlayer& player, int tech, int cost);
    void OnBuildingCompleted(CvCity& city, int building);
    void ClearAbsentPaperMaker(const CvCity& city,int building);
    int PalaceYield(const CvCity& city, int yield);
    int CityYield(const CvCity& city, int yield);
    int EmpireHappiness(int player);
    int SoloCapitalModifier(const CvCity& city, int yield);
    void GrantGoldenAge(CvPlayer& player, ChmEffects::Owned& item);
    int GiftedGoldenAgeStarts(int player);
    int GoldenAgeMoves(int player);
    int GoldenAgeStrength(int player);
    int LastYield(int player, int yield);
    bool FastBuild(CvUnit& unit, int build);
    void OnBuildFinished(CvUnit& unit, int build, bool fast);
    void ScientistDiscovered(CvUnit& unit);
    // S29 and G04 turns left before the ability can be used again.
    int Cooldown(const ChmEffects::Owned& item);
    void BeaconSight(CvPlot& plot, int owner, bool add);
    void BeaconOwnerChanged(CvPlot& plot, int newOwner);
    void ImprovementChanged(CvPlot& plot, int oldImprovement);
    // Revoking S29 removes its beacons.
    void ClearBeacons(int player);
    void RestoreBeaconArt();
    int BuildingProductionModifier(const CvCity& city, int building);
    bool MayConstruct(const CvCity& city, int building);
    void ApplyCredits(CvCity& city);
    void OnWonderLost(CvCity& city, int building, int lostProduction);
}
