#include "CvGameCoreDLLPCH.h"
#include "CHMEffects.h"
#include "../atlantis/Atlantis.h"
#include "../poolciv/ChmPoolCiv.h"
#include "../engineering/CHMEngineering.h"
#include "../heritage/CHMHeritage.h"
#include "../relations/CHMRelations.h"
#include "../voyage/CHMVoyage.h"
#include "../poolp/CHMPoolP.h"
#include "../poolsg/ChmPoolSG.h"
#include "../pool/ChmConcept.h"
#include "../terrain/CHMTerrain.h"
#include "CHMCities.h"
#include "../extra/CHMExtra.h"
#include "../extra/CHMEconomy.h"
#include "../specials/CHMSpecials.h"
#include "../units/CHMUnits.h"
#include "../units/OwnerPromotions.h"
#include "../expansion/ChmSilverGold.h"
#include "../prismatic/CHMPrismatic.h"
#include "CvGame.h"
#include "CvCity.h"
#include "CvPlayerAI.h"
#include "CvUnit.h"
#include "CvPlot.h"
#include "CvGameQueries.h"
#include "CvGameCoreUtils.h"
#include "CvBuildingClasses.h"
#include "CvReligionClasses.h"
#include "CvTechClasses.h"
#include "CvTreasury.h"
#include "CvInfos.h"
#include <algorithm>

namespace ChmEffects
{
    enum Card
    {
        Trailblazer = 4, Palace = 6, Housing = 9, Treasury = 11,
        AgileWorker = 31, GoldenAge = 37, Mines = 42, Eureka = 47,
        Engineer = 65, HolySites = 69, GreatPeople = 83
    };

    static State& GameState() { return GC.getGame().GetChmEffects(); }

    int Value(int card, const char* name, int stage)
    {
        return GameState().Value(card, name, stage);
    }

    bool Implemented(int card)
    {
        switch (card)
        {
        case Trailblazer: case Palace: case Housing: case Treasury:
        case AgileWorker: case GoldenAge: case Mines: case Eureka:
        case Engineer: case HolySites: case GreatPeople: case ChmAtlantis::Card:
            return true;
        default:
            return ChmTerrain::Implemented(card) || ChmCities::Implemented(card) || ChmSpecials::Implemented(card) || ChmExtra::Implemented(card)
                || ChmSilverGold::Implemented(card) || ChmPrismatic::Implemented(card) || ChmPoolCiv::Implemented(card) || ChmPoolSG::Implemented(card) || ChmPoolP::Implemented(card) || ChmConcept::Implemented(card)
                || ChmVoyage::Implemented(card) || ChmEngineering::Implemented(card) || ChmHeritage::Implemented(card) || ChmRelations::Implemented(card);
        }
    }

    static bool Contains(const std::vector<int>& values, int id)
    {
        return std::find(values.begin(), values.end(), id) != values.end();
    }

    static int Passive(int player, int card, const char* name)
    {
        Owned* item = GameState().Find(player, card);
        return item ? Value(card, name, item->stage) : 0;
    }

    int Happiness(int player)
    {
        return Passive(player, Housing, "Happiness") + ChmCities::EmpireHappiness(player);
    }

    bool HasPalace(const CvCity& city)
    {
        if (city.getOwner() >= MAX_MAJOR_CIVS || !city.isCapital()) return false;
        static const int palaceClass = GC.getInfoTypeForString("BUILDINGCLASS_PALACE");
        BuildingTypes palace = (BuildingTypes)GET_PLAYER(city.getOwner()).getCivilizationInfo().getCivilizationBuildings(palaceClass);
        return palace != NO_BUILDING && city.GetCityBuildings()->GetNumBuilding(palace) > 0;
    }

    // Dynamic building yields follow the Palace, even when it moves in the middle of a turn.
    int PalaceYield(const CvCity& city, int yield)
    {
        if (!HasPalace(city)) return 0;
        const int stories = yield == YIELD_CULTURE ? Passive(city.getOwner(), Palace, "PalaceCulture") : 0;
        return stories + ChmCities::PalaceYield(city,yield)
            + ChmSilverGold::PalaceYield(city,yield) + ChmPrismatic::PalaceYield(city,yield)
            + ChmPoolSG::PalaceYield(city,yield) + ChmPoolP::PalaceYield(city,yield);
    }

