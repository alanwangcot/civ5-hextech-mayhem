#pragma once
#include "ChmPoolSG.h"
#include "../expansion/SilverGoldInternal.h"
#include "../effects/CHMCities.h"
#include "CvCityCitizens.h"
#include "CvPolicyClasses.h"
#include "CvEspionageClasses.h"
#include "CvTypes.h"
#include "CvInternalGameCoreUtils.h"
namespace ChmPoolSG
{
    typedef ChmEffects::Owned Owned;
    using ChmSilverGold::type;
    using ChmSilverGold::held;
    using ChmSilverGold::landArmy;
    using ChmSilverGold::isMilitary;
    using ChmSilverGold::hasBuilding;
    using ChmSilverGold::distance;
    using ChmSilverGold::seen;
    enum Card { Table=270,Lunch,Letters,Payroll,Stamps,SmallCity,Flat,Pantry,Bags,Watch,
        Gate,Medic,Escape,Salvage,Aim,Aid,Supply,Eyes,Collection,Ribbon,CatchUp,Shop,Jobs,
        Mentor,News,Banquet,Haul,Open,Postcards,Quiet,Fallow,Export,Lessons,Parade,Boundary,
        Sale,Siege,Inventory,Issues,Shelter,Medals,Home,Insurance,Lumber,Upgrade,Archive,
        Studies,Empty,Brief,Roads,Welcome,Apostles,Atlas=323,River,Privateer,Heresy,Hazmat,
        Buy=479,UniqueOrder,LandDeal,Withdraw,Rest,Worker,Footnote,Swap,RemovedBaton,Underdog,
        Assist,Shield,PromotionHeal,CityHeal,Swords,RoadBuild,PalaceFocus,DraftGold,NewCity,
        Relocate,National,PalaceScientist,OneTile,Child,FirstPromote,Defense,Bombard,
        FourthRing,RemovedDelivery,SaveGold,RemovedRadar,Masters,Meet,Unarmed,Library,
        LocalDelivery,Exchange,Spy,Writings,RemovedCurator,Rebase,SiegeLock,Isolate,
        Rebuild,Joint,Avoid,Seats,Delegates,PeaceTreaty,Office,Chop,Informant,
        Tourist,Corvee,Bloomer,Festival,Toll,Exodus,LendLease,MovingMountains=559 };
    inline int amount(int quick) {return ChmEffects::SpeedAmount(quick);}
    inline int now() {return GC.getGame().getElapsedGameTurns();}
    inline bool first(Owned& s,int key) {
        if(seen(s.usedTargets,key)) return false;
        s.usedTargets.push_back(key);return true;
    }
    inline void cash(CvPlayer& p,int n) {p.GetTreasury()->ChangeGold(n);}
    inline void science(CvPlayer& p,int n) {
        TechTypes t=p.GetPlayerTechs()->GetCurrentResearch();
        if(t==NO_TECH)p.changeOverflowResearch(n);
        else GET_TEAM(p.getTeam()).GetTeamTechs()->ChangeResearchProgress(t,n,p.GetID());
    }
    inline bool organic(const CvCity& c,int b) {
        CvBuildingEntry* e=GC.getBuildingInfo((BuildingTypes)b);
        return e && !isLimitedWonderClass(*GC.getBuildingClassInfo((BuildingClassTypes)e->GetBuildingClassType()));
    }
    inline bool cityFirst(Owned& s,const CvCity& c) {
        int& epoch=s.cityCredits[c.plot()->GetPlotIndex()];
        if(epoch==c.getGameTurnFounded()+1)return false;
        epoch=c.getGameTurnFounded()+1;return true;
    }
    int branches(const CvPlayer& p);
    bool strategic(const CvPlayer& p);
    bool newer(const CvCity* c,const CvCity* other);
    CvCity* newest(CvPlayer& p);
    void updateContacts(CvPlayer& p);
    void AutoUse(CvPlayer& p);
    bool wonderSite(const CvPlayer& p);
    void atlasPicked(const CvPlayer& p);
}
