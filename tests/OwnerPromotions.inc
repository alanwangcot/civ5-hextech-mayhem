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
    // BNW drops owner promotions, then CHM rechecks them on upgrades and gifts.
    // An upgrade may change combat class (e.g. a Galley to a Dromon).
    const int dromon=type("UNIT_BYZANTINE_DROMON");
    GC.unitInfo[dromon].combatType=type("UNITCOMBAT_NAVALRANGED");GC.unitInfo[dromon].domain=DOMAIN_SEA;
    CvUnit& ranged=*holder.initUnit(dromon,11,0,0,0,true);
    ChmUnits::ApplyOwnerPromotions(ranged);
    assert(!ranged.isHasPromotion(crew));
    ChmUnits::ApplyOwnerPromotions(ranged,&navy);
    assert(ranged.isHasPromotion(crew));
    CvUnit& theirRanged=*ally.initUnit(dromon,12,0,0,0,true);
    ChmUnits::ApplyOwnerPromotions(theirRanged,&ranged);
    assert(!theirRanged.isHasPromotion(crew));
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
    assert(!navy.isHasPromotion(crew) && !ranged.isHasPromotion(crew) && received.isHasPromotion(ships));
    assert(worker.visibilityRange()==oldRange);
    // After conversion, preserve spent moves and attacks. P03 and P12 both
    // raise the donor's movement limit. The reverse gift must not restore moves.
    const int infantry=type("UNITCLASS_WARRIOR");
    GC.unitInfo[infantry].combatType=type("UNITCOMBAT_MELEE");
    CvUnit& donor=*holder.initUnit(infantry,9,0,0,0,true);
    CvUnit& receiver=*ally.initUnit(infantry,10,0,0,0,true);
    give(63);give(72);holder.changeGoldenAgeTurns(3);
    const int limit=receiver.maxMoves();
#if __has_include("StagedTravelHooks.inc")
    assert(donor.maxMoves()==limit+2*GC.getMOVE_DENOMINATOR());
#endif
    donor.m_iAttacksMade=1;
    for(int moves:{limit+120,limit,limit-35,0}) {
        donor.setMoves(moves);receiver.convert(&donor,false);
        ChmUnits::OnUpgrade(donor,receiver);
        assert(receiver.getMoves()==std::min(limit,moves) && receiver.m_iAttacksMade==1);
    }
    receiver.setMoves(35);donor.convert(&receiver,false);
    ChmUnits::OnUpgrade(receiver,donor);
    assert(donor.getMoves()==35);
    std::cout<<"Passed: owner-only P75, G53 and S87 promotions, gifts, movement limits, spent attacks and old saves.\n";
}
