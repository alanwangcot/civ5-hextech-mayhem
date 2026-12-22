#include "CvGameCoreDLLPCH.h"
#include "Internal.h"
namespace ChmPoolSG
{
    int CountSpecialists(const CvCity& c,bool distinct) {
        int n=0;
        for(int i=0;i<GC.getNumSpecialistInfos();++i){
            if(i==GC.getDEFAULT_SPECIALIST())continue;
            int count=c.GetCityCitizens()->GetSpecialistCount((SpecialistTypes)i);n+=distinct?(count>0):count;
        }
        return n;
    }
    static int adjacentWorked(const CvCity& c) {
        int n=0;
        for(int d=0;d<6;++d){CvPlot* p=plotDirection(c.getX(),c.getY(),(DirectionTypes)d);
            if(p && c.GetCityCitizens()->IsWorkingPlot(p))++n;}
        return n;
    }
    static bool singleOrder(const CvCity& c,int u,int b) {
        if(u==NO_UNIT && (b==NO_BUILDING || !organic(c,b)))return false;
        const CvPlayer& p=GET_PLAYER(c.getOwner());int it;
        for(const CvCity* other=p.firstCity(&it);other;other=p.nextCity(&it))
            if(other!=&c && ((u!=NO_UNIT && other->getProductionUnit()==u)||(b!=NO_BUILDING && other->getProductionBuilding()==b)))return false;
        return true;
    }
    // G141 Toll Road: each trade route from another team pays for the tiles of yours it crosses, outside cities,
    // up to 4 a route. The Gold is new; the route's owner keeps its full income.
    static int tolls(const CvPlayer& p) {
        CvGameTrade* trade=GC.getGame().GetGameTrade();int n=0;
        for(size_t i=0;i<trade->m_aTradeConnections.size();++i){const TradeConnection& r=trade->m_aTradeConnections[i];
            if(r.m_eOriginOwner==NO_PLAYER || GET_PLAYER(r.m_eOriginOwner).getTeam()==p.getTeam())continue;
            int tiles=0;
            for(size_t j=0;j<r.m_aPlotList.size() && tiles<4;++j){const CvPlot* pl=GC.getMap().plot(r.m_aPlotList[j].m_iX,r.m_aPlotList[j].m_iY);
                if(pl && pl->getOwner()==p.GetID() && !pl->isCity())++tiles;}
            n+=tiles;}
        return n;
    }
    static bool majorWar(const CvPlayer& p) {
        for(int i=0;i<MAX_MAJOR_CIVS;++i) {
            CvPlayer& other=GET_PLAYER((PlayerTypes)i);
            if(other.isAlive() && GET_TEAM(p.getTeam()).isAtWar(other.getTeam())) return true;
        }
        return false;
    }
    int PalaceYield(const CvCity& c,int y) {
        const int id=c.getOwner();const CvPlayer& p=GET_PLAYER(c.getOwner());int n=0;
        if(y!=YIELD_FOOD && y!=YIELD_PRODUCTION && y!=YIELD_SCIENCE && y!=YIELD_GOLD && y!=YIELD_CULTURE)return 0;
        if(y==YIELD_FOOD && Has(id,Table))n+=1+std::max(1,std::min(4,c.getPopulation()/4));
        if(Has(id,Letters)){if(y==YIELD_GOLD)++n;else if(y==YIELD_CULTURE)n+=std::min(5,p.getNumCities()-1);}
        if(y==YIELD_GOLD && Has(id,Toll))n+=tolls(p);
        if(y==YIELD_SCIENCE && Has(id,CatchUp)){
            ++n;TechTypes t=p.GetPlayerTechs()->GetCurrentResearch();
            if(t!=NO_TECH)for(int i=0;i<MAX_MAJOR_CIVS;++i){const CvPlayer& other=GET_PLAYER((PlayerTypes)i);
                if(other.isAlive() && other.getTeam()!=p.getTeam() && GET_TEAM(p.getTeam()).isHasMet(other.getTeam()) &&
                   GET_TEAM(other.getTeam()).GetTeamTechs()->HasTech(t))++n;}
        }
        if(y==YIELD_CULTURE && Has(id,Open)){int count=0;for(int i=0;i<MAX_MAJOR_CIVS;++i){const CvPlayer& o=GET_PLAYER((PlayerTypes)i);
            if(o.isAlive() && o.getTeam()!=p.getTeam() && GET_TEAM(p.getTeam()).IsAllowsOpenBordersToTeam(o.getTeam()))++count;}n+=std::min(4,2*count);}
        if(y==YIELD_CULTURE && Has(id,Export)){int count=0;for(int i=0;i<GC.getNumResourceInfos();++i)
            if(GC.getResourceInfo((ResourceTypes)i)->getResourceUsage()==RESOURCEUSAGE_LUXURY && p.getResourceExport((ResourceTypes)i)>0)++count;n+=std::min(4,count);}
        if(y==YIELD_GOLD && Has(id,Issues) && hasBuilding(c,"BUILDINGCLASS_MONUMENT"))n+=std::min(4,branches(p));
        if(Has(id,Relocate) && (y==YIELD_PRODUCTION || y==YIELD_CULTURE))n+=2;
        if((y==YIELD_SCIENCE || y==YIELD_CULTURE) && Has(id,PalaceFocus)){const Owned* f=held(id,PalaceFocus);n+=3+(f->aux>0?std::max(0,(int)p.GetCurrentEra()+1-f->aux):0);}
        if(y==YIELD_PRODUCTION && Has(id,PalaceScientist)){
            int b=type("BUILDING_CHM_PALACE_SCIENCE");if(b>=0)n+=c.GetCityCitizens()->GetNumSpecialistsInBuilding((BuildingTypes)b);
        }
        if((y==YIELD_FOOD || y==YIELD_CULTURE) && Has(id,Home))
            n+=majorWar(p) ? (y==YIELD_FOOD?2:0) : (y==YIELD_CULTURE?2:0);
        return n;
    }
    int CityYield(const CvCity& c,int y) {
        const int id=c.getOwner();const CvPlayer& p=GET_PLAYER(c.getOwner());int n=0;
        if(y!=YIELD_FOOD && y!=YIELD_PRODUCTION && y!=YIELD_SCIENCE && y!=YIELD_GOLD && y!=YIELD_CULTURE)return 0;
        if(y==YIELD_PRODUCTION && Has(id,Jobs) && c.GetCityCitizens()->GetNumDefaultSpecialists()>0) ++n;
        if(Has(id,Jobs) && (y==YIELD_FOOD || y==YIELD_GOLD))n+=c.GetCityCitizens()->GetNumDefaultSpecialists();
        const bool fallowFood=y==YIELD_FOOD && Has(id,Fallow),lumber=(y==YIELD_FOOD || y==YIELD_CULTURE) && Has(id,Lumber);
        bool fallowWorked=false,lumberWorked=false;
        if(fallowFood || lumber)
            for(int i=1;i<NUM_CITY_PLOTS;++i){CvPlot* pl=c.GetCityCitizens()->GetCityPlotFromIndex(i);if(!pl || !c.GetCityCitizens()->IsWorkingPlot(pl))continue;
                fallowWorked=fallowWorked || (pl->isFlatlands() && (pl->getTerrainType()==type("TERRAIN_GRASS") || pl->getTerrainType()==type("TERRAIN_PLAINS")) &&
                    pl->getResourceType(p.getTeam())==NO_RESOURCE && pl->getImprovementType()==NO_IMPROVEMENT);
                lumberWorked=lumberWorked || (pl->getImprovementType()==type("IMPROVEMENT_LUMBERMILL") && !pl->IsImprovementPillaged());}
        if(fallowFood && fallowWorked)n+=GET_TEAM(p.getTeam()).GetTeamTechs()->HasTech((TechTypes)type("TECH_POTTERY"))?2:1;
        if(lumber && lumberWorked)n+=y==YIELD_FOOD?2:1;
        if(!c.isCapital() && y==YIELD_PRODUCTION && Has(id,Home) && majorWar(p)) ++n;
        if(Has(id,Studies) && (y==YIELD_PRODUCTION || y==YIELD_SCIENCE) && CountSpecialists(c,true)>=2)n+=2;
        if((y==YIELD_PRODUCTION || y==YIELD_SCIENCE) && Has(id,Library)){
            bool library=hasBuilding(c,"BUILDINGCLASS_LIBRARY");if(y==(library?YIELD_PRODUCTION:YIELD_SCIENCE))n+=2;}
        if((y==YIELD_SCIENCE || y==YIELD_CULTURE) && Has(id,Spy)){CvPlayerEspionage* e=p.GetEspionage();
            for(uint i=0;i<e->m_aSpyList.size();++i){const CvEspionageSpy& s=e->m_aSpyList[i];if(s.m_eSpyState==SPY_STATE_COUNTER_INTEL &&
                s.m_iCityX==c.getX() && s.m_iCityY==c.getY())n+=6;}}
        if((y==YIELD_SCIENCE || y==YIELD_CULTURE) && Has(id,Writings)){int w=c.GetCityBuildings()->GetNumGreatWorks(CvTypes::getGREAT_WORK_SLOT_LITERATURE());
            if(y==YIELD_SCIENCE)n+=4*w;else if(!w && hasBuilding(c,"BUILDINGCLASS_UNIVERSITY"))n+=2;}
        if((y==YIELD_SCIENCE || y==YIELD_PRODUCTION) && Has(id,Seats)) {
            for(int i=0;i<GC.getNumBuildingInfos();++i){CvBuildingEntry* e=GC.getBuildingInfo((BuildingTypes)i);
                if(!e || e->GetSpecialistType()!=type("SPECIALIST_ENGINEER") || !c.GetCityBuildings()->GetNumBuilding((BuildingTypes)i))continue;
                int work=c.GetCityCitizens()->GetNumSpecialistsInBuilding((BuildingTypes)i),slots=c.GetCityCitizens()->GetNumSpecialistsAllowedByBuilding(*e);
                n+=2*(y==YIELD_SCIENCE?work:std::max(0,slots-work));}
        }
        if(y==YIELD_SCIENCE && Has(id,Office) && CountSpecialists(c,false)>0)n+=2;
        if(y==YIELD_PRODUCTION && Has(id,Avoid) && c.GetCityCitizens()->IsForcedAvoidGrowth() && !c.isFoodProduction()){
            int spare=c.foodDifferenceTimes100(false);n+=std::min(12,std::max(0,spare)/100);}
        return n;
    }
    int PlotYield(const CvPlot& pl,int id,int imp,int y) {
        if(id==NO_PLAYER)return 0;
        int n=0;
        if(Has(id,Tourist) && pl.getOwner()==id && pl.IsNaturalWonder() &&
           GC.getFeatureInfo(pl.getFeatureType())->getYieldChange(y)>0)n+=2;
        if((y==YIELD_FOOD || y==YIELD_PRODUCTION) && Has(id,OneTile) && !pl.isCity()) {
            CvCity* c=pl.getWorkingCity();if(c && c->getOwner()==id && c->GetCityCitizens()->IsWorkingPlot(&pl)){
                int k=0;for(int i=1;i<NUM_CITY_PLOTS && k<2;++i){CvPlot* v=c->GetCityCitizens()->GetCityPlotFromIndex(i);
                    if(v && c->GetCityCitizens()->IsWorkingPlot(v))++k;}if(k==1)n+=y==YIELD_FOOD?2:1;}
        }
        return n;
    }
    int CenterYield(const CvCity& c,int y) {
        const int id=c.getOwner();int n=0;
        if((y==YIELD_GOLD && Has(id,Shop))||(y==YIELD_PRODUCTION && Has(id,Roads))){
            int count=0;for(int d=0;d<6;++d){CvPlot* pl=plotDirection(c.getX(),c.getY(),(DirectionTypes)d);
                if(pl && pl->getOwner()==id && (y==YIELD_GOLD?(pl->getImprovementType()!=NO_IMPROVEMENT && !pl->IsImprovementPillaged()):(pl->getRouteType()!=NO_ROUTE && !pl->IsRoutePillaged())))++count;}n+=std::min(2,count);
        }
        if((y==YIELD_FOOD || y==YIELD_CULTURE) && Has(id,Quiet)){
            bool alone=true;
            for(int dx=-3;dx<=3 && alone;++dx)for(int dy=-3;dy<=3;++dy){CvPlot* pl=plotXYWithRangeCheck(c.getX(),c.getY(),dx,dy,3);
                if(pl && pl->isOwned() && pl->getOwner()!=id){alone=false;break;}}
            if(alone)++n;
        }
        return n;
    }
    void RefreshCenters(const CvPlot& changed,int radius) {
        if(!GC.getGame().isFinalInitialized()) return;
        for(int dx=-radius;dx<=radius;++dx) for(int dy=-radius;dy<=radius;++dy) {
            CvPlot* plot=plotXYWithRangeCheck(changed.getX(),changed.getY(),dx,dy,radius);
            if(plot && plot!=&changed && plot->isCity()) plot->updateYield();
        }
    }
    int FlatProduction(const CvPlot& plot) {
        const CvCity* c=plot.getPlotCity();
        if(!c || !plot.isFlatlands() || !Has(c->getOwner(),Flat)) return 0;
        CvPlayer& p=GET_PLAYER(c->getOwner());int it;
        for(CvCity* other=p.firstCity(&it);other;other=p.nextCity(&it))
            if(other->plot()->isFlatlands() && newer(c,other)) return 1;
        return 2;
    }
    int CityStrength(const CvCity& c,int base,bool ranged, ChmCombat::Rows* rows) {
        if(Has(c.getOwner(),Shelter))base+=100*ChmCombat::bonus(rows,Shelter,std::min(25,c.getPopulation()/2),"flatStrength");
        if(Has(c.getOwner(),Defense))base+=100*ChmCombat::bonus(rows,Defense,std::min(12,3*adjacentWorked(c)),"flatStrength");
        if(!ranged && Has(c.getOwner(),Empty) && !c.GetGarrisonedUnit())base=base*(100+ChmCombat::bonus(rows,Empty,50))/100;
        return base;
    }
    int FoodDifference(const CvCity& c,int base) {
        if(base<0 && Has(c.getOwner(),Pantry))return std::min(0,base+200);
        return base;
    }
    int CityModifier(const CvCity& c,int y) {
        return y==YIELD_SCIENCE && Has(c.getOwner(),Unarmed) && !strategic(GET_PLAYER(c.getOwner()))?15:0;
    }
    int BuildModifier(const CvCity& c,int u,int b) {
        int n=0;
        if(Has(c.getOwner(),UniqueOrder) && singleOrder(c,u,b))n+=15;
        if(u!=NO_UNIT && c.isCapital() && Has(c.getOwner(),Bags)){CvUnitEntry* e=GC.getUnitInfo((UnitTypes)u);
            if(e->GetCombat()>0 || e->GetRangedCombat()>0)n+=5;}
        if(b!=NO_BUILDING && Has(c.getOwner(),National) && c.isCapital() && isNationalWonderClass(GC.getBuildingInfo((BuildingTypes)b)->GetBuildingClassInfo()))n+=25;
        if(u!=NO_UNIT && Has(c.getOwner(),LocalDelivery)){
            int k=GC.getUnitInfo((UnitTypes)u)->GetUnitClassType();
            if(k==type("UNITCLASS_WORKER")||k==type("UNITCLASS_SETTLER")||k==type("UNITCLASS_CARAVAN")||k==type("UNITCLASS_CARGO_SHIP"))n+=30;}
        // P139: non-nuclear military units.
        if(u!=NO_UNIT && Has(c.getOwner(),FirstPromote)){CvUnitEntry* e=GC.getUnitInfo((UnitTypes)u);
            if((e->GetCombat()>0 || e->GetRangedCombat()>0) && e->GetNukeDamageLevel()<0)n+=15;}
        // S69 Wonder Race.
        if(b!=NO_BUILDING && Has(c.getOwner(),269) && isWorldWonderClass(GC.getBuildingInfo((BuildingTypes)b)->GetBuildingClassInfo()))n+=5;
        return n;
    }
    int BuyPrice(const CvCity& c,int u,int b,int cost) {
        if(!Has(c.getOwner(),Buy) || cost<=0)return cost;
        int invested=0;
        if(u!=NO_UNIT && c.getProductionUnit()==u)invested=c.getUnitProduction((UnitTypes)u);
        else if(b!=NO_BUILDING && c.getProductionBuilding()==b && organic(c,b))invested=c.GetCityBuildings()->GetBuildingProduction((BuildingTypes)b);
        return std::max((cost+3)/4,cost-invested*2);
    }
}
