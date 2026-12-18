#include "CvGameCoreDLLPCH.h"
#include "CHMTerrain.h"
#include "../effects/CHMEffects.h"
#include "CvGameCoreUtils.h"
#include "CvCity.h"
#include "CvBuildingClasses.h"
#include "CvPlot.h"
#include "CvPlayerAI.h"
#include "CvTradeClasses.h"
#include "CvTreasury.h"
#include "CvInfos.h"
#include <algorithm>
#include <iterator>
#include <set>

namespace ChmTerrain
{
    enum Card { Forage=13, Fields=14, Pastures=16, Roads=24, Poetry=48,
                Hills=55, Forestry=58, Petra=64, Workers=81, Waterways=89, Salt=91,
                Observatory=557, Riverside=558 };
    using ChmEffects::Owned;
    static int value(const Owned& item,const char* key) { return ChmEffects::Value(item.card,key,item.stage); }

    bool Implemented(int card)
    {
        switch(card) {
        case Forage: case Fields: case Pastures: case Roads: case Poetry:
        case Hills: case Forestry: case Petra: case Workers: case Waterways: case Salt: return true;
        case Observatory: case Riverside: return true;
        default: return false;
        }
    }

    // Use the current owner, including on founding or capture. This changes
    // city rules only. Farms and riverside tile bonuses still read CvPlot.
    bool RiverCity(const CvCity& city)
    {
        return city.plot()->isRiver() || GC.getGame().GetChmEffects().Find(city.getOwner(),Riverside);
    }

    bool IgnoreObservatoryMountain(const CvCity& city,int building)
    {
        return building==GC.getInfoTypeForString("BUILDING_OBSERVATORY") &&
               GC.getGame().GetChmEffects().Find(city.getOwner(),Observatory);
    }

    void AfterRevoke(CvPlayer& player,int card)
    {
        if(card==Riverside) player.GetTrade()->UpdateTradeConnectionValues();
    }

    void Pick(CvPlayer& player,Owned& item)
    {
        switch(item.card) {
        case Observatory: return;
        case Riverside:
            player.GetTrade()->UpdateTradeConnectionValues();
            player.DoUpdateHappiness();
            break;
        case Poetry: break;
        case Hills: player.DoUpdateHappiness(); break;
        case Petra: ChmEffects::BanWonder(player,"BUILDING_PETRA"); break;
        case Forestry: item.aux=value(item,"Forests"); break;
        case Salt: item.aux=value(item,"Deposits"); return;
        case Workers:
            for(int i=0;i<value(item,"Workers");++i) ChmEffects::QueueClass(player,"UNITCLASS_WORKER");
            break;
        default: player.GetTreasury()->ChangeGold(value(item,"Gold")); break;
        }
        player.updateYield();
    }

    static void luxurySites(const std::vector<int>& area,ResourceTypes type,std::vector<int>& sites)
    {
        sites.clear();
        for(size_t i=0;i<area.size();++i) {
            const CvPlot* plot=GC.getMap().plotByIndexUnchecked(area[i]);
            if(!plot->isCity() && !plot->isImpassable() && plot->getImprovementType()==NO_IMPROVEMENT &&
               plot->canHaveResource(type))
                sites.push_back(area[i]);
        }
    }