    int WorldWonderProduction(const CvCity& city)
    {
        return Passive(city.getOwner(), Engineer, "WonderPercent");
    }

    // Pick effects may recursively grant a second augment.
    static int grantingCard=0;
    struct GrantScope {
        int previous;
        GrantScope(int card):previous(grantingCard){grantingCard=card;}
        ~GrantScope(){grantingCard=previous;}
    };
    void QueueReward(CvPlayer& player, int card, int unit, int promotion, int experience)
    {
        Grant grant;
        grant.sourceCard=card;
        grant.unit = unit;
        grant.player = player.GetID();
        grant.promotion = promotion;
        grant.experience = experience;
        if (grant.unit != NO_UNIT)
            GameState().grants.push_back(grant);
    }

    void QueueType(CvPlayer& player, int unit, int promotion, int experience)
    {
        QueueReward(player, grantingCard, unit, promotion, experience);
    }

    int CivilizationUnit(CvPlayer& player, const char* unitClass)
    {
        return player.getCivilizationInfo().getCivilizationUnits(GC.getInfoTypeForString(unitClass));
    }

    void QueueReward(CvPlayer& player, int card, const char* unitClass)
    {
        QueueReward(player, card, CivilizationUnit(player,unitClass));
    }

    void QueueClass(CvPlayer& player, const char* unitClass, const char* promotion)
    {
        QueueType(player, CivilizationUnit(player,unitClass),
                  promotion ? GC.getInfoTypeForString(promotion) : NO_PROMOTION);
    }

    void MigrateEightRoundBonuses()
    {
        const std::vector<Owned>& cards=GameState().owned;
        for(size_t i=0;i<cards.size();++i) {
            const Owned& item=cards[i];
            CvPlayer& owner=GET_PLAYER((PlayerTypes)item.player);
            if(item.card==Mines) {
                ImprovementTypes mine=(ImprovementTypes)GC.getInfoTypeForString("IMPROVEMENT_MINE");
                owner.changeImprovementYieldChange(mine,YIELD_FOOD,-1);
                owner.changeImprovementYieldChange(mine,YIELD_GOLD,2);
            }
            if(item.card==73) owner.changeImprovementYieldChange((ImprovementTypes)GC.getInfoTypeForString("IMPROVEMENT_TERRACE_FARM"),YIELD_PRODUCTION,-1);
            if(item.card==64) BanWonder(owner,"BUILDING_PETRA");
        }
        GC.getMap().updateYield();
    }

