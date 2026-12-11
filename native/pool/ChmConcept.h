#pragma once
#include "../effects/CHMEffects.h"
class CvUnit;
class CvHandicapInfo;
namespace ChmConcept {
    bool Implemented(int);
    bool Has(int player,int card);
    bool Eligible(const CvPlayer&,int);
    void Pick(CvPlayer&,ChmEffects::Owned&);
    void Revoke(CvPlayer&,int);
    void OnCapital(CvPlayer&);
    void OnTurn(CvPlayer&);
    bool CanUse(CvPlayer&,const ChmEffects::Owned&,int target,int option);
    bool Use(CvPlayer&,ChmEffects::Owned&,int target,int option);
    int Quote(CvPlayer&,int minor);
    CvHandicapInfo& AIHandicap(int player);
    bool Window(int player,int card,int extra=0);
    bool DeityBonus(int player);
    bool WarProduction(int player);
    bool Shield(const CvUnit&);
    // Iron Curtain: whether a protected civilian keeps mover, an enemy, off this tile.
    bool Shelters(const CvPlot&,const CvUnit& mover);
    // Iron Curtain: units marked for the next activation, and units protected now.
    void IronCurtain(int player,std::vector<int>& marked,std::vector<int>& shielded);
    bool Duel(int player,int attacker);
    int DuelCooldown(const ChmEffects::Owned&);
    int Detail(int player,int card,int field);
    bool Fog(const CvPlot&,int team);
    bool BlocksSpy(const CvCity&,int player);
    bool FaithBuy(const CvCity&,int unit,int building);
    std::map<int,int> WonderRaces(CvPlayer&);
    void RefreshFog(const CvPlot*);
    int Factory(const CvCity&);
    void Upgrade(const CvUnit&,const CvUnit&);
}