    void PlaceLuxuries(CvPlayer& player,int count,int exclude)
    {
        // The player's own tiles come first; unclaimed tiles 4 from one of their cities are the fallback.
        std::vector<int> own,ring;
        for(int i=0;i<GC.getMap().numPlots();++i) {
            CvPlot* plot=GC.getMap().plotByIndexUnchecked(i);
            if(plot->getOwner()==player.GetID()) { own.push_back(i); continue; }
            if(plot->getOwner()!=NO_PLAYER) continue;
            int iter;
            for(CvCity* city=player.firstCity(&iter);city;city=player.nextCity(&iter))
                if(plotDistance(city->getX(),city->getY(),plot->getX(),plot->getY())==4) { ring.push_back(i); break; }
        }
        std::vector<int> placed(1,exclude),types,sites;
        for(int n=0;n<count;++n) {
            const std::vector<int>* area=&own;
            types.clear();
            for(int pass=0;pass<2 && types.empty();++pass) {
                area=pass ? &ring : &own;
                for(int r=0;r<GC.getNumResourceInfos();++r) {
                    if(GC.getResourceInfo((ResourceTypes)r)->getResourceUsage()!=RESOURCEUSAGE_LUXURY ||
                       std::find(placed.begin(),placed.end(),r)!=placed.end()) continue;
                    luxurySites(*area,(ResourceTypes)r,sites);
                    if(!sites.empty()) types.push_back(r);
                }
            }
            if(types.empty()) return;
            const int type=types[ChmEffects::Random(player.GetID(),(int)types.size(),"CHM Treasure Trove")];
            luxurySites(*area,(ResourceTypes)type,sites);
            GC.getMap().plotByIndexUnchecked(sites[ChmEffects::Random(player.GetID(),(int)sites.size(),"CHM Treasure Trove site")])
                ->setResourceType((ResourceTypes)type,1);
            placed.push_back(type);
        }
    }

    static void scatterSalt(CvPlayer& player)
    {
        Owned* item=GC.getGame().GetChmEffects().Find(player.GetID(),Salt);
        if(!item || !item->aux || !player.getNumCities()) return;
        const ResourceTypes salt=(ResourceTypes)GC.getInfoTypeForString("RESOURCE_SALT");
        const int radius=value(*item,"Radius");
        const int terrains[]={GC.getInfoTypeForString("TERRAIN_PLAINS"),GC.getInfoTypeForString("TERRAIN_GRASS"),
                              GC.getInfoTypeForString("TERRAIN_TUNDRA"),GC.getInfoTypeForString("TERRAIN_DESERT")};
        std::set<int> buckets[4];
        int index;
        for(CvCity* city=player.firstCity(&index);city;city=player.nextCity(&index)) {
            for(int dx=-radius;dx<=radius;++dx) for(int dy=-radius;dy<=radius;++dy) {
                CvPlot* plot=plotXYWithRangeCheck(city->getX(),city->getY(),dx,dy,radius);
                if(!plot || plot->isCity() || plot->isImpassable() || plot->isWater() ||
                   (plot->getOwner()!=NO_PLAYER && plot->getOwner()!=player.GetID()) ||
                   plot->getImprovementType()!=NO_IMPROVEMENT || plot->getResourceType()!=NO_RESOURCE) continue;
                if(!(plot->isFlatlands() && plot->getFeatureType()==NO_FEATURE) && !plot->canHaveResource(salt)) continue;
                for(int t=0;t<4;++t)
                    if(plot->getTerrainType()==terrains[t]) buckets[t].insert(plot->GetPlotIndex());
            }
        }
        int remaining=item->aux;
        item->aux=0;
        for(int t=0;t<4 && remaining;++t) {
            std::vector<int> candidates(buckets[t].begin(),buckets[t].end());
            while(remaining && !candidates.empty()) {
                int chosen=ChmEffects::Random(player.GetID(),(int)candidates.size(),"CHM Feeling Salty");
                GC.getMap().plotByIndexUnchecked(candidates[chosen])->setResourceType(salt,1);
                candidates[chosen]=candidates.back();
                candidates.pop_back();
                --remaining;
            }
        }
    }

