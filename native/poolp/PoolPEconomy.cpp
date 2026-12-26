#include "CvGameCoreDLLPCH.h"
#include "PoolPInternal.h"
#include "../effects/CHMCities.h"
#include "../prismatic/CHMPrismatic.h"
#include "CvCultureClasses.h"
#include "CvPolicyClasses.h"
#include "CvTradeClasses.h"
#include "CvImprovementClasses.h"
#include "CvInternalGameCoreUtils.h"
#include "FStlContainerSerialization.h"

namespace ChmPoolP {
void World::Read(FDataStream& s,int rules) {
    workOrigins.clear();wonderEras.clear();int n=0;s>>n;
    for(int i=0;i<n;++i) {int work,plot;s>>work>>plot;workOrigins[work]=plot;}
    s>>n;for(int i=0;i<n;++i) {int plot,cls,era;s>>plot>>cls>>era;wonderEras[std::make_pair(plot,cls)]=era;}
    // Older P114 saves identify types empire-wide, without any producing city.
    trainedTypes.clear();
    if(rules>=18) {
        s>>n;
        for(int i=0;i<n;++i) {int plot,unit;s>>plot>>unit;trainedTypes.insert(std::make_pair(plot,unit));}
    }
}
void World::Write(FDataStream& s,int rules) const {
    s<<(int)workOrigins.size();
    for(std::map<int,int>::const_iterator i=workOrigins.begin();i!=workOrigins.end();++i) s<<i->first<<i->second;
    s<<(int)wonderEras.size();
    for(std::map<std::pair<int,int>,int>::const_iterator i=wonderEras.begin();i!=wonderEras.end();++i)
        s<<i->first.first<<i->first.second<<i->second;
    if(rules>=18) {
        s<<(int)trainedTypes.size();
        for(std::set<std::pair<int,int> >::const_iterator i=trainedTypes.begin();i!=trainedTypes.end();++i)
            s<<i->first<<i->second;
    }
}
void placeWork(CvCity& c,int w) {if(w>=0) GC.getGame().GetChmEngine().poolPWorld().workOrigins.insert(std::make_pair(w,key(c)));}
void builtWonder(CvCity& c,int b) {
    if(!worldWonder(b) && !national(b)) return;
    GC.getGame().GetChmEngine().poolPWorld().wonderEras.insert(std::make_pair(std::make_pair(key(c),GC.getBuildingInfo((BuildingTypes)b)->GetBuildingClassType()),(int)GET_PLAYER(c.getOwner()).GetCurrentEra()));
}
bool Implemented(int n) {return n>=Formation && n<=Tithe;}
Owned* held(int p,int card) {return GC.getGame().GetChmEffects().Find(p,card);}
bool has(int p,int card) {return held(p,card)!=NULL;}
int type(const char* key) {return GC.getInfoTypeForString(key);}
int speed(int n) {return ChmEffects::SpeedAmount(n);}
int distance(const CvPlot& a,const CvPlot& b) {return plotDistance(a.getX(),a.getY(),b.getX(),b.getY());}
int key(const CvCity& c) {return c.plot()->GetPlotIndex();}
bool national(int b) {
    const CvBuildingEntry* building = b >= 0 ? GC.getBuildingInfo((BuildingTypes)b) : NULL;
    return building && !building->IsCapital() && ::isNationalWonderClass(building->GetBuildingClassInfo());
}
bool worldWonder(int b) {
    const CvBuildingEntry* building = b >= 0 ? GC.getBuildingInfo((BuildingTypes)b) : NULL;
    return building && ::isWorldWonderClass(building->GetBuildingClassInfo());
}
bool ordinary(int b) {
    if(b<0) return false;
    const CvBuildingEntry* building = GC.getBuildingInfo((BuildingTypes)b);
    return building && building->GetProductionCost()>0 && !worldWonder(b) && !national(b) &&
        !::isTeamWonderClass(building->GetBuildingClassInfo());
}
bool military(int unit) {
    if(unit<0) return false;CvUnitEntry* i=GC.getUnitInfo((UnitTypes)unit);
    return (i->GetCombat()>0 || i->GetRangedCombat()>0) && i->GetNukeDamageLevel()<0;
}
bool hasClass(const CvCity& c,const char* cls) {
    const int id=type(cls);
    const int b=GET_PLAYER(c.getOwner()).getCivilizationInfo().getCivilizationBuildings(id);
    if(b>=0 && c.GetCityBuildings()->GetNumBuilding((BuildingTypes)b)>0) return true;
    if(id==type("BUILDINGCLASS_BARRACKS")) return c.GetCityBuildings()->GetNumBuilding((BuildingTypes)type("BUILDING_IKANDA"))>0;
    if(id==type("BUILDINGCLASS_BANK")) return c.GetCityBuildings()->GetNumBuilding((BuildingTypes)type("BUILDING_HANSE"))>0;
    return false;
}
bool worked(const CvCity& c,const CvPlot* t) {return t && t!=c.plot() && c.GetCityCitizens()->IsWorkingPlot(t);}
void science(CvPlayer& p,int n) {
    TechTypes t=p.GetPlayerTechs()->GetCurrentResearch();
    if(t==NO_TECH) p.changeOverflowResearch(n);
    else GET_TEAM(p.getTeam()).GetTeamTechs()->ChangeResearchProgress(t,n,p.GetID());
}
static void freeClass(CvCity& c,const char* cls) {
    BuildingTypes b=(BuildingTypes)GET_PLAYER(c.getOwner()).getCivilizationInfo().getCivilizationBuildings((BuildingClassTypes)type(cls));
    if(b!=NO_BUILDING && !hasClass(c,cls)) c.GetCityBuildings()->SetNumFreeBuilding(b,1);
}
void Pick(CvPlayer& p,Owned& v) {
    int it,k=v.card;
    if(k==Rent || k==Standard || k==Loot) p.GetTreasury()->ChangeGold(k==Loot ? speed(120) :
        k==Rent ? speed(60)+p.GetCurrentEra()*speed(10) : speed(100)+p.GetCurrentEra()*speed(25));
    if(k==Forts || k==Zoning || k==Placement) {
        ChmEffects::QueueClass(p,"UNITCLASS_WORKER");
    }
    if(k==ArtTour) for(int n=0;n<2;++n) ChmEffects::QueueClass(p,"UNITCLASS_ARTIST");
    if(k==Treatise) ChmEffects::QueueClass(p,"UNITCLASS_WRITER");
    if(k==Command) ChmEffects::QueueClass(p,"UNITCLASS_GREAT_GENERAL");
    if(k==Freight) ChmEffects::QueueClass(p,"UNITCLASS_CARAVAN");
    if(k==Mileage) {
        const TradeConnectionList& routes=GC.getGame().GetGameTrade()->m_aTradeConnections;
        for(uint i=0;i<routes.size();++i) if(routes[i].m_eOriginOwner==p.GetID()) v.cityCredits[routes[i].m_iID]=1;
    }
    if(k==FieldTrip) ChmEffects::QueueClass(p,"UNITCLASS_SCOUT","PROMOTION_EXTRA_MOVES_I");
    if(k==Immunity) ChmEffects::QueueClass(p,"UNITCLASS_SCOUT","PROMOTION_CHM_DIPLOMATIC_IMMUNITY");
    if(k==FieldTrip) sight(p);
    if(k==NewGame || k==Builders || k==History || k==Heritage) {
        for(CvCity* c=p.firstCity(&it);c;c=p.nextCity(&it)) {
            if(k==NewGame) v.cityCredits[key(*c)]=1;
            if(k==Builders) v.cityCredits[key(*c)]=speed(30);
            if(k==History) for(int b=0;b<GC.getNumBuildingInfos();++b)
                if(national(b) && c->GetCityBuildings()->GetNumBuilding((BuildingTypes)b)) ++v.cityCredits[key(*c)];
            if(k==Heritage) for(int b=0;b<GC.getNumBuildingInfos();++b)
                if(c->GetCityBuildings()->GetNumBuilding((BuildingTypes)b)) builtWonder(*c,b);
        }
    }
    v.aux=(k==Numbers || k==Board || k==Franchise || k==Arts || k==Migration ||
        k==Fire || k==Packs || ((k==NewGame || k==Builders) && !p.getCapitalCity())) ? 1 : 0;
    capital(p);
    if(k==Sprawl) v.aux=std::max(0,p.GetNumCitiesFounded()-1);
    if(k==Campus || k==Zoning || k==OuterRing || k==Breadwinner || k==Living || k==BarracksTown) p.updateYield();
    if(k==HomeRule || k==Sprawl || k==Finish) p.DoUpdateNextPolicyCost();
    p.DoUpdateHappiness();
}
void Revoke(CvPlayer& p,Owned& item) {
    if(item.card!=Specialize && item.card!=Curriculum) return;
    int cls=type(item.card==Specialize?"BUILDINGCLASS_PALACE":"BUILDINGCLASS_NATIONAL_COLLEGE");
    BuildingTypes b=(BuildingTypes)p.getCivilizationInfo().getCivilizationBuildings((BuildingClassTypes)cls);
    if(b==NO_BUILDING) return;
    int it;
    for(CvCity* c=p.firstCity(&it);c;c=p.nextCity(&it)) {
        CvCityCitizens* citizens=c->GetCityCitizens();
        while(citizens->GetNumSpecialistsInBuilding(b)>GC.getBuildingInfo(b)->GetSpecialistCount())
            citizens->DoRemoveSpecialistFromBuilding(b,true);
    }
}
void AfterRevoke(CvPlayer&,int card) {
    if(card==Passage || card==Immunity) GC.getMap().verifyUnitValidPlot();
}
void capital(CvPlayer& p) {
    CvCity* c=p.getCapitalCity();if(!c) return;
    const int ones[]={Numbers,Board,Franchise,Arts,Migration,NewGame,Builders,Fire,Packs};
    for(size_t i=0;i<sizeof(ones)/sizeof(*ones);++i) {
        Owned* v=held(p.GetID(),ones[i]);if(!v || !v->aux) continue;
        v->aux=0;
        switch(v->card) {
        case Numbers:case Board:case Migration:c->changePopulation(v->card==Migration?2:1);break;
        case Franchise:freeClass(*c,"BUILDINGCLASS_MARKET");break;
        case Arts:freeClass(*c,"BUILDINGCLASS_BARRACKS");break;
        case NewGame:v->cityCredits[key(*c)]=1;break;
        case Builders:v->cityCredits[key(*c)]=speed(30);break;
        default:unitGrants(p,*v);break;
        }
    }
}
// A free Settler can found the first expansion without passing through CreateUnit.
// Only record it when the exemption has not already been claimed.
static void firstExpansion(int player,int founded) {
    Owned* s=held(player,Sprawl);
    if(s && !s->aux && founded>1) s->aux=1;
}
void found(CvCity& c) {
    CvPlayer& p=GET_PLAYER(c.getOwner());
    firstExpansion(p.GetID(),p.GetNumCitiesFounded());
    if(!has(p.GetID(),NewGame)) return;
    int n=std::min(4,p.GetCurrentEra()/2);if(n) c.changePopulation(n);
    for(int i=0;i<n;++i) {CvPlot* t=c.GetNextBuyablePlot();if(!t) break;c.DoAcquirePlot(t->getX(),t->getY());}
}
void razed(CvCity& c) {
    const int site=key(c);
    const int localBonuses[]={NewGame,History,Waste,Builders,Cannon,Seat};
    for(int player=0;player<MAX_MAJOR_CIVS;++player)
        for(size_t i=0;i<sizeof(localBonuses)/sizeof(*localBonuses);++i) {
            Owned* v=held(player,localBonuses[i]);if(v) v->cityCredits.erase(site);
        }
    World& history=GC.getGame().GetChmEngine().poolPWorld();
    for(std::map<int,int>::iterator it=history.workOrigins.begin();it!=history.workOrigins.end();++it)
        if(it->second==site) it->second=-1;
    history.trainedTypes.erase(history.trainedTypes.lower_bound(std::make_pair(site,INT_MIN)),
                               history.trainedTypes.upper_bound(std::make_pair(site,INT_MAX)));
    history.wonderEras.erase(history.wonderEras.lower_bound(std::make_pair(site,INT_MIN)),
                             history.wonderEras.upper_bound(std::make_pair(site,INT_MAX)));
}
int researchCost(int player,int cost,int oneCity,int allCities) {
    // Preserve the capital's normal modifier. Additional cities pay one third with
    // Home Rule and half with Infinite City Sprawl; together, one sixth.
    const int share=(has(player,HomeRule)?3:1)*(has(player,Sprawl)?2:1);
    return (int)((long long)cost*(share*(100+oneCity)+allCities-oneCity)/(share*100));
}
// P141: aux includes pre-pick expansions and later trained or purchased Settlers.
// Ignore the first across both groups. On Quick the sequence is 71, 71, 107, 143.
int settlerCost(const CvPlayer& p,int unit,int cost) {
    const Owned* s=held(p.GetID(),Sprawl);
    const CvUnitEntry* info=s ? GC.getUnitInfo((UnitTypes)unit) : NULL;
    return info && info->IsFound() ? std::max(0,s->aux-1)*((cost+1)/2) : 0;
}
// Every unit a city trains or buys.
void cityUnit(CvCity& c,CvUnit& u) {
    Owned* s=held(u.getOwner(),Sprawl);
    if(s && u.isFound()) ++s->aux;
}
// P142: whatever a city could buy with Gold it can buy with Faith for half the Gold price, near
// what Holy Warriors and Jesuit Education charge. BNW's own Faith purchases (beliefs, Great
// People, religious units) keep their price, or take the half-Gold one when that is lower.
static bool nativeOnly=false;
bool goldForFaith(CvCity& c,int unit,int building) {
    if(nativeOnly || (unit<0 && building<0) || !has(c.getOwner(),Tithe)) return false;
    nativeOnly=true;
    const UnitTypes u=(UnitTypes)unit;const BuildingTypes b=(BuildingTypes)building;
    const bool gold=!c.IsCanPurchase(false,false,u,b,NO_PROJECT,YIELD_FAITH) && c.IsCanPurchase(false,false,u,b,NO_PROJECT,YIELD_GOLD);
    nativeOnly=false;
    return gold;
}
int faithPrice(CvCity& c,int unit,int building,int cost) {
    if(nativeOnly || (unit<0 && building<0) || !has(c.getOwner(),Tithe)) return cost;
    nativeOnly=true;
    const UnitTypes u=(UnitTypes)unit;const BuildingTypes b=(BuildingTypes)building;
    const bool gold=c.IsCanPurchase(false,false,u,b,NO_PROJECT,YIELD_GOLD);
    const bool faith=gold && c.IsCanPurchase(false,false,u,b,NO_PROJECT,YIELD_FAITH);
    nativeOnly=false;
    if(!gold) return cost;
    const int step=GC.getGOLD_PURCHASE_VISIBLE_DIVISOR();
    const int half=(unit>=0 ? c.GetPurchaseCost(u) : c.GetPurchaseCost(b))/2/step*step;
    return faith ? std::min(cost,half) : half;
}
void growth(CvCity& c) {
    CvPlayer& p=GET_PLAYER(c.getOwner());
    if(has(p.GetID(),Citizen) && c.getPopulation()%2==0) ChmCities::GrantProduction(c,c.getPopulation()*speed(2));
    if(!has(p.GetID(),Migration)) return;
    int it;
    for(CvCity* x=p.firstCity(&it);x;x=p.nextCity(&it)) if(x!=&c) x->changeFood(std::min(5,c.getPopulation()/3));
}
void policy(CvPlayer& p) {
    Owned* v=held(p.GetID(),Seat);if(!v) return;
    CvCity* best=NULL;int it;
    for(CvCity* c=p.firstCity(&it);c;c=p.nextCity(&it)) if(!best || c->getPopulation()<best->getPopulation() ||
       (c->getPopulation()==best->getPopulation() && (c->getGameTurnAcquired()>best->getGameTurnAcquired() ||
       (c->getGameTurnAcquired()==best->getGameTurnAcquired() && c->GetID()>best->GetID())))) best=c;
    if(best) {best->changePopulation(1);v->cityCredits[key(*best)]=1;}
}
// P129: a Political Treatise also writes the Writer's Great Work into the nearest free Writing slot.
void greatWriter(CvUnit& writer) {
    CvPlayer& p=GET_PLAYER(writer.getOwner());
    const GreatWorkType work=writer.GetGreatWork();
    if(!has(p.GetID(),Treatise) || work==NO_GREAT_WORK) return;
    const GreatWorkClass workClass=CultureHelpers::GetGreatWorkClass(work);
    if(workClass!=type("GREAT_WORK_LITERATURE")) return;
    BuildingClassTypes building=NO_BUILDINGCLASS;
    int slot=-1;
    CvCity* city=p.GetCulture()->GetClosestAvailableGreatWorkSlot(writer.getX(),writer.getY(),CultureHelpers::GetGreatWorkSlot(work),&building,&slot);
    if(!city) return;
    const int index=GC.getGame().GetGameCulture()->CreateGreatWork(work,workClass,p.GetID(),p.GetCurrentEra(),writer.getName());
    ChmPrismatic::Writing(p);
    city->GetCityBuildings()->SetBuildingGreatWork(building,slot,index);
}
// P129: a Great Work of Writing also grants the Culture of the Writer's Political Treatise.
void wroteWork(CvUnit& writer,int workClass) {
    if(!has(writer.getOwner(),Treatise) || workClass!=type("GREAT_WORK_LITERATURE")) return;
    const int culture=writer.getGivePoliciesCulture();
    if(culture>0) GET_PLAYER(writer.getOwner()).changeJONSCulture(culture);
}
void built(CvCity& c,int b) {
    CvPlayer& p=GET_PLAYER(c.getOwner());Owned* v;
    if(ordinary(b)) {
        v=held(p.GetID(),Seat);if(v) v->cityCredits.erase(key(c));
        v=held(p.GetID(),Patent);
        int cls=GC.getBuildingInfo((BuildingTypes)b)->GetBuildingClassType();
        if(v && v->cityCredits.insert(std::make_pair(cls,1)).second) {
            int n=c.getProductionNeeded((BuildingTypes)b)*40/100;p.GetTreasury()->ChangeGold(n);science(p,n);
        }
        v=held(p.GetID(),Waste);if(v) v->cityCredits[key(c)]+=c.getProductionNeeded((BuildingTypes)b)*15/100;
    }
    if(national(b) && (v=held(p.GetID(),History))!=NULL) ++v->cityCredits[key(c)];
    if(!(worldWonder(b) || national(b)) || !has(p.GetID(),Builders)) return;
    int best=-1,cost=INT_MAX;
    for(int i=0;i<GC.getNumBuildingInfos();++i) if(ordinary(i) && c.canConstruct((BuildingTypes)i)) {
        int n=c.getProductionNeeded((BuildingTypes)i);if(n<cost){best=i;cost=n;}
    }
    if(best>=0) c.CreateBuilding((BuildingTypes)best);
}
void trained(CvCity& c,CvUnit& u) {
    if(!military(u.getUnitType())) return;
    Owned* bank=held(c.getOwner(),Waste);
    if(bank) bank->cityCredits[key(c)]+=c.getProductionNeeded(u.getUnitType())*15/100;
    // Only completed training reaches this hook. Remember it even before the P114 pick.
    GC.getGame().GetChmEngine().poolPWorld().trainedTypes.insert(std::make_pair(key(c),(int)u.getUnitType()));
    if(has(c.getOwner(),Command) && nearbyGeneral(c)) u.changeExperience(10);
}
void credits(CvCity& c) {
    bool b=ordinary(c.getProductionBuilding()),u=military(c.getProductionUnit());if(!b && !u) return;
    const int ids[]={Memorial,Waste,Builders};
    for(int i=0;i<3;++i) {
        Owned* v=held(c.getOwner(),ids[i]);if(!v || (i==0 && (!c.isCapital() || !u)) || (i==2 && !b)) continue;
        int plot=key(c),n=i==0?v->aux:v->cityCredits[plot];
        int left=c.getProductionNeeded()-c.getProduction();n=std::max(0,std::min(n,left));
        if(n>0) {c.changeProduction(n);if(i==0) v->aux-=n;else v->cityCredits[plot]-=n;}
    }
}
int workers(const CvCity& c) {
    int it,n=0;CvPlayer& p=GET_PLAYER(c.getOwner());
    for(CvUnit* u=p.firstUnit(&it);u && n<3;u=p.nextUnit(&it)) {
        const CvPlot* plot=u->plot();
        if(plot && u->getUnitClassType()==type("UNITCLASS_WORKER") && distance(*plot,*c.plot())<=1) ++n;
    }
    return n;
}
bool freeWorker(const CvUnit& u) {
    if(!has(u.getOwner(),Placement) || u.getUnitClassType()!=type("UNITCLASS_WORKER")) return false;
    int it,n=0;CvPlayer& p=GET_PLAYER(u.getOwner());
    for(CvUnit* x=p.firstUnit(&it);x;x=p.nextUnit(&it))
        if(x->getUnitClassType()==u.getUnitClassType() && x->GetID()<u.GetID()) ++n;
    return n<3;
}
bool nearbyGeneral(const CvCity& c) {
    CvPlayer& p=GET_PLAYER(c.getOwner());int it;
    for(CvUnit* u=p.firstUnit(&it);u;u=p.nextUnit(&it)) {
        const CvPlot* plot=u->plot();
        if(plot && u->IsGreatGeneral() && distance(*plot,*c.plot())<=2) return true;
    }
    return false;
}
int unitProduction(const CvCity& c,int u) {
    if(!military(u)) return 0;
    const bool repeat=has(c.getOwner(),Blueprint) &&
        GC.getGame().GetChmEngine().poolPWorld().trainedTypes.count(std::make_pair(key(c),u));
    return (repeat?25:0)+(has(c.getOwner(),Command) && nearbyGeneral(c)?25:0);
}
int buildingProduction(const CvCity& c,int b) {
    if(b<0) return 0;
    if(GC.getBuildingInfo((BuildingTypes)b)->GetBuildingClassType()==type("BUILDINGCLASS_NATIONAL_COLLEGE") && has(c.getOwner(),Curriculum)) return 50;
    if(!ordinary(b)) return 0;
    int n=0;Owned* v=held(c.getOwner(),Seat);if(v && v->cityCredits.count(key(c))) n+=40;
    if(has(c.getOwner(),Placement)) n+=15*workers(c);
    if(has(c.getOwner(),Foundry) && !hasClass(c,"BUILDINGCLASS_WORKSHOP")) n+=25;
    return n;
}
bool oldBuilding(const CvCity& c,int b) {
    if(!has(c.getOwner(),BackCatalogue) || !ordinary(b)) return false;
    TechTypes t=(TechTypes)GC.getBuildingInfo((BuildingTypes)b)->GetPrereqAndTech();
    return GET_PLAYER(c.getOwner()).GetCurrentEra()-(t==NO_TECH?0:GC.getTechInfo(t)->GetEra())>=2;
}
int buildingCost(const CvCity& c,int b,int cost) {return oldBuilding(c,b)?std::max(1,cost/2):cost;}
int maintenance(const CvPlayer& p,int cost) {
    if(!has(p.GetID(),Rent)) return cost;
    int remove=0,it;
    for(const CvCity* c=p.firstCity(&it);c;c=p.nextCity(&it)) for(int b=0;b<GC.getNumBuildingInfos();++b)
        if(c->GetCityBuildings()->GetNumRealBuilding((BuildingTypes)b)>0 && !c->GetCityBuildings()->GetNumFreeBuilding((BuildingTypes)b) && ordinary(b))
            remove+=GC.getBuildingInfo((BuildingTypes)b)->GetGoldMaintenance();
    return std::max(0,cost-remove);
}
int imports(const CvPlayer& p,int resource) {
    if(!has(p.GetID(),Imports)) return 0;
    CvResourceInfo* r=GC.getResourceInfo((ResourceTypes)resource);
    if(!r || r->getResourceUsage()!=RESOURCEUSAGE_STRATEGIC || p.getNumResourceTotal((ResourceTypes)resource,false)+p.getResourceExport((ResourceTypes)resource)>0) return 0;
    TechTypes t=(TechTypes)r->getTechReveal();
    return t==NO_TECH || GET_TEAM(p.getTeam()).GetTeamTechs()->HasTech(t) ? 3:0;
}
}
