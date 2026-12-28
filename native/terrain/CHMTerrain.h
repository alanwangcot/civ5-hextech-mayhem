#pragma once
class CvPlot;
class CvPlayer;
class CvCity;
namespace ChmEffects { struct Owned; }

namespace ChmTerrain
{
    bool Implemented(int card);
    void Pick(CvPlayer& player, ChmEffects::Owned& item);
    void AfterRevoke(CvPlayer& player,int card);
    bool RiverCity(const CvCity& city);
    bool IgnoreObservatoryMountain(const CvCity& city,int building);
    void OnCapital(CvPlayer& player);
    void PlaceLuxuries(CvPlayer& player,ChmEffects::Owned& item);
    int PlotYield(const CvPlot& plot, int owner, int feature, int improvement, int route, int yield);
    void RefreshMigratedPlayers();
    void RefreshAdjacentFarms(const CvPlot& plot);
    int CityCenterYield(const CvPlot& plot, int owner, int yield);
}
