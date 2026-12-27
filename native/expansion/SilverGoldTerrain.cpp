#include "CvGameCoreDLLPCH.h"
#include "SilverGoldInternal.h"
#include "CvImprovementClasses.h"
#include "CvCityCitizens.h"
#include <set>

namespace ChmSilverGold {
    static bool openPlot(const CvPlayer& p,const CvPlot& pl,bool replaceImprovement) {
        return !pl.isCity() && !pl.isImpassable() && !pl.isMountain() && (pl.getOwner()==p.GetID() || pl.getOwner()==NO_PLAYER) &&
            pl.getResourceType(NO_TEAM)==NO_RESOURCE && (replaceImprovement || pl.getImprovementType()==NO_IMPROVEMENT);
    }
    static bool eligibleSite(const CvPlayer& p,const CvPlot& pl,int card) {
        if(!openPlot(p,pl,card==Polder)) return false;
        const FeatureTypes feat=pl.getFeatureType();
        if(card==Banana) return feat==type("FEATURE_JUNGLE") && pl.canHaveResource((ResourceTypes)type("RESOURCE_BANANA"));
        if(card==Fish) return pl.isWater() && !pl.isLake() && pl.canHaveResource((ResourceTypes)type("RESOURCE_FISH"));
        if(pl.isWater() || pl.isHills() || feat!=NO_FEATURE) return false;
        if(card==Hills) return pl.getTerrainType()==type("TERRAIN_GRASS") || pl.getTerrainType()==type("TERRAIN_PLAINS");
        if(card==Polder) return pl.getTerrainType()==type("TERRAIN_GRASS") && pl.canHaveFeature((FeatureTypes)type("FEATURE_MARSH"));
        if(card==Oasis) return pl.getTerrainType()==type("TERRAIN_DESERT") && pl.canHaveFeature((FeatureTypes)type("FEATURE_OASIS"));
        return false;
    }
    static CvPlot* bestSite(const CvCity& city,int card) {
        CvPlot* best=NULL;int bestDistance=INT_MAX;
        for(int dx=-3;dx<=3;++dx) for(int dy=-3;dy<=3;++dy) {
            CvPlot* pl=plotXYWithRangeCheck(city.getX(),city.getY(),dx,dy,3);
            if(!pl || !eligibleSite(GET_PLAYER(city.getOwner()),*pl,card)) continue;
            const int d=distance(*city.plot(),*pl);
            bool prefer=!best || d<bestDistance || (d==bestDistance && pl->GetPlotIndex()<best->GetPlotIndex());
            if((card==Banana || card==Fish) && best && pl->getOwner()!=best->getOwner())
                prefer=pl->getOwner()==city.getOwner();
            if(prefer) {best=pl;bestDistance=d;}
        }
        return best;
    }
    bool hasBananaSite(const CvPlayer& p) {
        int it;
        for(const CvCity* c=p.firstCity(&it);c;c=p.nextCity(&it)) if(bestSite(*c,Banana)) return true;
        return false;
    }
    bool hasOasisSite(const CvPlayer& p) {
        int it;CvPlayer& owner=GET_PLAYER(p.GetID());
        for(CvCity* c=owner.firstCity(&it);c;c=owner.nextCity(&it)) if(bestSite(*c,Oasis)) return true;
        return false;
    }
    void terrainGrant(CvPlayer& p,Owned& item) {
        const int card=item.card;
        const bool resource=card==Banana || card==Fish;
        int n=0;
        switch(card) {
        case Banana:case Fish:
            // The initial charge also covers pending grants in older saves.
            n=item.charges ? (card==Fish ? 3 : 1) : item.aux;
            if(!n || item.lastTurn==GC.getGame().getGameTurn()) return;
            item.lastTurn=GC.getGame().getGameTurn();
            break;
        case Hills:n=3;break;
        case Polder:n=1;break;
        case Oasis:n=2;break;
        default:return;
        }
        item.charges=0;
        std::map<int,int> perCity;
        while(n>0) {
            CvPlot* pl=NULL;int priority=INT_MAX,count=INT_MAX,cityID=INT_MAX,it;
            for(CvCity* c=p.firstCity(&it);c;c=p.nextCity(&it)) {
                if(!resource && card!=Oasis && !c->isCapital()) continue;
                if(card==Fish && !c->isCoastal(GC.getMIN_WATER_SIZE_FOR_OCEAN())) continue;
                CvPlot* site=bestSite(*c,card);
                if(!site) continue;
                // Resources use capital sites first, owned before unclaimed in each group.
                const int rank=resource ? (c->isCapital()?0:2)+(site->getOwner()==NO_PLAYER) : 0;
                const int placed=perCity[c->GetID()];
                if(rank<priority || (rank==priority && (placed<count || (placed==count && c->GetID()<cityID)))) {
                    pl=site;priority=rank;count=placed;cityID=c->GetID();
                }
            }
            if(!pl) break;
            --n;
            ++perCity[cityID];
            if(resource) {
                pl->setResourceType((ResourceTypes)type(card==Fish ? "RESOURCE_FISH" : "RESOURCE_BANANA"),1);
                if(card==Fish) pl->setImprovementType((ImprovementTypes)type("IMPROVEMENT_FISHING_BOATS"),p.GetID());
            } else if(card==Hills) {
                pl->setPlotType(PLOT_HILLS);
                pl->setImprovementType((ImprovementTypes)type("IMPROVEMENT_MINE"),p.GetID());
            } else {
                pl->setFeatureType((FeatureTypes)type(card==Oasis ? "FEATURE_OASIS" : "FEATURE_MARSH"));
                if(card==Polder) pl->setImprovementType((ImprovementTypes)type("IMPROVEMENT_POLDER"),p.GetID());
            }
        }
        if(resource) item.aux=n;
    }
    int PlotYield(const CvPlot& pl,int owner,int feat,int imp,int y) {
        if(owner<0 || owner>=MAX_MAJOR_CIVS) return 0;
        int result=0;CvPlayer& p=GET_PLAYER((PlayerTypes)owner);
        // Check ownership before the type-name lookups: this runs for every plot yield.
        if((y==YIELD_FOOD || y==YIELD_GOLD) && held(owner,Reed) && feat==type("FEATURE_MARSH")) ++result;
        if((y==YIELD_FOOD || y==YIELD_GOLD) && held(owner,Polder) && imp==type("IMPROVEMENT_POLDER")) ++result;
        if(y==YIELD_FOOD && held(owner,Lake) && pl.isLake() && tech(p,"TECH_CIVIL_SERVICE")) ++result;
        if(y==YIELD_CULTURE && held(owner,Quarry) && imp==type("IMPROVEMENT_QUARRY")) ++result;
        if(y==YIELD_GOLD && held(owner,Banana) && pl.getResourceType(p.getTeam())==type("RESOURCE_BANANA")) ++result;
        if(((y==YIELD_GOLD && held(owner,Spice)) || (y==YIELD_FOOD && held(owner,Plantations))) &&
           imp==type("IMPROVEMENT_PLANTATION")) ++result;
        // A city's University adds to its assigned Jungle plots. Only worked tiles enter the city total.
        if((y==YIELD_FOOD || y==YIELD_SCIENCE) && held(owner,Jungle) && feat==type("FEATURE_JUNGLE")) {
            const CvCity* city=pl.getWorkingCity();
            if(city && city->getOwner()==owner && hasBuilding(*city,"BUILDINGCLASS_UNIVERSITY")) ++result;
        }
        if(y==YIELD_SCIENCE && held(owner,Lighthouse) && pl.isWater() && imp!=NO_IMPROVEMENT) ++result; // Built by Work Boats.
        if(held(owner,Tundra) && !pl.isMountain() && !pl.isCity() && feat!=type("FEATURE_FOREST") && pl.getTerrainType()==type("TERRAIN_TUNDRA"))
            if(y==(pl.isHills()?YIELD_PRODUCTION:YIELD_FOOD)) ++result;
        if((y==YIELD_FOOD || y==YIELD_GOLD || y==YIELD_PRODUCTION || y==YIELD_CULTURE) && held(owner,Oasis) && feat==type("FEATURE_OASIS")) ++result;
        if((y==YIELD_FOOD || y==YIELD_PRODUCTION || y==YIELD_GOLD) && held(owner,Merchant) &&
           imp==type("IMPROVEMENT_CUSTOMS_HOUSE") && pl.isCoastalLand()) result+=2;
        return result;
    }
    void Improved(CvPlot& pl) {
        const int id=pl.getOwner();
        if(id<0 || id>=MAX_MAJOR_CIVS || pl.getImprovementType()==NO_IMPROVEMENT || pl.IsImprovementPillaged()) return;
        CvPlayer& p=GET_PLAYER((PlayerTypes)id);
        Owned* c=held(id,Boats);
        ResourceTypes resource=pl.getResourceType(p.getTeam());
        if(c && pl.isWater() && resource!=NO_RESOURCE && GC.getImprovementInfo(pl.getImprovementType())->IsImprovementResourceTrade(resource) &&
           !seen(c->usedTargets,pl.GetPlotIndex())) {
            c->usedTargets.push_back(pl.GetPlotIndex());p.GetTreasury()->ChangeGold(ChmEffects::SpeedAmount(12));
        }
        c=held(id,Quarry);
        if(c && !c->aux && pl.getImprovementType()==type("IMPROVEMENT_QUARRY")) {
            CvCity* city=nearest(p,pl);if(city) {c->aux=1;grantProduction(*city,ChmEffects::SpeedAmount(15));}
        }
    }
    int TundraCenter(const CvPlot& pl,int owner,int y) {
        return held(owner,Tundra) && pl.getTerrainType()==type("TERRAIN_TUNDRA") && pl.getFeatureType()!=type("FEATURE_FOREST") && y==(pl.isHills()?YIELD_PRODUCTION:YIELD_FOOD) ? 1:0;
    }
    void updateIron(CvPlayer& p) {
        Owned* c=held(p.GetID(),Iron);if(!c) return;
        const ResourceTypes iron=(ResourceTypes)type("RESOURCE_IRON");
        int n=0;
        if(GET_TEAM(p.getTeam()).GetTeamTechs()->HasTech((TechTypes)GC.getResourceInfo(iron)->getTechCityTrade()))
            for(int i=0;i<GC.getMap().numPlots();++i) {
                CvPlot* pl=GC.getMap().plotByIndexUnchecked(i);
                if(pl->getOwner()==p.GetID() && pl->getResourceType(p.getTeam())==iron && !pl->IsImprovementPillaged() && pl->getImprovementType()==type("IMPROVEMENT_MINE")) ++n;
            }
        int delta=n-c->aux;
        if(delta) {c->aux=n;p.changeNumResourceTotal(iron,delta);}
    }
    void PlotChanged(CvPlot& pl,int oldOwner) {
        const int owner=pl.getOwner();
        if(oldOwner>=0 && oldOwner!=owner && held(oldOwner,Iron)) updateIron(GET_PLAYER((PlayerTypes)oldOwner));
        if(owner>=0 && held(owner,Iron)) updateIron(GET_PLAYER((PlayerTypes)owner));
    }
    bool IsPolder(const CvPlayer& p,int improvement) {return held(p.GetID(),Polder) && improvement==type("IMPROVEMENT_POLDER");}
}

