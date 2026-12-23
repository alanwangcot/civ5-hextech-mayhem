#pragma once
#include "../effects/CHMEffects.h"

namespace ChmVoyage {
    enum Card { DruidicLore=332, Voyage=744, Fathers, Radius, Patronage, LongCount, Corps=752 };
    inline bool Implemented(int card) {
        return card==DruidicLore || (card>=Voyage && card<=LongCount) || card==Corps;
    }
    int FormationBonus(const CvUnit&);
    int PromotionCombatPercent(const CvUnit&);
    inline int BaseStrength100(const CvUnit& unit,int base) {
        return base*(100+FormationBonus(unit));
    }
    inline int ModifiedStrength(int base100,int modifier) {
        return (base100*(100+modifier)+50)/100;
    }
    bool Eligible(CvPlayer&,int card);
    void Pick(CvPlayer&,ChmEffects::Owned&);
    void Founded(CvCity&);
    void EndTurn(CvPlayer&);
    void Turn(CvPlayer&);
    int CenterYield(const CvCity&,int yield);
    int CityModifier(const CvCity&,int yield);
    int unitProduction(const CvCity&,int unit);
    int Baktun(int year);
    int Date(int player,int index);
    int Remaining(CvPlayer&,const ChmEffects::Owned&);
    int SpecialistUnit(CvPlayer&,int option);
    int Price(CvPlayer&,int city,int option);
    bool CanUse(CvPlayer&,const ChmEffects::Owned&,int target,int option);
    bool Use(CvPlayer&,ChmEffects::Owned&,int target,int option);
}
