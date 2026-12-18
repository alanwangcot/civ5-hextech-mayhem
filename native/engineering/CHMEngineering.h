#pragma once
#include "../effects/CHMEffects.h"

namespace ChmEngineering
{
    enum Card { CaravanRoads = 545, Spotters = 556, Canals = 753 };
    bool Implemented(int card);
    bool Eligible(const CvPlayer& player, int card);
    void Pick(CvPlayer& player, ChmEffects::Owned& item);
    void Turn(CvPlayer& player);
    void OnTech(int team, int tech);

    bool IsSpotter(int unit);
    enum Support { None, Balloon, Drone };
    Support SiegeSupport(const CvUnit& siege);
    bool IsCanal(const CvPlot& plot);
    bool AllowsBuild(const CvPlot& plot, int player, int build);
}