    void OnCapital(CvPlayer& player)
    {
        scatterSalt(player);
        Owned* item=GC.getGame().GetChmEffects().Find(player.GetID(),Forestry);
        if(!item || item->aux<=0) return;
        CvCity* capital=player.getCapitalCity();
        if(!capital) return;
        const int count=item->aux;
        item->aux=0;
        FeatureTypes forest=(FeatureTypes)GC.getInfoTypeForString("FEATURE_FOREST");
        const int radius=value(*item,"Radius");
        std::vector<std::pair<int,int> > candidates;
        for(int i=0;i<GC.getMap().numPlots();++i) {
            CvPlot* plot=GC.getMap().plotByIndexUnchecked(i);
            if(plot->getOwner()!=player.GetID() || plot->isCity() || plot->getFeatureType()!=NO_FEATURE ||
               plot->getResourceType()!=NO_RESOURCE || plot->getImprovementType()!=NO_IMPROVEMENT ||
               plot->getRouteType()!=NO_ROUTE || plot->getNumUnits()>0 || !plot->canHaveFeature(forest)) continue;
            int distance=plotDistance(capital->getX(),capital->getY(),plot->getX(),plot->getY());
            if(distance>radius) continue;
            bool inProgress=false;
            for(int b=0;b<GC.getNumBuildInfos();++b)
                if(plot->getBuildProgress((BuildTypes)b)>0) {inProgress=true;break;}
            if(!inProgress) candidates.push_back(std::make_pair(distance,i));
        }
        std::sort(candidates.begin(),candidates.end());
        int planted=0;
        for(;planted<count && planted<(int)candidates.size();++planted)
            GC.getMap().plotByIndexUnchecked(candidates[planted].second)->setFeatureType(forest);
        if(count>planted) player.GetTreasury()->ChangeGold((count-planted)*value(*item,"MissingGold"));
    }

    static bool developedImprovement(int improvement)
    {
        return improvement!=NO_IMPROVEMENT && improvement!=GC.getInfoTypeForString("IMPROVEMENT_CITY_RUINS") &&
               improvement!=GC.getInfoTypeForString("IMPROVEMENT_GOODY_HUT") &&
               improvement!=GC.getInfoTypeForString("IMPROVEMENT_BARBARIAN_CAMP");
    }

    // S24 pays on tiles the capital claimed, including its own center.
    static bool capitalTile(const CvPlot& plot,int owner)
    {
        const CvCity* capital=GET_PLAYER((PlayerTypes)owner).getCapitalCity();
        return capital && const_cast<CvPlot&>(plot).GetCityPurchaseID()==capital->GetID();
    }

    static int petraBonus(const Owned& item,const CvPlot& plot,int feature,int yield)
    {
        if(plot.getTerrainType()==GC.getInfoTypeForString("TERRAIN_DESERT") &&
           feature!=GC.getInfoTypeForString("FEATURE_FLOOD_PLAINS"))
            return yield==YIELD_FOOD || yield==YIELD_PRODUCTION ? value(item,"DesertYield") : 0;
        return 0;
    }

    static int waterwayBonus(const Owned& item,const CvPlot& plot,int yield)
    {
        if((yield!=YIELD_GOLD && yield!=YIELD_PRODUCTION) || plot.isWater() || !plot.isRiver()) return 0;
        if(yield==YIELD_GOLD) return value(item,"PlotYield");

        const CvCity* city=plot.isCity() ? plot.getPlotCity() : plot.getWorkingCity();
        if(!city || city->getOwner()!=item.player || !RiverCity(*city)) return 0;
        CvCityBuildings* buildings=city->GetCityBuildings();
        if(buildings->GetNumBuilding((BuildingTypes)GC.getInfoTypeForString("BUILDING_WATERMILL")) ||
           buildings->GetNumBuilding((BuildingTypes)GC.getInfoTypeForString("BUILDING_FLOATING_GARDENS")))
            return value(item,"PlotYield");
        return 0;
    }

    int CityCenterYield(const CvPlot& plot,int owner,int yield)
    {
        const Owned* petra=GC.getGame().GetChmEffects().Find(owner,Petra);
        int result=petra ? petraBonus(*petra,plot,plot.getFeatureType(),yield) : 0;
        if(yield==YIELD_GOLD && plot.getRouteType()!=NO_ROUTE && !plot.IsRoutePillaged() && capitalTile(plot,owner)) {
            const Owned* roads=GC.getGame().GetChmEffects().Find(owner,Roads);
            if(roads) result+=value(*roads,"PlotYield");
        }
        if(yield==YIELD_GOLD || yield==YIELD_PRODUCTION) {
            const Owned* waterways=GC.getGame().GetChmEffects().Find(owner,Waterways);
            if(waterways) result+=waterwayBonus(*waterways,plot,yield);
        }
        return result;
    }

