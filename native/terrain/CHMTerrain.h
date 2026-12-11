#pragma once
class CvPlot;
class CvPlayer;
class CvCity;
namespace ChmEffects { struct Owned; }

namespace ChmTerrain
{
    bool Implemented(int card);
    void Pick(CvPlayer& player, ChmEffects::Owned& item);
    void OnCapital(CvPlayer& player);
    void PlaceLuxuries(CvPlayer& player,int count,int exclude);
    int PlotYield(const CvPlot& plot, int owner, int feature, int improvement, int route, int yield);
    void RefreshMigratedPlayers();
    void RefreshAdjacentFarms(const CvPlot& plot);
    int CityCenterYield(const CvPlot& plot, int owner, int yield);
}
