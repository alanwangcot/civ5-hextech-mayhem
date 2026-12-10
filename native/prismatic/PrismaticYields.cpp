#include "CvGameCoreDLLPCH.h"
#include "CHMPrismatic.h"
#include "../effects/CHMCities.h"
#include "CvPlayerAI.h"
#include "CvCity.h"
#include "CvPlot.h"
#include "CvCityCitizens.h"
#include "CvGameCoreUtils.h"
#include "CvBuildingClasses.h"
#include "CvImprovementClasses.h"
#include "CvCultureClasses.h"
#include "CvTypes.h"
#include "CvReligionClasses.h"
#include "CvTradeClasses.h"
#include "CvCityConnections.h"
#include <algorithm>

namespace ChmPrismatic
{
    using ChmEffects::Owned;
    static int id(const char* key) { return GC.getInfoTypeForString(key); }
    static Owned* owned(int p,int card) { return GC.getGame().GetChmEffects().Find(p,card); }
    static int buildings(const CvCity& c,const char* key) {
        return c.GetCityBuildings()->GetNumBuilding((BuildingTypes)id(key));
    }
    static bool adjacent(const CvCity& c,bool mountain) {
        for(int i=0;i<NUM_DIRECTION_TYPES;++i) {
            CvPlot* t=plotDirection(c.getX(),c.getY(),(DirectionTypes)i);
            if(t && (mountain ? t->isMountain() : (t->isLake() || t->getFeatureType()==id("FEATURE_OASIS")))) return true;
        }
        return false;
    }
    bool IceWork(const CvCity& c,const CvPlot& t) {
        return t.getOwner()==c.getOwner() && t.isWater() && t.getFeatureType()==id("FEATURE_ICE") && Has(c.getOwner(),Ice);
    }
    int PlotYield(const CvPlot& t,int owner,int feature,int improvement,int y) {
        if(owner<0 || owner>=MAX_MAJOR_CIVS) return 0;
        int n=0;
        // Check ownership before the type-name lookups: this runs for every plot yield.
        if((y==YIELD_FOOD || y==YIELD_PRODUCTION || y==YIELD_GOLD || y==YIELD_CULTURE) &&
           Has(owner,Pearls) && improvement==id("IMPROVEMENT_FISHING_BOATS")) {
            int r=t.getResourceType();if(r==id("RESOURCE_PEARLS") || r==id("RESOURCE_CRAB") || r==id("RESOURCE_WHALE")) n+=2;
        }
        if((y==YIELD_FOOD || y==YIELD_PRODUCTION || y==YIELD_SCIENCE || y==YIELD_GOLD) && Has(owner,Ice) &&
           t.isWater() && feature==id("FEATURE_ICE")) n+=5;
        if(y==YIELD_CULTURE && Has(owner,Caravan) && t.getTerrainType()==id("TERRAIN_DESERT")) n+=2;
        if(y==YIELD_PRODUCTION && Has(owner,Canal) && !t.isCity() && improvement==id("IMPROVEMENT_FARM")) {
            CvCity* c=t.getWorkingCity();
            if(c && c->getOwner()==owner && adjacent(*c,false)) ++n;
        }
        return n;
    }
    int CenterYield(const CvPlot& t,int owner,int y) {
        CvCity* c=t.getPlotCity();
        return c && y==YIELD_PRODUCTION && c->getOwner()==owner && Has(owner,Canal) && adjacent(*c,false) ? 1 : 0;
    }
    static bool calculatingMasterwork = false;
    static bool refreshingMasterwork = false;