    void MigrateAuditRetunes()
    {
        // Rules 15: G12 changed from +2 Gold on Mines to +1 Gold on Mines and Quarries.
        // G95 (card 495) counts eras from the load for holders that picked it earlier.
        // G77 (card 477) holders that used it once may use it again after its cooldown.
        // G24 and P16 units carry the promotions those cards now grant. S29 and G04 become repeatable; P30 loses its city choice.
        // G23 places its luxuries without invitations. P32 holders gain the Great Wall's border obstacle and Walls.
        std::vector<Owned>& cards=GameState().owned;
        for(size_t i=0;i<cards.size();++i) {
            if(cards[i].card==495 && !cards[i].aux) cards[i].aux=GET_PLAYER((PlayerTypes)cards[i].player).GetCurrentEra()+1;
            if(cards[i].card==477) cards[i].charges=1; // G77 is now a repeatable ability.
            if(cards[i].card==29) {
                // S29 now keeps up to 3 beacons: the old one moves into the list.
                if(cards[i].target>=0) cards[i].usedTargets.push_back(cards[i].target);
                cards[i].target=-1;
                cards[i].charges+=Value(29,"Beacons",cards[i].stage)-1;
            }
            if(cards[i].card==34) cards[i].charges=1; // G04 can move its city after the cooldown.
            if(cards[i].card==152) {
                cards[i].aux=1; // Grant the capital the wonder itself.
                cards[i].usedTargets.clear();
            }
            if(cards[i].card==90) cards[i].charges=0; // P30 no longer has a city to choose.
            if(cards[i].card==53) {
                // G23 now places 2 luxuries by itself: old holders receive the ones they never placed at their next turn.
                cards[i].charges=0;
                cards[i].aux=std::max(0,Value(53,"Luxuries",cards[i].stage)-(int)cards[i].usedTargets.size()/2);
            }
            if(cards[i].card==54 || cards[i].card==76) {
                // G24 marks its units with a promotion. P16 grants Logistics instead of an unnamed second attack.
                const PromotionTypes second=(PromotionTypes)GC.getInfoTypeForString("PROMOTION_SECOND_ATTACK");
                const PromotionTypes logistics=(PromotionTypes)GC.getInfoTypeForString("PROMOTION_LOGISTICS");
                CvPlayer& owner=GET_PLAYER((PlayerTypes)cards[i].player);
                for(size_t n=0;n<cards[i].usedTargets.size();++n) {
                    CvUnit* unit=owner.getUnit(cards[i].usedTargets[n]);
                    if(!unit) continue;
                    if(cards[i].card==54) unit->setHasPromotion((PromotionTypes)GC.getInfoTypeForString("PROMOTION_CHM_GLASS_CANNON"),true);
                    else if(!unit->isHasPromotion(logistics)) {unit->setHasPromotion(second,false);unit->setHasPromotion(logistics,true);}
                }
            }
            if(cards[i].card!=Mines) continue;
            CvPlayer& owner=GET_PLAYER((PlayerTypes)cards[i].player);
            owner.changeImprovementYieldChange((ImprovementTypes)GC.getInfoTypeForString("IMPROVEMENT_MINE"),YIELD_GOLD,-1);
            owner.changeImprovementYieldChange((ImprovementTypes)GC.getInfoTypeForString("IMPROVEMENT_QUARRY"),YIELD_GOLD,1);
        }
        GC.getMap().updateYield();
    }

    void BanWonder(CvPlayer& player,const char* buildingType)
    {
        const BuildingTypes building=(BuildingTypes)GC.getInfoTypeForString(buildingType);
        int iter;
        for(CvCity* city=player.firstCity(&iter);city;city=player.nextCity(&iter)) {
            CvCityBuildings* buildings=city->GetCityBuildings();
            const int refund=buildings->GetBuildingProductionTimes100(building);
            buildings->SetBuildingProductionTimes100(building,0);
            for(int i=city->getOrderQueueLength()-1;i>=0;--i) {
                const OrderData* order=city->getOrderFromQueue(i);
                if(order->eOrderType==ORDER_CONSTRUCT && order->iData1==building)
                    city->popOrder(i,false,true);
            }
            if(refund) player.GetTreasury()->ChangeGoldTimes100(refund);
        }
    }

    CvPlot* FindGrantPlot(const CvPlayer& player, int unit,const CvCity* origin)
    {
        const CvCity* capital = origin ? origin : player.getCapitalCity();
        if (!capital) return NULL;
        const CvUnitEntry* info = GC.getUnitInfo((UnitTypes)unit);
        if (info->IsTrade())
        {
            // BNW starts routes in a city and exempts traders from unit stacking.
            if (info->GetDomainType() != DOMAIN_SEA || ChmEngineering::TradePort(*capital, player.GetID()))
                return capital->plot();
            int index;
            for (const CvCity* city = player.firstCity(&index); city; city = player.nextCity(&index))
                if (ChmEngineering::TradePort(*city, player.GetID())) return city->plot();
            return NULL;
        }
        const bool sea=info->GetDomainType()==DOMAIN_SEA;
        if(sea && !capital->isCoastal()) {
            int index;
            for(capital=player.firstCity(&index);capital && !capital->isCoastal();capital=player.nextCity(&index)) {}
            if(!capital) return NULL;
        }
        // A crowded harbor deploys its ship into adjacent water.
        CvPlot* best = NULL;
        int bestDistance = INT_MAX;
        for (int i = 0; i < GC.getMap().numPlots(); ++i)
        {
            CvPlot* plot = GC.getMap().plotByIndexUnchecked(i);
            const int distance = plotDistance(capital->getX(), capital->getY(), plot->getX(), plot->getY());
            if(sea && distance!=0 && (!plot->isWater() || distance!=1)) continue;
            if(plot->getOwner()!=player.GetID() || plot->isImpassable() || plot->isMountain()) continue;
            if (distance >= bestDistance) continue;
            // Land units can stand in an ocean city and on their owner's Atlantean waters.
            if(!sea && plot->isWater() && !plot->IsAllowsWalkWater(player.GetID())) continue;
            int stacked = 0;
            bool blocked = false;
            for (int j = 0; j < plot->getNumUnits(); ++j)
            {
                const CvUnit* other = plot->getUnitByIndex(j);
                if (!other || other->isDelayedDeath() || other->isTrade()) continue;
                if (other->getTeam() != player.getTeam())
                {
                    blocked = true;
                    break;
                }
                if (CvGameQueries::AreUnitsSameType((UnitTypes)unit, other->getUnitType()))
                    ++stacked;
            }
            if (!blocked && stacked < GC.getPLOT_UNIT_LIMIT())
            {
                best = plot;
                bestDistance = distance;
                if (distance == 0) break;
            }
        }
        return best;
    }

