#include "CvGameCoreDLLPCH.h"
#include "CHMEconomy.h"
#include "../effects/CHMCities.h"
#include "../units/CHMUnits.h"
#include "CvGame.h"
#include "CvCity.h"
#include "CvPlayerAI.h"
#include "CvGameQueries.h"
#include "CvInternalGameCoreUtils.h"
#include "CvTreasury.h"
#include "CvTechClasses.h"
#include "CvMinorCivAI.h"
#include "CvDiplomacyAI.h"
#include "CvTradeClasses.h"
#include "CvUnit.h"
#include "CvBuildingClasses.h"
#include <algorithm>

namespace ChmEconomy {
using ChmEffects::Owned;
static Owned* owned(int owner,int card) { return GC.getGame().GetChmEffects().Find(owner,card); }
static int value(const Owned& item,const char* name) { return ChmEffects::Value(item.card,name,item.stage); }
static int now() { return GC.getGame().getElapsedGameTurns(); }
static bool friends(CvPlayer& player,int other) {
    return other >= 0 && other < MAX_MAJOR_CIVS && other != player.GetID() &&
        GET_PLAYER((PlayerTypes)other).isAlive() && player.GetDiplomacyAI()->IsDoFAccepted((PlayerTypes)other);
}
bool Implemented(int card) {
    switch(card) {
    case 1: case 17: case 19: case 20: case 22: case 44: case 46: case 50:
    case 49: case 59: case 71: case 77: case 78: case 79: case 80: case 86: return true;
    default: return false;
    }
}
void Pick(CvPlayer& player,Owned& item) {
    switch(item.card) {
    case 1: case 17: item.charges=value(item,"Purchases");break;
    case 19: player.GetTreasury()->ChangeGold(value(item,"Gold"));item.charges=value(item,"Kills");break;
    case 20: case 50: case 78: item.charges=1;break;
    case 22: item.charges=value(item,"Gold");break;
    case 46:
        item.aux=1; // New trade grants already use a city as their origin.
        ChmEffects::QueueClass(player,"UNITCLASS_CARAVAN");
        break;
    case 49: case 79:
        item.charges=item.card==49 ? 0 : value(item,"Kills");
        item.aux=value(item,item.card==49?"Units":"Infantry");
        ResolveHunters(player);
        break;
    case 59: item.charges=value(item,"Upgrades");break;
    case 71: player.GetTreasury()->ChangeGold(value(item,"Gold"));item.charges=1;break;
    case 77: item.charges=value(item,"Cities");break;
    case 80: item.charges=value(item,"CityStates");break;
    case 86: player.GetTreasury()->ChangeGold(value(item,"Gold"));break;
    }
}
int PlotPrice(int owner,int base,const CvCity* city) {
    if(city && ChmCities::FoundingDiscount(*city)) base-=base*value(*owned(owner,38),"DiscountPercent")/100;
    Owned* item=owned(owner,1);
    return item && item->charges>0 ? base-base*value(*item,"DiscountPercent")/100 : base;
}
void BoughtPlot(int owner) {
    Owned* item=owned(owner,1);
    if(item && item->charges>0) --item->charges;
}
int UpgradePrice(const CvUnit& unit,int base,bool commit) {
    Owned* veteran=owned(unit.getOwner(),44);
    if(veteran) base-=base*value(*veteran,"DiscountPercent")/100;
    Owned* free=owned(unit.getOwner(),59);
    if(free && free->charges>0 && (unit.IsCombatUnit() || unit.IsCanAttackRanged())) {
        if(commit) --free->charges;
        return 0;
    }
    Owned* credit=owned(unit.getOwner(),22);
    if(credit) {
        int spent=std::min(base,credit->charges);
        if(commit) credit->charges-=spent;
        base-=spent;
    }
    return base;
}
void Trained(CvUnit* unit) {
    if(!unit || unit->getDomainType()!=DOMAIN_LAND || !(unit->IsCombatUnit() || unit->IsCanAttackRanged())) return;
    ChmUnits::OnTrained(*unit);
    Owned* glass=owned(unit->getOwner(),54);
    if(glass && glass->charges>0 && unit->getUnitInfo().GetRangedCombat()>0 && unit->getUnitInfo().GetNukeDamageLevel()<0) {
        glass->usedTargets.push_back(unit->GetID());
        --glass->charges;
        unit->setHasPromotion((PromotionTypes)GC.getInfoTypeForString("PROMOTION_CHM_GLASS_CANNON"),true);
    }
    Owned* item=owned(unit->getOwner(),44);
    if(item) unit->changeExperience(value(*item,"Experience"));
}
void GoldPurchase(CvCity& city,int price) {
    if(price<=0) return;
    Owned* rebate=owned(city.getOwner(),17);
    if(rebate && rebate->charges>0) {
        GET_PLAYER(city.getOwner()).GetTreasury()->ChangeGold(std::min(value(*rebate,"MaxRefund"),price*value(*rebate,"RefundPercent")/100));
        --rebate->charges;
    }
    Owned* stimulus=owned(city.getOwner(),86);
    if(stimulus && stimulus->lastTurn!=now()) {
        stimulus->lastTurn=now();
        const int amount=std::min(ChmEffects::SpeedAmount(60),price*value(*stimulus,"ProductionPercent")/100);
        if(city.isProduction() && !city.isProductionProcess()) city.changeProduction(amount);
        else city.changeOverflowProductionTimes100(amount*100);
    }
}
int GiftInfluence(int owner,int original) {
    Owned* item=owned(owner,50);
    return item ? original+original*value(*item,"GiftInfluencePercent")/100 : original;
}
void ResolveHunters(CvPlayer& player) {
    for(int card=49;card<=79;card+=30) {
        Owned* item=owned(player.GetID(),card);
        if(!item || !item->aux || !player.getCapitalCity()) continue;
        if(item->target==NO_UNIT) item->target=ChmUnits::Infantry(player);
        if(item->target==NO_UNIT) continue;
        const int pending=item->aux;
        while(item->aux>0) {
            CvPlot* tile=ChmEffects::FindGrantPlot(player,item->target);
            if(!tile) break;
            CvUnit* recruit=player.initUnit((UnitTypes)item->target,tile->getX(),tile->getY(),NO_UNITAI,NO_DIRECTION,true);
            if(!recruit) break;
            recruit->finishMoves();
            ChmEffects::ReportUnit(*recruit,card);
            if(card==49) {
                recruit->changeExperience(value(*item,"Experience"));
                recruit->testPromotionReady();
            }
            if(card==79) {
                recruit->setHasPromotion((PromotionTypes)GC.getInfoTypeForString("PROMOTION_CHM_HUNTER"),true);
                item->usedTargets.push_back(recruit->GetID());
            }
            --item->aux;
        }
        ChmEffects::ReportReward(player,card,ChmEffects::RewardUnit,pending-item->aux,item->target);
    }
}
void OnKill(CvUnit& winner,CvUnit& loser) {
    if(!(loser.IsCombatUnit() || loser.IsCanAttackRanged())) return;
    Owned* bounty=owned(winner.getOwner(),49);
    if(bounty && ChmUnits::LandInfantry(winner)) {
        int strength=loser.getUnitInfo().GetCombat();
        if(!strength) strength=loser.getUnitInfo().GetRangedCombat();
        GET_PLAYER(winner.getOwner()).GetTreasury()->ChangeGold(strength*value(*bounty,"GoldPercent")/100);
    }
    if(!loser.isBarbarian()) return;
    Owned* item=owned(winner.getOwner(),79);
    if(!item || item->charges<=0 ||
       std::find(item->usedTargets.begin(),item->usedTargets.end(),winner.GetID())==item->usedTargets.end()) return;
    --item->charges;
    ++item->cityCredits[winner.GetID()];
    winner.testPromotionReady();
}
bool FreePromotion(const CvUnit& unit,bool spend) {
    Owned* item=owned(unit.getOwner(),79);
    if(!item) return false;
    std::map<int,int>::iterator credit=item->cityCredits.find(unit.GetID());
    if(credit==item->cityCredits.end()) return false;
    if(spend && --credit->second==0) item->cityCredits.erase(credit);
    return true;
}
void OnUpgrade(const CvUnit& before,const CvUnit& after) {
    if(before.getOwner()!=after.getOwner()) return;
    Owned* item=owned(before.getOwner(),79);
    if(!item) return;
    std::replace(item->usedTargets.begin(),item->usedTargets.end(),before.GetID(),after.GetID());
    std::map<int,int>::iterator credit=item->cityCredits.find(before.GetID());
    if(credit!=item->cityCredits.end()) {
        item->cityCredits[after.GetID()]=credit->second;
        item->cityCredits.erase(credit);
    }
}
void BarbarianKilled(int owner) {
    // Rules 9 and older did not store which unit G19 granted. Honor the
    // original unspent barbarian bounties on those saves.
    Owned* old=owned(owner,49);
    if(old && old->charges>0) {
        const int gold[]={20,45,80};
        --old->charges;GET_PLAYER((PlayerTypes)owner).GetTreasury()->ChangeGold(gold[old->stage<2 ? 0 : old->stage<5 ? 1 : 2]);
    }
    Owned* item=owned(owner,19);
    if(item && item->charges>0) {
        --item->charges;
        GET_PLAYER((PlayerTypes)owner).GetTreasury()->ChangeGold(value(*item,"Gold"));
    }
}
int ExtraRoutes(int owner) { Owned* item=owned(owner,46);return item?value(*item,"RouteSlots"):0; }

void RestoreStrandedCaravans(CvPlayer& player)
{
    Owned* item=owned(player.GetID(),46);
    if(!item || item->aux || !player.getCapitalCity()) return;
    // Older saves recorded the grant, but not the ID of the gifted Caravan.
    // Only idle land traders outside cities could have been placed by that grant.
    item->aux=1;
    int index;
    for(CvUnit* unit=player.firstUnit(&index); unit; unit=player.nextUnit(&index)) {
        if(!unit->isTrade() || unit->getDomainType()!=DOMAIN_LAND || unit->isDelayedDeath() ||
           !unit->plot() || unit->plot()->isCity()) continue;
        if(GC.getGame().GetGameTrade()->GetIndexFromUnitID(unit->GetID(),player.GetID())>=0) continue;
        const CvCity* capital=player.getCapitalCity();
        unit->setXY(capital->getX(),capital->getY());
        unit->setMoves(unit->maxMoves());
    }
}
int CityYield(const CvCity& city,int yield) {
    if(yield!=YIELD_PRODUCTION && yield!=YIELD_SCIENCE && yield!=YIELD_CULTURE) return 0;
    int bonus=0;
    Owned* twin=owned(city.getOwner(),77);
    if(yield==YIELD_PRODUCTION && twin && twin->usedTargets.size()==2 &&
       std::find(twin->usedTargets.begin(),twin->usedTargets.end(),city.GetID())!=twin->usedTargets.end())
        bonus+=value(*twin,"Production");
    if(city.isCapital()) {
        Owned* item=owned(city.getOwner(),80);
        int totalTimes100=0;
        if(item) for(int id=MAX_MAJOR_CIVS;id<MAX_CIV_PLAYERS;++id) {
            CvPlayer& minor=GET_PLAYER((PlayerTypes)id);
            if(!minor.isAlive() || !minor.isMinorCiv() || minor.GetMinorCivAI()->GetAlly()!=city.getOwner()) continue;
            if(yield==YIELD_CULTURE) totalTimes100+=100*minor.GetTotalJONSCulturePerTurn();
            else if(yield==YIELD_SCIENCE) totalTimes100+=minor.GetScienceTimes100();
            else {
                int iter;
                for(CvCity* c=minor.firstCity(&iter);c;c=minor.nextCity(&iter))
                    totalTimes100+=c->getYieldRateTimes100(YIELD_PRODUCTION,false);
            }
        }
        if(item) bonus+=totalTimes100*value(*item,"YieldPercent")/10000;
    }
    if(yield!=YIELD_PRODUCTION) return bonus;
    CvGameTrade* trade=GC.getGame().GetGameTrade();
    if(!trade) return bonus;
    for(size_t i=0;i<trade->m_aTradeConnections.size();++i) {
        const TradeConnection& route=trade->m_aTradeConnections[i];
        if(route.m_eOriginOwner==NO_PLAYER) continue;
        Owned* item=owned(route.m_eOriginOwner,46);
        if(!item) continue;
        if(route.m_iOriginX==city.getX() && route.m_iOriginY==city.getY())
            bonus+=value(*item,"OriginProduction");
        else if(route.m_iDestX==city.getX() && route.m_iDestY==city.getY() &&
                (route.m_eOriginOwner==city.getOwner() || friends(GET_PLAYER(route.m_eOriginOwner),city.getOwner())))
            bonus+=value(*item,"DestinationProduction");
    }
    return bonus;
}
static int remainingHundredths(CvCity& city) {return std::max(0,city.getProductionNeeded()*100-city.getProductionTimes100());}
static int wonderPrice(CvCity& city,const Owned& item) {
    return (remainingHundredths(city)*value(item,"GoldPerProduction")+99)/100;
}
static bool canRushWonder(CvCity& city) {
    BuildingTypes building=city.getProductionBuilding();
    return building!=NO_BUILDING && ::isWorldWonderClass(GC.getBuildingInfo(building)->GetBuildingClassInfo()) &&
        city.canConstruct(building,true);
}
static bool knownAbroad(CvPlayer& player,int target) {
    if(target<0 || target>=GC.getNumTechInfos()) return false;
    const TechTypes tech=(TechTypes)target;
    CvTeam& team=GET_TEAM(player.getTeam());
    if(team.GetTeamTechs()->HasTech(tech)) return false;
    for(int id=0;id<MAX_MAJOR_CIVS;++id) {
        CvPlayer& other=GET_PLAYER((PlayerTypes)id);
        if(other.isAlive() && other.getTeam()!=player.getTeam() && team.isHasMet(other.getTeam()) &&
           GET_TEAM(other.getTeam()).GetTeamTechs()->HasTech(tech)) return true;
    }
    return false;
}
int GoldQuote(CvPlayer& player,const Owned& item,int target,int option) {
    if(item.card==71) {
        CvCity* city=target>=0?player.getCity(target):NULL;
        if(!city || city->getProductionBuilding()!=option || !canRushWonder(*city) ||
           item.lastTurn==(int)GET_TEAM(player.getTeam()).GetCurrentEra()) return -1;
        return wonderPrice(*city,item);
    }
    if(item.card==78 && option==-1 && knownAbroad(player,target))
        return player.GetPlayerTechs()->GetResearchCost((TechTypes)target)*value(item,"GoldPercent")/100;
    return -1;
}
bool CanUse(CvPlayer& player,const Owned& item,int target,int option) {
    if(item.card==77) {
        // A link is permanent. Until it is made, the first city may be replaced if it was lost.
        if(target<0 || !player.getCity(target) || item.usedTargets.size()==2) return false;
        return std::find(item.usedTargets.begin(),item.usedTargets.end(),target)==item.usedTargets.end();
    }
    if(item.charges<=0) return false;
    if(item.card==20 || item.card==50 || item.card==80) {
        if(target<MAX_MAJOR_CIVS || target>=MAX_CIV_PLAYERS) return false;
        CvPlayer& minor=GET_PLAYER((PlayerTypes)target);
        return minor.isAlive() && minor.isMinorCiv() && GET_TEAM(player.getTeam()).isHasMet(minor.getTeam()) &&
            std::find(item.usedTargets.begin(),item.usedTargets.end(),target)==item.usedTargets.end();
    }
    if(item.card==78) {
        return option==-1 && knownAbroad(player,target);
    }
    CvCity* city=target>=0?player.getCity(target):NULL;
    if(!city) return false;
    if(item.card==71) {
        const int price=GoldQuote(player,item,target,option);
        return price>=0 && player.GetTreasury()->GetGold()>=price;
    }
    return false;
}
bool Use(CvPlayer& player,Owned& item,int target,int option) {
    if(!CanUse(player,item,target,option)) return false;
    if(item.card==20 || item.card==50 || item.card==80) {
        GET_PLAYER((PlayerTypes)target).GetMinorCivAI()->ChangeFriendshipWithMajor(player.GetID(),value(item,"Influence"));
        item.usedTargets.push_back(target);
        --item.charges;
    } else if(item.card==77) {
        // The first city may have been lost before the link was made.
        if(item.usedTargets.size()==1 && !player.getCity(item.usedTargets[0])) {
            item.usedTargets.clear();
            item.charges=value(item,"Cities");
        }
        item.usedTargets.push_back(target);--item.charges;
    } else if(item.card==71) {
        CvCity& city=*player.getCity(target);
        player.GetTreasury()->ChangeGold(-GoldQuote(player,item,target,option));
        item.lastTurn=GET_TEAM(player.getTeam()).GetCurrentEra();
        city.changeProductionTimes100(remainingHundredths(city));
        city.popOrder(0,true,true);
    } else if(item.card==78) {
        const TechTypes tech=(TechTypes)target;
        const int gold=GoldQuote(player,item,target,option);
        --item.charges;
        GET_TEAM(player.getTeam()).setHasTech(tech,true,player.GetID(),true,true);
        player.GetTreasury()->ChangeGold(gold);
    }
    return true;
}
void BuildingFinished(CvCity& source,int building) {
    Owned* item=owned(source.getOwner(),77);
    if(!item || item->usedTargets.size()!=2) return;
    int other=-1;
    if(source.GetID()==item->usedTargets[0]) other=item->usedTargets[1];
    if(source.GetID()==item->usedTargets[1]) other=item->usedTargets[0];
    if(other<0) return;
    CvPlayer& owner=GET_PLAYER(source.getOwner());
    CvCity* twin=owner.getCity(other);
    CvBuildingEntry* built=GC.getBuildingInfo((BuildingTypes)building);
    if(!twin || !built || ::isLimitedWonderClass(built->GetBuildingClassInfo())) return;
    const BuildingClassTypes cls=(BuildingClassTypes)built->GetBuildingClassType();
    BuildingTypes equivalent=(BuildingTypes)owner.getCivilizationInfo().getCivilizationBuildings(cls);
    if(equivalent==NO_BUILDING || !twin->canConstruct(equivalent)) return;
    // A borrowed unique building (e.g. a Mayan Pyramid) already fills this class.
    for(int i=0;i<GC.getNumBuildingInfos();++i) {
        CvBuildingEntry* entry=GC.getBuildingInfo((BuildingTypes)i);
        if(entry && entry->GetBuildingClassType()==cls && twin->GetCityBuildings()->GetNumBuilding((BuildingTypes)i)) return;
    }
    CvCityBuildings* buildings=twin->GetCityBuildings();
    const int half=twin->getProductionNeeded(equivalent)*50;
    const int missing=half-buildings->GetBuildingProductionTimes100(equivalent);
    if(missing>0) buildings->ChangeBuildingProductionTimes100(equivalent,missing);
}
}
