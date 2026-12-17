#include "CvGameCoreDLLPCH.h"
#include "CHMSpecials.h"
#include "../effects/CHMCities.h"
#include "../terrain/CHMTerrain.h"
#include "../expansion/ChmSilverGold.h"
#include "CvPlayerAI.h"
#include "CvUnit.h"
#include "CvCity.h"
#include "CvPlot.h"
#include "CvGameCoreUtils.h"
#include "CvGameQueries.h"
#include "CvBuildingClasses.h"
#include "CvTechClasses.h"
#include "CvTreasury.h"
#include "CvBarbarians.h"

namespace ChmSpecials
{
    using ChmEffects::Owned;
    enum { Pyramid=39, Trove=53, Longbow=57, Terrace=73, Airlift=88, SupplyBox=56 };
    static ChmEffects::State& state() { return GC.getGame().GetChmEffects(); }
    static int type(const char* name) { return GC.getInfoTypeForString(name); }
    static Owned* held(const CvPlayer& p,int card) { return state().Find(p.GetID(),card); }
    static int val(const Owned& c,const char* key) { return ChmEffects::Value(c.card,key,c.stage); }
    static bool hasTech(const CvPlayer& p,const char* tech)
    {
        return GET_TEAM(p.getTeam()).GetTeamTechs()->HasTech((TechTypes)type(tech));
    }
    bool Implemented(int card)
    {
        return card==Pyramid || card==Trove || card==Longbow || card==Terrace || card==Airlift || card==BarbarianCamp;
    }

    int CampCooldown(const Owned& c)
    {
        return c.lastTurn<0 ? 0 : std::max(0, c.lastTurn+15-GC.getGame().getGameTurn());
    }

    static bool canPlaceCamp(const CvPlayer& player, int target)
    {
        CvGame& game=GC.getGame();
        // S124 also works with barbarians off: the camp and its defender are placed directly.
        if(game.GetBarbarianCampImprovementType()==NO_IMPROVEMENT ||
           target<0 || target>=GC.getMap().numPlots()) return false;
        const CvPlot& plot=*GC.getMap().plotByIndex(target);
        if(!plot.isRevealed(player.getTeam()) || plot.isWater() || plot.isMountain() || plot.isImpassable() ||
           plot.isCity() || plot.getOwner()!=NO_PLAYER || plot.getNumUnits()!=0 ||
           plot.getResourceType()!=NO_RESOURCE || plot.getImprovementType()!=NO_IMPROVEMENT) return false;
        return plot.getFeatureType()==NO_FEATURE || !GC.getFeatureInfo(plot.getFeatureType())->isNoImprovement();
    }

    static bool placeCamp(CvPlot& plot)
    {
        static const char* const defenders[]={
            "UNITCLASS_WARRIOR", "UNITCLASS_SWORDSMAN", "UNITCLASS_PIKEMAN", "UNITCLASS_MUSKETMAN",
            "UNITCLASS_RIFLEMAN", "UNITCLASS_INFANTRY", "UNITCLASS_MARINE", "UNITCLASS_XCOM_SQUAD"
        };
        CvPlayer& barbarians=GET_PLAYER(BARBARIAN_PLAYER);
        const int era=GC.getGame().getCurrentEra();
        if(era<0 || era>=int(sizeof(defenders)/sizeof(defenders[0]))) return false;
        const UnitTypes unit=(UnitTypes)ChmEffects::CivilizationUnit(barbarians,defenders[era]);
        if(unit==NO_UNIT) return false;
        CvUnit* defender=barbarians.initUnit(unit,plot.getX(),plot.getY(),UNITAI_DEFENSE,NO_DIRECTION,true);
        if(!defender) return false;
        defender->finishMoves();
        CvBarbarians::PlaceCamp(&plot);
        return true;
    }

