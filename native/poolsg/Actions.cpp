#include "CvGameCoreDLLPCH.h"
#include "Internal.h"
#include "CvAStar.h"
namespace ChmPoolSG
{
    static CvPlot* retreat(const CvPlayer& p,const CvUnit& u) {
        CvCity* c=ChmSilverGold::nearest(p,*u.plot(),NULL);if(!c)return NULL;
        CvPlot* best=NULL;int closest=INT_MAX;
        for(int i=0;i<GC.getMap().numPlots();++i){CvPlot* pl=GC.getMap().plotByIndexUnchecked(i);
            int d=distance(*c->plot(),*pl);if(d>1 || d>=closest || pl==u.plot() || pl->isWater() || pl->isImpassable() || pl->isMountain())continue;
            if(pl->getOwner()!=NO_PLAYER && pl->getOwner()!=p.GetID())continue;
            bool clear=true;for(int j=0;j<pl->getNumUnits();++j){CvUnit* o=pl->getUnitByIndex(j);if(o->getOwner()!=p.GetID() || landArmy(*o)){clear=false;break;}}
            if(clear){best=pl;closest=d;if(!d)break;}}
        return best;
    }
    // G82: up to 3 withdrawals a turn, each costing 15% of the unit's base Combat Strength in Gold.
    static int withdrawCost(const CvUnit& u) {return std::max(amount(20),u.getUnitInfo().GetCombat()*15/100);}
    // S131 Corvée: a city of at least 4 Population gives one up for Production.
    static bool levyable(const CvCity& c) {return c.getPopulation()>=4 && !c.IsRazing();}
    static void levy(CvCity& c) {ChmCities::GrantProduction(c,amount(20)+amount(4)*c.getPopulation());c.changePopulation(-1,true);}
    int Remaining(CvPlayer& p,int k) {
        Owned* s=held(p.GetID(),k);if(!s)return 0;
        switch(k){
        case Withdraw:return s->lastTurn!=now();
        case Swap:return s->charges>0? s->charges:0;
        case Masters:case MovingMountains:return s->charges;
        case Relocate:return s->lastTurn<0 || now()-s->lastTurn>=amount(15);
        case Corvee:return s->lastTurn<0 || now()-s->lastTurn>=amount(8);
        case Exchange:return s->lastTurn!=(int)p.GetCurrentEra();
        case FourthRing:return p.getNumCities()>0;
        default:return 0;}
    }
    static bool markable(CvPlayer& p,int target){
        if(target<0 || target>=GC.getMap().numPlots())return false;
        CvPlot* pl=GC.getMap().plotByIndexUnchecked(target);if(pl->getOwner()!=p.GetID() || pl->isWater() || pl->isCity() || pl->isMountain() || pl->isImpassable())return false;
        CvCity* c=pl->getWorkingCity();
        return c && c->getOwner()==p.GetID() && distance(*c->plot(),*pl)<=3 && c->GetCityCitizens()->IsCanWork(pl);
    }
    static CvCity* buyer(CvPlayer& p,int t){
        if(t<0 || t>=GC.getMap().numPlots())return NULL;
        CvPlot* pl=GC.getMap().plotByIndexUnchecked(t);int it,price=INT_MAX;CvCity* best=NULL;
        for(CvCity* c=p.firstCity(&it);c;c=p.nextCity(&it))if(distance(*pl,*c->plot())==4 && c->CanBuyPlot(pl->getX(),pl->getY(),false)){
            int cost=c->GetBuyPlotCost(pl->getX(),pl->getY());
            if(cost<price || (cost==price && best && c->GetID()<best->GetID())){best=c;price=cost;}}
        return best;
    }
    // G159. Check the actual resource, including deposits not yet revealed
    // by technology. NO_FEATURE also excludes every natural wonder.
    static bool barePlot(const CvPlayer& p,const CvPlot& tile) {
        return tile.getOwner()==p.GetID() && !tile.isCity() && !tile.getNumLayerUnits() &&
            tile.getResourceType()==NO_RESOURCE && tile.getFeatureType()==NO_FEATURE &&
            tile.getImprovementType()==NO_IMPROVEMENT && tile.getRouteType()==NO_ROUTE;
    }
    static bool mountainPair(const CvPlayer& p,const CvPlot* from,const CvPlot* to) {
        return from && to && from->isMountain() && to->isFlatlands() && distance(*from,*to)==1 &&
            barePlot(p,*from) && barePlot(p,*to);
    }
    static void moveMountain(CvPlot& from,CvPlot& to) {
        // BNW keeps each tile's underlying terrain, updates sight and yield
        // and dirties its layout. Raise first to avoid briefly opening sight.
        to.setPlotType(PLOT_MOUNTAIN);
        from.setPlotType(PLOT_LAND);

        // Land-to-land changes don't refresh adjacent Terrace Farms in BNW.
        CvPlot* ends[]={&from,&to};
        for(int i=0;i<2;++i) {
            CvPlot& tile=*ends[i];
            for(int d=0;d<NUM_DIRECTION_TYPES;++d) {
                CvPlot* nearTile=plotDirection(tile.getX(),tile.getY(),(DirectionTypes)d);
                if(nearTile)nearTile->updateYield();
            }
        }
        for(int i=0;i<2;++i) {
            CvCity* city=ends[i]->getWorkingCity();
            if(!city)continue;
            CvCityCitizens* citizens=city->GetCityCitizens();
            if(!citizens->IsCanWork(ends[i])) {
                citizens->SetForcedWorkingPlot(ends[i],false);
                citizens->DoVerifyWorkingPlot(ends[i]);
            }
        }
        GC.getPathFinder().ForceReset();
        GC.getInterfacePathFinder().ForceReset();
        GC.getIgnoreUnitsPathFinder().ForceReset();
        GC.GetTacticalAnalysisMapFinder().ForceReset();
        GC.GetEngineUserInterface()->setDirty(CityInfo_DIRTY_BIT,true);
    }
    // Look for a new Observatory site without removing another city's
    // mountain. The stock location check also accounts for G157.
    bool MountainPlan(CvPlayer& player,int& from,int& to) {
        const BuildingTypes observatory=(BuildingTypes)type("BUILDING_OBSERVATORY");
        int best=INT_MAX,it;
        for(CvCity* c=player.firstCity(&it);c;c=player.nextCity(&it)) {
            if(c->IsRazing() || c->isValidBuildingLocation(observatory) ||
               hasBuilding(*c,"BUILDINGCLASS_OBSERVATORY"))continue;
            for(int d=0;d<NUM_DIRECTION_TYPES;++d) {
                CvPlot* site=plotDirection(c->getX(),c->getY(),(DirectionTypes)d);
                if(!site || !site->isFlatlands() || site->isBeingWorked())continue;
                int value=0;
                for(int y=0;y<NUM_YIELD_TYPES;++y)value+=site->getYield((YieldTypes)y);
                if(value>=best)continue;
                for(int n=0;n<NUM_DIRECTION_TYPES;++n) {
                    CvPlot* peak=plotDirection(site->getX(),site->getY(),(DirectionTypes)n);
                    if(!mountainPair(player,peak,site) || peak->GetAdjacentCity())continue;
                    from=peak->GetPlotIndex();
                    to=site->GetPlotIndex();
                    best=value;
                    break;
                }
            }
        }
        return best!=INT_MAX;
    }
    bool CanUse(CvPlayer& p,int k,int t,int o) {
        Owned* s=held(p.GetID(),k);if(!s || Remaining(p,k)<=0)return false;
        if(k==MovingMountains)return mountainPair(p,GC.getMap().plotByIndex(t),GC.getMap().plotByIndex(o));
        if(k==Withdraw){CvUnit* u=p.getUnit(t);return u && landArmy(*u) && u->getUnitInfo().GetNukeDamageLevel()<0 &&
            u->GetCurrHitPoints()<=30 && p.GetTreasury()->GetGold()>=withdrawCost(*u) && retreat(p,*u)!=NULL;}
        if(k==Swap){
            if(t==-1 && o==1)return !s->usedTargets.empty() && s->charges==3;
            return markable(p,t) && !seen(s->usedTargets,t) && (s->usedTargets.size()<3 || s->charges==3);
        }
        if(k==Masters)return o>=1 && o<=3 && s->target!=o;
        if(k==FourthRing)return buyer(p,t)!=NULL;
        CvCity* c=p.getCity(t);if(!c)return false;
        if(k==Relocate)return !c->isCapital();
        if(k==Corvee)return levyable(*c);
        if(k==Exchange){CvCity* to=p.getCity(o);return to && c!=to && c->getProductionBuilding()!=NO_BUILDING && to->getProductionBuilding()!=NO_BUILDING &&
            organic(*c,c->getProductionBuilding()) && organic(*to,to->getProductionBuilding());}
        return false;
    }
    bool Use(CvPlayer& p,int k,int t,int o) {
        if(!CanUse(p,k,t,o))return false;
        Owned* s=held(p.GetID(),k);
        if(k==MovingMountains){
            --s->charges;
            moveMountain(*GC.getMap().plotByIndexUnchecked(t),*GC.getMap().plotByIndexUnchecked(o));
        }
        else if(k==Withdraw){CvUnit* u=p.getUnit(t);CvPlot* dest=retreat(p,*u);cash(p,-withdrawCost(*u));
            if(s->lastTurn!=now()){s->lastTurn=now();s->charges=0;}++s->charges;
            u->ClearMissionQueue();u->SetActivityType(ACTIVITY_AWAKE);u->setXY(dest->getX(),dest->getY(),false,true,false);u->finishMoves();}
        else if(k==Swap){
            if(s->charges==3){std::vector<int> old=s->usedTargets;s->usedTargets.clear();
                for(size_t i=0;i<old.size();++i)GC.getMap().plotByIndexUnchecked(old[i])->updateYield();}
            if(t>=0){s->usedTargets.push_back(t);--s->charges;GC.getMap().plotByIndexUnchecked(t)->updateYield();}
        }
        else if(k==Masters){s->target=o;s->charges=0;p.updateYield();}
        else if(k==FourthRing){CvCity* c=buyer(p,t);CvPlot* pl=GC.getMap().plotByIndexUnchecked(t);c->BuyPlot(pl->getX(),pl->getY());}
        else if(k==Relocate){CvCity* old=p.getCapitalCity();CvCity* dest=p.getCity(t);
            BuildingTypes palace=(BuildingTypes)p.getCivilizationInfo().getCivilizationBuildings(GC.getCAPITAL_BUILDINGCLASS());
            if(old){old->GetCityBuildings()->SetNumRealBuilding(palace,0);old->GetCityBuildings()->SetNumFreeBuilding(palace,0);}
            dest->GetCityBuildings()->SetNumRealBuilding(palace,1);p.setCapitalCity(dest);s->lastTurn=now();OnCapital(p);p.updateYield();}
        else if(k==Corvee){levy(*p.getCity(t));s->lastTurn=now();}
        else if(k==Exchange){CvCity* a=p.getCity(t);CvCity* b=p.getCity(o);
            int aa=a->getProductionTimes100(),bb=b->getProductionTimes100();
            int na=std::min(bb,100*a->getProductionNeeded()),nb=std::min(aa,100*b->getProductionNeeded());
            a->changeProductionTimes100(na-aa);b->changeProductionTimes100(nb-bb);
            a->changeOverflowProductionTimes100(aa-nb);b->changeOverflowProductionTimes100(bb-na);s->lastTurn=(int)p.GetCurrentEra();}
        return true;
    }
    int Detail(int id,int k,int field){
        Owned* s=held(id,k);if(!s)return -1;
        if(k==Swap)return field<0 || field>=(int)s->usedTargets.size()?-1:s->usedTargets[field];
        if(k==Relocate)return s->lastTurn<0?0:std::max(0,s->lastTurn+amount(15)-now());
        if(k==Corvee)return s->lastTurn<0?0:std::max(0,s->lastTurn+amount(8)-now());
        if(k==Masters)return s->target;
        return -1;
    }
    void AutoUse(CvPlayer& p) {
        if(CanUse(p,Masters,-1,1))Use(p,Masters,-1,1);
        if(Remaining(p,Withdraw)){int it;for(CvUnit* u=p.firstUnit(&it);u;u=p.nextUnit(&it))
            if(u->GetCurrHitPoints()<=20 && CanUse(p,Withdraw,u->GetID(),0))Use(p,Withdraw,u->GetID(),0);}
        if(Remaining(p,Swap)){
            int it;for(CvCity* c=p.firstCity(&it);c;c=p.nextCity(&it))for(int i=1;i<NUM_CITY_PLOTS;++i){CvPlot* pl=c->GetCityCitizens()->GetCityPlotFromIndex(i);
                if(pl && c->GetCityCitizens()->IsWorkingPlot(pl) && pl->getYield(YIELD_FOOD)>=pl->getYield(YIELD_PRODUCTION)+3 &&
                    CanUse(p,Swap,pl->GetPlotIndex(),0))Use(p,Swap,pl->GetPlotIndex(),0);}}
        if(Remaining(p,Relocate)){CvCity* cap=p.getCapitalCity();CvCity* best=cap;int it;for(CvCity* c=p.firstCity(&it);c;c=p.nextCity(&it))
            if(best && c->getPopulation()>best->getPopulation()+3 && c->getDamage()==0)best=c;
            if(best && best!=cap)Use(p,Relocate,best->GetID(),0);}
        if(Remaining(p,Exchange)){int i,j;for(CvCity* c=p.firstCity(&i);c;c=p.nextCity(&i))for(CvCity* d=p.firstCity(&j);d;d=p.nextCity(&j))
            if(CanUse(p,Exchange,c->GetID(),d->GetID()) && c->getProductionTimes100()>d->getProductionTimes100()
                && d->getProductionNeeded()>0 && c->getProduction()>=d->getProductionNeeded()){Use(p,Exchange,c->GetID(),d->GetID());return;}}
    }
    bool SwapsFoodProduction(const CvPlot& plot) {
        Owned* swap=held(plot.getOwner(),Swap);
        return swap && !plot.isCity() && seen(swap->usedTargets,plot.GetPlotIndex());
    }
}
