// This fixture exercises the original 91 card IDs. Expansion behavior uses
// the production BNW SDK and the separate expansion and prismatic suites.
#include "CvGameCoreDLLPCH.h"
#include "../../native/expansion/ChmSilverGold.h"
#include "../../native/prismatic/CHMPrismatic.h"
#include "../../native/atlantis/Atlantis.h"

int mealNotifications=0, mealNotifiedGold=0, scientistNotifications=0;
std::vector<std::vector<int> > unitNotifications;
void ChmEffects::ReportReward(const CvPlayer& player,int card,RewardKind kind,int amount,int unit) {
    if (kind==RewardUnit && amount>0) unitNotifications.push_back({player.GetID(),card,amount,unit});
    if (card==66 && kind==RewardUnit) scientistNotifications+=amount;
    if (card==21 && kind==RewardGold) {
        ++mealNotifications;
        mealNotifiedGold+=amount;
    }
}

std::vector<std::pair<int,int> > reportedUnits;
void ChmEffects::ReportUnit(const CvUnit& unit,int card) {reportedUnits.push_back(std::make_pair(card,unit.GetID()));}

// The fixture's fixed roll stands in for each holder's own CHM stream.
int ChmEffects::Random(int,int exclusive,const char* label) {
    return GC.getGame().getJonRandNum(exclusive,label);
}

// Moving units between walking and embarked uses the production BNW SDK.
void ChmAtlantis::Refresh(CvPlayer&) {}

namespace ChmSilverGold {
    int PalaceYield(const CvCity&,int) {return 0;}
    bool FreePromotion(CvUnit&,bool) {return false;}
    int PlotYield(const CvPlot&,int,int,int,int) { return 0; }
    bool Implemented(int) { return false; }
    int ForestSight(const CvUnit&) {return 0;}
    int RangedDamage(const CvUnit*,int damage,ChmCombat::Rows*) {return damage;}
    bool BuildingPrerequisite(const CvCity&,int) { return false; }
    void OnCapital(CvPlayer&) {}
    void OnTurn(CvPlayer&) {}
    void Pick(CvPlayer&,ChmEffects::Owned&,int) { assert(false); }
}
namespace ChmPrismatic {
    int PalaceYield(const CvCity&,int) {return 0;}
    int PlotYield(const CvPlot&,int,int,int,int) { return 0; }
    bool Implemented(int) { return false; }
    void Refresh(CvPlayer&) {}
    void RefreshMasterwork(CvCity*) {}
    void Pick(CvPlayer&,ChmEffects::Owned&) { assert(false); }
    bool CanUse(CvPlayer&,const ChmEffects::Owned&,int,int) { assert(false);return false; }
    bool Use(CvPlayer&,ChmEffects::Owned&,int,int) { assert(false);return false; }
}
namespace ChmVoyage {
    void Pick(CvPlayer&,ChmEffects::Owned&) {assert(false);}
    void Turn(CvPlayer&) {}
    int Remaining(CvPlayer&,const ChmEffects::Owned&) {return 0;}
    int SpecialistUnit(CvPlayer&,int) {return NO_UNIT;}
    int Price(CvPlayer&,int,int) {return 0;}
    bool CanUse(CvPlayer&,const ChmEffects::Owned&,int,int) {return false;}
    bool Use(CvPlayer&,ChmEffects::Owned&,int,int) {return false;}
}
namespace ChmEngineering {
    bool TradePort(const CvCity& city, int, bool) {return city.isCoastal();}
    bool Implemented(int) {return false;}
    void Pick(CvPlayer&,ChmEffects::Owned&) {assert(false);}
    void Turn(CvPlayer&) {}
    void OnTech(int,int) {}
}
namespace ChmRelations {
    bool Implemented(int) {return false;}
    void Pick(CvPlayer&,ChmEffects::Owned&) {assert(false);}
    void Turn(CvPlayer&) {}
}
namespace ChmHeritage {
    bool Implemented(int) {return false;}
    void Pick(CvPlayer&,ChmEffects::Owned&) {assert(false);}
    void Turn(CvPlayer&) {}
    void Tech(int,int) {}
}
namespace ChmPoolCiv {
    bool Implemented(int) {return false;}
    void Pick(CvPlayer&,ChmEffects::Owned&) {assert(false);}
    int PlotYield(const CvPlot&,int,int,int,int) {return 0;}
}
namespace ChmPoolP {
    bool Implemented(int) {return false;}
    void Pick(CvPlayer&,ChmEffects::Owned&) {assert(false);}
#if !__has_include("PoolCombatRules.inc")
    int PalaceYield(const CvCity&,int) {return 0;}
    int plotYield(const CvPlot&,int,int,int,bool) {return 0;}
#endif
}
namespace ChmPoolSG {
    int PalaceYield(const CvCity&,int) {return 0;}
    bool Implemented(int) {return false;}
    void Pick(CvPlayer&,ChmEffects::Owned&,int) {assert(false);}
    void OnCapital(CvPlayer&) {}
    void OnTurn(CvPlayer&) {}
    int Remaining(CvPlayer&,int) {return 0;}
    bool CanUse(CvPlayer&,int,int,int) {return false;}
    bool Use(CvPlayer&,int,int,int) {return false;}
    int FinalDamage(const CvUnit*,const CvUnit*,int damage,bool,ChmCombat::Rows*,ChmCombat::Rows*) {return damage;}
    bool FreePromotion(CvUnit&,bool) {return false;}
}
namespace ChmConcept {
    void Upgrade(const CvUnit&,const CvUnit&) {}
    bool Implemented(int) {return false;}
    bool Has(int,int) {return false;}
    void Pick(CvPlayer&,ChmEffects::Owned&) {assert(false);}
    void OnCapital(CvPlayer&) {}
    void OnTurn(CvPlayer&) {}
    int Quote(CvPlayer&,int) {return 0;}
    bool Use(CvPlayer&,ChmEffects::Owned&,int,int) {return false;}
    bool CanUse(CvPlayer&,const ChmEffects::Owned&,int,int) {return false;}
    int DuelCooldown(const ChmEffects::Owned&) {return 0;}
}
