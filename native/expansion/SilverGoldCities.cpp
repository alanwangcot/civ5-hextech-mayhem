#include "CvGameCoreDLLPCH.h"
#include "SilverGoldInternal.h"
#include "../heritage/CHMHeritage.h"
#include "../terrain/CHMTerrain.h"
#include "CvCityCitizens.h"
#include "CvCultureClasses.h"
#include "CvTypes.h"
#include "CvTradeClasses.h"
#include "CvPolicyClasses.h"
#include "CvDiplomacyAI.h"
#include "CvMinorCivAI.h"
#include "CvImprovementClasses.h"
#include <set>

namespace ChmSilverGold {
    static int guildJobs(const CvCity& c) {
        const char* guilds[]={"BUILDING_ARTISTS_GUILD","BUILDING_WRITERS_GUILD","BUILDING_MUSICIANS_GUILD"};
        int n=0;for(int i=0;i<3;++i) n+=c.GetCityCitizens()->GetNumSpecialistsInBuilding((BuildingTypes)type(guilds[i]));
        return n;
    }
    int artifacts(const CvCity& c) {
        int n=0;
        const BuildingClassTypes cls=(BuildingClassTypes)type("BUILDINGCLASS_MUSEUM");
        if(!hasBuilding(c,"BUILDINGCLASS_MUSEUM")) return 0;
        for(int i=0;i<2;++i) {int work=c.GetCityBuildings()->GetBuildingGreatWork(cls,i);
            if(work>=0 && GC.getGame().GetGameCulture()->GetGreatWorkClass(work)==type("GREAT_WORK_ARTIFACT")) ++n;}
        return n;
    }
    static bool connected(CvPlayer& p,const CvCity& c) {
        return !c.isCapital() && p.getCapitalCity() && p.IsCityConnectedToCity(p.getCapitalCity(),p.getCity(c.GetID()),NO_ROUTE,true);
    }
    static int tradeYield(const CvCity& c,int y,bool tourism) {
        int id=c.getOwner(),total=0;
        if(!held(id,Winds) && !held(id,Pilgrims) && !held(id,Business)) return 0;
        CvGameTrade* trade=GC.getGame().GetGameTrade();
        for(size_t i=0;i<trade->m_aTradeConnections.size();++i) {
            const TradeConnection& r=trade->m_aTradeConnections[i];
            if(r.m_eOriginOwner==NO_PLAYER) continue;
            bool origin=r.m_eOriginOwner==id && r.m_iOriginX==c.getX() && r.m_iOriginY==c.getY();
            if(origin && r.m_eDestOwner==id && !tourism) {
                if(y==YIELD_GOLD && r.m_eDomain==DOMAIN_SEA && held(id,Winds)) ++total;
                if(held(id,Pilgrims) && (y==YIELD_FAITH || y==YIELD_GOLD || y==YIELD_CULTURE)) {
                    ReligionTypes rel=c.GetCityReligions()->GetReligiousMajority();
                    CvPlot* tile=GC.getMap().plot(r.m_iDestX,r.m_iDestY);
                    CvCity* to=tile ? tile->getPlotCity():NULL;
                    if(to && rel>RELIGION_PANTHEON) {
                        int routes=0;
                        if(GC.getGame().GetGameReligions()->GetAdjacentCityReligiousPressure(rel,GET_PLAYER(c.getOwner()).getCity(c.GetID()),to,routes,false)>0) total+=2;
                    }
                }
            }
            if(held(id,Business) && r.m_eOriginOwner!=id && r.m_eDestOwner==id && r.m_iDestX==c.getX() && r.m_iDestY==c.getY()) {
                if(tourism || y==YIELD_SCIENCE || y==YIELD_CULTURE) total+=2;
                else if(y==YIELD_GOLD) total+=3;
            }
        }
        return total;
    }
    int DomesticPressure(CvCity* from,CvCity* to,int religion,int routes,int base) {
        if(!from || !to || base<=0 || from->getOwner()!=to->getOwner() || !held(from->getOwner(),Pilgrims) ||
           from->GetCityReligions()->GetReligiousMajority()!=religion) return base;
        CvGameTrade* trade=GC.getGame().GetGameTrade();
        for(size_t i=0;i<trade->m_aTradeConnections.size();++i) {
            const TradeConnection& r=trade->m_aTradeConnections[i];
            if(r.m_eOriginOwner==from->getOwner() && r.m_eDestOwner==to->getOwner() &&
               r.m_iOriginX==from->getX() && r.m_iOriginY==from->getY() && r.m_iDestX==to->getX() && r.m_iDestY==to->getY()) return 2*base;
        }
        return base;
    }
    int TradeRange(const CvPlayer& p,int domain,int base) {return domain==DOMAIN_SEA && held(p.GetID(),Winds)?5*base/4:base;}
    int Tourism(const CvCity& c) {
        int total=tradeYield(c,-1,true);
        if(held(c.getOwner(),Theater) && hasBuilding(c,"BUILDINGCLASS_AMPHITHEATER")) total+=3;
        if(held(c.getOwner(),Museum)) total+=2*artifacts(c);
        return total;
    }
    int LocalHappiness(const CvCity& c) {
        int id=c.getOwner(),result=0;
        if(held(id,Arena) && hasBuilding(c,"BUILDINGCLASS_COLOSSEUM")) ++result;
        if(held(id,Garrison) && c.GetGarrisonedUnit() && landArmy(*c.GetGarrisonedUnit())) ++result;
        if(held(id,Guilds)) result+=guildJobs(c);
        return result;
    }
    int EmpireHappiness(const CvPlayer& p) {
        const int id=p.GetID();
        bool lake=held(id,Lake)!=NULL,museum=held(id,Museum)!=NULL;
        int result=0,it;
        if(lake || museum) for(const CvCity* c=p.firstCity(&it);c;c=p.nextCity(&it)) {
            if(lake && adjacent(*c,NO_TERRAIN,NO_FEATURE,true)) ++result;
            if(museum && artifacts(*c)==2) result+=2;
        }
        const CvCity* cap=p.getCapitalCity();
        if(cap && held(id,Spice) && (cap->IsHasResourceLocal((ResourceTypes)type("RESOURCE_SPICES"),false) ||
                                    cap->IsHasResourceLocal((ResourceTypes)type("RESOURCE_SUGAR"),false))) ++result;
        return result;
    }
    // Both capitals share a qualifying pair once, even if both own the card.
    static bool paysFriend(int holder,int friendID) {
        CvPlayer& p=GET_PLAYER((PlayerTypes)holder);
        if(!p.isAlive() || !held(holder,Neighbors)) return false;
        int slots=2;
        for(int i=0;i<MAX_MAJOR_CIVS && slots;++i) {
            if(i==holder || !GET_PLAYER((PlayerTypes)i).isAlive() || !p.GetDiplomacyAI()->IsDoFAccepted((PlayerTypes)i)) continue;
            if(i==friendID) return true;
            --slots;
        }
        return false;
    }
    int PalaceYield(const CvCity& c,int y) {
        const int id=c.getOwner();
        CvPlayer& p=GET_PLAYER(c.getOwner());
        int out=0;
        if(y==YIELD_CULTURE && held(id,Notes) && hasBuilding(c,"BUILDINGCLASS_MONUMENT")) ++out;
        if(y==YIELD_CULTURE && held(id,Arena) && p.GetExcessHappiness()>0) ++out;
        if(y==YIELD_GOLD) {
            if(held(id,Writing) && !c.GetCityBuildings()->GetNumGreatWorks(CvTypes::getGREAT_WORK_SLOT_LITERATURE())) out+=2;
            for(int i=0;i<MAX_MAJOR_CIVS;++i)
                if(i!=id && (paysFriend(id,i) || paysFriend(i,id))) out+=2;
        }
        if(y==YIELD_PRODUCTION && held(id,Roads)) {
            int it,n=0;
            for(CvCity* s=p.firstCity(&it);s;s=p.nextCity(&it)) if(connected(p,*s)) ++n;
            out+=n/2;
        }
        return out;
    }
    int CityYield(const CvCity& c,int y) {
        int id=c.getOwner(),out=tradeYield(c,y,false);
        CvPlayer& p=GET_PLAYER(c.getOwner());
        if(y==YIELD_FOOD && held(id,Lake) && adjacent(c,NO_TERRAIN,NO_FEATURE,true)) out+=2;
        if(held(id,Shrine) && y==YIELD_GOLD && hasBuilding(c,"BUILDINGCLASS_SHRINE")) out+=2;
        if(held(id,Granary) && (y==YIELD_FAITH || y==YIELD_FOOD) && hasBuilding(c,"BUILDINGCLASS_GRANARY") && c.GetCityReligions()->GetReligiousMajority()>RELIGION_PANTHEON) ++out;
        if(held(id,Writing) && y==YIELD_GOLD) {
            int works=c.GetCityBuildings()->GetNumGreatWorks(CvTypes::getGREAT_WORK_SLOT_LITERATURE());
            out+=5*works;
        }
        Owned* first=held(id,Theater);
        if(first && y==YIELD_CULTURE && first->target==c.GetID() && hasBuilding(c,"BUILDINGCLASS_AMPHITHEATER")) out+=3;
        if(held(id,Notes) && y==YIELD_SCIENCE && hasBuilding(c,"BUILDINGCLASS_MONUMENT")) ++out;
        if(held(id,Concerts) && y==YIELD_CULTURE) {
            if(hasBuilding(c,"BUILDINGCLASS_MUSICIANS_GUILD")) out+=2;
            out+=2*(c.GetCityBuildings()->GetNumGreatWorks(CvTypes::getGREAT_WORK_SLOT_MUSIC())+
                    c.GetCityCitizens()->GetSpecialistCount((SpecialistTypes)type("SPECIALIST_MUSICIAN")));
        }
        if(held(id,Lighthouse) && y==YIELD_SCIENCE && hasBuilding(c,"BUILDINGCLASS_LIGHTHOUSE")) ++out;
        if(held(id,Markets) && (y==YIELD_FOOD || y==YIELD_GOLD) && c.isCoastal(GC.getMIN_WATER_SIZE_FOR_OCEAN()) && hasBuilding(c,"BUILDINGCLASS_MARKET")) ++out;
        if(held(id,Seats) && y==YIELD_SCIENCE && hasBuilding(c,"BUILDINGCLASS_LIBRARY")) {
            for(int i=0;i<GC.getNumSpecialistInfos();++i) if(c.GetCityCitizens()->GetSpecialistCount((SpecialistTypes)i)>0) {out+=2;break;}
        }
        if(y==YIELD_FOOD && held(id,Roads) && connected(p,c)) ++out;
        if(held(id,Faiths) && (y==YIELD_FAITH || y==YIELD_CULTURE) && c.GetCityReligions()->GetNumReligionsWithFollowers()>=2) out+=(y==YIELD_FAITH?2:1);
        if(held(id,Temples) && y==YIELD_SCIENCE && hasBuilding(c,"BUILDINGCLASS_TEMPLE")) {
            ReligionTypes rel=c.GetCityReligions()->GetReligiousMajority();
            if(rel>RELIGION_PANTHEON) out+=std::min(6,c.GetCityReligions()->GetNumFollowers(rel)/2);
        }
        if(held(id,Guilds) && (y==YIELD_FOOD || y==YIELD_CULTURE)) out+=2*guildJobs(c);
        if(held(id,Garrison) && y==YIELD_CULTURE && c.GetGarrisonedUnit() && landArmy(*c.GetGarrisonedUnit()) &&
            (p.GetPlayerPolicies()->HasPolicy((PolicyTypes)type("POLICY_OLIGARCHY")) || p.GetPlayerPolicies()->HasPolicy((PolicyTypes)type("POLICY_MILITARY_CASTE")))) out+=2;
        if(held(id,Workshop) && (y==YIELD_GOLD || y==YIELD_PRODUCTION)) out+=(y==YIELD_GOLD?3:1)*c.GetCityCitizens()->GetSpecialistCount((SpecialistTypes)type("SPECIALIST_ENGINEER"));
        if(held(id,Jungle) && (y==YIELD_FOOD || y==YIELD_PRODUCTION) && hasBuilding(c,"BUILDINGCLASS_UNIVERSITY")) {
            int n=0;
            for(int i=0;i<NUM_CITY_PLOTS;++i) {CvPlot* pl=plotCity(c.getX(),c.getY(),i);
                if(pl && pl->getFeatureType()==type("FEATURE_JUNGLE") && c.GetCityCitizens()->IsWorkingPlot(pl)) ++n;}
            out+=n/2;
        }
        return out;
    }
    int CenterYield(const CvCity& c,int y) {
        const int id=c.getOwner();int out=0;
        if(held(id,Scouts) && y==YIELD_PRODUCTION && adjacent(c,NO_TERRAIN,type("FEATURE_FOREST"),false,true)>=2) out+=2;
        Owned* polar=held(id,Polar);
        if(polar && y==YIELD_SCIENCE) {
            int eras=std::max(0,(int)GET_PLAYER(c.getOwner()).GetCurrentEra()-polar->aux);
            if(adjacent(c,type("TERRAIN_SNOW"),NO_FEATURE)) out+=3+2*eras;
            if(adjacent(c,type("TERRAIN_TUNDRA"),NO_FEATURE)) out+=1+eras;
        }
        return out;
    }
    static void examination(CvPlayer& p) {
        CvCity* a=NULL;CvCity* b=NULL;int it;
        for(CvCity* c=p.firstCity(&it);c;c=p.nextCity(&it)) {
            if(!a || c->getPopulation()<a->getPopulation() || (c->getPopulation()==a->getPopulation() && c->GetID()<a->GetID())) {b=a;a=c;}
            else if(!b || c->getPopulation()<b->getPopulation() || (c->getPopulation()==b->getPopulation() && c->GetID()<b->GetID())) b=c;
        }
        const int award=ChmEffects::SpeedAmount(10);
        if(a) {grantProduction(*a,award);a->changeFood(award);}
        if(b) {grantProduction(*b,award);b->changeFood(award);}
    }
    void Policy(CvPlayer& p) {if(held(p.GetID(),Exams)) examination(p);}
    int WorkshopSlots(const CvCity& city,int b) {
        return held(city.getOwner(),Workshop) && GC.getBuildingInfo((BuildingTypes)b)->GetBuildingClassType()==type("BUILDINGCLASS_WORKSHOP") ? 1:0;
    }
    bool MaintenanceFree(const CvUnit& u) {return landArmy(u) && u.IsGarrisoned() && held(u.getOwner(),Garrison);}
    static int replacement(int cls,const CvPlayer& p) {
        if(cls==type("BUILDINGCLASS_WATERMILL") && held(p.GetID(),Gardens)) return type("BUILDING_FLOATING_GARDENS");
        if(cls==type("BUILDINGCLASS_MARKET") && held(p.GetID(),Bazaar)) return type("BUILDING_BAZAAR");
        const int base=p.getCivilizationInfo().getCivilizationBuildings(cls);
        const int result=ChmHeritage::ReplaceBuilding(p,base);
        return result==base ? NO_BUILDING:result;
    }
    bool IsBorrowed(const CvPlayer& p,int b) {return b!=NO_BUILDING && replacement(GC.getBuildingInfo((BuildingTypes)b)->GetBuildingClassType(),p)==b;}
    int ReplacedBuilding(const CvCity& c,int b) {
        if(b==NO_BUILDING) return b;
        int r=replacement(GC.getBuildingInfo((BuildingTypes)b)->GetBuildingClassType(),GET_PLAYER(c.getOwner()));
        return r==NO_BUILDING?b:r;
    }
    static bool floatingGardensSite(const CvCity& c) {
        return ChmTerrain::RiverCity(c) || adjacent(c,NO_TERRAIN,type("FEATURE_OASIS"),true);
    }
    bool CanConstruct(const CvCity& c,int b,bool continuing) {
        if(b==NO_BUILDING) return true;
        int r=ReplacedBuilding(c,b);
        if(r==type("BUILDING_FLOATING_GARDENS") && held(c.getOwner(),Gardens) && !floatingGardensSite(c)) return false;
        return r==b || (continuing && !c.GetCityBuildings()->GetNumBuilding((BuildingTypes)r));
    }
    bool IgnoresFreshWater(const CvCity& c,int b) {return b==type("BUILDING_FLOATING_GARDENS") && held(c.getOwner(),Gardens) && floatingGardensSite(c);}
    bool BuildingPrerequisite(const CvCity& c,int b) {
        int r=ReplacedBuilding(c,b);return r!=b && c.GetCityBuildings()->GetNumBuilding((BuildingTypes)r)>0;
    }
    static void convert(CvCity& c,int newType,const char* cls) {
        const int cl=type(cls);
        CvCityBuildings* buildings=c.GetCityBuildings();
        BuildingTypes original=(BuildingTypes)GET_PLAYER(c.getOwner()).getCivilizationInfo().getCivilizationBuildings(cl);
        if(original==newType || original==NO_BUILDING || !buildings->GetNumBuilding(original)) return;
        bool real=buildings->GetNumRealBuilding(original)>0;
        buildings->SetNumRealBuilding(original,0);buildings->SetNumFreeBuilding(original,0);
        if(!buildings->GetNumBuilding((BuildingTypes)newType)) {
            if(real) buildings->SetNumRealBuilding((BuildingTypes)newType,1);else buildings->SetNumFreeBuilding((BuildingTypes)newType,1);
        }
    }
    void cityGrant(CvPlayer& p,Owned& c) {
        if(c.card==Exams && c.charges>0) {c.charges=0;examination(p);return;}
        if(c.card==Quarry && !c.aux) {
            for(int i=0;i<GC.getMap().numPlots() && !c.aux;++i) {
                CvPlot* pl=GC.getMap().plotByIndexUnchecked(i);
                if(pl->getOwner()==p.GetID() && pl->getImprovementType()==type("IMPROVEMENT_QUARRY") && !pl->IsImprovementPillaged())
                    Improved(*pl);
            }
        }
        if(c.card!=Shrine && c.card!=Theater && c.card!=Polar && c.card!=Gardens && c.card!=Bazaar) return;
        if((c.card==Shrine && c.aux) || (c.card==Theater && c.target>=0) || (c.card==Polar && c.target>=0)) return;
        int it;CvCity* chosen=NULL;
        for(CvCity* city=p.firstCity(&it);city;city=p.nextCity(&it)) {
            if(c.card==Gardens) convert(*city,type("BUILDING_FLOATING_GARDENS"),"BUILDINGCLASS_WATERMILL");
            if(c.card==Bazaar) convert(*city,type("BUILDING_BAZAAR"),"BUILDINGCLASS_MARKET");
            if((c.card==Shrine && hasBuilding(*city,"BUILDINGCLASS_SHRINE")) ||
               (c.card==Theater && hasBuilding(*city,"BUILDINGCLASS_AMPHITHEATER")) ||
               (c.card==Polar && adjacent(*city,type("TERRAIN_SNOW"),NO_FEATURE))) {
                if(!chosen || city->getGameTurnAcquired()<chosen->getGameTurnAcquired() ||
                   (city->getGameTurnAcquired()==chosen->getGameTurnAcquired() && city->GetID()<chosen->GetID())) chosen=city;
            }
        }
        if(!chosen) return;
        if(c.card==Shrine) {c.aux=1;p.GetTreasury()->ChangeGold(ChmEffects::SpeedAmount(12));}
        if(c.card==Theater) c.target=chosen->GetID();
        if(c.card==Polar) {
            c.target=chosen->GetID();
            if(hasBuilding(*chosen,"BUILDINGCLASS_LIBRARY")) {
                TechTypes current=p.GetPlayerTechs()->GetCurrentResearch();
                const int award=ChmEffects::SpeedAmount(30);
                if(current==NO_TECH) p.changeOverflowResearch(award);else GET_TEAM(p.getTeam()).GetTeamTechs()->ChangeResearchProgress(current,award,p.GetID());
            } else {
                BuildingTypes lib=(BuildingTypes)p.getCivilizationInfo().getCivilizationBuildings(type("BUILDINGCLASS_LIBRARY"));
                if(lib!=NO_BUILDING) chosen->GetCityBuildings()->SetNumFreeBuilding(lib,1);
            }
        }
    }
    void BuildingChanged(CvCity& city,int building) {
        const int cls=GC.getBuildingInfo((BuildingTypes)building)->GetBuildingClassType();
        if(cls==type("BUILDINGCLASS_SHRINE") || cls==type("BUILDINGCLASS_AMPHITHEATER")) {
            Owned* c=held(city.getOwner(),cls==type("BUILDINGCLASS_SHRINE") ? Shrine:Theater);
            if(c) cityGrant(GET_PLAYER(city.getOwner()),*c);
        }
    }
    void turnCities(CvPlayer& p) {
        Owned* c=held(p.GetID(),Visitor);if(!c || c->lastTurn==GC.getGame().getGameTurn()) return;
        c->lastTurn=GC.getGame().getGameTurn();
        std::set<int> partners;CvGameTrade* trade=GC.getGame().GetGameTrade();
        for(size_t i=0;i<trade->m_aTradeConnections.size();++i) {
            const TradeConnection& r=trade->m_aTradeConnections[i];
            if(r.m_eOriginOwner==p.GetID() && r.m_eDestOwner!=NO_PLAYER && GET_PLAYER(r.m_eDestOwner).isMinorCiv()) partners.insert(r.m_eDestOwner);
        }
        for(std::set<int>::iterator it=partners.begin();it!=partners.end();++it)
            GET_PLAYER((PlayerTypes)*it).GetMinorCivAI()->ChangeFriendshipWithMajor(p.GetID(),1);
    }
}

