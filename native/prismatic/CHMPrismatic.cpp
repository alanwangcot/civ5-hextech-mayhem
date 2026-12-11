#include "CvGameCoreDLLPCH.h"
#include "cityui/ChmCityYields.h"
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
    bool Implemented(int card) { return card>=Wayfinding && card<=Grid; }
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
    static bool besideWater(const CvCity& city) {
        for(int d=0;d<NUM_DIRECTION_TYPES;++d) {
            CvPlot* plot=plotDirection(city.getX(),city.getY(),(DirectionTypes)d);
            if(plot && (plot->isLake() || plot->getFeatureType()==type("FEATURE_OASIS"))) return true;
        }
        return false;
    }
    static bool power(const CvCity& city) {
        const char* names[]={"BUILDING_HYDRO_PLANT","BUILDING_SOLAR_PLANT","BUILDING_NUCLEAR_PLANT"};
        for(int i=0;i<3;++i) if(city.GetCityBuildings()->GetNumBuilding((BuildingTypes)type(names[i]))) return true;
        return false;
    }
    static void resourceSites(const CvCity& city,bool wheat,std::set<int>& out) {
        ResourceTypes r=(ResourceTypes)type(wheat ? "RESOURCE_WHEAT" : "RESOURCE_PEARLS");
        for(int dx=-3;dx<=3;++dx) for(int dy=-3;dy<=3;++dy) {
            CvPlot* tile=plotXYWithRangeCheck(city.getX(),city.getY(),dx,dy,3);
            if(!tile || tile->getOwner()!=city.getOwner() || tile->isCity() || tile->isImpassable() ||
               tile->getImprovementType()!=NO_IMPROVEMENT || tile->getResourceType()!=NO_RESOURCE ||
               tile->isWater()==wheat || tile->IsNaturalWonder() || tile->getNumUnits() || !tile->canHaveResource(r)) continue;
            if(tile->getFeatureType()!=NO_FEATURE && GC.getFeatureInfo(tile->getFeatureType())->isNoImprovement()) continue;
            bool inProgress=false;
            for(int i=0;i<GC.getNumBuildInfos();++i)
                if(tile->getBuildProgress((BuildTypes)i)>0) {inProgress=true;break;}
            if(!inProgress) out.insert(tile->GetPlotIndex());
        }
    }
    static void scatter(CvPlayer& p,bool wheat) {
        CvCity* cap=p.getCapitalCity();
        std::set<int> tiles;
        int iter;
        for(CvCity* c=p.firstCity(&iter);c;c=p.nextCity(&iter))
            if(wheat ? c==cap : coast(*c)) resourceSites(*c,wheat,tiles);
        std::vector<int> pool(tiles.begin(),tiles.end());
        for(int n=wheat ? 3 : 4;n>0 && !pool.empty();--n) {
            int pos=ChmEffects::Random(p.GetID(),(int)pool.size(),"CHM improved resource");
            CvPlot* tile=GC.getMap().plotByIndexUnchecked(pool[pos]);
            tile->setResourceType((ResourceTypes)type(wheat ? "RESOURCE_WHEAT" : "RESOURCE_PEARLS"),1);
            tile->setImprovementType((ImprovementTypes)type(wheat ? "IMPROVEMENT_FARM" : "IMPROVEMENT_FISHING_BOATS"),p.GetID());
            pool[pos]=pool.back();pool.pop_back();
        }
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
        case Bread: {
            if(!p.getCapitalCity()) return true;
            std::set<int> sites;resourceSites(*p.getCapitalCity(),true,sites);return !sites.empty();
        }
        case Siam:
            for(i=MAX_MAJOR_CIVS;i<MAX_CIV_PLAYERS;++i)
                if(GET_PLAYER((PlayerTypes)i).isAlive() && GET_PLAYER((PlayerTypes)i).isMinorCiv() &&
                   GET_TEAM(p.getTeam()).isHasMet(GET_PLAYER((PlayerTypes)i).getTeam())) return true;
            return false;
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
        case Wayfinding: case Harbor: case Pearls: case Silk: case Ice: case Turtle: case Grid:
            for(const CvCity* c=p.firstCity(&i);c;c=p.nextCity(&i)) {
                if(card==Grid) { if(power(*c)) return true;continue; }
                if(!coast(*c)) continue;
                if(card==Pearls) { std::set<int> sites;resourceSites(*c,false,sites);if(!sites.empty()) return true; }
                else if(card==Ice) {
                    for(int j=0;j<NUM_CITY_PLOTS;++j) {
                        CvPlot* tile=c->GetCityCitizens()->GetCityPlotFromIndex(j);
                        if(tile && tile->getOwner()==p.GetID() && tile->isWater() &&
                           tile->getFeatureType()==type("FEATURE_ICE")) return true;
                    }
                } else return true;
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
    static void sumSiam(const CvPlayer& p,int& cap,int& other) {
        cap=other=0;
        for(int i=MAX_MAJOR_CIVS;i<MAX_CIV_PLAYERS;++i) {
            CvPlayer& minor=GET_PLAYER((PlayerTypes)i);
            if(!minor.isAlive() || !minor.isMinorCiv() || minor.GetMinorCivAI()->GetTrait()!=MINOR_CIV_TRAIT_MARITIME) continue;
            cap+=minor.GetMinorCivAI()->GetCurrentCapitalFoodBonus(p.GetID());
            other+=minor.GetMinorCivAI()->GetCurrentOtherCityFoodBonus(p.GetID());
        }
    }
    int SiamBonus(int player) {
        Owned* item=held(player,Siam);
        return item && item->aux ? std::max(0,50-GET_PLAYER((PlayerTypes)player).GetPlayerTraits()->GetCityStateBonusModifier()) : 0;
    }
    int SiamCityFood100(const CvCity& city) {
        const CvPlayer& player=GET_PLAYER(city.getOwner());
        int boostedCapital, boostedOther, normalCapital, normalOther;
        {
            ChmCityYields::Exclude includeCards(false);
            if(!SiamBonus(player.GetID())) return 0;
            sumSiam(player,boostedCapital,boostedOther);
        }
        ChmCityYields::Exclude withoutCards;
        sumSiam(player,normalCapital,normalOther);
        return city.isCapital() ? boostedCapital-normalCapital : boostedOther-normalOther;
    }
    static void grantSiam(CvPlayer& p,Owned& c) {
        int c0,o0,c1,o1;sumSiam(p,c0,o0);c.aux=1;sumSiam(p,c1,o1);
        p.ChangeCapitalYieldChange(YIELD_FOOD,c1-c0-(o1-o0));
        p.ChangeCityYieldChange(YIELD_FOOD,o1-o0);
        CvMinorCivAI* best=NULL;
        for(int i=MAX_MAJOR_CIVS;i<MAX_CIV_PLAYERS;++i) {
            CvPlayer& m=GET_PLAYER((PlayerTypes)i);
            if(!m.isAlive() || !m.isMinorCiv() || !GET_TEAM(p.getTeam()).isHasMet(m.getTeam())) continue;
            CvMinorCivAI* ai=m.GetMinorCivAI();
            if(!best || ai->GetEffectiveFriendshipWithMajorTimes100(p.GetID())<best->GetEffectiveFriendshipWithMajorTimes100(p.GetID())) best=ai;
        }
        if(best) best->ChangeFriendshipWithMajor(p.GetID(),40);
    }
    bool MayBuild(const CvCity& c,int building) {
        return !Has(c.getOwner(),Border) || building!=type("BUILDING_GREAT_WALL");
    }
    bool LocalResourceWaived(const CvCity& c,int building) {
        return Has(c.getOwner(),Circus) && building==type("BUILDING_CIRCUS");
    }
    int HillMaintenance(const CvPlot& tile,int who,int cost) {
        return tile.isHills() && Has(who,Alpine) ? 0 : cost;
    }
    static void updateHillUpkeep(CvPlayer& p,int sign) {
        int total=0;
        for(int i=0;i<GC.getMap().numPlots();++i) {
            CvPlot* t=GC.getMap().plotByIndexUnchecked(i);
            if(!t->isHills() || t->isCity() || t->getRouteType()==NO_ROUTE ||
               (t->getOwner()!=p.GetID() && (t->getOwner()!=NO_PLAYER || t->GetPlayerResponsibleForRoute()!=p.GetID())) ||
               !t->MustPayMaintenanceHere(p.GetID())) continue;
            total+=GC.getRouteInfo(t->getRouteType())->GetGoldMaintenance();
        }
        p.GetTreasury()->ChangeBaseImprovementGoldMaintenance(sign*total);
    }
    void Revoke(CvPlayer& p,Owned& c) {
        if(c.card==Wayfinding) {
            GET_TEAM(p.getTeam()).changeCanEmbarkCount(-1);
            GET_TEAM(p.getTeam()).changeEmbarkedAllWaterPassage(-1);
        }
        if(c.card==Alpine) updateHillUpkeep(p,1);
        if(c.card==Siam && c.aux) {
            int oldCap,oldOther,cap,other;sumSiam(p,oldCap,oldOther);c.aux=0;sumSiam(p,cap,other);
            p.ChangeCapitalYieldChange(YIELD_FOOD,cap-oldCap-(other-oldOther));
            p.ChangeCityYieldChange(YIELD_FOOD,other-oldOther);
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
            ChmEffects::BanWonder(p,"BUILDING_GREAT_WALL");
            ChmEffects::QueueType(p,type(p.GetCurrentEra()<=type("ERA_CLASSICAL") ? "UNIT_COMPOSITE_BOWMAN" : "UNIT_CHINESE_CHUKONU"),
                p.GetCurrentEra()<=type("ERA_CLASSICAL") ? type("PROMOTION_SECOND_ATTACK") : -1);
            break;
        case Alpine: updateHillUpkeep(p,-1);break;
        case Pearls: case Bread: case Canal: case Palace: case Dig: case Panzer: case Bolts: c.aux=1;break;
        case Pantheon: c.charges=1;break;
        case Music: for(int i=0;i<3;++i) ChmEffects::QueueClass(p,"UNITCLASS_MUSICIAN");break;
        case Theme: ChmEffects::QueueClass(p,"UNITCLASS_ARTIST");break;
        case Writer: ChmEffects::QueueClass(p,"UNITCLASS_WRITER");break;
        case Silk: ChmEffects::QueueClass(p,"UNITCLASS_CARGO_SHIP");break;
        case Siam: grantSiam(p,c);break;
        case Turtle: c.aux=2;break;
        }
        Refresh(p);p.updateYield();
        if(c.card==Caravan || c.card==Silk || c.card==Bread) p.GetTrade()->UpdateTradeConnectionValues();
        if(c.card==Circus) p.DoUpdateHappiness();
    }
    static bool spawnAt(CvPlayer& p,CvCity& c,UnitTypes type,CvUnit*& unit) {
        CvPlot* where=ChmEffects::FindGrantPlot(p,type,&c);
        if(!where) return false;
        unit=p.initUnit(type,where->getX(),where->getY(),NO_UNITAI,NO_DIRECTION,true);
        if(unit) unit->finishMoves();
        return unit!=NULL;
    }
    void Refresh(CvPlayer& p) {
        CvCity* cap=p.getCapitalCity();if(!cap) return;
        CvCity* port=NULL;CvCity* wet=NULL;bool portsChanged=false;
        int it;
        for(CvCity* city=p.firstCity(&it);city;city=p.nextCity(&it)) {
            if(coast(*city)) {
                if(!port || older(*city,*port)) port=city;
                if(Has(p.GetID(),Harbor) && freeBuilding(*city,p.getCivilizationType()==type("CIVILIZATION_CARTHAGE") ? "BUILDING_SEAPORT" : "BUILDING_HARBOR")) portsChanged=true;
            }
            if(Has(p.GetID(),Canal) && besideWater(*city) && (!wet || older(*city,*wet))) wet=city;
            if(Has(p.GetID(),Caravan) && city->plot()->getTerrainType()==type("TERRAIN_DESERT")) freeBuilding(*city,"BUILDING_CARAVANSARY");
        }
        Owned* harbor=held(p.GetID(),Harbor);
        if(harbor && (portsChanged || harbor->target<0)) {
            harbor->target=0;p.GetCityConnections()->Update();
        }
        Owned* c=held(p.GetID(),Wayfinding);
        if(c && c->aux && port) {
            CvUnit* unit=NULL;
            if(spawnAt(p,*port,(UnitTypes)ChmEffects::CivilizationUnit(p,"UNITCLASS_SETTLER"),unit)) {
                c->aux=0;
                ChmEffects::ReportReward(p,Wayfinding,ChmEffects::RewardUnit,1,unit->getUnitType());
            }
        }
        c=held(p.GetID(),Pearls);if(c && c->aux && port) {c->aux=0;scatter(p,false);}
        c=held(p.GetID(),Bread);if(c && c->aux) {c->aux=0;scatter(p,true);}
        c=held(p.GetID(),Canal);if(c && c->aux && wet) {c->aux=0;wet->changePopulation(2);}
        c=held(p.GetID(),Palace);
        if(c) grantPalace(*cap,*c);
        c=held(p.GetID(),Dig);
        if(c && c->aux && tech(p,"TECH_ARCHAEOLOGY")) {c->aux=0;for(int i=0;i<2;++i) ChmEffects::QueueClass(p,"UNITCLASS_ARCHAEOLOGIST");}
        c=held(p.GetID(),Panzer);
        if(c && c->aux && tech(p,"TECH_COMBINED_ARMS")) {
            c->aux=0;p.changeNumResourceTotal((ResourceTypes)type("RESOURCE_OIL"),2);
            for(int i=0;i<3;++i) ChmEffects::QueueType(p,type("UNIT_GERMAN_PANZER"),-1,15);
        }
        c=held(p.GetID(),Bolts);
        if(c && c->aux && tech(p,"TECH_MACHINERY")) {
            c->aux=0;for(int i=0;i<2;++i) ChmEffects::QueueType(p,type("UNIT_CHINESE_CHUKONU"),type("PROMOTION_RANGE"),15);
        }
        c=held(p.GetID(),Turtle);
        if(c && c->aux && port && tech(p,"TECH_ASTRONOMY")) {
            const int before=c->aux;
            const UnitTypes turtle=(UnitTypes)type("UNIT_KOREAN_TURTLE_SHIP");
            while(c->aux>0) {
                CvUnit* ship=NULL;if(!spawnAt(p,*port,turtle,ship)) break;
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
        if(c.card!=Pantheon || !c.charges || option!=0 || target<0 ||
           !GC.getGame().GetGameReligions()->HasCreatedPantheon(p.GetID())) return false;
        std::vector<BeliefTypes> beliefs=GC.getGame().GetGameReligions()->GetAvailablePantheonBeliefs();
        return std::find(beliefs.begin(),beliefs.end(),(BeliefTypes)target)!=beliefs.end();
    }
    bool Use(CvPlayer& p,Owned& c,int target,int option) {
        if(!CanUse(p,c,target,option)) return false;
        c.charges=0;c.target=target;
        GC.getGame().GetGameReligions()->AddChmPantheon(p.GetID(),(BeliefTypes)target);
        return true;
    }
    int SecondBelief(int player) { Owned* c=held(player,Pantheon);return c && !c->charges ? c->target : -1; }
    void Trained(CvUnit* unit) {
        if(unit && unit->getDomainType()==DOMAIN_LAND && (unit->IsCombatUnit() || unit->IsCanAttackRanged()) && Has(unit->getOwner(),Wayfinding))
            unit->setHasPromotion((PromotionTypes)type("PROMOTION_AMPHIBIOUS"),true);
    }
    bool Stops(const CvUnit& u,const CvPlot& from,const CvPlot& to,bool commit) {
        int owner=to.getOwner();
        if(owner<0 || owner>=MAX_MAJOR_CIVS || u.getOwner()>=MAX_MAJOR_CIVS || u.getDomainType()!=DOMAIN_LAND ||
           from.getOwner()==owner || !GET_TEAM(u.getTeam()).isAtWar(to.getTeam())) return false;
        Owned* c=held(owner,Border);if(!c) return false;
        int turn=GC.getGame().getElapsedGameTurns();
        if(c->lastTurn==turn) {
            for(size_t n=0;n+1<c->usedTargets.size();n+=2)
                if(c->usedTargets[n]==u.getOwner() && c->usedTargets[n+1]==u.GetID()) return false;
        }
        if(commit) {
            if(c->lastTurn!=turn) {c->lastTurn=turn;c->usedTargets.clear();}
            c->usedTargets.push_back(u.getOwner());c->usedTargets.push_back(u.GetID());
        }
        return true;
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
    int RailWork(const CvUnit& u,int build,int rate) {
        return build>=0 && Has(u.getOwner(),Rail) && u.getUnitClassType()==type("UNITCLASS_WORKER") &&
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