    // G27, P22 and P71 replace the unit for its class. BNW still checks technology and cost.
    int ReplaceUnit(const CvPlayer& p,int unit)
    {
        if(unit==NO_UNIT) return unit;
        const int cls=GC.getUnitInfo((UnitTypes)unit)->GetUnitClassType();
        if(cls==type("UNITCLASS_CROSSBOWMAN") && held(p,Longbow)) return type("UNIT_ENGLISH_LONGBOWMAN");
        if(cls==type("UNITCLASS_SWORDSMAN") && held(p,82)) return type("UNIT_ROMAN_LEGION");
        if(cls==type("UNITCLASS_CHARIOT_ARCHER") && held(p,671)) return type("UNIT_HUN_HORSE_ARCHER");
        return unit;
    }
    bool CanBorrowBuilding(const CvPlayer& p,int b)
    {
        return (b==type("BUILDING_MAYA_PYRAMID") && held(p,Pyramid)!=NULL) ||
               (b==type("BUILDING_PAPER_MAKER") && held(p,36)!=NULL);
    }
    bool CanBorrowImprovement(const CvPlayer& p,int imp)
    {
        return imp==type("IMPROVEMENT_TERRACE_FARM") && held(p,Terrace)!=NULL;
    }
    int CompletedBuildingType(const CvCity& city,int b)
    {
        return b!=NO_BUILDING && state().Find(city.getOwner(),36) &&
               GC.getBuildingInfo((BuildingTypes)b)->GetBuildingClassType()==type("BUILDINGCLASS_LIBRARY")
               ? type("BUILDING_PAPER_MAKER") : b;
    }
    bool MayConstruct(const CvCity& city,int b,bool continuing)
    {
        CvPlayer& p=GET_PLAYER(city.getOwner());
        if(held(p,36) && GC.getBuildingInfo((BuildingTypes)b)->GetBuildingClassType()==type("BUILDINGCLASS_LIBRARY")) {
            if(b!=type("BUILDING_PAPER_MAKER"))
                return continuing && city.GetCityBuildings()->GetNumBuilding((BuildingTypes)type("BUILDING_PAPER_MAKER"))==0;
            int native=p.getCivilizationInfo().getCivilizationBuildings(type("BUILDINGCLASS_LIBRARY"));
            return native==NO_BUILDING || native==b || city.GetCityBuildings()->GetNumBuilding((BuildingTypes)native)==0;
        }
        if (!held(p,Pyramid) || !hasTech(p,"TECH_POTTERY")) return true;
        BuildingTypes pyramid=(BuildingTypes)type("BUILDING_MAYA_PYRAMID");
        BuildingTypes shrine=(BuildingTypes)type("BUILDING_SHRINE");
        int cls=type("BUILDINGCLASS_SHRINE");
        if(GC.getBuildingInfo((BuildingTypes)b)->GetBuildingClassType()!=cls) return true;
        if(b==shrine) return false;
        if(b!=pyramid) return city.GetCityBuildings()->GetNumBuilding(pyramid)==0;
        BuildingTypes native=(BuildingTypes)p.getCivilizationInfo().getCivilizationBuildings(cls);
        return (native==NO_BUILDING || native==pyramid || city.GetCityBuildings()->GetNumBuilding(native)==0) &&
               city.GetCityBuildings()->GetNumBuilding(shrine)==0;
    }
    bool PyramidPrerequisite(const CvCity& city,int b)
    {
        if(ChmSilverGold::BuildingPrerequisite(city,b)) return true;
        if(b!=NO_BUILDING && GC.getBuildingInfo((BuildingTypes)b)->GetBuildingClassType()==type("BUILDINGCLASS_LIBRARY"))
            return city.GetCityBuildings()->GetNumBuilding((BuildingTypes)type("BUILDING_PAPER_MAKER"))>0;
        return b!=NO_BUILDING && GC.getBuildingInfo((BuildingTypes)b)->GetBuildingClassType()==type("BUILDINGCLASS_SHRINE") &&
               city.GetCityBuildings()->GetNumBuilding((BuildingTypes)type("BUILDING_MAYA_PYRAMID"))>0;
    }
    static void unlockPyramids(CvPlayer& p,Owned& c)
    {
        if(!hasTech(p,"TECH_POTTERY")) return;
        BuildingTypes pyramid=(BuildingTypes)type("BUILDING_MAYA_PYRAMID");
        BuildingTypes shrine=(BuildingTypes)type("BUILDING_SHRINE");
        BuildingTypes native=(BuildingTypes)p.getCivilizationInfo().getCivilizationBuildings(type("BUILDINGCLASS_SHRINE"));
        if(!c.aux)
        {
            c.aux=1;
            int iter;
            for(CvCity* city=p.firstCity(&iter);city;city=p.nextCity(&iter))
            {
                CvCityBuildings* buildings=city->GetCityBuildings();
                if(buildings->GetNumBuilding(shrine)==0) continue;
                int real=buildings->GetNumRealBuilding(shrine),free=buildings->GetNumFreeBuilding(shrine);
                buildings->SetNumRealBuilding(shrine,0);
                buildings->SetNumFreeBuilding(shrine,0);
                if(buildings->GetNumBuilding(pyramid)>0 || (native!=NO_BUILDING && native!=shrine && buildings->GetNumBuilding(native)>0)) continue;
                if(real) buildings->SetNumRealBuilding(pyramid,1);
                else if(free) buildings->SetNumFreeBuilding(pyramid,1);
            }
        }
        c.charges=0;
    }
    void OnTech(int team)
    {
        for(int i=0;i<MAX_MAJOR_CIVS;++i)
        {
            CvPlayer& p=GET_PLAYER((PlayerTypes)i);
            if(!p.isAlive() || p.getTeam()!=team) continue;
            Owned* c=held(p,Pyramid);
            if(c) unlockPyramids(p,*c);
        }
    }
    void OnCapital(CvPlayer& p)
    {
        Owned* c=held(p,Pyramid); if(c && c->charges>0) unlockPyramids(p,*c);
        c=held(p,Trove); // Picked before founding: the luxuries wait for the capital.
        if(c && c->aux>0 && p.getCapitalCity()) { ChmTerrain::PlaceLuxuries(p,c->aux,c->target); c->aux=0; }
    }