    CvUnit* CreateRewardUnit(CvPlayer& player, int card, int unitType, const CvCity* origin)
    {
        if (unitType == NO_UNIT) return NULL;
        UnitTypes type = (UnitTypes)unitType;
        CvPlot* plot = FindGrantPlot(player, type, origin);
        if (!plot) return NULL;
        const bool trade = GC.getUnitInfo(type)->IsTrade();
        CvUnit* unit = player.initUnit(type, plot->getX(), plot->getY(), trade ? UNITAI_TRADE_UNIT : NO_UNITAI,
                                       NO_DIRECTION, !trade);
        if (!unit) return NULL;
        // Even ships deployed at a different port use the capital's purchase bonuses.
        if (unit->IsCombatUnit() || unit->IsCanAttackRanged())
        {
            if (CvCity* capital = player.getCapitalCity()) capital->addProductionExperience(unit);
            unit->finishMoves();
        }
        ReportUnit(*unit, card);
        return unit;
    }

    static bool GiveUnit(CvPlayer& player, const Grant& grant)
    {
        CvUnit* unit = CreateRewardUnit(player, grant.sourceCard, grant.unit);
        if (!unit) return false;
        if(grant.experience) { unit->changeExperience(grant.experience); unit->testPromotionReady(); }
        if (grant.promotion != NO_PROMOTION)
        {
            unit->setHasPromotion((PromotionTypes)grant.promotion, true);
            // Work Boots raises the Worker's movement limit after it spawns.
            if (unit->getMoves() > 0) unit->setMoves(unit->maxMoves());
        }
        if (unit->getUnitInfo().IsFoundReligion())
        {
            ReligionTypes religion = player.GetReligions()->GetReligionCreatedByPlayer();
            if (religion > RELIGION_PANTHEON)
            {
                unit->GetReligionData()->SetReligion(religion);
                unit->GetReligionData()->SetReligiousStrength(unit->getUnitInfo().GetReligiousStrength());
                unit->GetReligionData()->SetSpreadsLeft(unit->getUnitInfo().GetReligionSpreads());
            }
        }
        return true;
    }

    void ReportUnits(const CvPlayer& player, int card, const std::map<int,int>& counts)
    {
        for (std::map<int,int>::const_iterator it=counts.begin();it!=counts.end();++it)
            ReportReward(player,card,RewardUnit,it->second,it->first);
    }

    void OnCapitalReady(CvPlayer& player)
    {
        ChmEconomy::RestoreStrandedCaravans(player);
        ChmTerrain::OnCapital(player);
        ChmSilverGold::OnCapital(player);
        ChmPoolSG::OnCapital(player);
        ChmConcept::OnCapital(player);
        ChmPrismatic::Refresh(player);
        ChmCities::OnCapital(player);
        ChmSpecials::OnCapital(player);
        Owned* people=GameState().Find(player.GetID(),GreatPeople);
        if(people && people->charges>0) {
            people->charges=0;
            QueueReward(player,GreatPeople,"UNITCLASS_SCIENTIST");
            QueueReward(player,GreatPeople,"UNITCLASS_ENGINEER");
        }
        std::vector<Grant>& grants = GameState().grants;
        std::map<int,std::map<int,int> > deployed;
        for (size_t i = 0; i < grants.size();)
        {
            if (grants[i].player == player.GetID() && GiveUnit(player, grants[i])) {
                ++deployed[grants[i].sourceCard][grants[i].unit];
                grants.erase(grants.begin() + i);
            } else
                ++i;
        }
        for (std::map<int,std::map<int,int> >::const_iterator it=deployed.begin();it!=deployed.end();++it)
            ReportUnits(player,it->first,it->second);
    }

