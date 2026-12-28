#include "CvGameCoreDLLPCH.h"
#include "SilverGoldInternal.h"
#include "../heritage/CHMHeritage.h"
#include "CvCityCitizens.h"
#include "CvPolicyClasses.h"
#include "../effects/CHMCities.h"

namespace ChmSilverGold {
    bool Implemented(int card) {return (card>=Reed && card<=Merchant && card!=Impi) || card==Plantations;}
    CvCity* firstCity(const CvPlayer& p,bool coastal) {
        CvCity* first=NULL;
        int it;
        for(CvCity* c=GET_PLAYER(p.GetID()).firstCity(&it);c;c=GET_PLAYER(p.GetID()).nextCity(&it))
            if((!coastal || c->isCoastal(GC.getMIN_WATER_SIZE_FOR_OCEAN())) &&
               (!first || c->getGameTurnAcquired()<first->getGameTurnAcquired() ||
                (c->getGameTurnAcquired()==first->getGameTurnAcquired() && c->GetID()<first->GetID()))) first=c;
        return first;
    }
    CvCity* nearest(const CvPlayer& p,const CvPlot& at,const CvCity* except) {
        CvCity* best=NULL;int bestDistance=INT_MAX,it;
        for(CvCity* c=GET_PLAYER(p.GetID()).firstCity(&it);c;c=GET_PLAYER(p.GetID()).nextCity(&it)) {
            if(c==except) continue;
            int d=distance(at,*c->plot());
            if(d<bestDistance || (d==bestDistance && (!best || c->GetID()<best->GetID()))) {best=c;bestDistance=d;}
        }
        return best;
    }
    bool hasBuilding(const CvCity& c,const char* name) {
        const BuildingClassTypes cls=(BuildingClassTypes)type(name);
        const CvPlayer& p=GET_PLAYER(c.getOwner());
        BuildingTypes b=(BuildingTypes)ChmHeritage::ReplaceBuilding(p,p.getCivilizationInfo().getCivilizationBuildings(cls));
        if(b!=NO_BUILDING && c.GetCityBuildings()->GetNumBuilding(b)>0) return true;
        const char* borrowed=NULL;
        if(cls==type("BUILDINGCLASS_LIBRARY")) borrowed="BUILDING_PAPER_MAKER";
        else if(cls==type("BUILDINGCLASS_SHRINE")) borrowed="BUILDING_MAYA_PYRAMID";
        else if(cls==type("BUILDINGCLASS_MARKET")) borrowed="BUILDING_BAZAAR";
        else if(cls==type("BUILDINGCLASS_WATERMILL")) borrowed="BUILDING_FLOATING_GARDENS";
        return borrowed && c.GetCityBuildings()->GetNumBuilding((BuildingTypes)type(borrowed))>0;
    }
    int adjacent(const CvCity& c,int terrain,int feature,bool lake,bool unimproved) {
        int n=0;
        for(int d=0;d<NUM_DIRECTION_TYPES;++d) {
            CvPlot* pl=plotDirection(c.getX(),c.getY(),(DirectionTypes)d);
            if(pl && (!unimproved || pl->getImprovementType()==NO_IMPROVEMENT) && ((terrain!=NO_TERRAIN && pl->getTerrainType()==terrain) ||
                       (feature!=NO_FEATURE && pl->getFeatureType()==feature) || (lake && pl->isLake()))) ++n;
        }
        return n;
    }
    void grantProduction(CvCity& c,int amount) {ChmCities::GrantProduction(c,amount);}
    bool Eligible(const CvPlayer& p,int card) {
        switch(card) {
        case Museum:case Concerts: {
            int it;
            for(const CvCity* c=p.firstCity(&it);c;c=p.nextCity(&it))
                if(card==Museum ? artifacts(*c)>0 : hasBuilding(*c,"BUILDINGCLASS_MUSICIANS_GUILD")) return true;
            return false;
        }
        case Missionary: {
            if(GC.getGame().isOption(GAMEOPTION_NO_RELIGION) || !p.getCapitalCity() ||
               p.getCapitalCity()->GetCityReligions()->GetReligiousMajority()<=RELIGION_PANTHEON) return false;
            CvPlayer& owner=GET_PLAYER(p.GetID());
            int u=ChmEffects::CivilizationUnit(owner,"UNITCLASS_MISSIONARY");
            return u!=NO_UNIT && ChmEffects::FindGrantPlot(owner,u,NULL)!=NULL;
        }
        case Banana:return hasBananaSite(p);
        case Oasis:return hasOasisSite(p);
        case Boats:case Winds:case CoastGuard:case Lighthouse:case Markets:case Fish:case Broadside:
        case PrizeCrew:case Drydock:case Merchant:return firstCity(p,true)!=NULL;
        case Repair: {
            if(p.GetPlayerPolicies()->HasPolicy((PolicyTypes)type("POLICY_CITIZENSHIP"))) return false;
            int it;for(CvCity* c=GET_PLAYER(p.GetID()).firstCity(&it);c;c=GET_PLAYER(p.GetID()).nextCity(&it))
                if(c->GetCityBuildings()->GetNumBuilding((BuildingTypes)type("BUILDING_PYRAMID"))>0) return false;
            return true;
        }
        case Jungle: {
            if(!tech(p,"TECH_EDUCATION")) return false;
            for(int i=0;i<GC.getMap().numPlots();++i) {
                CvPlot* pl=GC.getMap().plotByIndexUnchecked(i);
                if(pl->getOwner()!=p.GetID() || pl->getFeatureType()!=type("FEATURE_JUNGLE")) continue;
                if(pl->getWorkingCity() || (pl->GetCityPurchaseOwner()==p.GetID() && p.getCity(pl->GetCityPurchaseID()))) return true;
            }
            return false;
        }
        case Camp:return !GC.getGame().isOption(GAMEOPTION_NO_BARBARIANS);
        default:return true;
        }
    }
    void Pick(CvPlayer& p,Owned& item,int round) {
        switch(item.card) {
        case Banana:case Fish:case Polder:case Hills:case Oasis:case Boats:case CoastGuard:
        case Archers:case Legion:case Broadside:case Missionary:case Standard:case Merchant:
        case Exams:item.charges=1;break;
        default:break;
        }
        if(item.card==Boats) for(int i=0;i<GC.getMap().numPlots();++i) {
            CvPlot* pl=GC.getMap().plotByIndexUnchecked(i);
            if(pl->getOwner()==p.GetID() && pl->isWater() && pl->getImprovementType()!=NO_IMPROVEMENT && pl->getResourceType(p.getTeam())!=NO_RESOURCE)
                item.usedTargets.push_back(i);
        }
        if(item.card==Iron) updateIron(p);
        if(item.card==Writing) p.changeJONSCulture(ChmEffects::SpeedAmount(40));
        if(item.card==Museum) p.changeJONSCulture(ChmEffects::SpeedAmount(60));
        if(item.card==Concerts) p.changeJONSCulture(ChmEffects::SpeedAmount(20));
        if(item.card==Markets) p.GetTreasury()->ChangeGold(ChmEffects::SpeedAmount(35));
        if(item.card==Lighthouse) {
            int n=ChmEffects::SpeedAmount(20);
            TechTypes t=p.GetPlayerTechs()->GetCurrentResearch();
            if(t==NO_TECH) p.changeOverflowResearch(n);
            else GET_TEAM(p.getTeam()).GetTeamTechs()->ChangeResearchProgress(t,n,p.GetID());
        }
        if(item.card==Archers) {static const int turns[]={0,10,25,40,60,85,110,130};item.aux=std::min(25,turns[round-1]);}
        if(item.card==Polar) item.aux=(int)p.GetCurrentEra();
        if(item.card==America || item.card==Scouts) updateSight(p,item.card);
        if(item.card==Alps) {int it;for(CvUnit* u=p.firstUnit(&it);u;u=p.nextUnit(&it)) Spawned(*u);}
        p.updateYield();p.DoUpdateHappiness();
    }
    void OnCapital(CvPlayer& p) {
        if(!p.getCapitalCity()) return;
        std::vector<Owned>& cards=GC.getGame().GetChmEffects().owned;
        for(size_t i=0;i<cards.size();++i) if(cards[i].player==p.GetID() && Implemented(cards[i].card)) {
            Owned& item=cards[i];
            cityGrant(p,item);
            if(item.charges>0 || ((item.card==Banana || item.card==Fish) && item.aux>0)) terrainGrant(p,item);
            if(item.charges>0) militaryGrant(p,item);
        }
    }
    void TechChange(int team) {
        for(int i=0;i<MAX_MAJOR_CIVS;++i) {
            CvPlayer& p=GET_PLAYER((PlayerTypes)i);
            if(!p.isAlive() || p.getTeam()!=team) continue;
            if(held(i,Lake)) p.updateYield();
            if(held(i,Iron)) updateIron(p);
            if(held(i,Broadside)) OnCapital(p);
        }
    }
    void OnTurn(CvPlayer& p) {
        turnCities(p);
        if(held(p.GetID(),Iron)) updateIron(p);
    }
}

