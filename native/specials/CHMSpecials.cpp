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

    // P155, P22 and P71 replace the unit for its class. BNW still checks technology and cost.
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

    // Any land unit except a trade unit, which follows its route.
    static bool passenger(CvUnit* u) {
        return u && !u->isDelayedDeath() && !u->isCargo() && !u->isFighting() && u->plot() &&
            u->getDomainType()==DOMAIN_LAND && !u->isTrade();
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
    // Explored land every rider may enter, other than mountains, impassable
    // tiles and cities. Units standing there are moved away on landing. A mark
    // is judged on the borders and cities its owner remembers, so it reveals
    // nothing hidden by fog; the landing uses the actual ones.
    static bool landingTile(const CvPlayer& p,const std::vector<CvUnit*>& riders,const CvPlot& plot,bool remembered)
    {
        const TeamTypes team=p.getTeam();
        if(plot.isWater() || plot.isMountain() || plot.isImpassable() || !plot.isRevealed(team)) return false;
        if(plot.isCity() && (!remembered || plot.getPlotCity()->isRevealed(team,false))) return false;
        const TeamTypes owner=remembered ? plot.getRevealedTeam(team) : plot.getTeam();
        for(size_t i=0;i<riders.size();++i)
            if(!riders[i]->canEnterTerritory(owner,false,false) ||
               !riders[i]->canEnterTerrain(plot,CvUnit::MOVEFLAG_PRETEND_CORRECT_EMBARK_STATE)) return false;
        return true;
    }
    typedef std::pair<int,int> ByDistance;
    // Landing tiles within the radius, nearest the mark first. Borders or a new
    // city can shrink the area after marking, so a landing that still needs
    // room continues with the nearest land beyond it.
    static std::vector<CvPlot*> landingZone(const CvPlayer& p,const std::vector<CvUnit*>& riders,
                                            const CvPlot& marker,int radius,size_t wanted,bool remembered)
    {
        std::set<ByDistance> inside,beyond;
        for(int dx=-radius;dx<=radius;++dx) for(int dy=-radius;dy<=radius;++dy)
        {
            CvPlot* plot=plotXYWithRangeCheck(marker.getX(),marker.getY(),dx,dy,radius);
            if(plot && landingTile(p,riders,*plot,remembered)) inside.insert(ByDistance(distanceTo(marker,*plot),plot->GetPlotIndex()));
        }
        if(inside.size()<wanted)
            for(int i=0;i<GC.getMap().numPlots();++i)
            {
                CvPlot* plot=GC.getMap().plotByIndexUnchecked(i);
                const int distance=distanceTo(marker,*plot);
                if(distance>radius && landingTile(p,riders,*plot,remembered)) beyond.insert(ByDistance(distance,i));
            }
        std::vector<CvPlot*> tiles;
        for(std::set<ByDistance>::const_iterator it=inside.begin();it!=inside.end();++it)
            tiles.push_back(GC.getMap().plotByIndex(it->second));
        for(std::set<ByDistance>::const_iterator it=beyond.begin();it!=beyond.end() && tiles.size()<wanted;++it)
            tiles.push_back(GC.getMap().plotByIndex(it->second));
        return tiles;
    }

    // BNW's rules for bumping a unit to the nearest tile where it may stay
    // (CvUnit::jumpToNearestValidPlot), limited to tiles outside the landing area.
    static void pushOut(CvUnit& unit,const CvPlot& marker,int radius,const std::set<int>& zone)
    {
        CvPlot* best=NULL;
        int bestValue=-1;
        for(int i=0;i<GC.getMap().numPlots();++i)
        {
            CvPlot* plot=GC.getMap().plotByIndexUnchecked(i);
            const TeamTypes team=plot->getTeam();
            if(distanceTo(marker,*plot)<=radius || zone.count(i) || plot->isMountain() ||
               !plot->isRevealed(unit.getTeam()) || !plot->isValidDomainForLocation(unit) ||
               (unit.getDomainType()==DOMAIN_SEA && !plot->isWater()) || !unit.canMoveInto(*plot,0) ||
               plot->getNumFriendlyUnitsOfType(&unit)>=GC.getPLOT_UNIT_LIMIT() ||
               !unit.canEnterTerritory(team,false,false) ||
               (!unit.isBarbarian() && team!=NO_TEAM && GET_TEAM(unit.getTeam()).isAtWar(team))) continue;
            int value=plotDistance(unit.getX(),unit.getY(),plot->getX(),plot->getY())*2;
            if(plot->getArea()!=unit.plot()->getArea()) value*=3;
            if(bestValue<0 || value<bestValue) { best=plot; bestValue=value; }
        }
        if(!best) { unit.kill(false); return; }
        unit.setXY(best->getX(),best->getY());
        unit.ClearMissionQueue();
        unit.SetActivityType(ACTIVITY_AWAKE);
    }

    static void deliverAirlift(CvPlayer& p,Owned& c)
    {
        CvPlot* marker=GC.getMap().plotByIndex(c.target);
        const int radius=val(c,"Radius"), limit=val(c,"Units");
        std::vector<ByDistance> order;
        int iter;
        for(CvUnit* unit=p.firstUnit(&iter);unit;unit=p.nextUnit(&iter))
        {
            if(!passenger(unit)) continue;
            const int id=unit->GetID(), distance=distanceTo(*marker,*unit->plot());
            // Only pre-Chronoshift warnings have no roster. They send the nearest
            // military units from outside the area, with pre-rule-9 plans first.
            if(c.usedTargets.empty() ? unit->IsCombatUnit() && distance>radius :
               std::find(c.usedTargets.begin(),c.usedTargets.end(),id)!=c.usedTargets.end())
                order.push_back(ByDistance(c.cityCredits.count(id) ? -1 : distance,id));
        }
        std::sort(order.begin(),order.end());
        if((int)order.size()>limit) order.resize(limit);
        c.target=-1;
        c.usedTargets.clear();
        c.cityCredits.clear();
        if(order.empty()) return;
        std::vector<CvUnit*> riders;
        for(size_t i=0;i<order.size();++i) riders.push_back(p.getUnit(order[i].second));
        const std::vector<CvPlot*> zone=landingZone(p,riders,*marker,radius,riders.size(),false);
        std::set<int> claimed;
        for(size_t i=0;i<zone.size();++i) claimed.insert(zone[i]->GetPlotIndex());
        // A selected unit already in the area keeps its tile. Every other unit leaves.
        std::set<const CvUnit*> riding(riders.begin(),riders.end());
        std::vector<bool> stays(riders.size(),false);
        std::set<int> occupied;
        for(size_t i=0;i<riders.size();++i)
        {
            const int at=riders[i]->plot()->GetPlotIndex();
            stays[i]=claimed.count(at)>0;
            if(stays[i]) occupied.insert(at);
        }
        for(size_t i=0;i<zone.size();++i)
        {
            std::vector<CvUnit*> others;
            for(int k=0;k<zone[i]->getNumUnits();++k)
            {
                CvUnit* unit=zone[i]->getUnitByIndex(k);
                if(unit && !riding.count(unit) && !unit->isCargo() && !unit->isDelayedDeath()) others.push_back(unit);
            }
            for(size_t k=0;k<others.size();++k) pushOut(*others[k],*marker,radius,claimed);
        }
        size_t next=0;
        for(size_t i=0;i<riders.size();++i)
        {
            if(stays[i]) continue;
            while(next<zone.size() && occupied.count(zone[next]->GetPlotIndex())) ++next;
            if(next==zone.size()) break;
            CvUnit* unit=riders[i];
            CvPlot* dest=zone[next++];
            if(unit->IsAutomated()) unit->SetAutomateType(NO_AUTOMATE);
            else {
                unit->ClearMissionQueue();
                unit->SetActivityType(ACTIVITY_AWAKE);
            }
            if(unit->isEmbarked()) unit->disembark(unit->plot());
            unit->setXY(dest->getX(),dest->getY(),false,true,false);
            // As after a paradrop, the landing uses the turn's attack. Civilians stop.
            if(unit->IsCombatUnit()) {
                unit->setMoves(unit->maxMoves());
                unit->setMadeAttack(true);
            } else unit->setMoves(0);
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
            std::vector<CvUnit*> riders;
            for(size_t i=0;i<c.usedTargets.size();++i)
            {
                CvUnit* unit=p.getUnit(c.usedTargets[i]);
                if(!passenger(unit)) return false;
                riders.push_back(unit);
            }
            CvPlot* dest=GC.getMap().plotByIndex(target);
            // Each selected unit needs its own landing tile within the radius.
            return !dest->isWater() && dest->isRevealed(p.getTeam()) &&
                landingZone(p,riders,*dest,val(c,"Radius"),0,true).size()>=riders.size();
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
