#pragma once

class CvPlayer;
class CvPlot;
class CvCity;

namespace ChmAtlantis
{
    enum { Card = 741 };
    bool Has(const CvPlayer& player);
    bool CanFound(const CvPlot& plot, const CvPlayer* player);
    bool IsSettler(int unitClass);
    bool IsWorkBoat(int unit);
    bool IsPlatformBuild(int build);
    bool CanBuildPlatform(const CvPlot& plot, const CvPlayer& player);
    int WaterYield(const CvPlot& plot, int owner, const CvCity* city, int yield);
    // The holder's land units walk on the holder's own water tiles without embarking.
    bool Walks(const CvPlot& plot, int player);
    // After a tile's walkability changes, its land units walk or embark in place.
    void RefreshUnits(CvPlot& plot);
    void Refresh(CvPlayer& player);
}
