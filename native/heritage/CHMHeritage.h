#pragma once
#include "../effects/CHMEffects.h"

namespace ChmHeritage
{
    enum Card { Impi=133, Bolts=175, Stele=333, Bowman=546, Nau=548, Hanse=549, Elephant=749, LegacyImpi=750, Greece=751 };

    bool Implemented(int card);
    bool Eligible(CvPlayer& player,int card);
    void Pick(CvPlayer& player,ChmEffects::Owned& item);
    void AfterRevoke(CvPlayer& player,int card);
    void RestoreReplacements(std::vector<ChmEffects::Grant>& grants);
    void Turn(CvPlayer& player);
    void Tech(int team,int tech);

    int ReplaceUnit(const CvPlayer& player,int unit);
    bool AdditionalUnit(const CvPlayer& player,int unit);
    int ReplaceBuilding(const CvPlayer& player,int building);
    int Flanking(const CvUnit& unit);
}