    void OnTurnStart(CvPlayer& player)
    {
        ChmCities::OnTurn(player);
        ChmSpecials::OnTurn(player);
        ChmSilverGold::OnTurn(player);
        ChmPoolSG::OnTurn(player);
        ChmConcept::OnTurn(player);
        ChmEngineering::Turn(player);
        ChmHeritage::Turn(player);
        ChmRelations::Turn(player);
        ChmVoyage::Turn(player);
        OnCapitalReady(player);
    }

    void OnCityReady(CvPlayer& player)
    {
        ChmHeritage::Turn(player);
        ChmUnits::OnCapitalReady(player);
        OnCapitalReady(player);
        ChmEconomy::ResolveHunters(player);
    }

    void OnPicked(CvPlayer& player, int card, int stage, int prize)
    {
        State& state = GameState();
        if (card == Treasury || !Implemented(card) || state.Find(player.GetID(), card))
            return;
        Owned item;
        item.player = player.GetID();
        item.card = card;
        item.stage = stage;
        item.target = -1;
        item.charges = 0;
        item.aux = 0;
        item.lastTurn = -1;
        if (card == Trailblazer) item.charges = Value(card, "Units", stage);
        if (card == Eureka) item.charges = Value(card, "StartingCharges", stage);
        if (card == GreatPeople) item.charges = 1;
        state.Add(item);
        { GrantScope grant(card);
        switch (card)
        {
        case Palace: player.changeJONSCulture(Value(card, "Culture", stage)); break;
        case Housing:
            player.GetTreasury()->ChangeGold(Value(card, "Gold", stage));
            player.DoUpdateHappiness();
            break;
        case AgileWorker:
            for (int i = Value(card, "Workers", stage); i > 0; --i) QueueClass(player, "UNITCLASS_WORKER", "PROMOTION_CHM_AGILE_WORKER");
            break;
        case GoldenAge:
            player.changeJONSCulture(Value(card, "Culture", stage));
            ChmCities::GrantGoldenAge(player, state.owned.back());
            break;
        case Mines:
            player.changeImprovementYieldChange((ImprovementTypes)GC.getInfoTypeForString("IMPROVEMENT_MINE"),
                                                YIELD_GOLD, Value(card, "Gold", stage));
            player.changeImprovementYieldChange((ImprovementTypes)GC.getInfoTypeForString("IMPROVEMENT_QUARRY"),
                                                YIELD_GOLD, Value(card, "Gold", stage));
            break;
        case Engineer: QueueClass(player, "UNITCLASS_ENGINEER"); break;
        case ChmAtlantis::Card: ChmAtlantis::Refresh(player); break;
        case HolySites:
        {
            player.ChangeFaith(Value(card, "Faith", stage));
            ImprovementTypes holySite = (ImprovementTypes)GC.getInfoTypeForString("IMPROVEMENT_HOLY_SITE");
            player.changeImprovementYieldChange(holySite, YIELD_FOOD, Value(card, "Food", stage));
            player.changeImprovementYieldChange(holySite, YIELD_PRODUCTION, Value(card, "Production", stage));
            QueueClass(player, "UNITCLASS_PROPHET");
            break;
        }
        default:
            if (ChmPoolCiv::Implemented(card)) ChmPoolCiv::Pick(player,state.owned.back());
            else if (ChmPoolSG::Implemented(card)) ChmPoolSG::Pick(player,state.owned.back(),stage+1);
            else if (ChmPoolP::Implemented(card)) ChmPoolP::Pick(player,state.owned.back());
            else if (ChmEngineering::Implemented(card)) ChmEngineering::Pick(player,state.owned.back());
            else if (ChmHeritage::Implemented(card)) ChmHeritage::Pick(player,state.owned.back());
            else if (ChmRelations::Implemented(card)) ChmRelations::Pick(player,state.owned.back());
            else if (ChmVoyage::Implemented(card)) ChmVoyage::Pick(player,state.owned.back());
            else if (ChmConcept::Implemented(card)) ChmConcept::Pick(player,state.owned.back());
            else if (ChmSilverGold::Implemented(card)) ChmSilverGold::Pick(player,state.owned.back(),stage+1);
            else if (ChmPrismatic::Implemented(card)) ChmPrismatic::Pick(player,state.owned.back());
            else if (ChmTerrain::Implemented(card)) ChmTerrain::Pick(player, state.owned.back());
            else if (ChmCities::Implemented(card)) ChmCities::Pick(player, state.owned.back(),prize);
            else if (ChmSpecials::Implemented(card)) ChmSpecials::Pick(player, state.owned.back());
            else if (ChmExtra::Implemented(card)) ChmExtra::Pick(player, state.owned.back());
            break;
        }
        }
        ChmUnits::OwnerCardChanged(player,card);
        OnCapitalReady(player);
    }