    static bool passenger(CvUnit* u) {
        return u && !u->isDelayedDeath() && !u->isCargo() && !u->isFighting() && u->plot() &&
            u->IsCombatUnit() && u->getDomainType()==DOMAIN_LAND;
    }
    int DropCooldown(const Owned& c) {
        return c.lastTurn<0 ? 0 : std::max(0,c.lastTurn-val(c,"WarningTurns")+ChmEffects::SpeedAmount(15)-GC.getGame().getGameTurn());
    }
    static void deliverAirlift(CvPlayer& p,Owned& c);
    void OnTurn(CvPlayer& p)
    {
        Owned* c=held(p,Airlift);
        if(!c || !c->charges) return;
        if(c->target<0) {
            for(size_t i=c->usedTargets.size();i>0;--i)
                if(!p.getUnit(c->usedTargets[i-1])) c->usedTargets.erase(c->usedTargets.begin()+i-1);
        } else if(c->lastTurn<=GC.getGame().getGameTurn()) deliverAirlift(p,*c);
    }
    int Detail(int player,int card,int field)
    {
        Owned* c=state().Find(player,card);
        if(!c) return -1;
        if(card==27 && field==3) return c->target>=0 && GET_PLAYER((PlayerTypes)player).getCity(c->target) ? c->aux : 0;
        if(card==43 && (field==0 || field==1)) return ChmCities::Assignment(player,card,field);
        if(card==47 && field==0) return c->target;
        if((card==29 || card==34) && field==3) return ChmCities::Cooldown(*c);
        if((card==18 || card==26 || card==27 || card==34) && field==0)
            return ChmCities::Assignment(player,card,0);
        
        if(card==77 && field>=0 && field<=1 && (size_t)field<c->usedTargets.size())
        {
            const int city=c->usedTargets[field];
            return GET_PLAYER((PlayerTypes)player).getCity(city) ? city : -1;
        }
        if(field==2 && (card==3 || card==23 || card==27 || card==34 || card==SupplyBox))
        {
            if(card==3 && !c->aux) return 100*val(*c,"Production");
            int total=0;
            for(std::map<int,int>::const_iterator it=c->cityCredits.begin();it!=c->cityCredits.end();++it)
                if(card==3 || GET_PLAYER((PlayerTypes)player).getCity(it->first)) total+=it->second;
            return total; // Production hundredths; excludes credits still awaiting assignment.
        }
        if(card==SupplyBox && field==0) return std::abs(c->aux);
        if(card==82 && field==0) return c->aux-1;
        if(card==BarbarianCamp && field==0) return CampCooldown(*c);
        if(card==Airlift)
        {
            if(field==0) return c->target;
            if(field==1) return c->lastTurn;
            if(field==2) return (int)c->usedTargets.size();
            if(field==3) return DropCooldown(*c);
            if(field>=4 && field<4+(int)c->usedTargets.size()) return c->usedTargets[field-4];
        }
        return -1;
    }

