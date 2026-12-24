#pragma once
#include "../effects/CHMEffects.h"
class CvUnit;
namespace ChmPrismatic
{
    enum Card { Wayfinding=151, Border, Alpine, Harbor, Pearls, Silk, Ice, Caravan, Bread, Masterwork,
        Canal, Palace, Circus, Leap, Pantheon, FaithTour, Music, Theme, Writer, Dig, Academy, Siam,
        Panzer, Turtle, Rail=176, Review, Parade, Grid };
    bool Implemented(int card);
    bool Eligible(const CvPlayer& player,int card);
    void Pick(CvPlayer& player,ChmEffects::Owned& item);
    void Revoke(CvPlayer&,ChmEffects::Owned&);
    void Refresh(CvPlayer& player);
    bool GrantHarbor(CvPlayer& player,CvCity& city);
    bool CanUse(CvPlayer& player,const ChmEffects::Owned& item,int target,int option);
    bool Use(CvPlayer& player,ChmEffects::Owned& item,int target,int option);
    bool Has(int player,int card);
    int PlotYield(const CvPlot& plot,int owner,int feature,int improvement,int yield);
    bool MasterworkDoubles(CvPlot& plot);
    void RefreshMasterwork(CvCity* city);
    void UpdateSeaConnections(CvPlayer& player);
    int PalaceYield(const CvCity& city, int yield);
    int CityYield(const CvCity& city,int yield);
    int ProductionModifier(const CvCity& city);
    int PalaceTourism(const CvCity& city);
    int Tourism(const CvCity& city);
    int SiamBonus(int player);
    int SiamCityFood(const CvCity& city);
    void MigrateSiamFood();
    void FaithPurchase(CvCity& city,int cost);
    void Writing(CvPlayer& player);
    void Excavation(CvPlayer& player,CvPlot* plot,int choice);
    void LandmarkRemoved(CvPlot& plot);
    void NewImprovement(CvPlot& plot,int builder,int improvement);
    void Captured(CvPlayer& player,CvCity& oldCity);
    int SecondBelief(int player);
    bool CanMaintain(const CvCity& city,int process);
    bool LocalResourceWaived(const CvCity& city,int building);
    bool IceWork(const CvCity& city,const CvPlot& plot);
    void Trained(CvUnit* unit);
    void RailTurn(CvUnit& unit);
    int WorkRate(const CvUnit& unit,int build,int rate);
    void Killed(CvUnit* winner,CvUnit* loser);
    int TradeYield(int player,int domain,int kind,int yield,bool origin,int originX,int originY,int base);
}
