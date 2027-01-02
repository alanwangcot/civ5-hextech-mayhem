#include "CvGameCoreDLLPCH.h"
#include "ChmPoolCiv.h"
#include "../terrain/CHMTerrain.h"
#include "CvCity.h"
#include "CvPlot.h"
#include "CvPlayerAI.h"
#include "CvUnit.h"
#include "CvInfos.h"
#include "CvUnitClasses.h"
#include "CvBuildingClasses.h"
#include "CvCityCitizens.h"
#include "CvCultureClasses.h"
#include "CvMinorCivAI.h"
#include "CvTechClasses.h"

namespace ChmPoolCiv {
    static int type(const char* t) { return GC.getInfoTypeForString(t); }
    static ChmEffects::Owned* held(int player,int card) {
        return player<0 ? NULL : GC.getGame().GetChmEffects().Find(player,card);
    }
    bool Has(int player,int card) { return held(player,card)!=NULL; }
    struct Requirement { int card; const char* civ; };
    const Requirement cards[]={
        {Library,"CIVILIZATION_ASSYRIA"},{Anglers,"CIVILIZATION_JAPAN"},{Vienna,"CIVILIZATION_AUSTRIA"},
        {Brazilwood,"CIVILIZATION_BRAZIL"},{Chateau,"CIVILIZATION_FRANCE"},{Delivery,"CIVILIZATION_GERMANY"},
        {Woods,"CIVILIZATION_IROQUOIS"},{Polder,"CIVILIZATION_NETHERLANDS"},{Fleet,"CIVILIZATION_OTTOMAN"},
        {Feitoria,"CIVILIZATION_PORTUGAL"},{Rivers,"CIVILIZATION_SONGHAI"},{Nobel,"CIVILIZATION_SWEDEN"},
        {Kasbah,"CIVILIZATION_MOROCCO"},{Letters,"CIVILIZATION_SIAM"},{Republic,"CIVILIZATION_VENICE"}
    };
    static const Requirement* required(int card) {
        for(size_t i=0;i<sizeof(cards)/sizeof(cards[0]);++i) if(cards[i].card==card) return &cards[i];
        return NULL;
    }
    bool Implemented(int card) { return required(card)!=NULL; }
    bool Eligible(const CvPlayer& p,int card) {
        const Requirement* r=required(card);
        if(!r || p.getCivilizationType()!=type(r->civ)) return false;
        if(card!=Fleet && card!=Anglers) return true;
        int iter;
        for(const CvCity* c=p.firstCity(&iter);c;c=p.nextCity(&iter))
            if(c->isCoastal(GC.getMIN_WATER_SIZE_FOR_OCEAN())) return true;
        return false;
    }
    static bool tech(int player,const char* key) {
        return GET_TEAM(GET_PLAYER((PlayerTypes)player).getTeam()).GetTeamTechs()->HasTech((TechTypes)type(key));
    }
    int PlotYield(const CvPlot& plot,int player,int feature,int improvement,int yield) {
        if(player<0) return 0;
        int n=0;
        if(Has(player,Woods) && improvement!=NO_IMPROVEMENT && (yield==YIELD_PRODUCTION || yield==YIELD_GOLD) && (feature==type("FEATURE_FOREST") || feature==type("FEATURE_JUNGLE"))) ++n;
        if(improvement==NO_IMPROVEMENT) return n;
        if(Has(player,Brazilwood) && improvement==type("IMPROVEMENT_BRAZILWOOD_CAMP")) {
            if(yield==YIELD_CULTURE || yield==YIELD_FOOD || yield==YIELD_GOLD) ++n;
        }
        if(Has(player,Chateau) && improvement==type("IMPROVEMENT_CHATEAU")) {
            if(yield==YIELD_FOOD || yield==YIELD_PRODUCTION) ++n;
            if(yield==YIELD_GOLD) n+=2+(tech(player,"TECH_FLIGHT")?2:0);
            if(yield==YIELD_CULTURE) n+=tech(player,"TECH_ACOUSTICS")+tech(player,"TECH_FLIGHT");
        }
        if(Has(player,Anglers) && improvement==type("IMPROVEMENT_FISHING_BOATS") && yield==YIELD_CULTURE) ++n;
        if(Has(player,Polder) && improvement==type("IMPROVEMENT_POLDER") && yield==YIELD_FOOD) ++n;
        if(Has(player,Kasbah)) {
            if(improvement==type("IMPROVEMENT_FARM") && plot.getTerrainType()==type("TERRAIN_DESERT") && yield==YIELD_FOOD) ++n;
            if(improvement==type("IMPROVEMENT_KASBAH")) {
                if(yield==YIELD_FOOD) n+=1+tech(player,"TECH_FERTILIZER");
                if(yield==YIELD_GOLD) n+=1+(tech(player,"TECH_ECONOMICS")?2:0);
                if(yield==YIELD_PRODUCTION || yield==YIELD_CULTURE) ++n;
            }
        }
        return n;
    }
    static bool riverBonus(const CvCity& city) {
        return Has(city.getOwner(),Rivers) && ChmTerrain::RiverCity(city);
    }
    int CityYield(const CvCity& city,int yield) {
        const int player=city.getOwner();
        int n=0;
        if(yield==YIELD_FOOD && riverBonus(city)) n+=2;
        if(Has(player,Vienna) && (yield==YIELD_SCIENCE || yield==YIELD_CULTURE)
            && city.GetCityBuildings()->GetNumBuilding((BuildingTypes)type("BUILDING_COFFEE_HOUSE")))
            n+=city.GetCityCitizens()->GetTotalSpecialistCount()*(yield==YIELD_SCIENCE ? 2:1);
        if(Has(player,Kasbah) && (yield==YIELD_FOOD || yield==YIELD_GOLD || yield==YIELD_CULTURE))
            n+=2*city.GetCityCitizens()->GetSpecialistCount((SpecialistTypes)type("SPECIALIST_MERCHANT"));
        return n;
    }
    static void stockLibrary(CvCity& city,ChmEffects::Owned& item) {
        BuildingTypes library=(BuildingTypes)type("BUILDING_ROYAL_LIBRARY");
        if(!city.GetCityBuildings()->GetNumBuilding(library) || item.aux>=4) return;
        int key=city.plot()->GetPlotIndex(), stamp=city.getGameTurnFounded()+1;
        if(item.cityCredits[key]==stamp) return;
        item.cityCredits[key]=stamp;
        BuildingClassTypes cls=(BuildingClassTypes)GC.getBuildingInfo(library)->GetBuildingClassType();
        if(city.GetCityBuildings()->GetBuildingGreatWork(cls,0)>=0) return;
        // These stock literary manuscripts have no Great Writer attached. Normal writers keep their works.
        static const char* manuscripts[]={"GREAT_WORK_GILGAMESH","GREAT_WORK_HAMMURABI","GREAT_WORK_LINEAR_B",
            "GREAT_WORK_ROSETTA","GREAT_WORK_DEAD_SEA","GREAT_WORK_PAPYRUS_ANI","GREAT_WORK_NAG_HAMMADI",
            "GREAT_WORK_MAWANGDUI","GREAT_WORK_RUNESTONE","GREAT_WORK_BAKHSHALI","GREAT_WORK_CODEX_PEREZ",
            "GREAT_WORK_JUSHICHIJO_KEMPO","GREAT_WORK_KELLS","GREAT_WORK_CODEX_BORGIA","GREAT_WORK_KEDUKAN_BUKRIT"};
        CvGameCulture* culture=GC.getGame().GetGameCulture();
        const int count=sizeof(manuscripts)/sizeof(manuscripts[0]);
        std::set<int> existing;
        for(int i=0;i<culture->GetNumGreatWorks();++i) existing.insert(culture->GetGreatWorkType(i));
        int choice=0;
        while(choice<count && existing.count(type(manuscripts[choice]))) ++choice;
        if(choice==count) choice=culture->GetNumGreatWorks()%count;
        GreatWorkType work=(GreatWorkType)type(manuscripts[choice]);
        int index=culture->CreateGreatWork(work,CultureHelpers::GetGreatWorkClass(work),city.getOwner(),
            GET_PLAYER(city.getOwner()).GetCurrentEra(),CvString());
        city.GetCityBuildings()->SetBuildingGreatWork(cls,0,index);
        ++item.aux;
        city.updateYield();
    }
    void Building(CvCity& city,int building) {
        if(building!=type("BUILDING_ROYAL_LIBRARY")) return;
        ChmEffects::Owned* item=held(city.getOwner(),Library);
        if(item) stockLibrary(city,*item);
    }
    bool Purchase(CvUnit& unit) {
        if(!Has(unit.getOwner(),Delivery)) return false;
        unit.setHasPromotion((PromotionTypes)type("PROMOTION_CHM_BLITZ_DELIVERY"),true);
        unit.setMoves(unit.maxMoves());return true;
    }
    int TrainingCost(const CvCity& city,int unit,int cost) {
        return Has(city.getOwner(),Anglers) && unit==type("UNIT_WORKBOAT") ? (cost+1)/2:cost;
    }
    int PuppetPrice(const CvCity& c,int gold) {
        return gold>0 && c.IsPuppet() && Has(c.getOwner(),Republic) ? (gold+1)/2:gold;
    }
    bool MerchantFounder(const CvUnit& u) {
        return Has(u.getOwner(),Republic) && u.getUnitType()==type("UNIT_VENETIAN_MERCHANT");
    }
    void Puppet(CvPlayer& player,CvCity& c) {
        ChmEffects::Owned& item=*held(player.GetID(),Republic);
        c.DoCreatePuppet();
        for(int k=0;k<GC.getNumMinorCivInfos();++k) {
            if(std::find(item.usedTargets.begin(),item.usedTargets.end(),k)!=item.usedTargets.end()) continue;
            bool used=false;
            for(int i=MAX_MAJOR_CIVS;i<MAX_CIV_PLAYERS;++i) {
                CvPlayer& minor=GET_PLAYER((PlayerTypes)i);
                if(minor.isEverAlive() && minor.isMinorCiv() && minor.GetMinorCivAI()->GetMinorCivType()==k) {used=true;break;}
            }
            if(used) continue;
            CvMinorCivInfo* info=GC.getMinorCivInfo((MinorCivTypes)k);
            if(!info || !info->getNumCityNames()) continue;
            CvString key=info->getCityNames(0);
            for(int i=0;i<MAX_CIV_PLAYERS && !used;++i) {
                int it;const CvPlayer& p=GET_PLAYER((PlayerTypes)i);
                for(const CvCity* city=p.firstCity(&it);city;city=p.nextCity(&it))
                    if(key==city->getNameKey()) {used=true;break;}
            }
            if(!used) {c.setName(key.c_str());item.usedTargets.push_back(k);return;}
        }
    }
    bool EarlierBuild(const CvPlayer& p,int build) {
        int who=p.GetID();
        if(Has(who,Polder) && build==type("BUILD_POLDER")) return true;
        if((Has(who,Chateau) && build==type("BUILD_CHATEAU")) || (Has(who,Kasbah) && build==type("BUILD_KASBAH")))
            return tech(who,"TECH_CIVIL_SERVICE");
        return Has(who,Feitoria) && build==type("BUILD_FEITORIA") && tech(who,"TECH_COMPASS");
    }
    bool LuxurySite(const CvPlot& plot,int who,int build) {
        if(!Has(who,Feitoria) || build!=type("BUILD_FEITORIA") || plot.isCity() || plot.isMountain() || plot.isImpassable()) return false;
        if(plot.getFeatureType()!=NO_FEATURE && GC.getFeatureInfo(plot.getFeatureType())->isNoImprovement()) return false;
        const ResourceTypes r=plot.getResourceType(GET_PLAYER((PlayerTypes)who).getTeam());
        return r!=NO_RESOURCE && GC.getResourceInfo(r)->getResourceUsage()==RESOURCEUSAGE_LUXURY;
    }
    bool BoatStation(const CvUnit& u,int build) {
        return u.getUnitType()==type("UNIT_WORKBOAT") && build==type("BUILD_FEITORIA");
    }
    int WorkRate(const CvUnit& u,int build,int rate) {
        return Has(u.getOwner(),Polder) && build==type("BUILD_POLDER") ? rate*3/2:rate;
    }
    int CaptureChance(const CvUnit& u,int chance) {
        return chance>0 && u.getDomainType()==DOMAIN_SEA && !u.IsCanAttackRanged() && Has(u.getOwner(),Fleet) ? 100:chance;
    }
    int RiverProduction(const CvCity& c) { return riverBonus(c) ? 5:0; }
    int FriendshipModifier(const CvPlayer& p,int percent) { return Has(p.GetID(),Nobel) ? 2*percent:percent; }
    int FriendshipCount(const CvPlayer& p,int friends) { return Has(p.GetID(),Nobel) ? std::min(4,friends):friends; }
    void AfterRevoke(CvPlayer& p,int card) {
        if(!Implemented(card)) return;
        if(card==Feitoria) p.UpdateResourcesSiphoned();
        if(card==Nobel) p.recomputeGreatPeopleModifiers();
        GC.getMap().updateYield();
    }
    void Pick(CvPlayer& p,ChmEffects::Owned& item) {
        if(item.card==Nobel) p.recomputeGreatPeopleModifiers();
        if(item.card==Anglers) ChmEffects::QueueClass(p,"UNITCLASS_WORKBOAT");
        if(item.card==Library) {
            int i;for(CvCity* c=p.firstCity(&i);c;c=p.nextCity(&i)) stockLibrary(*c,item);
        }
        GC.getMap().updateYield(); p.updateYield();
    }
}