    bool MasterworkDoubles(CvPlot& plot) {
        if(calculatingMasterwork || plot.getOwner()<0 || plot.getOwner()>=MAX_MAJOR_CIVS ||
           !Has(plot.getOwner(),Masterwork)) return false;
        CvCity* city=plot.getWorkingCity();
        if(!city || city->getOwner()!=plot.getOwner() || !city->GetCityCitizens()->IsWorkingPlot(&plot)) return false;
        if(plot.getImprovementType()==NO_IMPROVEMENT || plot.IsImprovementPillaged() ||
           !GC.getImprovementInfo(plot.getImprovementType())->IsCreatedByGreatPerson()) return false;

        calculatingMasterwork=true;
        int best=0,index=INT_MAX;
        for(int i=1;i<NUM_CITY_PLOTS;++i) {
            CvPlot* candidate=city->GetCityCitizens()->GetCityPlotFromIndex(i);
            if(!candidate || candidate->getWorkingCity()!=city || candidate->getOwner()!=city->getOwner() ||
               candidate->getImprovementType()==NO_IMPROVEMENT || candidate->IsImprovementPillaged() ||
               !GC.getImprovementInfo(candidate->getImprovementType())->IsCreatedByGreatPerson() ||
               !city->GetCityCitizens()->IsWorkingPlot(candidate)) continue;
            int sum=0;
            for(int y=0;y<NUM_YIELD_TYPES;++y) sum+=candidate->calculateYield((YieldTypes)y,false);
            if(sum>best || (sum==best && candidate->GetPlotIndex()<index)) {
                best=sum;
                index=candidate->GetPlotIndex();
            }
        }
        calculatingMasterwork=false;
        return plot.GetPlotIndex()==index;
    }

