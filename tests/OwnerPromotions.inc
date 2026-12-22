#include "OwnerPromotions.h"

static void ownerPromotions() {
    reset();
    CvPlayer& holder=players[0];
    CvPlayer& ally=players[1];
    const int skirmish=ChmPoolP::Skirmish,prize=ChmSilverGold::PrizeCrew,eyes=287;
    const int scoot=type("PROMOTION_CHM_SHOOT_AND_SCOOT"),crew=type("PROMOTION_CHM_PRIZE_CREW");
    const int ships=type("PROMOTION_PRIZE_SHIPS"),boarding=type("PROMOTION_BOARDING_PARTY_1");
    const int move=type("PROMOTION_CAN_MOVE_AFTER_ATTACKING"),sight=type("PROMOTION_CHM_EYES_ON_THE_ROAD");
    auto give=[&](int card) {
        Owned value={};value.player=holder.id;value.card=card;
        GC.game.effects.Add(value);
        ChmUnits::OwnerCardChanged(holder,card);
    };
    const int bow=type("UNITCLASS_ARCHER"),horse=type("UNITCLASS_KNIGHT"),ship=type("UNITCLASS_TRIREME");
    GC.unitInfo[bow].combatType=type("UNITCOMBAT_ARCHER");GC.unitInfo[bow].ranged=8;
    GC.unitInfo[horse]=GC.unitInfo[bow];
    GC.unitInfo[ship].combatType=type("UNITCOMBAT_NAVALMELEE");GC.unitInfo[ship].domain=DOMAIN_SEA;
    CvUnit& archer=*holder.initUnit(bow,1,0,0,0,true);
    CvUnit& mounted=*holder.initUnit(horse,2,0,0,0,true);
    CvUnit& navy=*holder.initUnit(ship,3,0,0,0,true);
    CvUnit& worker=*holder.initUnit(type("UNITCLASS_WORKER"),4,0,0,0,true);
    int oldRange=worker.visibilityRange();
    give(skirmish);give(prize);give(eyes);
    assert(archer.isHasPromotion(scoot) && !mounted.isHasPromotion(scoot));
    assert(archer.getCanMoveAfterAttackingCount()==1 && !archer.isHasPromotion(move));
    assert(navy.isHasPromotion(crew) && !navy.isHasPromotion(ships));
    assert(worker.isHasPromotion(sight) && worker.visibilityRange()==oldRange+1);
    // BNW's conversion discards owner promotions and copies trained or innate ones.
    // Reapply for both directions of a gift and the same owner's upgrade.
    CvUnit& gifted=*ally.initUnit(ship,5,0,0,0,true);
    gifted.setHasPromotion(boarding,true);
    gifted.setHasPromotion(crew,true);
    ChmUnits::ApplyOwnerPromotions(gifted);
    assert(!gifted.isHasPromotion(crew) && gifted.isHasPromotion(boarding));
    CvUnit& otherBow=*ally.initUnit(bow,8,0,0,0,true);
    otherBow.setHasPromotion(scoot,true);
    ChmUnits::ApplyOwnerPromotions(otherBow);
    assert(!otherBow.isHasPromotion(scoot) && !otherBow.getCanMoveAfterAttackingCount());
    CvUnit& received=*holder.initUnit(ship,6,0,0,0,true);
    ChmUnits::ApplyOwnerPromotions(received);
    assert(received.isHasPromotion(crew) && !received.isHasPromotion(boarding));
    received.setHasPromotion(ships,true);
    ChmUnits::ApplyOwnerPromotions(received);
    assert(received.isHasPromotion(ships) && !received.isHasPromotion(crew));
    CvUnit& upgraded=*holder.initUnit(bow,7,0,0,0,true);
    ChmUnits::ApplyOwnerPromotions(upgraded);
    assert(upgraded.isHasPromotion(scoot));
    // Old saves tracked the P75 stock grant by unit ID and added S87 sight directly.
    archer.setHasPromotion(scoot,false);archer.setHasPromotion(move,true);
    GC.game.effects.Find(holder.id,skirmish)->usedTargets.push_back(archer.GetID());
    upgraded.setHasPromotion(scoot,false);upgraded.setHasPromotion(move,true);
    worker.setHasPromotion(sight,false);worker.changeExtraVisibilityRange(1);
    ChmUnits::RestoreOwnerPromotions();ChmUnits::RestoreOwnerPromotions();
    assert(archer.isHasPromotion(scoot) && !archer.isHasPromotion(move));
    assert(upgraded.isHasPromotion(move) && !upgraded.isHasPromotion(scoot));
    assert(worker.visibilityRange()==oldRange+1);
    for(int card:{skirmish,prize,eyes}) {
        GC.game.effects.Remove(holder.id,card);
        ChmUnits::OwnerCardChanged(holder,card);
    }
    assert(!archer.isHasPromotion(scoot) && upgraded.isHasPromotion(move));
    assert(!navy.isHasPromotion(crew) && received.isHasPromotion(ships));
    assert(worker.visibilityRange()==oldRange);
    std::cout<<"Passed: owner-only P75, G53 and S87 promotions, native abilities, gifts, revocation and old saves.\n";
}