    int Remaining(CvPlayer& player, int card)
    {
        Owned* item = GameState().Find(player.GetID(), card);
        if(item && ChmVoyage::Implemented(card)) return ChmVoyage::Remaining(player,*item);
        if(ChmPoolSG::Implemented(card)) return ChmPoolSG::Remaining(player,card);
        if(ChmTerrain::Implemented(card)) return 0;
        if(card==ChmSpecials::BarbarianCamp && item) return ChmSpecials::CampCooldown(*item)==0 ? item->charges : 0;
        if(card==88 && item && item->target<0 && ChmSpecials::DropCooldown(*item)>0) return 0;
        if(card==477 && item) return ChmConcept::DuelCooldown(*item)==0 ? item->charges : 0;
        if((card==29 || card==34) && item) return ChmCities::Cooldown(*item)==0 ? item->charges : 0;
        // P11 spends its charge when the player rushes a World Wonder.
        if(card==71 && item && item->lastTurn==(int)GET_TEAM(player.getTeam()).GetCurrentEra()) return 0;
        if(card==77 && item && item->usedTargets.size()==1 && !player.getCity(item->usedTargets[0]))
            return Value(card,"Cities",item->stage); // The first city was lost before the link was made.
        return item ? item->charges : 0;
    }

    bool CanUse(CvPlayer& player, int card, int target, int option)
    {
        Owned* item = GameState().Find(player.GetID(), card);
        if (!item || ChmTerrain::Implemented(card))
            return false;
        if(ChmVoyage::Implemented(card)) return ChmVoyage::CanUse(player,*item,target,option);
        if(ChmPoolSG::Implemented(card)) return ChmPoolSG::CanUse(player,card,target,option);
        if(ChmConcept::Implemented(card)) return ChmConcept::CanUse(player,*item,target,option);
        if (ChmPrismatic::Implemented(card)) return ChmPrismatic::CanUse(player,*item,target,option);
        if (ChmCities::Implemented(card)) return ChmCities::CanUse(player, *item, target, option);
        if (ChmSpecials::Implemented(card)) return ChmSpecials::CanUse(player, *item, target, option);
        if (ChmExtra::Implemented(card))
            return ChmExtra::CanUse(player, *item, target, option);
        if (item->charges <= 0 || target < 0)
            return false;
        switch (card)
        {
        case Trailblazer:
        {
            CvUnit* unit = player.getUnit(target);
            return unit && !unit->isDelayedDeath() && unit->getDomainType() == DOMAIN_LAND &&
                   (unit->IsCombatUnit() || unit->IsCanAttackRanged()) &&
                   !unit->isHasPromotion((PromotionTypes)GC.getInfoTypeForString("PROMOTION_CHM_TRAILBLAZER"));
        }
        case Eureka:
            return target < GC.getNumTechInfos() && player.GetPlayerTechs()->CanResearch((TechTypes)target) &&
                   !Contains(item->usedTargets, target) && item->target != target;
        default: return false;
        }
    }

