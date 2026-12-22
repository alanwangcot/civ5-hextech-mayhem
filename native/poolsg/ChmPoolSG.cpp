#include "CvGameCoreDLLPCH.h"
#include "Internal.h"
#include "../ChmEngine.h"
#include "../specials/CHMSpecials.h"
#include "../prismatic/CHMPrismatic.h"
namespace ChmPoolSG
{
    bool Implemented(int k) {
        return (k>=Table && k<=Apostles) || (k>=Atlas && k<=Hazmat) || k==MovingMountains ||
            (k>=Buy && k<=LendLease && k!=RemovedBaton && k!=RemovedDelivery && k!=RemovedRadar && k!=RemovedCurator);
    }
    bool Eligible(const CvPlayer& p,int k) {
        int it;
        if(k==SmallCity) {
            int count=0;
            for(const CvCity* c=p.firstCity(&it);c;c=p.nextCity(&it))
                if(c->getPopulation()<3 && ++count>=2) return true;
            return false;
        }
        if(k==Brief) {
            if(GC.getGame().isOption(GAMEOPTION_NO_ESPIONAGE)) return false;
            CvPlayerEspionage* spies=p.GetEspionage();
            for(uint i=0;i<spies->m_aSpyList.size();++i)
                if(spies->m_aSpyList[i].m_eSpyState!=SPY_STATE_DEAD) return true;
            return false;
        }
        if(k==Apostles) return !GC.getGame().isOption(GAMEOPTION_NO_RELIGION) && p.GetReligions()->HasCreatedPantheon();
        if(k==Heresy) {
            if(GC.getGame().isOption(GAMEOPTION_NO_RELIGION)) return false;
            CvPlayer& owner=GET_PLAYER(p.GetID());
            for(CvCity* c=owner.firstCity(&it);c;c=owner.nextCity(&it)) {
                ReligionTypes rel=c->GetCityReligions()->GetReligiousMajority();
                if(rel<=RELIGION_PANTHEON || !c->IsCanPurchase(false,true,(UnitTypes)type("UNIT_INQUISITOR"),NO_BUILDING,NO_PROJECT,YIELD_FAITH)) continue;
                int other;
                for(CvCity* target=owner.firstCity(&other);target;target=owner.nextCity(&other))
                    if(target->GetCityReligions()->GetFollowersOtherReligions(rel)>0) return true;
            }
            return false;
        }
        return Implemented(k) && (k!=Delegates || !GC.getGame().isGameMultiPlayer()) &&
        ((k!=Spy && k!=Informant) || !GC.getGame().isOption(GAMEOPTION_NO_ESPIONAGE)) && (k!=Tourist || wonderSite(p));
    }
    bool Has(int p,int k) {return held(p,k)!=NULL;}
    bool CapitalPrerequisite(const CvCity& c,int b){return ChmSpecials::PyramidPrerequisite(c,b);}
    bool CapitalAllowsLocal(const CvCity& city,int building,int prerequisite) {
        if(!Has(city.getOwner(),National))return false;
        CvBuildingEntry* wonder=GC.getBuildingInfo((BuildingTypes)building);
        int cls=GC.getBuildingInfo((BuildingTypes)prerequisite)->GetBuildingClassType();
        if(!isNationalWonderClass(wonder->GetBuildingClassInfo()) || wonder->GetPrereqNumOfBuildingClass(cls)!=-1)return false;
        CvCity* cap=GET_PLAYER(city.getOwner()).getCapitalCity();
        return cap && (cap->GetCityBuildings()->GetNumBuilding((BuildingTypes)prerequisite)>0 || CapitalPrerequisite(*cap,prerequisite));
    }
    static bool civilianSight(const CvUnit& u){return u.getUnitClassType()==type("UNITCLASS_WORKER") || u.getUnitClassType()==type("UNITCLASS_SETTLER");}
    void Spawned(CvUnit& u){if(Has(u.getOwner(),Eyes) && civilianSight(u))u.changeExtraVisibilityRange(1);JointGreat(u);}
    void WorkersChanged(CvCity& c){
        if(!Has(c.getOwner(),OneTile) && !Has(c.getOwner(),Swap))return;
        for(int i=1;i<NUM_CITY_PLOTS;++i){CvPlot* pl=c.GetCityCitizens()->GetCityPlotFromIndex(i);if(pl)pl->updateYield();}
    }
    int RoadCost100(const CvPlayer& p,int base) {
        const bool all=Has(p.GetID(),RoadBuild);
        if(!all && !ChmPrismatic::Has(p.GetID(),ChmPrismatic::Alpine))return 100*base;
        // G94 waives the upkeep of every Road and Railroad you pay for. Other improvement upkeep remains.
        int total=0;
        for(int i=0;i<GC.getMap().numPlots();++i){const CvPlot* pl=GC.getMap().plotByIndexUnchecked(i);
            if(pl->getRouteType()==NO_ROUTE || pl->isCity() || !pl->MustPayMaintenanceHere(p.GetID()))continue;
            if(pl->getOwner()!=p.GetID() && (pl->isOwned() || pl->GetPlayerResponsibleForRoute()!=p.GetID()))continue;
            if(all || pl->isHills()) total+=GC.getRouteInfo(pl->getRouteType())->GetGoldMaintenance();
        }
        const int rebate=total*(all?100:50)*(100+p.GetRouteGoldMaintenanceMod())/100*p.getHandicapInfo().getRouteCostPercent()/100;
        return std::max(0,100*base-rebate);
    }
    void SpyArrived(CvPlayer& p){
        Owned* s=held(p.GetID(),Spy);if(!s || !s->charges)return;
        CvPlayerEspionage* esp=p.GetEspionage();int best=-1;
        for(uint i=0;i<esp->m_aSpyList.size();++i){const CvEspionageSpy& sp=esp->m_aSpyList[i];
            if(sp.m_eSpyState==SPY_STATE_DEAD)continue;
            if(best<0 || sp.m_eRank<esp->m_aSpyList[best].m_eRank)best=i;}
        if(best>=0){s->charges=0;esp->LevelUpSpy(best);}
    }
    // BNW adds a civilization's extra Spies, such as England's, with its first Spy and skips them once it has one.
    static void GrantSpy(CvPlayer& p){
        CvPlayerEspionage* esp=p.GetEspionage();
        if(esp->GetNumSpies()==0)for(int i=0;i<p.GetPlayerTraits()->GetExtraSpies();++i)esp->CreateSpy();
        esp->CreateSpy();
    }
    void Revoke(CvPlayer& p,Owned& s) {
        int it;
        if(s.card==Payroll)p.changeBaseFreeUnits(-2);
        if(s.card==Watch)for(int i=0;i<GC.getMap().numPlots();++i){CvPlot* pl=GC.getMap().plotByIndexUnchecked(i);if(pl->getOwner()==p.GetID())TileSight(*pl,p.GetID(),false);}
        if(s.card==Eyes)for(CvUnit* u=p.firstUnit(&it);u;u=p.nextUnit(&it))if(civilianSight(*u))u->changeExtraVisibilityRange(-1);
        if(s.card==PalaceScientist){BuildingTypes b=(BuildingTypes)type("BUILDING_CHM_PALACE_SCIENCE");
            for(CvCity* c=p.firstCity(&it);c;c=p.nextCity(&it))if(c->GetCityBuildings()->GetNumFreeBuilding(b))c->GetCityBuildings()->SetNumFreeBuilding(b,0);}
        if(s.card==Swap){std::vector<int> old=s.usedTargets;s.usedTargets.clear();for(size_t i=0;i<old.size();++i)GC.getMap().plotByIndexUnchecked(old[i])->updateYield();}
        if(s.card==FirstPromote){std::vector<int> old=s.usedTargets;s.usedTargets.clear();for(size_t i=0;i<old.size();++i){
            CvUnit* u=p.getUnit(old[i]);if(u)u->testPromotionReady();}}
    }
    bool strategic(const CvPlayer& p) {
        for(int i=0;i<GC.getNumResourceInfos();++i) if(GC.getResourceInfo((ResourceTypes)i)->getResourceUsage()==RESOURCEUSAGE_STRATEGIC &&
            p.getNumResourceTotal((ResourceTypes)i)>0) return true;
        return false;
    }
    int branches(const CvPlayer& p) {
        int n=0;
        for(int i=0;i<GC.getNumPolicyBranchInfos();++i) if(!GC.getPolicyBranchInfo((PolicyBranchTypes)i)->IsPurchaseByLevel() &&
            p.GetPlayerPolicies()->IsPolicyBranchUnlocked((PolicyBranchTypes)i)) ++n;
        return n;
    }
    // The city acquired last is the newest. On the same turn the later city has the higher ID.
    bool newer(const CvCity* c,const CvCity* other) {
        return c->getGameTurnAcquired()>other->getGameTurnAcquired() ||
               (c->getGameTurnAcquired()==other->getGameTurnAcquired() && c->GetID()>other->GetID());
    }
    CvCity* newest(CvPlayer& p) {
        CvCity* best=NULL;int it;
        for(CvCity* c=p.firstCity(&it);c;c=p.nextCity(&it))if(!best || newer(c,best))best=c;
        return best;
    }
    void Pick(CvPlayer& p,Owned& s,int) {
        int gold=0,culture=0,research=0,it;
        switch(s.card) {
        case Lunch:case SmallCity:case Pantry:case Quiet:case Fallow:case Boundary:
        case Siege:case Empty:case Roads:s.charges=1;break;
        case PalaceFocus:s.aux=p.GetCurrentEra()+1;break;
        case Payroll:gold=20;p.changeBaseFreeUnits(2);break;
        case Stamps:case Supply:gold=15;break;
        case Salvage:gold=50;break;
        case Eyes:
            for(CvUnit* u=p.firstUnit(&it);u;u=p.nextUnit(&it))
                if(u->getUnitClassType()==type("UNITCLASS_WORKER") || u->getUnitClassType()==type("UNITCLASS_SETTLER"))u->changeExtraVisibilityRange(1);
            gold=12;break;
        case Watch:
            for(int i=0;i<GC.getMap().numPlots();++i) {
                CvPlot* pl=GC.getMap().plotByIndexUnchecked(i);
                if(pl->getOwner()==p.GetID()) TileSight(*pl,p.GetID(),true);
            }
            break;
        case Medic:s.charges=2;break;
        case Collection:case News:case Export:culture=10;break;
        case Jobs:gold=12;break;
        case Open:culture=15;break;
        case Postcards:research=10;updateContacts(p);break;
        case Haul:case Upgrade:culture=20;break;
        case Lessons:research=12;break;
        case Parade:p.ChangeGoldenAgeProgressMeter(amount(15));break;
        case Sale:case Insurance:gold=50;break;
        case Inventory:{
            int food=0;
            for(CvCity* c=p.firstCity(&it);c;c=p.nextCity(&it))food+=c->getFood();
            cash(p,std::min(amount(120),std::max(amount(75),food/2)));break;}
        case Issues:p.changeJONSCulture(std::max(amount(24),branches(p)*amount(12)));break;
        case Shelter:for(CvCity* c=p.firstCity(&it);c;c=p.nextCity(&it))c->changeDamage(-10);break;
        case Medals:{
            int level=0;for(CvUnit* u=p.firstUnit(&it);u;u=p.nextUnit(&it))if(isMilitary(*u))level=std::max(level,u->getLevel());
            p.changeJONSCulture(std::max(amount(36),std::min(amount(108),amount(18)*level)));break;}
        case Archive:{
            int n=0;for(CvCity* c=p.firstCity(&it);c;c=p.nextCity(&it))for(int b=0;b<GC.getNumBuildingInfos();++b) {
                CvBuildingEntry* e=GC.getBuildingInfo((BuildingTypes)b);
                if(e && isNationalWonderClass(e->GetBuildingClassInfo()))n+=c->GetCityBuildings()->GetNumBuilding((BuildingTypes)b);
            }
            science(p,std::max(amount(25),std::min(amount(100),n*amount(18))));s.charges=1;break;}
        case Studies:research=15;break;
        case Brief:research=60;break;
        case Masters:case Spy:s.charges=1;break;
        case Swap:case MovingMountains:s.charges=3;break;
        case Meet:updateContacts(p);break;
        case Writings:case PeaceTreaty:culture=30;break;
        case Chop:ChmEffects::QueueClass(p,"UNITCLASS_WORKER");break;
        case Informant:GrantSpy(p);break;
        case Atlas:atlasPicked(p);break;
        }
        if(gold)cash(p,amount(gold));
        if(s.card==Swap || s.card==Masters)s.lastTurn=p.GetCurrentEra();
        if(s.card==Spy)SpyArrived(p);
        if(culture)p.changeJONSCulture(amount(culture));
        if(research)science(p,amount(research));
        p.updateYield();
    }
    void OnCapital(CvPlayer& p) {
        CvCity* cap=p.getCapitalCity();if(!cap)return;
        const int food[]={Lunch,Pantry,Quiet,Fallow};const int foods[]={15,20,12,10};
        for(int i=0;i<4;++i){Owned* s=held(p.GetID(),food[i]);if(s && s->charges){s->charges=0;cap->changeFood(amount(foods[i]));}}
        const int production[]={Siege,Empty,Roads};const int values[]={18,15,10};
        for(int i=0;i<3;++i){Owned* s=held(p.GetID(),production[i]);if(s && s->charges){s->charges=0;ChmCities::GrantProduction(*cap,amount(values[i]));}}
        // S75: up to 3 cities below 3 Population each gain 1, smallest first, then newest.
        Owned* s=held(p.GetID(),SmallCity);if(s && s->charges){s->charges=0;std::vector<CvCity*> grown;
            for(int n=0;n<3;++n){CvCity* best=NULL;int it;
                for(CvCity* c=p.firstCity(&it);c;c=p.nextCity(&it)){
                    if(c->getPopulation()>=3 || std::find(grown.begin(),grown.end(),c)!=grown.end())continue;
                    if(!best || c->getPopulation()<best->getPopulation() || (c->getPopulation()==best->getPopulation() && newer(c,best)))best=c;}
                if(!best)break;grown.push_back(best);}
            for(size_t i=0;i<grown.size();++i)grown[i]->changePopulation(1);}
        s=held(p.GetID(),Boundary);if(s && s->charges){s->charges=0;cap->ChangeJONSCultureStored(amount(10));}
        for(int i=0;i<MAX_MAJOR_CIVS;++i){
            Owned* d=held(i,Meet);if(!d)continue;
            std::map<int,int>::iterator credit=d->cityCredits.find(-1-(int)p.GetID());
            if(credit!=d->cityCredits.end()){cap->ChangeJONSCultureStored(credit->second);d->cityCredits.erase(credit);}
        }
        if(held(p.GetID(),PalaceScientist)){
            int it;BuildingTypes b=(BuildingTypes)type("BUILDING_CHM_PALACE_SCIENCE");
            for(CvCity* c=p.firstCity(&it);c;c=p.nextCity(&it)){
                if(c->GetCityBuildings()->GetNumFreeBuilding(b)!=(c==cap?1:0))c->GetCityBuildings()->SetNumFreeBuilding(b,c==cap?1:0);
            }
        }
    }
    void OnTurn(CvPlayer& p) {
        const int id=p.GetID();int it;
        BeginHealing(p);
        Owned* shield=held(id,Shield);if(shield)shield->usedTargets.clear();
        Owned* combo=held(id,Assist);if(combo)combo->usedTargets.clear();
        Owned* plane=held(id,Rebase);if(plane)plane->cityCredits.clear();
        if(Has(id,Parade) || Has(id,Bags)){
            int g=0;
            for(CvCity* c=p.firstCity(&it);c;c=p.nextCity(&it)) {
                if(c->GetGarrisonedUnit())++g;
                UnitTypes t=c->getProductionUnit();
                if(Has(id,Bags) && t!=NO_UNIT && (GC.getUnitInfo(t)->GetCombat()>0 || GC.getUnitInfo(t)->GetRangedCombat()>0))c->changeDamage(-5);
            }
            if(Has(id,Parade))p.ChangeGoldenAgeProgressMeter(std::min(6,g*2));
        }
        if(Has(id,Aid)){
            // Count wounded neighbours before anyone heals, so the order of units does not matter.
            std::vector<std::pair<CvUnit*,int> > heal;
            for(CvUnit* u=p.firstUnit(&it);u;u=p.nextUnit(&it)) if(landArmy(*u) && u->getDamage()>0) {
                int buddies=0;
                for(int d=0;d<6;++d){CvPlot* pl=plotDirection(u->getX(),u->getY(),(DirectionTypes)d);if(!pl)continue;
                    for(int n=0;n<pl->getNumUnits();++n){CvUnit* v=pl->getUnitByIndex(n);if(v->getOwner()==p.GetID() && landArmy(*v) && v->getDamage()>0)++buddies;}}
                if(buddies)heal.push_back(std::make_pair(u,buddies));
            }
            for(size_t i=0;i<heal.size();++i)heal[i].first->changeDamage(-5*heal[i].second);
        }
        Owned* s;
        for(int i=0;i<2;++i){s=held(id,i?Masters:Swap);if(s && s->lastTurn!=(int)p.GetCurrentEra()){
            s->lastTurn=(int)p.GetCurrentEra();s->charges=i?1:3;}}
        // Permanent terrain changes are never delegated by a human seat.
        int from,to;
        if(Remaining(p,MovingMountains)>0 && GC.getGame().GetChmEngine().isComputerSeat(id) &&
           MountainPlan(p,from,to))Use(p,MovingMountains,from,to);
        if(GC.getGame().GetChmEngine().delegatesCardActions(id))AutoUse(p);
    }
}
