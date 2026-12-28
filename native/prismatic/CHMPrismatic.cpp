#include "CvGameCoreDLLPCH.h"
#include "CHMPrismatic.h"
#include "../effects/CHMCities.h"
#include "CvPlayerAI.h"
#include "CvCity.h"
#include "CvCityCitizens.h"
#include "CvCityConnections.h"
#include "CvPlot.h"
#include "CvUnit.h"
#include "CvGameCoreUtils.h"
#include "CvTechClasses.h"
#include "CvTraitClasses.h"
#include "CvInfos.h"
#include "CvReligionClasses.h"
#include "CvBuildingClasses.h"
#include "ICvDLLUserInterface.h"
#include "CvMinorCivAI.h"
#include "CvDiplomacyAI.h"
#include "CvTradeClasses.h"
#include "CvTreasury.h"
#include <algorithm>
#include <set>

namespace ChmPrismatic
{
    using ChmEffects::Owned;
    static int type(const char* key) { return GC.getInfoTypeForString(key); }
    static Owned* held(int p,int card) { return GC.getGame().GetChmEffects().Find(p,card); }
    bool Has(int player,int card) { return player>=0 && held(player,card)!=NULL; }
    bool Implemented(int card) { return (card>=Wayfinding && card<=Turtle) || (card>=Rail && card<=Grid); }
    static bool palaceAvailable() {
        return !GC.getGame().isBuildingClassMaxedOut((BuildingClassTypes)type("BUILDINGCLASS_FORBIDDEN_PALACE"));
    }
    static bool mayClaimPalace(const CvPlayer& player) {
        return player.getCapitalCity()!=NULL && palaceAvailable();
    }
    static void grantPalace(CvCity& city,Owned& item) {
        if(!item.aux) return;
        item.aux=0;
        if(palaceAvailable()) city.CreateBuilding((BuildingTypes)type("BUILDING_FORBIDDEN_PALACE"));
    }
    static bool tech(const CvPlayer& p,const char* key) {
        return GET_TEAM(p.getTeam()).GetTeamTechs()->HasTech((TechTypes)type(key));
    }
    static bool coast(const CvCity& city) { return city.isCoastal(GC.getMIN_WATER_SIZE_FOR_OCEAN()); }
    static bool older(const CvCity& a,const CvCity& b) {
        return a.getGameTurnAcquired()<b.getGameTurnAcquired() ||
               (a.getGameTurnAcquired()==b.getGameTurnAcquired() && a.GetID()<b.GetID());
    }
    static bool power(const CvCity& city) {
        const char* names[]={"BUILDING_HYDRO_PLANT","BUILDING_SOLAR_PLANT","BUILDING_NUCLEAR_PLANT"};
        for(int i=0;i<3;++i) if(city.GetCityBuildings()->GetNumBuilding((BuildingTypes)type(names[i]))) return true;
        return false;
    }
    enum ResourcePass { OwnedPrimary, OwnedOtherFood, UnclaimedPrimary, UnclaimedOtherFood, ResourcePasses };
    struct Food {const char* resource;const char* improvement;};
    static std::vector<Food> foodChoices(const CvPlot& tile) {
        static const Food alternatives[]={
            {"RESOURCE_BANANA","IMPROVEMENT_PLANTATION"},
            {"RESOURCE_BISON","IMPROVEMENT_CAMP"},
            {"RESOURCE_COW","IMPROVEMENT_PASTURE"}
        };
        std::vector<Food> choices;
        for(int i=0;i<3;++i)
            if(tile.canHaveResource((ResourceTypes)type(alternatives[i].resource))) choices.push_back(alternatives[i]);
        return choices;
    }
    static bool resourceSites(const CvCity& city,bool bread,std::set<int> sites[]) {
        if(!bread && !coast(city)) return false;
        const ResourceTypes primary=(ResourceTypes)type(bread ? "RESOURCE_WHEAT" : "RESOURCE_PEARLS");
        bool found=false;
        for(int dx=-3;dx<=3;++dx) for(int dy=-3;dy<=3;++dy) {
            CvPlot* tile=plotXYWithRangeCheck(city.getX(),city.getY(),dx,dy,3);
            if(!tile || (tile->getOwner()!=city.getOwner() && tile->getOwner()!=NO_PLAYER) ||
               tile->isCity() || tile->isImpassable() || tile->isWater()==bread ||
               tile->getImprovementType()!=NO_IMPROVEMENT || tile->getResourceType()!=NO_RESOURCE ||
               tile->IsNaturalWonder() || tile->getNumUnits()) continue;
            if(tile->getFeatureType()!=NO_FEATURE && GC.getFeatureInfo(tile->getFeatureType())->isNoImprovement()) continue;
            const bool unclaimed=tile->getOwner()==NO_PLAYER;
            ResourcePass pass=unclaimed ? UnclaimedPrimary : OwnedPrimary;
            if(!tile->canHaveResource(primary)) {
                if(!bread || foodChoices(*tile).empty()) continue;
                pass=unclaimed ? UnclaimedOtherFood : OwnedOtherFood;
            }
            bool inProgress=false;
            for(int i=0;i<GC.getNumBuildInfos();++i)
                if(tile->getBuildProgress((BuildTypes)i)>0) {inProgress=true;break;}
            if(inProgress) continue;
            sites[pass].insert(tile->GetPlotIndex());
            found=true;
        }
        return found;
    }
    static bool resourcesAvailable(const CvPlayer& p,int card) {
        if(card==Bread && !p.getCapitalCity()) return true;
        std::set<int> sites[ResourcePasses];
        int iter;
        for(const CvCity* c=p.firstCity(&iter);c;c=p.nextCity(&iter))
            if(resourceSites(*c,card==Bread,sites)) return true;
        return false;
    }
    static void placeResources(const CvPlayer& p,bool bread,std::set<int> sites[],int& left) {
        for(int pass=0;pass<ResourcePasses && left>0;++pass) {
            const bool otherFood=pass==OwnedOtherFood || pass==UnclaimedOtherFood;
            std::vector<int> pool(sites[pass].begin(),sites[pass].end());
            for(;left>0 && !pool.empty();--left) {
                int pos=ChmEffects::Random(p.GetID(),(int)pool.size(),"CHM improved resource");
                CvPlot* tile=GC.getMap().plotByIndexUnchecked(pool[pos]);
                const char* resource=bread ? "RESOURCE_WHEAT" : "RESOURCE_PEARLS";
                const char* improvement=bread ? "IMPROVEMENT_FARM" : "IMPROVEMENT_FISHING_BOATS";
                if(otherFood) {
                    const std::vector<Food> choices=foodChoices(*tile);
                    // Cattle and Bison share Grassland. Give both a chance on the selected tile.
                    const Food& food=choices[choices.size()==1 ? 0 : ChmEffects::Random(p.GetID(),(int)choices.size(),"CHM Breadbasket")];
                    resource=food.resource;
                    improvement=food.improvement;
                }
                tile->setResourceType((ResourceTypes)type(resource),1);
                if(otherFood && tile->getFeatureType()==type("FEATURE_JUNGLE")) tile->setFeatureType(NO_FEATURE);
                tile->setImprovementType((ImprovementTypes)type(improvement),p.GetID());
                pool[pos]=pool.back();pool.pop_back();
            }
        }
    }
    static void scatter(CvPlayer& p,Owned& item) {
        const int turn=GC.getGame().getElapsedGameTurns();
        if(!item.aux || item.lastTurn==turn) return;
        item.lastTurn=turn;
        const bool bread=item.card==Bread;
        // Legacy saves use 1 for an untouched grant and 0 for a completed one.
        // After each attempt a negative balance records just the missing sites.
        int left=item.aux==1 ? (bread ? 3 : 4) : -item.aux;
        const CvCity* cap=p.getCapitalCity();
        std::set<int> capital[ResourcePasses];
        resourceSites(*cap,bread,capital);
        placeResources(p,bread,capital,left);
        if(left>0) {
            std::set<int> others[ResourcePasses];
            int iter;
            for(const CvCity* c=p.firstCity(&iter);c;c=p.nextCity(&iter))
                if(c!=cap) resourceSites(*c,bread,others);
            placeResources(p,bread,others,left);
        }
        item.aux=-left;
    }
    bool Eligible(const CvPlayer& p,int card) {
        int i;
        switch(card) {
        case Border:
            return p.getBuildingClassCount((BuildingClassTypes)type("BUILDINGCLASS_GREAT_WALL"))==0;
        case Palace:
            return mayClaimPalace(p);
        case Leap: case FaithTour: return !GC.getGame().isOption(GAMEOPTION_NO_RELIGION);
        case Pantheon: {
            // Only while this player could still found a Pantheon, regardless of current Faith.
            CvGameReligions* religions=GC.getGame().GetGameReligions();
            return !GC.getGame().isOption(GAMEOPTION_NO_RELIGION) &&
                religions->CanCreatePantheon(p.GetID(),false)==CvGameReligions::FOUNDING_OK &&
                religions->GetAvailablePantheonBeliefs().size()>=2u;
        }
        case Bread: case Pearls: return resourcesAvailable(p,card);
        case Review:
            if(GC.getGame().isOption(GAMEOPTION_NO_SCIENCE)) return false;
            for(i=0;i<MAX_MAJOR_CIVS;++i) {
                CvPlayer& other=GET_PLAYER((PlayerTypes)i);
                if(!other.isAlive() || other.getTeam()==p.getTeam()) continue;
                const CvTeam& t=GET_TEAM(p.getTeam());
                const CvTeam& partner=GET_TEAM(other.getTeam());
                if(t.IsHasResearchAgreement(other.getTeam()) ||
                   (t.isHasMet(other.getTeam()) && !t.isAtWar(other.getTeam()) &&
                    t.HasEmbassyAtTeam(other.getTeam()) && partner.HasEmbassyAtTeam(p.getTeam()) &&
                    (t.IsResearchAgreementTradingAllowed() || partner.IsResearchAgreementTradingAllowed()) &&
                    p.GetDiplomacyAI()->IsDoFAccepted(other.GetID()) && other.GetDiplomacyAI()->IsDoFAccepted(p.GetID()) &&
                    !t.GetTeamTechs()->HasResearchedAllTechs() && !partner.GetTeamTechs()->HasResearchedAllTechs())) return true;
            }
            return false;
        case Wayfinding: case Harbor: case Silk: case Turtle: case Grid:
            for(const CvCity* c=p.firstCity(&i);c;c=p.nextCity(&i)) {
                if(card==Grid) { if(power(*c)) return true;continue; }
                if(coast(*c)) return true;
            }
            return false;
        default: return true;
        }
    }
    static bool freeBuilding(CvCity& city,const char* key) {
        BuildingTypes b=(BuildingTypes)type(key);
        if(city.GetCityBuildings()->GetNumFreeBuilding(b)) return false;
        city.GetCityBuildings()->SetNumFreeBuilding(b,1);
        return true;
    }
    bool GrantHarbor(CvPlayer& p,CvCity& city) {
        return Has(p.GetID(),Harbor) && freeBuilding(city,
            p.getCivilizationType()==type("CIVILIZATION_CARTHAGE") ? "BUILDING_SEAPORT" : "BUILDING_HARBOR");
    }
    static void grantWall(CvCity& city,Owned& item) {
        if(!item.aux) return;
        item.aux=0;
        // P32 grants a free copy, bypassing BNW's real building completion.
        if(!freeBuilding(city,"BUILDING_GREAT_WALL")) return;
        // Refund the owner's unfinished orders before the local-only popup.
        ChmEffects::BanWonder(GET_PLAYER(city.getOwner()),"BUILDING_GREAT_WALL");
        if(city.getOwner()!=GC.getGame().getActivePlayer()) return;
        CvPopupInfo popup(BUTTONPOPUP_WONDER_COMPLETED_ACTIVE_PLAYER,type("BUILDING_GREAT_WALL"));
        GC.GetEngineUserInterface()->AddPopup(popup);
    }
    int SiamBonus(int player) {
        Owned* item=held(player,Siam);
        return item && !item->aux ? std::max(0,50-GET_PLAYER((PlayerTypes)player).GetPlayerTraits()->GetCityStateBonusModifier()) : 0;
    }
    static int maritimeFood100(const CvPlayer& p,bool capital) {
        const int percent=SiamBonus(p.GetID());
        if(!percent) return 0;
        int food=0;
        for(int i=MAX_MAJOR_CIVS;i<MAX_CIV_PLAYERS;++i) {
            CvPlayer& minor=GET_PLAYER((PlayerTypes)i);
            if(!minor.isAlive() || !minor.isMinorCiv()) continue;
            food+=capital ? minor.GetMinorCivAI()->GetCurrentCapitalFoodBonus(p.GetID())
                          : minor.GetMinorCivAI()->GetCurrentOtherCityFoodBonus(p.GetID());
        }
        return food*percent/100;
    }
    int SiamCityFood(const CvCity& city) {
        const CvPlayer& p=GET_PLAYER(city.getOwner());
        const bool capital=city.isCapital();
        const int extra=maritimeFood100(p,capital);
        if(!extra) return 0;
        // BNW rounds all city and capital aid together, including half-Food from allies.
        const int base=p.GetCityYieldChange(YIELD_FOOD)+(capital ? p.GetCapitalYieldChange(YIELD_FOOD) : 0);
        return (base+extra)/100-base/100;
    }
    void MigrateSiamFood() {
        // Old P53 saves marked the boosted city-center counters with aux=1.
        for(int i=0;i<MAX_MAJOR_CIVS;++i) {
            Owned* item=held(i,Siam);
            if(!item || !item->aux) continue;
            item->aux=0;
            CvPlayer& p=GET_PLAYER((PlayerTypes)i);
            const int other=maritimeFood100(p,false);
            p.ChangeCapitalYieldChange(YIELD_FOOD,other-maritimeFood100(p,true));
            p.ChangeCityYieldChange(YIELD_FOOD,-other);
        }
    }
    bool LocalResourceWaived(const CvCity& c,int building) {
        return Has(c.getOwner(),Circus) && building==type("BUILDING_CIRCUS");
    }
    void Revoke(CvPlayer& p,Owned& c) {
        if(c.card==Wayfinding) {
            GET_TEAM(p.getTeam()).changeCanEmbarkCount(-1);
            GET_TEAM(p.getTeam()).changeEmbarkedAllWaterPassage(-1);
        }
    }
    void Pick(CvPlayer& p,Owned& c) {
        switch(c.card) {
        case Wayfinding: {
            GET_TEAM(p.getTeam()).changeCanEmbarkCount(1);GET_TEAM(p.getTeam()).changeEmbarkedAllWaterPassage(1);
            int i;
            for(CvUnit* u=p.firstUnit(&i);u;u=p.nextUnit(&i)) if(u->getDomainType()==DOMAIN_LAND) {
                u->setHasPromotion(p.GetEmbarkationPromotion(),true);
                u->setHasPromotion((PromotionTypes)GC.getPROMOTION_OCEAN_IMPASSABLE(),false);
                u->setHasPromotion((PromotionTypes)GC.getPROMOTION_OCEAN_IMPASSABLE_UNTIL_ASTRONOMY(),false);
            }
            c.aux=1;break;
        }
        case Border:
            c.aux=1;
            ChmEffects::QueueType(p,type("UNIT_COMPOSITE_BOWMAN"));
            break;
        case Pearls: case Bread: case Palace: case Dig: case Panzer: c.aux=1;break;
        case Pantheon: case Siam: c.charges=1;break;
        case Music:
            ChmEffects::QueueClass(p,"UNITCLASS_MUSICIAN");
            ChmEffects::QueueClass(p,"UNITCLASS_WRITER");
            ChmEffects::QueueClass(p,"UNITCLASS_ARTIST");
            break;
        case Academy: ChmEffects::QueueClass(p,"UNITCLASS_SCIENTIST");break;
        case Theme: for(int i=0;i<2;++i) ChmEffects::QueueClass(p,"UNITCLASS_ARTIST");break;
        case Writer: ChmEffects::QueueClass(p,"UNITCLASS_WRITER");break;
        case Silk: ChmEffects::QueueClass(p,"UNITCLASS_CARGO_SHIP");break;
        case Turtle: c.aux=2;break;
        }
        Refresh(p);p.updateYield();
        if(c.card==Caravan || c.card==Silk || c.card==Bread) p.GetTrade()->UpdateTradeConnectionValues();
    }
    void Refresh(CvPlayer& p) {
        CvCity* cap=p.getCapitalCity();if(!cap) return;
        CvCity* port=NULL;bool portsChanged=false;
        int it;
        for(CvCity* city=p.firstCity(&it);city;city=p.nextCity(&it)) {
            if(coast(*city)) {
                if(!port || older(*city,*port)) port=city;
                if(GrantHarbor(p,*city)) portsChanged=true;
            }
            if(Has(p.GetID(),Caravan) && city->plot()->getTerrainType()==type("TERRAIN_DESERT")) freeBuilding(*city,"BUILDING_CARAVANSARY");
        }
        Owned* harbor=held(p.GetID(),Harbor);
        if(harbor && (portsChanged || harbor->target<0)) {
            harbor->target=0;p.GetCityConnections()->Update();
        }
        Owned* c=held(p.GetID(),Wayfinding);
        if(c && c->aux && port) {
            if(CvUnit* unit=ChmEffects::CreateRewardUnit(p,Wayfinding,ChmEffects::CivilizationUnit(p,"UNITCLASS_SETTLER"),port)) {
                c->aux=0;
                ChmEffects::ReportReward(p,Wayfinding,ChmEffects::RewardUnit,1,unit->getUnitType());
            }
        }
        c=held(p.GetID(),Border);
        if(c) grantWall(*cap,*c);
        c=held(p.GetID(),Pearls);if(c && port) scatter(p,*c);
        c=held(p.GetID(),Bread);if(c) scatter(p,*c);
        c=held(p.GetID(),Palace);
        if(c) grantPalace(*cap,*c);
        c=held(p.GetID(),Dig);
        if(c && c->aux && tech(p,"TECH_ARCHAEOLOGY")) {c->aux=0;for(int i=0;i<2;++i) ChmEffects::QueueReward(p,Dig,"UNITCLASS_ARCHAEOLOGIST");}
        c=held(p.GetID(),Panzer);
        if(c && c->aux && tech(p,"TECH_COMBINED_ARMS")) {
            c->aux=0;p.changeNumResourceTotal((ResourceTypes)type("RESOURCE_OIL"),5);
            for(int i=0;i<3;++i) ChmEffects::QueueReward(p,Panzer,type("UNIT_GERMAN_PANZER"),-1,15);
        }
        c=held(p.GetID(),Turtle);
        if(c && c->aux && port && tech(p,"TECH_ASTRONOMY")) {
            const int before=c->aux;
            const UnitTypes turtle=(UnitTypes)type("UNIT_KOREAN_TURTLE_SHIP");
            while(c->aux>0) {
                CvUnit* ship=ChmEffects::CreateRewardUnit(p,Turtle,turtle,port);
                if(!ship) break;
                --c->aux;
                ship->setHasPromotion((PromotionTypes)type("PROMOTION_TARGETING_1"),true);
                ship->setHasPromotion((PromotionTypes)type("PROMOTION_TARGETING_2"),true);
                ship->setHasPromotion((PromotionTypes)type("PROMOTION_OCEAN_IMPASSABLE"),false);
                ship->setHasPromotion((PromotionTypes)type("PROMOTION_OCEAN_IMPASSABLE_UNTIL_ASTRONOMY"),false);
            }
            ChmEffects::ReportReward(p,Turtle,ChmEffects::RewardUnit,before-c->aux,turtle);
        }
    }
    bool CanUse(CvPlayer& p,const Owned& c,int target,int option) {
        if(c.card==Siam) {
            if(!c.charges || option!=0 || target<MAX_MAJOR_CIVS || target>=MAX_CIV_PLAYERS) return false;
            CvPlayer& minor=GET_PLAYER((PlayerTypes)target);
            return minor.isAlive() && minor.isMinorCiv() && GET_TEAM(p.getTeam()).isHasMet(minor.getTeam());
        }
        if(c.card!=Pantheon || !c.charges || option!=0 || target<0 ||
           !GC.getGame().GetGameReligions()->HasCreatedPantheon(p.GetID())) return false;
        std::vector<BeliefTypes> beliefs=GC.getGame().GetGameReligions()->GetAvailablePantheonBeliefs();
        return std::find(beliefs.begin(),beliefs.end(),(BeliefTypes)target)!=beliefs.end();
    }
    bool Use(CvPlayer& p,Owned& c,int target,int option) {
        if(!CanUse(p,c,target,option)) return false;
        c.charges=0;c.target=target;
        if(c.card==Siam) {GET_PLAYER((PlayerTypes)target).GetMinorCivAI()->ChangeFriendshipWithMajor(p.GetID(),40);return true;}
        GC.getGame().GetGameReligions()->AddChmPantheon(p.GetID(),(BeliefTypes)target);
        return true;
    }
    int SecondBelief(int player) { Owned* c=held(player,Pantheon);return c && !c->charges ? c->target : -1; }
    void Trained(CvUnit* unit) {
        if(unit && unit->getDomainType()==DOMAIN_LAND && (unit->IsCombatUnit() || unit->IsCanAttackRanged()) && Has(unit->getOwner(),Wayfinding))
            unit->setHasPromotion((PromotionTypes)type("PROMOTION_AMPHIBIOUS"),true);
    }
    void RailTurn(CvUnit& u) {
        if(!Has(u.getOwner(),Rail) || !u.plot() || u.plot()->isWater() || u.getDomainType()!=DOMAIN_LAND ||
           (!u.IsCombatUnit() && !u.IsCanAttackRanged())) return;
        for(int i=-1;i<NUM_DIRECTION_TYPES;++i) {
            CvPlot* tile=i<0 ? u.plot() : plotDirection(u.getX(),u.getY(),(DirectionTypes)i);
            if(tile && tile->getOwner()==u.getOwner() && tile->getRouteType()==type("ROUTE_RAILROAD") && !tile->IsRoutePillaged()) {
                u.changeMoves(GC.getMOVE_DENOMINATOR());u.changeDamage(-10);return;
            }
        }
    }
    int WorkRate(const CvUnit& u,int build,int rate) {
        if(build<0) return rate;
        if(Has(u.getOwner(),Dig) && build==type("BUILD_ARCHAEOLOGY_DIG")) return rate*3/2;
        return Has(u.getOwner(),Rail) && u.getUnitClassType()==type("UNITCLASS_WORKER") &&
               GC.getBuildInfo((BuildTypes)build)->getRoute()==type("ROUTE_RAILROAD") ? rate*2 : rate;
    }
    // P55: every naval kill by one of your Turtle Ships counts for your city nearest the ship.
    // CityYield gives each such city +2 Production, Science and Culture per kill.
    void Killed(CvUnit* winner,CvUnit* loser) {
        if(!winner || !loser || loser->getDomainType()!=DOMAIN_SEA || winner->getUnitType()!=type("UNIT_KOREAN_TURTLE_SHIP")) return;
        Owned* c=held(winner->getOwner(),Turtle);if(!c) return;
        CvPlayer& p=GET_PLAYER(winner->getOwner());CvCity* best=NULL;int distance=INT_MAX,it;
        for(CvCity* city=p.firstCity(&it);city;city=p.nextCity(&it)) {
            int d=plotDistance(winner->getX(),winner->getY(),city->getX(),city->getY());
            if(d<distance || (d==distance && city->GetID()<best->GetID())) {best=city;distance=d;}
        }
        if(best) ++c->cityCredits[best->GetID()];
    }
    int ProductionModifier(const CvCity& c) {
        if(!Has(c.getOwner(),Grid)) return 0;
        CvPlayer& p=GET_PLAYER(c.getOwner());int result=0,i,j;
        for(CvCity* plant=p.firstCity(&i);plant;plant=p.nextCity(&i)) {
            if(plant==&c || !power(*plant)) continue;
            int limit=plotDistance(c.getX(),c.getY(),plant->getX(),plant->getY());bool nearest=true;
            for(CvCity* other=p.firstCity(&j);other;other=p.nextCity(&j)) {
                if(other==plant || other==&c) continue;
                int d=plotDistance(other->getX(),other->getY(),plant->getX(),plant->getY());
                if(d<limit || (d==limit && other->GetID()<c.GetID())) {nearest=false;break;}
            }
            if(nearest) result+=30;
        }
        return result;
    }
}
