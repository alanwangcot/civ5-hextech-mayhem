#include "CvGameCoreDLLPCH.h"
#include "PoolPInternal.h"
#include "CvPolicyClasses.h"
#include "CvTradeClasses.h"
#include "CvTraitClasses.h"

namespace ChmPoolP {
bool inTopThree(const CvCity& c) {
    int it,ahead=0;CvPlayer& p=GET_PLAYER(c.getOwner());
    for(CvCity* x=p.firstCity(&it);x;x=p.nextCity(&it))
        if(x->getPopulation()>c.getPopulation() || (x->getPopulation()==c.getPopulation() && x->GetID()<c.GetID())) ++ahead;
    return ahead<3;
}
int spareLux(CvPlayer& p) {
    int copies=0;
    for(int i=0;i<GC.getNumResourceInfos();++i) if(GC.getResourceInfo((ResourceTypes)i)->getResourceUsage()==RESOURCEUSAGE_LUXURY)
        copies+=std::max(0,p.getNumResourceTotal((ResourceTypes)i,false)-1);
    return std::min(5,copies);
}
int barracksCount(const CvCity& c) {
    return hasClass(c,"BUILDINGCLASS_BARRACKS")+hasClass(c,"BUILDINGCLASS_ARMORY")+hasClass(c,"BUILDINGCLASS_MILITARY_ACADEMY");
}
static int resources(const CvCity& c,std::set<int>& set,bool bonus) {
    for(int i=1;i<NUM_CITY_PLOTS;++i) {
        CvPlot* t=c.GetCityCitizens()->GetCityPlotFromIndex(i);if(!worked(c,t)) continue;
        ResourceTypes r=t->getResourceType(c.getTeam());
        if(r==NO_RESOURCE) continue;
        if(bonus && (GC.getResourceInfo(r)->getResourceUsage()!=RESOURCEUSAGE_BONUS ||
            t->getImprovementType()==NO_IMPROVEMENT || t->IsImprovementPillaged() ||
            !GC.getImprovementInfo(t->getImprovementType())->IsImprovementResourceTrade(r))) continue;
        set.insert(r);
    }
    return (int)set.size();
}
static int countBuilding(CvPlayer& p,const char* cls) {
    int it,n=0;for(CvCity* c=p.firstCity(&it);c;c=p.nextCity(&it)) if(hasClass(*c,cls)) ++n;
    return n;
}
static int sinceMoved(const CvCity& c) {
    World& data=GC.getGame().GetChmEngine().poolPWorld();
    int n=0;
    for(int i=0;i<GC.getNumBuildingInfos();++i) {
        BuildingTypes b=(BuildingTypes)i;
        if(!c.GetCityBuildings()->GetNumBuilding(b)) continue;
        CvBuildingEntry* entry=GC.getBuildingInfo(b);
        for(int slot=0;slot<entry->GetGreatWorkCount();++slot) {
            int w=c.GetCityBuildings()->GetBuildingGreatWork((BuildingClassTypes)entry->GetBuildingClassType(),slot);
            std::map<int,int>::const_iterator src=data.workOrigins.find(w);
            if(src!=data.workOrigins.end() && src->second!=key(c)) ++n;
        }
    }
    return n;
}
static int wonderYields(const CvCity& c,bool age) {
    int n=0;World& data=GC.getGame().GetChmEngine().poolPWorld();
    for(int i=0;i<GC.getNumBuildingInfos();++i) {
        if(!c.GetCityBuildings()->GetNumBuilding((BuildingTypes)i) || (!national(i) && !worldWonder(i))) continue;
        if(!age) {++n;continue;}
        std::map<std::pair<int,int>,int>::const_iterator t=data.wonderEras.find(std::make_pair(key(c),GC.getBuildingInfo((BuildingTypes)i)->GetBuildingClassType()));
        if(t!=data.wonderEras.end()) n+=std::max(0,std::min(6,GET_PLAYER(c.getOwner()).GetCurrentEra()-t->second));
    }
    return n;
}
static int records(Owned* item,int k) {
    if(!item) return 0;
    std::map<int,int>::const_iterator it=item->cityCredits.find(k);
    return it==item->cityCredits.end()?0:it->second;
}
int PalaceYield(const CvCity& c,int y) {
    const int owner=c.getOwner();if(owner<0 || owner>=MAX_MAJOR_CIVS) return 0;
    CvPlayer& p=GET_PLAYER(c.getOwner());
    int it,n=0;const bool prod=y==YIELD_PRODUCTION,food=y==YIELD_FOOD,sci=y==YIELD_SCIENCE,gold=y==YIELD_GOLD,cult=y==YIELD_CULTURE;
    if(!prod && !food && !sci && !gold && !cult) return 0;
    if(prod && has(owner,Rising) && p.getNumCities()==1) n+=4;
    if(cult && has(owner,PostRoad)) n+=3;
    if((sci || gold || cult) && has(owner,Collector)) {
        std::set<int> types;for(CvCity* x=p.firstCity(&it);x;x=p.nextCity(&it)) resources(*x,types,false);
        n+=2*std::min(6,(int)types.size());
    }
    if((gold || prod) && has(owner,Spare)) n+=3*spareLux(p);
    if(prod && has(owner,Standard)) n+=std::min(18,p.GetTreasury()->GetGold()/speed(27));
    if(gold && has(owner,RedInk)) n+=4;
    if(food && has(owner,Breadwinner)) n+=2;
    if(!gold && has(owner,Built)) {
        // A bonus can arrive after a regular pick in the same round. Count back to the
        // acquisition itself, so only a regular pick of Built gives an immediate stack.
        const std::vector<chm::Event>& events=GC.getGame().GetChmEngine().draft().history();
        for(size_t i=events.size();i>0;--i) {
            const chm::Event& e=events[i-1];
            if(e.player!=owner) continue;
            const bool regular=e.action==chm::Pick || e.action==chm::Auto;
            if(regular) n+=(sci || cult) ? 1 : 2;
            if(e.card==Built && (regular || e.action==chm::Bonus || e.action==chm::DevGrant)) break;
        }
    }
    if(cult) {
        n+=honoursBonus(owner);
        Owned* v=held(owner,Songs);if(v) n+=v->aux;
    }
    return n;
}
int wealthScience100(const CvCity& c) {
    const int goldRate=c.getProductionToYieldModifier(YIELD_GOLD);
    if(!goldRate || c.getProductionProcess()!=type("PROCESS_WEALTH") || !has(c.getOwner(),Wealth)) return 0;
    // Match BNW's process Gold in hundredths before taking half.
    const int gold100=c.getYieldRateTimes100(YIELD_PRODUCTION,false)*goldRate/100;
    return gold100/2;
}
int cityYield(const CvCity& c,int y) {
    const int owner=c.getOwner();if(owner<0 || owner>=MAX_MAJOR_CIVS) return 0;
    CvPlayer& p=GET_PLAYER(c.getOwner());const bool cap=c.isCapital();
    int it,n=0;const bool prod=y==YIELD_PRODUCTION,food=y==YIELD_FOOD,sci=y==YIELD_SCIENCE,gold=y==YIELD_GOLD,cult=y==YIELD_CULTURE;
    if(!prod && !food && !sci && !gold && !cult) return 0;
    if(prod && has(owner,Rising) && !cap && p.getCapitalCity()) {
        CvCity* latest=NULL;
        for(CvCity* x=p.firstCity(&it);x;x=p.nextCity(&it)) if(!x->isCapital() && (!latest ||
            x->getGameTurnAcquired()>latest->getGameTurnAcquired() ||
            (x->getGameTurnAcquired()==latest->getGameTurnAcquired() && x->GetID()>latest->GetID()))) latest=x;
        // Half the capital's base Production, up to 20, during the first 10 Quick turns (scaled by speed)
        // after the city was founded or acquired.
        if(latest==&c && GC.getGame().getGameTurn()-c.getGameTurnAcquired()<speed(10))
            n+=std::min(20,p.getCapitalCity()->getBaseYieldRate(YIELD_PRODUCTION)/2);
    }
    if(!cap && gold && has(owner,PostRoad) && p.IsCapitalConnectedToCity(const_cast<CvCity*>(&c))) n+=c.getPopulation()/2;
    if(cult && has(owner,Numbers) && inTopThree(c)) n+=std::min(3,c.getPopulation()/4);
    if((sci || prod || cult) && has(owner,Finish)) n+=2*p.GetPlayerPolicies()->GetNumPolicyBranchesFinished();
    if(has(owner,Franchise)) {
        const char* cls=gold?"BUILDINGCLASS_MARKET":"BUILDINGCLASS_BANK";
        if((gold || prod) && hasClass(c,cls)) n+=(gold?2:1)*std::min(3,countBuilding(p,cls));
    }
    if(sci && has(owner,Arts)) n+=3*barracksCount(c);
    if((food || prod) && records(held(owner,NewGame),key(c))) n+=2;
    if(food && has(owner,Feast)) {std::set<int> types;n+=2*std::min(4,resources(c,types,true));}
    if((prod || sci) && has(owner,ArtTour)) n+=3*sinceMoved(c);
    if(prod || cult) n+=3*std::min(3,records(held(owner,History),key(c)));
    if(sci && has(owner,Curriculum) && hasClass(c,"BUILDINGCLASS_LIBRARY") && !hasClass(c,"BUILDINGCLASS_NATIONAL_COLLEGE")) {
        for(CvCity* x=p.firstCity(&it);x;x=p.nextCity(&it)) if(hasClass(*x,"BUILDINGCLASS_NATIONAL_COLLEGE"))
            n+=2*std::min(2,x->GetCityCitizens()->GetSpecialistCount((SpecialistTypes)type("SPECIALIST_SCIENTIST")));
    }
    if((food || prod) && has(owner,Heritage)) n+=(food?2:1)*wonderYields(c,false);
    if((prod || sci) && has(owner,Foundry) && hasClass(c,"BUILDINGCLASS_WORKSHOP")) {
        int mines=0;for(int i=1;i<NUM_CITY_PLOTS && mines<2;++i) {CvPlot* t=c.GetCityCitizens()->GetCityPlotFromIndex(i);
            if(worked(c,t) && t->getImprovementType()==type("IMPROVEMENT_MINE") && !t->IsImprovementPillaged()) ++mines;}
        if(mines>=2) n+=std::min(6,c.getPopulation()/3);
    }
    return n;
}
int tourism(const CvCity& c) {return has(c.getOwner(),Heritage)?wonderYields(c,true):0;}
// P94 needs at least 3 different types of improvement on the neighbouring tiles the owner's cities
// can work. City centers hold no improvement; tiles beyond every city's third ring have no working city.
static bool mixedUse(const CvPlot& t,int owner) {
    int types[3],count=0;
    for(int d=0;d<6 && count<3;++d) {
        CvPlot* adjacent=plotDirection(t.getX(),t.getY(),(DirectionTypes)d);
        if(!adjacent || adjacent->getOwner()!=owner || !adjacent->getWorkingCity() || adjacent->IsImprovementPillaged() ||
           adjacent->getImprovementType()==NO_IMPROVEMENT) continue;
        if(std::find(types,types+count,adjacent->getImprovementType())==types+count) types[count++]=adjacent->getImprovementType();
    }
    return count==3;
}
// P94 raises the yield the tile's terrain and improvement give most of; the earlier yield type wins a tie.
static int zoningYield(const CvPlot& t,int owner,int improvement) {
    const TeamTypes team=GET_PLAYER((PlayerTypes)owner).getTeam();
    const ImprovementTypes built=(ImprovementTypes)improvement;
    int best=YIELD_FOOD,most=INT_MIN;
    for(int y=0;y<NUM_YIELD_TYPES;++y) {
        const int amount=t.calculateNatureYield((YieldTypes)y,team)+t.calculateImprovementYieldChange(built,(YieldTypes)y,(PlayerTypes)owner);
        if(amount>most) {most=amount;best=y;}
    }
    return best;
}
// P93 and G132 skip tiles that yield nothing on their own, such as flat Desert.
static bool baseYield(const CvPlot& t,int owner,bool ignoreFeature=false) {
    const TeamTypes team=GET_PLAYER((PlayerTypes)owner).getTeam();
    for(int y=0;y<NUM_YIELD_TYPES;++y) if(t.calculateNatureYield((YieldTypes)y,team,ignoreFeature)>0) return true;
    return false;
}
int plotYield(const CvPlot& t,int owner,int improvement,int y,bool ignoreFeature) {
    if(owner<0 || owner>=MAX_MAJOR_CIVS || t.isCity()) return 0;
    int n=0;
    if((y==YIELD_FOOD || y==YIELD_PRODUCTION) && !t.isWater() && improvement==NO_IMPROVEMENT && t.getImprovementType()==NO_IMPROVEMENT &&
       has(owner,Campus) && t.getResourceType(GET_PLAYER((PlayerTypes)owner).getTeam())==NO_RESOURCE) {
        CvCity* city=t.getWorkingCity();
        if(city && city->getOwner()==owner && !city->isCapital()) {
            // Compare the terrain and feature before any augment bonuses. A chop previews the bare tile.
            const int food=t.calculateNatureYield(YIELD_FOOD,NO_TEAM,ignoreFeature);
            const int production=t.calculateNatureYield(YIELD_PRODUCTION,NO_TEAM,ignoreFeature);
            const int bonus=food>=production ? YIELD_FOOD : YIELD_PRODUCTION;
            if(y==bonus && (food || production || baseYield(t,owner,ignoreFeature))) ++n;
        }
    }
    if(improvement!=NO_IMPROVEMENT && has(owner,Zoning) && mixedUse(t,owner) && y==zoningYield(t,owner,improvement)) ++n;
    if((y==YIELD_PRODUCTION || y==YIELD_GOLD) && has(owner,OuterRing)) {
        CvCity* c=t.getWorkingCity();if(c && c->getOwner()==owner && distance(t,*c->plot())==3) ++n;
    }
    if((y==YIELD_PRODUCTION || y==YIELD_GOLD) && improvement!=NO_IMPROVEMENT && has(owner,Imports)) {
        const int r=t.getResourceType(GET_PLAYER((PlayerTypes)owner).getTeam());
        if(r!=NO_RESOURCE && GC.getResourceInfo((ResourceTypes)r)->getResourceUsage()==RESOURCEUSAGE_STRATEGIC &&
           GC.getImprovementInfo((ImprovementTypes)improvement)->IsImprovementResourceTrade(r)) n+=2;
    }
    if(y==YIELD_FOOD && has(owner,Breadwinner)) {
        CvCity* capital=t.getWorkingCity();
        if(capital && capital->getOwner()==owner && capital->isCapital() && distance(t,*capital->plot())==1 && baseYield(t,owner)) ++n;
    }
    return n;
}
int centerYield(const CvPlot& t,int owner,int y) {
    if(y!=YIELD_FOOD && y!=YIELD_PRODUCTION) return 0;
    int n=0;
    if(y==YIELD_PRODUCTION && has(owner,BarracksTown)) {
        for(int d=0;d<NUM_DIRECTION_TYPES && n<5;++d) {
            const CvPlot* tile=plotDirection(t.getX(),t.getY(),(DirectionTypes)d);
            if(!tile) continue;
            for(int i=0;i<tile->getNumUnits() && n<5;++i) {
                const CvUnit* u=tile->getUnitByIndex(i);
                if(u && u->getOwner()==owner && !u->isDelayedDeath() && barracksGuard(*u)) ++n;
            }
        }
    }
    if(has(owner,Living))
        n+=((t.getTerrainType()==type("TERRAIN_GRASS") && y==YIELD_PRODUCTION) ||
            (t.getTerrainType()==type("TERRAIN_PLAINS") && y==YIELD_FOOD)) ? 2:1;
    return n;
}
int PalaceHappiness(const CvCity& c) {
    return has(c.getOwner(),Pride) && ChmEffects::HasPalace(c) ? 4 : 0;
}
int happy(CvPlayer& p) {
    int n=0,it,owner=p.GetID();
    if(has(owner,Spare)) n+=2*spareLux(p);
    if(p.getCapitalCity()) n+=PalaceHappiness(*p.getCapitalCity())+(has(owner,HomeRule)?4:0);
    if(!has(owner,PostRoad) && !has(owner,Numbers) && !has(owner,Feast)) return n;
    int roads=0;
    for(CvCity* c=p.firstCity(&it);c;c=p.nextCity(&it)) {
        if(has(owner,PostRoad) && !c->isCapital() && p.IsCapitalConnectedToCity(c)) roads+=2;
        if(has(owner,Numbers) && inTopThree(*c)) n+=std::min(3,c->getPopulation()/4);
        if(has(owner,Feast)) n+=c->getPopulation()/4;
    }
    return n+std::min(10,roads); // P85: up to +10 Happiness.
}
int yieldModifier(const CvCity& c,int y) {
    return (y==YIELD_PRODUCTION || y==YIELD_SCIENCE) && has(c.getOwner(),Pride) && c.GetWeLoveTheKingDayCounter()>0 ? 25:0;
}
}