    static int distanceTo(const CvPlot& marker,const CvPlot& plot)
    {
        return plotDistance(marker.getX(),marker.getY(),plot.getX(),plot.getY());
    }
    static bool canLand(CvUnit& unit,CvPlot& dest)
    {
        // Human movement normally consults remembered borders under fog. The
        // drop also needs the current owner's permission and real occupancy.
        if(!unit.canEnterTerritory(dest.getTeam(),false,dest.isCity()) ||
           !unit.canMoveInto(dest,CvUnit::MOVEFLAG_DESTINATION | CvUnit::MOVEFLAG_PRETEND_CORRECT_EMBARK_STATE))
            return false;
        if(dest.isCity() && dest.getPlotCity()->getTeam()!=unit.getTeam()) return false;
        for(int i=0;i<dest.getNumUnits();++i)
        {
            const CvUnit* other=dest.getUnitByIndex(i);
            if(other && other->getTeam()!=unit.getTeam()) return false;
        }
        return dest.getNumFriendlyUnitsOfType(&unit)<GC.getPLOT_UNIT_LIMIT();
    }

    struct DropTile {
        CvPlot* plot;
        CvUnit* passenger;
        bool reserved;
    };

    // Keep closer units, then find as many distinct legal landings as possible.
    // A previously assigned unit can yield its tile to one with no alternative.
    static bool seatPassenger(CvUnit& unit,std::vector<DropTile>& landings,std::set<int>& checked)
    {
        for(int pass=0;pass<2;++pass) for(size_t i=0;i<landings.size();++i)
        {
            DropTile& tile=landings[i];
            if(tile.reserved || (tile.passenger!=NULL)!=(pass==1) || checked.count((int)i) || !canLand(unit,*tile.plot)) continue;
            checked.insert((int)i);
            if(!tile.passenger || seatPassenger(*tile.passenger,landings,checked))
            {
                tile.passenger=&unit;
                return true;
            }
        }
        return false;
    }