    bool PreviewUse(CvPlayer& player,int card,int target,int option,Preview& preview)
    {
        const Owned* item=GameState().Find(player.GetID(),card);
        if(!item || item->charges<=0) return false;
        preview.gold=-1;preview.food=0;preview.production=0;preview.faith=0;preview.unit=NO_UNIT;
        if(card==ChmVoyage::Patronage && ChmVoyage::Remaining(player,*item)) {
            const int price=ChmVoyage::Price(player,target,option);
            preview.unit=ChmVoyage::SpecialistUnit(player,option);
            if(option&1) preview.faith=price;
            else preview.gold=price;
            return price>0;
        }
        if(card==268) { preview.gold=ChmConcept::Quote(player,target);return preview.gold>0; }
        if(card==71 || card==78) {
            preview.gold=ChmEconomy::GoldQuote(player,*item,target,option);
            return preview.gold>=0;
        }
        return false;
    }

    bool Use(CvPlayer& player, int card, int target, int option)
    {
        if (!CanUse(player, card, target, option)) return false;
        Owned& item = *GameState().Find(player.GetID(), card);
        if(ChmVoyage::Implemented(card)) return ChmVoyage::Use(player,item,target,option);
        if(ChmPoolSG::Implemented(card)) return ChmPoolSG::Use(player,card,target,option);
        if(ChmConcept::Implemented(card)) return ChmConcept::Use(player,item,target,option);
        if (ChmPrismatic::Implemented(card)) return ChmPrismatic::Use(player,item,target,option);
        if (ChmSpecials::Implemented(card)) return ChmSpecials::Use(player,item,target,option);
        if (ChmCities::Implemented(card))
        {
            bool accepted = ChmCities::Use(player, item, target, option);
            if (accepted) OnCapitalReady(player);
            return accepted;
        }
        if (ChmExtra::Implemented(card))
        {
            bool accepted = ChmExtra::Use(player, item, target, option);
            if (accepted) OnCapitalReady(player);
            return accepted;
        }
        switch (card)
        {
        case Eureka:
            item.target = target; // A charge is spent by a genuine completed order.
            return true;
        case Trailblazer:
        {
            CvUnit* unit = player.getUnit(target);
            const int oldMaximum = unit->maxMoves();
            unit->setHasPromotion((PromotionTypes)GC.getInfoTypeForString("PROMOTION_CHM_TRAILBLAZER"), true);
            // BNW adjusts the permanent movement allowance, but leaves this turn's balance untouched.
            unit->changeMoves(unit->maxMoves() - oldMaximum);
            break;
        }
        default: return false;
        }
        --item.charges;
        OnCapitalReady(player);
        return true;
    }

    void OnTechAcquired(int team, int tech)
    {
        ChmSpecials::OnTech(team);
        ChmEngineering::OnTech(team,tech);
        ChmHeritage::Tech(team,tech);
        for(int i=0;i<MAX_MAJOR_CIVS;++i) {
            CvPlayer& owner=GET_PLAYER((PlayerTypes)i);
            if(owner.isAlive() && owner.getTeam()==team) { ChmPrismatic::Refresh(owner);ChmConcept::OnCapital(owner); }
        }
        std::vector<Owned>& cards = GameState().owned;
        for (size_t i = 0; i < cards.size(); ++i)
            if (cards[i].card == Eureka && cards[i].target == tech && GET_PLAYER((PlayerTypes)cards[i].player).getTeam() == team)
                cards[i].target = -1;
    }

    void OnEraEntered(int team)
    {
        ChmCities::OnEra(team);
        std::vector<Owned>& cards = GameState().owned;
        for (size_t i = 0; i < cards.size(); ++i)
            if (cards[i].card == Eureka && GET_PLAYER((PlayerTypes)cards[i].player).getTeam() == team)
                cards[i].charges += Value(Eureka, "ChargesPerEra", cards[i].stage);
    }

    void OnEligibleOrderCompleted(CvPlayer& player)
    {
        Owned* item = GameState().Find(player.GetID(), Eureka);
        if (!item || !item->charges || item->target < 0) return;
        TechTypes tech = (TechTypes)item->target;
        item->target = -1;
        if (GET_TEAM(player.getTeam()).GetTeamTechs()->HasTech(tech) || Contains(item->usedTargets, tech))
            return;
        --item->charges;
        item->usedTargets.push_back(tech);
        GET_TEAM(player.getTeam()).GetTeamTechs()->ChangeResearchProgressPercent(tech, Value(Eureka, "SciencePercent", item->stage), player.GetID());
    }
}
