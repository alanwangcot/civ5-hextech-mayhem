#pragma once
#include "../effects/CHMEffects.h"
class CvUnit;
namespace ChmEconomy {
    bool Implemented(int card);
    void Pick(CvPlayer&, ChmEffects::Owned&);
    bool CanUse(CvPlayer&, const ChmEffects::Owned&, int target, int option);
    bool Use(CvPlayer&, ChmEffects::Owned&, int target, int option);
    int PlotPrice(int owner, int price,const CvCity* city=NULL);
    void BoughtPlot(int owner);
    int UpgradePrice(const CvUnit&, int original, bool commit);
    void GoldPurchase(CvCity&, int price);
    void Trained(CvUnit*);
    int GiftInfluence(int owner, int original);
    void BarbarianKilled(int owner);
    void ResolveHunters(CvPlayer& player);
    int GoldQuote(CvPlayer& player,const ChmEffects::Owned& item,int target,int option);
    void OnKill(CvUnit& winner,CvUnit& loser);
    bool FreePromotion(const CvUnit& unit,bool spend);
    void OnUpgrade(const CvUnit& oldUnit,const CvUnit& newUnit);
    int ExtraRoutes(int owner);
    void RestoreStrandedCaravans(CvPlayer& player);
    int PalaceYield(const CvCity& city, int yield);
    int CityYield(const CvCity&, int yield);
    void BuildingFinished(CvCity&, int building);
}