    static void deliverAirlift(CvPlayer& p,Owned& c)
    {
        const int attempt=GC.getGame().getGameTurn()+1;
        if(c.aux==attempt) return;
        c.aux=attempt;
        CvPlot* marker=GC.getMap().plotByIndex(c.target);
        const int radius=val(c,"Radius"), limit=val(c,"Units");
        typedef std::pair<int,int> ByDistance;
        std::set<ByDistance> plots;
        for(int dx=-radius;dx<=radius;++dx) for(int dy=-radius;dy<=radius;++dy)
        {
            CvPlot* plot=plotXYWithRangeCheck(marker->getX(),marker->getY(),dx,dy,radius);
            if(plot && !plot->isWater() && plot->isRevealed(p.getTeam()))
                plots.insert(ByDistance(distanceTo(*marker,*plot),plot->GetPlotIndex()));
        }
        std::vector<DropTile> landings;
        for(std::set<ByDistance>::const_iterator it=plots.begin();it!=plots.end();++it)
        {
            DropTile tile={GC.getMap().plotByIndex(it->second),NULL,false};
            landings.push_back(tile);
        }
        std::vector<ByDistance> passengers;
        int iter;
        for(CvUnit* unit=p.firstUnit(&iter);unit;unit=p.nextUnit(&iter))
        {
            if(!passenger(unit)) continue;
            // Only pre-Chronoshift warnings have no roster.
            if(!c.usedTargets.empty() && std::find(c.usedTargets.begin(),c.usedTargets.end(),unit->GetID())==c.usedTargets.end()) continue;
            const int distance=distanceTo(*marker,*unit->plot());
            if(distance>radius) passengers.push_back(ByDistance(distance,unit->GetID()));
        }
        std::sort(passengers.begin(),passengers.end());
        std::set<int> booked;
        // Pre-rule-9 saves may contain explicit unit/plot pairs. Honor legal
        // pairs first, then fill remaining capacity automatically.
        for(size_t i=0;i<passengers.size() && (int)booked.size()<limit;++i)
        {
            const int id=passengers[i].second;
            std::map<int,int>::const_iterator old=c.cityCredits.find(id);
            if(old==c.cityCredits.end()) continue;
            CvUnit* unit=p.getUnit(id);
            for(size_t k=0;k<landings.size();++k)
            {
                DropTile& tile=landings[k];
                if(tile.reserved || tile.plot->GetPlotIndex()!=old->second || !canLand(*unit,*tile.plot)) continue;
                tile.passenger=unit;tile.reserved=true;booked.insert(id);break;
            }
        }
        for(size_t i=0;i<passengers.size() && (int)booked.size()<limit;++i)
        {
            const int id=passengers[i].second;
            if(booked.count(id)) continue;
            std::set<int> checked;
            if(seatPassenger(*p.getUnit(id),landings,checked)) booked.insert(id);
        }
        if(booked.empty() && DropCooldown(c)>0 && (!passengers.empty() || c.usedTargets.empty())) return;
        c.target=-1;
        c.usedTargets.clear();
        c.cityCredits.clear();
        for(size_t i=0;i<landings.size();++i)
        {
            CvUnit* unit=landings[i].passenger;
            if(!unit) continue;
            CvPlot* dest=landings[i].plot;
            if(unit->IsAutomated()) unit->SetAutomateType(NO_AUTOMATE);
            else {
                unit->ClearMissionQueue();
                unit->SetActivityType(ACTIVITY_AWAKE);
            }
            if(unit->isEmbarked()) unit->disembark(unit->plot());
            unit->setXY(dest->getX(),dest->getY(),false,true,false);
            unit->setMoves(GC.getMOVE_DENOMINATOR());
            ChmEffects::ReportUnit(*unit,Airlift);
        }
    }
    void Pick(CvPlayer& p,Owned& c)
    {
        switch(c.card)
        {
        case Pyramid: c.charges=1; unlockPyramids(p,c); break;
        case Longbow:
            c.charges=0;
            break;
        case Terrace:
            ChmEffects::QueueClass(p,"UNITCLASS_WORKER");
            break;
        case Trove: c.aux=val(c,"Luxuries"); break;
        case Airlift: c.charges=val(c,"Charges"); break;
        case BarbarianCamp: c.charges=1; break;
        }
    }
    bool CanUse(CvPlayer& p,const Owned& c,int target,int option)
    {
        if(c.charges<=0) return false;
        switch(c.card)
        {
        case BarbarianCamp: return option==0 && CampCooldown(c)==0 && canPlaceCamp(p,target);
        case Airlift:
        {
            if(c.target>=0 || DropCooldown(c)>0) return false;
            if(option==0) {
                if(std::find(c.usedTargets.begin(),c.usedTargets.end(),target)!=c.usedTargets.end()) return true;
                return (int)c.usedTargets.size()<val(c,"Units") && passenger(p.getUnit(target));
            }
            if(option!=-1 || c.usedTargets.empty() || target<0 || target>=GC.getMap().numPlots()) return false;
            for(size_t i=0;i<c.usedTargets.size();++i)
                if(!passenger(p.getUnit(c.usedTargets[i]))) return false;
            CvPlot* dest=GC.getMap().plotByIndex(target);
            return !dest->isWater() && dest->isRevealed(p.getTeam());
        }
        default: return false;
        }
    }
    bool Use(CvPlayer& p,Owned& c,int target,int option)
    {
        if(!CanUse(p,c,target,option)) return false;
        switch(c.card)
        {
        case BarbarianCamp:
            if(!placeCamp(*GC.getMap().plotByIndex(target))) return false;
            c.lastTurn=GC.getGame().getGameTurn();
            return true;
        case Airlift:
            if(option==0) {
                std::vector<int>::iterator it=std::find(c.usedTargets.begin(),c.usedTargets.end(),target);
                if(it==c.usedTargets.end()) c.usedTargets.push_back(target);
                else c.usedTargets.erase(it);
                return true;
            }
            c.target=target;
            c.lastTurn=GC.getGame().getGameTurn()+val(c,"WarningTurns");
            return true;
        default: return false;
        }
        --c.charges;
        return true;
    }
}
