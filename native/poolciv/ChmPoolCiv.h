#pragma once
#include "../effects/CHMEffects.h"
class CvUnit;
namespace ChmPoolCiv
{
    enum Card { Library=261, Anglers=262, Vienna=462, Brazilwood=463, Chateau=464, Delivery=465,
        Woods=466, Polder=467, Fleet=468, Feitoria=469, Rivers=470, Nobel=471,
        Kasbah=661, Letters=662, Republic=663 };
    bool Implemented(int card);
    bool Eligible(const CvPlayer& player,int card);
    bool Has(int player,int card);
    void AfterRevoke(CvPlayer& player,int card);
    void Pick(CvPlayer& player,ChmEffects::Owned& item);
    int PlotYield(const CvPlot& plot,int player,int feature,int improvement,int yield);
    int CityYield(const CvCity& city,int yield);
    void Building(CvCity& city,int type);
    bool Purchase(CvUnit& unit);
    int TrainingCost(const CvCity& city,int unit,int normal);
    int PuppetPrice(const CvCity& city,int gold);
    bool MerchantFounder(const CvUnit& unit);
    void Puppet(CvPlayer& p,CvCity& city);
    bool EarlierBuild(const CvPlayer& player,int build);
    bool LuxurySite(const CvPlot& plot,int player,int build);
    bool BoatStation(const CvUnit& unit,int build);
    void FinishedImprovement(CvPlot& plot,int builder,int improvement);
    void RefreshStation(CvPlot& plot);
    void StationCopies(const CvPlayer& p,std::vector<int>& quantities);
    int WorkRate(const CvUnit& unit,int build,int rate);
    int CaptureChance(const CvUnit& unit,int chance);
    int RiverProduction(const CvCity& city);
    int FriendshipCount(const CvPlayer& player,int friends);
    int FriendshipModifier(const CvPlayer& p,int percent);
    void Snapshot();
    void ReadSnapshots(ChmEffects::State& state,FDataStream& stream);
    void WriteSnapshots(const ChmEffects::State& state,FDataStream& stream);
    int FriendshipYield100(const CvCity& city,int yield);
}
