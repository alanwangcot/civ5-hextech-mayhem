#pragma once
#include "../effects/CHMEffects.h"

class CvBuildingEntry;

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
    int CanalPortsBefore(const CvPlot& tile, int nextType, bool pillaged);
    void CanalChanged(CvPlot& tile, int previousPorts);
    void RefreshLegacyPorts();
    bool Suspended(const CvCity& city, const CvBuildingEntry& building);
    bool HasTradeCapacity(const CvPlayer& player);
    void EnforceCanalCapacity(CvPlayer& player);
    bool HasLandAhoy(int player);
    bool CoastInReach(const CvPlot& site);
    bool LandAhoyPort(const CvPlot& site);
    void LandAhoyPorts(CvPlayer& player, ChmEffects::Owned* item);
    bool TradePort(const CvCity& city, int trader, bool destination = false);
    void RecheckSeaTrade(const CvPlayer* owner = NULL);
    void RelocateCanalUnits(CvPlot& tile);
    int CanalArt(const CvPlot& plot, int improvement, int route, int team, bool debug);
    void RefreshCanalNeighbours(const CvPlot& plot, int team);
    int CanalMaintenance(const CvPlayer& player);
    bool CanalCrossing(const CvUnit& unit, const CvPlot& to);
    bool AllowsBuild(const CvPlot& plot, int player, int build);
    bool LandShip(const CvUnit& unit);
    bool NearWater(const CvPlot& land);
    void RecheckLandShips(CvPlayer& player);
    bool CanSail(const CvUnit& unit, const CvPlot& land);
    int SailingCost(const CvUnit& unit, const CvPlot& to);
    bool ChangesShore(const CvUnit& unit, const CvPlot& from, const CvPlot& to);
    bool IgnoresZOC(const CvUnit& mover, const CvUnit& enemy, const CvPlot& at);
    bool SharesLandSlot(const CvPlot& plot, const CvUnit& a, const CvUnit& b);
}
