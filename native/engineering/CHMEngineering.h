#pragma once
#include "../effects/CHMEffects.h"

namespace ChmEngineering
{
    enum Card { CaravanRoads = 545, Spotters = 556, Canals = 753, LandShips = 754 };
    bool Implemented(int card);
    bool Eligible(const CvPlayer& player, int card);
    void Pick(CvPlayer& player, ChmEffects::Owned& item);
    void AfterRevoke(CvPlayer& player, int card);
    void Turn(CvPlayer& player);
    void OnTech(int team, int tech);

    bool IsSpotter(int unit);
    enum Support { None, Balloon, Drone };
    Support SiegeSupport(const CvUnit& siege);
    bool IsCanal(const CvPlot& plot);
    int CanalArt(const CvPlot& plot, int improvement, int route, int team, bool debug);
    void RefreshCanalNeighbours(const CvPlot& plot, int team);
    int CanalMaintenance(const CvPlayer& player);
    bool CanalCrossing(const CvUnit& unit, const CvPlot& to);
    bool AllowsBuild(const CvPlot& plot, int player, int build);
    bool LandShip(const CvUnit& unit);
    bool CanSail(const CvUnit& unit, const CvPlot& land);
    int SailingCost(const CvUnit& unit, const CvPlot& to);
    bool ChangesShore(const CvUnit& unit, const CvPlot& from, const CvPlot& to);
    bool IgnoresZOC(const CvUnit& mover, const CvUnit& enemy, const CvPlot& at);
    bool SharesLandSlot(const CvPlot& plot, const CvUnit& a, const CvUnit& b);
}
