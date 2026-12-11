#include "CvGameCoreDLLPCH.h"
#include "ChmConcept.h"
#include "../prismatic/CHMPrismatic.h"
#include "../expansion/SilverGoldInternal.h"
#include "../effects/CHMCities.h"
#include "../ChmEngine.h"
#include "CvPlayerAI.h"
#include "CvCity.h"
#include "CvPlot.h"
#include "CvUnit.h"
#include "CvGameCoreUtils.h"
#include "CvBuildingClasses.h"
#include "CvReligionClasses.h"
#include "CvMinorCivAI.h"
#include "CvTechClasses.h"
#include "CvTreasury.h"
#include "CvEspionageClasses.h"
#include "CvInfos.h"
#include <algorithm>

namespace ChmConcept {
using ChmEffects::Owned;
static int type(const char* s) {return GC.getInfoTypeForString(s);}
static int turn() {return GC.getGame().getElapsedGameTurns();}
static Owned* held(int p,int c) {return GC.getGame().GetChmEffects().Find(p,c);}
static bool contains(const std::vector<int>& v,int id) {return std::find(v.begin(),v.end(),id)!=v.end();}
bool Has(int p,int c) {return held(p,c)!=NULL;}
bool Implemented(int c) {return (c>=263 && c<=269) || (c>=472 && c<=478) || (c>=664 && c<=671);}
CvHandicapInfo& AIHandicap(int p) {
    return DeityBonus(p) ? *GC.getHandicapInfo((HandicapTypes)type("HANDICAP_DEITY")) : GC.getGame().getHandicapInfo();
}
bool Window(int p,int card,int extra) {
    Owned* item=held(p,card);
    return item && item->lastTurn>=0 && turn()>item->lastTurn && turn()<=item->lastTurn+item->aux+extra;
}
// S66: the Deity AI bonuses last while the AI plays and for as many turns after control returns.
bool DeityBonus(int p) {
    Owned* item=held(p,266);
    return item && Window(p,266,item->aux);
}
// G73: the Production bonuses outlast the income penalty by 10 Quick turns, at +25% instead of +50%.
bool WarProduction(int p) {return Window(p,473,ChmEffects::SpeedAmount(10));}
bool Shield(const CvUnit& u) {
    Owned* item=held(u.getOwner(),664);
    return item && item->lastTurn>=0 && turn()<item->lastTurn+3 && contains(item->usedTargets,u.GetID());
}
// P64: outside cities a protected civilian holds its tile against enemies. A unit guarding it can
// still be fought; once no living enemy combat unit is left there, entering would be a capture.
bool Shelters(const CvPlot& plot,const CvUnit& mover) {
    if(plot.isCity()) return false;
    bool sheltered=false;
    for(int i=0;i<plot.getNumUnits();++i) {
        const CvUnit* u=plot.getUnitByIndex(i);
        if(!u || u->isDelayedDeath() || !GET_TEAM(mover.getTeam()).isAtWar(u->getTeam())) continue;
        if(u->IsCombatUnit()) return false;
        sheltered=sheltered || Shield(*u);
    }
    return sheltered;
}
void IronCurtain(int player,std::vector<int>& marked,std::vector<int>& shielded) {
    Owned* item=held(player,664);
    if(!item) return;
    for(std::map<int,int>::const_iterator it=item->cityCredits.begin();it!=item->cityCredits.end();++it) marked.push_back(it->first);
    if(item->lastTurn>=0 && turn()<item->lastTurn+3) shielded=item->usedTargets;
}
// G77: the protection lasts 5 Quick turns. The ability is ready again 20 Quick turns after it ends.
static int duelTurns() {return ChmEffects::SpeedAmount(5);}
int DuelCooldown(const Owned& item) {
    return item.lastTurn<0 ? 0 : std::max(0,item.lastTurn+duelTurns()+ChmEffects::SpeedAmount(20)-turn());
}
bool Duel(int p,int attacker) {
    Owned* item=held(p,477);
    return item && item->target>=0 && item->lastTurn>=0 && item->target!=attacker && turn()<item->lastTurn+duelTurns() &&
           GET_PLAYER((PlayerTypes)item->target).isAlive();
}
int Detail(int player,int card,int field) {
    Owned* item=held(player,card);
    return item && card==477 && field==0 ? DuelCooldown(*item) : -1;
}
bool Fog(const CvPlot& plot,int team) {
    if(!plot.isCity() || team<0 || plot.getTeam()==team || !Has(plot.getOwner(),474)) return false;
    if(!plot.getPlotCity()->isCapital() || GET_TEAM((TeamTypes)team).HasEmbassyAtTeam(plot.getTeam())) return false;
    for(int d=0;d<NUM_DIRECTION_TYPES;++d) {
        CvPlot* tile=plotDirection(plot.getX(),plot.getY(),(DirectionTypes)d);
        if(!tile) continue;
        for(int i=0;i<tile->getNumUnits();++i) if(tile->getUnitByIndex(i)->getTeam()==team) return false;
    }
    return true;
}
// G74: no foreign spy or diplomat may enter the holder's capital.
bool BlocksSpy(const CvCity& city,int player) {
    return city.getOwner()!=player && city.isCapital() && Has(city.getOwner(),474);
}
static void expelSpies(CvPlayer& p) {
    CvCity* capital=p.getCapitalCity();
    if(!capital) return;
    for(int i=0;i<MAX_MAJOR_CIVS;++i) {
        CvPlayer& other=GET_PLAYER((PlayerTypes)i);
        if(i==p.GetID() || !other.isAlive() || !other.GetEspionage()) continue;
        const int spy=other.GetEspionage()->GetSpyIndexInCity(capital);
        if(spy>=0) other.GetEspionage()->MoveSpyTo(NULL,(uint)spy,false);
    }
}
static BuildingTypes building(const CvCity& c,const char* name) {
    return (BuildingTypes)GET_PLAYER(c.getOwner()).getCivilizationInfo().getCivilizationBuildings(type(name));
}
int Factory(const CvCity& c) {
    if(!Has(c.getOwner(),668)) return 0;
    BuildingTypes b=building(c,"BUILDINGCLASS_FACTORY");
    return b!=NO_BUILDING && c.GetCityBuildings()->GetNumBuilding(b) ? 15 : 0;
}
bool FaithBuy(const CvCity& c,int unit,int b) {
    if(unit>=0 && Has(c.getOwner(),264)) {
        CvUnitEntry* info=GC.getUnitInfo((UnitTypes)unit);
        if(!info || info->GetDomainType()!=DOMAIN_LAND || (!info->GetCombat() && !info->GetRangedCombat()) || !info->IsRequiresFaithPurchaseEnabled()) return false;
        int tech=info->GetPrereqAndTech();
        return tech<0 || GC.getTechInfo((TechTypes)tech)->GetEra()<=type("ERA_RENAISSANCE");
    }
    if(b>=0 && Has(c.getOwner(),265)) {
        return b==building(c,"BUILDINGCLASS_UNIVERSITY") || b==building(c,"BUILDINGCLASS_PUBLIC_SCHOOL") || b==building(c,"BUILDINGCLASS_LABORATORY");
    }
    return false;
}
static bool army(const CvUnit& u) {return !u.isDelayedDeath() && (u.IsCombatUnit() || u.IsCanAttackRanged());}
int Quote(CvPlayer& p,int id) {
    if(id<MAX_MAJOR_CIVS || id>=MAX_CIV_PLAYERS) return -1;
    CvPlayer& minor=GET_PLAYER((PlayerTypes)id);
    CvCity* city=minor.getCapitalCity();
    if(!city || !minor.isAlive() || !minor.isMinorCiv() || minor.GetMinorCivAI()->GetAlly()!=p.GetID()) return -1;
    int cost=0,it;
    for(CvUnit* u=minor.firstUnit(&it);u;u=minor.nextUnit(&it)) if(army(*u)) {
        int price=city->GetPurchaseCost(u->getUnitType());
        if(price<=0) price=city->GetPurchaseCostFromProduction(city->getProductionNeeded(u->getUnitType()));
        cost+=price;
    }
    return cost>0 ? (cost+3)/4 : -1;
}
bool Eligible(const CvPlayer& p,int c) {
    if(c==268) {
        for(int id=MAX_MAJOR_CIVS;id<MAX_CIV_PLAYERS;++id) if(Quote(const_cast<CvPlayer&>(p),id)>0) return true;
        return false;
    }
    if(c==477) {
        for(int i=0;i<MAX_MAJOR_CIVS;++i) if(GET_PLAYER((PlayerTypes)i).isAlive() && GET_TEAM(p.getTeam()).isAtWar(GET_PLAYER((PlayerTypes)i).getTeam())) return true;
        return false;
    }
    if(c==263 || c==264 || c==265) {
        if(GC.getGame().isOption(GAMEOPTION_NO_RELIGION)) return false;
        ReligionTypes faith=p.GetReligions()->GetReligionCreatedByPlayer();
        const CvReligion* r=faith>RELIGION_PANTHEON ? GC.getGame().GetGameReligions()->GetReligion(faith,p.GetID()) : NULL;
        if(r && c==264 && r->m_Beliefs.IsFaithBuyingEnabled((EraTypes)type("ERA_RENAISSANCE"))) return false;
        if(r && c==265 && r->m_Beliefs.IsBuildingClassEnabled((BuildingClassTypes)type("BUILDINGCLASS_UNIVERSITY"))) return false;
    }
    return c!=671 || p.getCivilizationType()!=type("CIVILIZATION_HUNS");
}
static CvUnit* convert(CvUnit& old,CvPlayer& p,UnitTypes unit) {
    CvUnit* u=p.initUnit(unit,old.getX(),old.getY());
    if(u) {int moves=old.getMoves();u->convert(&old,true);u->setMoves(std::min(moves,u->maxMoves()));}
    return u;
}
static bool experienced(const CvUnit* a,const CvUnit* b) {
    return a->getExperience()!=b->getExperience() ? a->getExperience()>b->getExperience() : a->GetID()<b->GetID();
}
static void horseArchers(CvPlayer& p) {
    TechTypes wheel=(TechTypes)type("TECH_THE_WHEEL");
    CvTeamTechs* techs=GET_TEAM(p.getTeam()).GetTeamTechs();
    if(!techs->HasTech(wheel)) GET_TEAM(p.getTeam()).setHasTech(wheel,true,p.GetID(),true,true);
    std::vector<CvUnit*> list;int it;
    UnitTypes horse=(UnitTypes)type("UNIT_HUN_HORSE_ARCHER");
    for(CvUnit* u=p.firstUnit(&it);u;u=p.nextUnit(&it))
        if(u->getUnitClassType()==type("UNITCLASS_CHARIOT_ARCHER") && u->getUnitType()!=horse) list.push_back(u);
    std::sort(list.begin(),list.end(),experienced);
    for(size_t n=0;n<list.size() && n<3;++n) convert(*list[n],p,horse);
}
void Pick(CvPlayer& p,Owned& item) {
    const int c=item.card,round=item.stage+1;
    ChmEngine& engine=GC.getGame().GetChmEngine();
    switch(c) {
    case 267:case 475:engine.bonus(p,c==267?1:2,round);break;
    case 666:
        engine.randomBonus(p,1,round);
        engine.randomBonus(p,0,round);break;
    case 667: {
        std::vector<int> old;
        for(int n=1;n<=chm::LastCardID;++n) if(n!=667 && engine.draft().owns(p.GetID(),n)) old.push_back(n);
        for(size_t i=0;i<old.size();++i) if(!engine.bonus(p,2,round,old[i])) break;
        break;
    }
    case 266:case 473:item.lastTurn=turn();item.aux=ChmEffects::SpeedAmount(c==266 ? 3 : 15);break;
    case 268:case 477:case 670:case 664:item.charges=1;break;
    case 669:p.DoUpdateNextPolicyCost();break;
    case 668:item.aux=3;p.changeNumResourceTotal((ResourceTypes)type("RESOURCE_COAL"),item.aux);break;
    case 671:horseArchers(p);for(int n=0;n<2;++n) ChmEffects::QueueType(p,type("UNIT_HUN_HORSE_ARCHER"));break;
    case 474:if(p.getCapitalCity()) p.getCapitalCity()->plot()->updateFog();expelSpies(p);break;
    }
}
static void freeBuilding(CvCity& city,BuildingTypes b) {
    CvCityBuildings* buildings=city.GetCityBuildings();
    if(buildings->GetNumRealBuilding(b)) buildings->SetNumRealBuilding(b,0);
    if(!buildings->GetNumFreeBuilding(b)) buildings->SetNumFreeBuilding(b,1);
}
void OnCapital(CvPlayer& p) {
    if(!Has(p.GetID(),478)) return;
    const char* defense[]={"BUILDINGCLASS_WALLS","BUILDINGCLASS_CASTLE","BUILDINGCLASS_ARSENAL","BUILDINGCLASS_MILITARY_BASE"};
    int it;
    for(CvCity* c=p.firstCity(&it);c;c=p.nextCity(&it))
        for(int i=0;i<4;++i) {
            BuildingTypes b=building(*c,defense[i]);
            if(b!=NO_BUILDING && !c->GetCityBuildings()->GetNumBuilding(b) && c->canConstruct(b)) freeBuilding(*c,b);
        }
}
bool CanUse(CvPlayer& p,const Owned& item,int target,int option) {
    if(item.charges<=0) return false;
    switch(item.card) {
    case 664:return option==1 ? target==-1 && !item.cityCredits.empty() : option==0 && target>=0 && p.getUnit(target) && !p.getUnit(target)->isDelayedDeath() && item.cityCredits.size()<3 && !item.cityCredits.count(target);
    case 268:{int quote=Quote(p,target);return quote>0 && p.GetTreasury()->GetGold()>=quote;}
    case 477:return DuelCooldown(item)==0 && target>=0 && target<MAX_MAJOR_CIVS && GET_PLAYER((PlayerTypes)target).isAlive() && GET_TEAM(p.getTeam()).isAtWar(GET_PLAYER((PlayerTypes)target).getTeam());
    case 670:return target>=0 && target<MAX_MAJOR_CIVS && target!=p.GetID() && GET_PLAYER((PlayerTypes)target).isAlive() && GC.getGame().GetChmEngine().draft().owns(target,option);
    }
    return false;
}
bool Use(CvPlayer& p,Owned& item,int target,int option) {
    const int c=item.card;
    if(!CanUse(p,item,target,option)) return false;
    if(c==664 && option==0) {item.cityCredits[target]=1;return true;}
    if(c!=477) item.charges=0;
    item.target=target;item.lastTurn=turn();
    if(c==664) {
        item.usedTargets.clear();
        for(std::map<int,int>::const_iterator it=item.cityCredits.begin();it!=item.cityCredits.end();++it) {
            item.usedTargets.push_back(it->first);
            if(CvUnit* u=p.getUnit(it->first)) ChmEffects::ReportUnit(*u,c);
        }
        item.cityCredits.clear();
    } else if(c==670) {return GC.getGame().GetChmEngine().removeCard(GET_PLAYER((PlayerTypes)target),option,item.stage+1);}
    else if(c==268) {
        int price=Quote(p,target);
        CvPlayer& minor=GET_PLAYER((PlayerTypes)target);std::vector<int> ids;int i;
        for(CvUnit* u=minor.firstUnit(&i);u;u=minor.nextUnit(&i)) if(army(*u)) ids.push_back(u->GetID());
        p.GetTreasury()->ChangeGold(-price);
        for(size_t n=0;n<ids.size();++n) {
            CvUnit* old=minor.getUnit(ids[n]);CvUnit* u=convert(*old,p,old->getUnitType());
            if(u) {item.usedTargets.push_back(u->GetID());ChmEffects::ReportUnit(*u,c);}
        }
    }
    return true;
}
static void returnArmy(CvPlayer& p,Owned& item) {
    if(item.target<0) return;
    CvPlayer& minor=GET_PLAYER((PlayerTypes)item.target);
    std::vector<int> ids;ids.swap(item.usedTargets);item.target=-1;
    for(size_t i=0;i<ids.size();++i) {
        CvUnit* u=p.getUnit(ids[i]);if(!u || u->isDelayedDeath())continue;
        if(minor.isAlive()) convert(*u,minor,u->getUnitType());
    }
}
void Upgrade(const CvUnit& before,const CvUnit& after) {
    if(before.getOwner()!=after.getOwner())return;
    const int id=before.GetID(), replacement=after.GetID();
    Owned* loan=held(before.getOwner(),268);
    if(loan) std::replace(loan->usedTargets.begin(),loan->usedTargets.end(),id,replacement);
    Owned* shield=held(before.getOwner(),664);
    if(shield) {
        std::replace(shield->usedTargets.begin(),shield->usedTargets.end(),id,replacement);
        if(shield->cityCredits.erase(id)) shield->cityCredits[replacement]=1;
    }
}
void Revoke(CvPlayer& p,int c) {
    Owned* item=held(p.GetID(),c);if(!item)return;
    if(ChmPrismatic::Implemented(c))ChmPrismatic::Revoke(p,*item);
    if(c==ChmSilverGold::Iron && item->aux)p.changeNumResourceTotal((ResourceTypes)type("RESOURCE_IRON"),-item->aux);
    if(c==ChmSilverGold::Scouts || c==ChmSilverGold::America)ChmSilverGold::updateSight(p,c,false);
    if(c==29) {std::vector<int> beacons=item->usedTargets;for(size_t i=0;i<beacons.size();++i)ChmCities::BeaconSight(*GC.getMap().plotByIndexUnchecked(beacons[i]),p.GetID(),false);}
    if(c==72)p.changeGoldenAgeModifier(-ChmEffects::Value(c,"LengthPercent",item->stage));
    if(c==268)returnArmy(p,*item);
    if(c==668 && item->aux)p.changeNumResourceTotal((ResourceTypes)type("RESOURCE_COAL"),-item->aux);
    if(c==42) {
        p.changeImprovementYieldChange((ImprovementTypes)type("IMPROVEMENT_MINE"),YIELD_GOLD,-ChmEffects::Value(c,"Gold",item->stage));
        p.changeImprovementYieldChange((ImprovementTypes)type("IMPROVEMENT_QUARRY"),YIELD_GOLD,-ChmEffects::Value(c,"Gold",item->stage));
    }
    if(c==69) {
        ImprovementTypes holy=(ImprovementTypes)type("IMPROVEMENT_HOLY_SITE");
        p.changeImprovementYieldChange(holy,YIELD_FOOD,-ChmEffects::Value(c,"Food",item->stage));
        p.changeImprovementYieldChange(holy,YIELD_PRODUCTION,-ChmEffects::Value(c,"Production",item->stage));
    }
}
std::map<int,int> WonderRaces(CvPlayer& p) {
    std::map<int,int> races;
    if(!Has(p.GetID(),269)) return races;
    std::map<BuildingTypes,int> pursuing;
    int it;
    for(CvCity* city=p.firstCity(&it);city;city=p.nextCity(&it)) {
        const BuildingTypes wonder=city->getProductionBuilding();
        if(wonder==NO_BUILDING || GC.getBuildingInfo(wonder)->GetBuildingClassInfo().getMaxGlobalInstances()!=1) continue;
        const int turns=city->getCurrentProductionDifferenceTimes100(true,false)>0 ? city->getProductionTurnsLeft() : INT_MAX;
        std::pair<std::map<BuildingTypes,int>::iterator,bool> entry=pursuing.insert(std::make_pair(wonder,turns));
        if(!entry.second) entry.first->second=std::min(entry.first->second,turns);
    }
    if(pursuing.empty()) return races;
    for(std::map<BuildingTypes,int>::const_iterator entry=pursuing.begin();entry!=pursuing.end();++entry)
        races[entry->first*MAX_MAJOR_CIVS+p.GetID()]=entry->second;
    for(int id=0;id<MAX_MAJOR_CIVS;++id) {
        CvPlayer& rival=GET_PLAYER((PlayerTypes)id);
        if(id==p.GetID() || !rival.isAlive()) continue;
        for(CvCity* city=rival.firstCity(&it);city;city=rival.nextCity(&it)) {
            const BuildingTypes wonder=city->getProductionBuilding();
            if(!pursuing.count(wonder)) continue;
            const int turns=city->getCurrentProductionDifferenceTimes100(true,false)>0 ? city->getProductionTurnsLeft() : INT_MAX;
            std::pair<std::map<int,int>::iterator,bool> entry=races.insert(std::make_pair(wonder*MAX_MAJOR_CIVS+id,turns));
            if(!entry.second) entry.first->second=std::min(entry.first->second,turns);
        }
    }
    return races;
}
void RefreshFog(const CvPlot* origin) {
    if(!origin || !GC.getGame().isFinalInitialized())return;
    for(int d=0;d<NUM_DIRECTION_TYPES;++d) {
        CvPlot* tile=plotDirection(origin->getX(),origin->getY(),(DirectionTypes)d);
        if(tile && tile->isCity() && Has(tile->getOwner(),474) && tile->getPlotCity()->isCapital()) tile->updateFog();
    }
}
void OnTurn(CvPlayer& p) {
    // Also covers spies already travelling when G74 was taken and a capital that moved.
    if(Has(p.GetID(),474)) expelSpies(p);
    Owned* item=held(p.GetID(),664);if(item && item->lastTurn>=0 && turn()>=item->lastTurn+15)item->charges=1;
    item=held(p.GetID(),268);if(item && item->target>=0 && turn()>=item->lastTurn+ChmEffects::SpeedAmount(20))returnArmy(p,*item);
    if(!GC.getGame().GetChmEngine().delegatesCardActions(p.GetID()))return;
    const int targeted[]={268,477,664,670};
    for(int j=0;j<4;++j) {
        int c=targeted[j];item=held(p.GetID(),c);if(!item || !item->charges)continue;
        if(c==664) {
            int it;for(CvUnit* u=p.firstUnit(&it);u && item->cityCredits.size()<3;u=p.nextUnit(&it))if(army(*u))Use(p,*item,u->GetID(),0);
            Use(p,*item,-1,1);
        } else if(c==670) {
            bool removed=false;
            for(int id=0;id<MAX_MAJOR_CIVS && !removed;++id)
                if(GET_PLAYER((PlayerTypes)id).isAlive() && GET_TEAM(p.getTeam()).isAtWar(GET_PLAYER((PlayerTypes)id).getTeam()))
                    for(int n=chm::LastCardID;n>0;--n)if(CanUse(p,*item,id,n)){removed=Use(p,*item,id,n);break;}
        } else {
            for(int n=0;n<MAX_CIV_PLAYERS;++n)if(CanUse(p,*item,n,0)){Use(p,*item,n,0);break;}
        }
    }
}
}