    void RefreshMasterwork(CvCity* city) {
        if(refreshingMasterwork || !city || !Has(city->getOwner(),Masterwork)) return;
        refreshingMasterwork=true;
        for(int i=1;i<NUM_CITY_PLOTS;++i) {
            CvPlot* plot=city->GetCityCitizens()->GetCityPlotFromIndex(i);
            if(plot && plot->getWorkingCity()==city && plot->getImprovementType()!=NO_IMPROVEMENT &&
               GC.getImprovementInfo(plot->getImprovementType())->IsCreatedByGreatPerson()) plot->updateYield();
        }
        refreshingMasterwork=false;
    }
    static int followers(const CvCity& holy,bool foreign) {
        CvGameReligions* religions=GC.getGame().GetGameReligions();
        ReligionTypes r=religions->GetReligionCreatedByPlayer(holy.getOwner());
        if(r<=RELIGION_PANTHEON) return 0;
        const CvReligion* religion=religions->GetReligion(r,holy.getOwner());
        if(!religion || religion->m_iHolyCityX!=holy.getX() || religion->m_iHolyCityY!=holy.getY()) return 0;
        int n=religions->GetNumCitiesFollowing(r);
        if(foreign) {
            CvPlayer& p=GET_PLAYER(holy.getOwner());int i;
            for(CvCity* c=p.firstCity(&i);c;c=p.nextCity(&i)) if(c->GetCityReligions()->GetReligiousMajority()==r) --n;
        }
        return n;
    }
    void UpdateSeaConnections(CvPlayer& p) {
        Owned* item=owned(p.GetID(),Harbor);if(!item) return;
        item->usedTargets.clear();CvCity* cap=p.getCapitalCity();if(!cap) return;
        CvCityConnections* connections=p.GetCityConnections();
        uint a=connections->GetIndexFromCity(cap);int iter;
        for(CvCity* city=p.firstCity(&iter);city;city=p.nextCity(&iter)) {
            if(city==cap) continue;
            CvCityConnections::RouteInfo* link=connections->GetRouteInfo(a,connections->GetIndexFromCity(city));
            // A mixed road/harbor connection can supply an inland city as well.
            if((link && (link->m_cRouteState & CvCityConnections::HAS_WATER_ROUTE)) ||
               (city->IsRouteToCapitalConnected() && !p.IsCityConnectedToCity(cap,city,NO_ROUTE,true)))
                item->usedTargets.push_back(city->GetID());
        }
    }
    int TradeYield(int player,int domain,int kind,int y,bool origin,int x,int ypos,int base) {
        if(player<0) return base;
        CvPlot* t=GC.getMap().plot(x,ypos);
        if(origin && domain==DOMAIN_LAND && y==YIELD_GOLD && Has(player,Caravan) && t && t->getTerrainType()==id("TERRAIN_DESERT")) base+=300;
        if(!origin && kind==TRADE_CONNECTION_FOOD && y==YIELD_FOOD && Has(player,Bread) && t &&
           t->getPlotCity() && t->getPlotCity()->isCapital()) base*=2;
        return base;
    }
    // P55: +2 Production, Science and Culture for each Turtle Ship kill credited to this city.
    static int turtleYield(const CvCity& c,int y) {
        if(y!=YIELD_PRODUCTION && y!=YIELD_SCIENCE && y!=YIELD_CULTURE) return 0;
        Owned* turtle=owned(c.getOwner(),Turtle);if(!turtle) return 0;
        std::map<int,int>::const_iterator kills=turtle->cityCredits.find(c.GetID());
        return kills==turtle->cityCredits.end() ? 0 : 2*kills->second;
    }
    int CityYield(const CvCity& c,int y) {
        int p=c.getOwner();if(p<0 || p>=MAX_MAJOR_CIVS) return 0;
        int n=0;
        if(y==YIELD_CULTURE && Has(p,Pantheon)) n+=2*followers(c,false);
        if((y==YIELD_CULTURE || y==YIELD_PRODUCTION) && c.isCapital() && Has(p,Palace))
            n+=std::min(12,std::max(0,GET_PLAYER((PlayerTypes)p).GetExcessHappiness())/2);
        if(y==YIELD_PRODUCTION) {
            if(Has(p,Alpine) && buildings(c,"BUILDING_WORKSHOP") && adjacent(c,true)) n+=3;
            Owned* ports=owned(p,Harbor);
            if(ports && !c.isCapital() && std::find(ports->usedTargets.begin(),ports->usedTargets.end(),c.GetID())!=ports->usedTargets.end()) n+=3;
            if(c.isCapital() && Has(p,Parade) && GET_TEAM(c.getTeam()).getAtWarCount(false)==0)
                n+=2*c.GetCityBuildings()->GetNumGreatWorks(CvTypes::getGREAT_WORK_SLOT_ART_ARTIFACT());
        }
        n+=turtleYield(c,y);
        if(y==YIELD_FOOD && Has(p,Circus)) {
            n+=buildings(c,"BUILDING_CIRCUS");
            BuildingTypes colosseum=(BuildingTypes)GET_PLAYER((PlayerTypes)p).getCivilizationInfo().getCivilizationBuildings(id("BUILDINGCLASS_COLOSSEUM"));
            if(colosseum!=NO_BUILDING) n+=2*c.GetCityBuildings()->GetNumBuilding(colosseum);
        }
        if(y==YIELD_SCIENCE && c.isCapital()) {
            for(int i=0;i<MAX_MAJOR_CIVS;++i) {
                CvPlayer& other=GET_PLAYER((PlayerTypes)i);
                if(other.isAlive() && other.getTeam()!=c.getTeam() && GET_TEAM(c.getTeam()).IsHasResearchAgreement(other.getTeam()) &&
                    (Has(p,Review) || Has(i,Review))) n+=4;
            }
        }
        return n;
    }
    static CvCity* ownerCity(CvPlot& t) {
        if(t.getOwner()==NO_PLAYER) return NULL;
        CvCity* working=t.getWorkingCity();
        if(working && working->getOwner()==t.getOwner() && working->GetCityCitizens()->IsWorkingPlot(&t)) return working;
        CvCity* c=t.GetCityPurchaseID()>=0 ? GET_PLAYER(t.getOwner()).getCity(t.GetCityPurchaseID()) : NULL;
        return c ? c : working;
    }
    int Tourism(const CvCity& c) {
        int p=c.getOwner(),n=0;
        if(Has(p,Pantheon)) n+=2*followers(c,true);
        if(c.isCapital() && Has(p,Music)) n+=2*c.GetCityBuildings()->GetNumGreatWorks(CvTypes::getGREAT_WORK_SLOT_MUSIC());
        for(int i=0;i<MAX_MAJOR_CIVS;++i) {
            Owned* item=owned(i,Dig);if(!item) continue;
            for(size_t j=0;j<item->usedTargets.size();++j) {
                CvPlot* t=GC.getMap().plotByIndexUnchecked(item->usedTargets[j]);
                if(t->getOwner()==p && !t->IsImprovementPillaged() && ownerCity(*t)==&c) n+=10;
            }
        }
        return n;
    }
    bool CanMaintain(const CvCity& c,int process) {
        return process!=id("PROCESS_CHM_ENTERTAINMENT") || Has(c.getOwner(),Circus);
    }
    int Happiness(CvPlayer& p) {
        if(!Has(p.GetID(),Circus)) return 0;
        int n=0,i;
        for(CvCity* c=p.firstCity(&i);c;c=p.nextCity(&i))
            if(c->getProductionProcess()==id("PROCESS_CHM_ENTERTAINMENT"))
                n+=std::min(10,c->getCurrentProductionDifferenceTimes100(true,false)/400);
        return n;
    }
    static void influence(CvPlayer& p,int n) {
        if(!n) return;
        for(int i=0;i<MAX_MAJOR_CIVS;++i) {
            CvPlayer& other=GET_PLAYER((PlayerTypes)i);
            if(other.isAlive() && other.GetID()!=p.GetID() && GET_TEAM(p.getTeam()).isHasMet(other.getTeam()))
                p.GetCulture()->ChangeInfluenceOn(other.GetID(),n);
        }
    }
    void FaithPurchase(CvCity& city,int cost) {
        if(cost<=0) return;
        CvPlayer& p=GET_PLAYER(city.getOwner());Owned* c=owned(p.GetID(),Leap);
        if(c) {
            int turn=GC.getGame().getElapsedGameTurns();
            if(c->lastTurn!=turn) {c->lastTurn=turn;c->aux=0;}
            int production=std::min(60-c->aux,cost/4);
            if(production>0) {c->aux+=production;ChmCities::GrantProduction(city,production);}
        }
        if(Has(p.GetID(),FaithTour)) influence(p,cost/2);
    }
    void Writing(CvPlayer& p) {
        if(Has(p.GetID(),Writer)) influence(p,ChmCities::LastYield(p.GetID(),YIELD_CULTURE)*5/2);
    }
    void Excavation(CvPlayer& p,CvPlot* t,int choice) {
        Owned* c=owned(p.GetID(),Dig);if(!c || choice==ARCHAEOLOGY_DO_NOTHING) return;
        p.changeJONSCulture(ChmEffects::SpeedAmount(60));influence(p,ChmEffects::SpeedAmount(250));
        if(t && choice==ARCHAEOLOGY_LANDMARK && t->getImprovementType()==id("IMPROVEMENT_LANDMARK"))
            c->usedTargets.push_back(t->GetPlotIndex());
    }
    void LandmarkRemoved(CvPlot& t) {
        for(int i=0;i<MAX_MAJOR_CIVS;++i) {
            Owned* item=owned(i,Dig);if(!item) continue;
            std::vector<int>& plots=item->usedTargets;
            plots.erase(std::remove(plots.begin(),plots.end(),t.GetPlotIndex()),plots.end());
        }
    }
    void NewImprovement(CvPlot& t,int player,int improvement) {
        if(improvement==id("IMPROVEMENT_ACADEMY") && t.getOwner()==player && Has(player,Academy)) {
            CvCity* city=ownerCity(t);if(city) ChmCities::GrantProduction(*city,ChmEffects::SpeedAmount(50));
        }
    }
    void Captured(CvPlayer& p,CvCity& old) {
        Owned* c=owned(p.GetID(),Parade);int former=old.getOriginalOwner();
        if(!c || !old.IsOriginalCapital() || former<0 || former>=MAX_MAJOR_CIVS || former==p.GetID() ||
           !GET_TEAM(p.getTeam()).isAtWar(old.getTeam()) || !GET_TEAM(p.getTeam()).isAtWar(GET_PLAYER((PlayerTypes)former).getTeam()) ||
           std::find(c->usedTargets.begin(),c->usedTargets.end(),former)!=c->usedTargets.end()) return;
        c->usedTargets.push_back(former);influence(p,ChmEffects::SpeedAmount(c->usedTargets.size()==1 ? 150 : c->usedTargets.size()==2 ? 300 : 500));
    }
}