    void RefreshAdjacentFarms(const CvPlot& plot)
    {
        const int farm=GC.getInfoTypeForString("IMPROVEMENT_FARM");
        for(int i=0;i<NUM_DIRECTION_TYPES;++i) {
            CvPlot* adjacent=plotDirection(plot.getX(),plot.getY(),(DirectionTypes)i);
            if(adjacent && adjacent->getImprovementType()==farm && adjacent->isRiver())
                adjacent->updateYield();
        }
    }

    int PlotYield(const CvPlot& plot,int owner,int feature,int improvement,int route,int yield)
    {
        if(owner==NO_PLAYER || owner>=MAX_MAJOR_CIVS || plot.isCity() || plot.isMountain() || plot.isImpassable()) return 0;
        // Every plot recalculates its yields through here, so only visit the owner's terrain cards.
        static const int terrainCards[]={Forage,Fields,Pastures,Roads,Poetry,Hills,Forestry,Petra,Workers,Waterways};
        ChmEffects::State& state=GC.getGame().GetChmEffects();
        int result=0;
        for(size_t i=0;i<sizeof(terrainCards)/sizeof(terrainCards[0]);++i) {
            const Owned* held=state.Find(owner,terrainCards[i]);
            if(!held) continue;
            const Owned& item=*held;
            switch(item.card) {
            case Forage: case Poetry: case Forestry:
                if(yield!=(item.card==Forage ? YIELD_GOLD : item.card==Poetry ? YIELD_CULTURE : YIELD_PRODUCTION)) break;
                if(item.card==Forage && developedImprovement(improvement)) break;
                if(feature==GC.getInfoTypeForString("FEATURE_FOREST") ||
                   (item.card!=Forestry && feature==GC.getInfoTypeForString("FEATURE_JUNGLE"))) result+=value(item,"PlotYield");
                break;
            case Fields:
                if(yield==YIELD_FOOD && plot.isRiver() && improvement==GC.getInfoTypeForString("IMPROVEMENT_FARM")) {
                    int farms=0;
                    for(int d=0;d<NUM_DIRECTION_TYPES;++d) {
                        const CvPlot* adjacent=plotDirection(plot.getX(),plot.getY(),(DirectionTypes)d);
                        if(adjacent && adjacent->getImprovementType()==improvement && !adjacent->IsImprovementPillaged()) ++farms;
                    }
                    result+=farms/2*value(item,"PlotYield");
                }
                break;
            case Pastures:
                if((yield==YIELD_PRODUCTION || yield==YIELD_GOLD) && (improvement==GC.getInfoTypeForString("IMPROVEMENT_PASTURE") ||
                   improvement==GC.getInfoTypeForString("IMPROVEMENT_CAMP"))) result+=value(item,yield==YIELD_GOLD ? "PlotGold" : "PlotYield");
                break;
            case Roads:
                if(yield==YIELD_GOLD && route!=NO_ROUTE && capitalTile(plot,owner)) result+=value(item,"PlotYield");
                break;
            case Hills:
                if(yield==YIELD_FOOD && plot.isHills() && improvement==GC.getInfoTypeForString("IMPROVEMENT_FARM")) result+=value(item,"PlotYield");
                break;
            case Petra:
                result+=petraBonus(item,plot,feature,yield);
                break;
            case Workers:
                if(yield==YIELD_PRODUCTION && (improvement==GC.getInfoTypeForString("IMPROVEMENT_MINE") ||
                   improvement==GC.getInfoTypeForString("IMPROVEMENT_QUARRY")))
                    result+=value(item,"PlotYield");
                break;
            case Waterways:
                result+=waterwayBonus(item,plot,yield);
                break;
            }
        }
        return result;
    }

    void RefreshMigratedPlayers()
    {
        std::vector<Owned>& cards=GC.getGame().GetChmEffects().owned;
        bool changed=false;
        for(size_t i=0;i<cards.size();++i) {
            Owned& item=cards[i];
            if(!Implemented(item.card) || item.card==Salt) continue;
            item.charges=0;
            item.target=-1;
            item.aux=0;
            item.lastTurn=-1;
            item.usedTargets.clear();
            item.cityCredits.clear();
            changed=true;
        }
        // Old G144 (ID 14) plot bonuses could belong to a different player by now.
        if(changed) GC.getMap().updateYield();
    }
}
