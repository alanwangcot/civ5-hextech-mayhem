#include "CvGameCoreDLLPCH.h"
#include "OwnerPromotions.h"
#include "CHMUnits.h"
#include "../expansion/ChmSilverGold.h"
#include "../poolp/CHMPoolP.h"
#include "CvPlayerAI.h"
#include "CvUnit.h"

namespace ChmUnits {
    static const int EyesOnTheRoad=287;

    static PromotionTypes promotion(const char* name) {
        return (PromotionTypes)GC.getInfoTypeForString(name);
    }

    static bool civilianSight(const CvUnit& unit) {
        const int cls=unit.getUnitClassType();
        return cls==GC.getInfoTypeForString("UNITCLASS_WORKER") ||
               cls==GC.getInfoTypeForString("UNITCLASS_SETTLER");
    }

    // The owner's benefits use separate promotions. Never take away a unit's
    // own Prize Ships or move-after-attacking ability when it changes hands.
    void ApplyOwnerPromotions(CvUnit& unit,const CvUnit* previous) {
        const int owner=unit.getOwner();
        ChmEffects::State& cards=GC.getGame().GetChmEffects();
        // BNW drops owner bonuses on conversion so gifts never reveal extra
        // tiles. Keep an upgrade's existing bonuses even if its class changes.
        const CvUnit& source=previous && previous->getOwner()==owner ? *previous : unit;
        const PromotionTypes scoot=promotion("PROMOTION_CHM_SHOOT_AND_SCOOT");
        const PromotionTypes prize=promotion("PROMOTION_CHM_PRIZE_CREW");
        const PromotionTypes sight=promotion("PROMOTION_CHM_EYES_ON_THE_ROAD");
        if(IsArcheryLine(unit) || source.isHasPromotion(scoot))
            unit.setHasPromotion(scoot,
                cards.Find(owner,ChmPoolP::Skirmish) && !unit.isHasPromotion(promotion("PROMOTION_CAN_MOVE_AFTER_ATTACKING")));
        if(unit.getUnitCombatType()==GC.getInfoTypeForString("UNITCOMBAT_NAVALMELEE") || source.isHasPromotion(prize))
            unit.setHasPromotion(prize,
                cards.Find(owner,ChmSilverGold::PrizeCrew) && !unit.isHasPromotion(promotion("PROMOTION_PRIZE_SHIPS")));
        if(civilianSight(unit) || source.isHasPromotion(sight))
            unit.setHasPromotion(sight,cards.Find(owner,EyesOnTheRoad)!=NULL);
    }

    void OwnerCardChanged(CvPlayer& player,int card) {
        if(card==10 && !GC.getGame().GetChmEffects().Find(player.GetID(),card)) {
            const PromotionTypes mark=promotion("PROMOTION_CHM_CARTOGRAPHER");
            int it;
            for(CvUnit* u=player.firstUnit(&it);u;u=player.nextUnit(&it))
                if(u->isHasPromotion(mark)) u->setHasPromotion(mark,false);
            return;
        }
        if(card!=ChmPoolP::Skirmish && card!=ChmSilverGold::PrizeCrew && card!=EyesOnTheRoad) return;
        int it;
        for(CvUnit* u=player.firstUnit(&it);u;u=player.nextUnit(&it)) ApplyOwnerPromotions(*u);
    }

    void RestoreOwnerPromotions() {
        ChmEffects::State& cards=GC.getGame().GetChmEffects();
        for(int id=0;id<MAX_MAJOR_CIVS;++id) {
            ChmEffects::Owned* skirmish=cards.Find(id,ChmPoolP::Skirmish);
            const bool eyes=cards.Find(id,EyesOnTheRoad)!=NULL;
            if(!skirmish && !eyes && !cards.Find(id,ChmSilverGold::PrizeCrew)) continue;
            CvPlayer& player=GET_PLAYER((PlayerTypes)id);
            // Older P75 saves recorded the units given the stock promotion.
            // G53 never tracked its grants, which may also come from Privateers.
            if(skirmish) {
                for(size_t i=0;i<skirmish->usedTargets.size();++i) {
                    CvUnit* u=player.getUnit(skirmish->usedTargets[i]);
                    if(u) u->setHasPromotion(promotion("PROMOTION_CAN_MOVE_AFTER_ATTACKING"),false);
                }
                skirmish->usedTargets.clear();
            }
            int it;
            for(CvUnit* u=player.firstUnit(&it);u;u=player.nextUnit(&it)) {
                // S87 previously changed the land sight counter directly.
                if(eyes && civilianSight(*u) && !u->isHasPromotion(promotion("PROMOTION_CHM_EYES_ON_THE_ROAD")))
                    u->changeExtraVisibilityRange(-1);
                ApplyOwnerPromotions(*u);
            }
        }
    }
}
