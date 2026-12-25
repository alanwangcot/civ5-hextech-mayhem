#include "CvGameCoreDLLPCH.h"
#if defined(CHM_DEV_PANEL) && defined(CHM_GAMECORE)
#include "../spectator/ChmSpectator.h"
#endif
#include "CHMVoyage.h"
#include "../poolsg/ChmPoolSG.h"
#include "../units/CHMUnits.h"
#include "CvCityCitizens.h"
#include "CvGameCoreUtils.h"
#include "CvTreasury.h"
#include "CvPromotionClasses.h"
#include "../expansion/SilverGoldInternal.h"

namespace ChmVoyage {
using ChmEffects::Owned;

int Remaining(CvPlayer& p,const Owned& card) {
    if(card.card==Patronage && card.lastTurn==p.GetCurrentEra()) return 0;
    if(card.card==Corps && !ChmSilverGold::tech(p,"TECH_MILITARY_SCIENCE")) return 0;
    return card.charges;
}

int SpecialistUnit(CvPlayer& p,int option) {
    if(option<0 || option/2>=GC.getNumSpecialistInfos()) return NO_UNIT;
    const int cls=GC.getSpecialistInfo((SpecialistTypes)(option/2))->getGreatPeopleUnitClass();
    return cls==NO_UNITCLASS ? NO_UNIT : (UnitTypes)p.getCivilizationInfo().getCivilizationUnits(cls);
}

// The low bit selects the currency. Read the same threshold and progress
// used by DoSpecialists so the preview never rolls an extra Great Person.
int Price(CvPlayer& p,int city,int option) {
    if(city<0 || ((option&1) && GC.getGame().isOption(GAMEOPTION_NO_RELIGION))) return 0;
    CvCity* c=p.getCity(city);
    if(!c || c->getOwner()!=p.GetID()) return 0;
    const UnitTypes unit=(UnitTypes)SpecialistUnit(p,option);
    if(unit==NO_UNIT) return 0;
    CvCityCitizens* citizens=c->GetCityCitizens();
    const UnitClassTypes cls=(UnitClassTypes)GC.getUnitInfo(unit)->GetUnitClassType();
    const int missing=citizens->GetSpecialistUpgradeThreshold(cls) -
        citizens->GetSpecialistGreatPersonProgress((SpecialistTypes)(option/2));
    return std::max(0,missing)*((option&1) ? 4 : 5);
}

static bool eligiblePerson(CvPlayer& p,int unit) {
    const CvUnitEntry* info=GC.getUnitInfo((UnitTypes)unit);
    if(!info || info->GetSpecialUnitType()!=GC.getInfoTypeForString("SPECIALUNIT_PEOPLE")) return false;
    if(p.getCivilizationInfo().getCivilizationUnits(info->GetUnitClassType())!=unit) return false;
    return !info->IsFoundReligion() || !GC.getGame().isOption(GAMEOPTION_NO_RELIGION);
}

static bool chosen(const Owned& card,int unit) {
    const int cls=GC.getUnitInfo((UnitTypes)unit)->GetUnitClassType();
    return std::find(card.usedTargets.begin(),card.usedTargets.end(),cls)!=card.usedTargets.end();
}

static bool choice(CvPlayer& p,const Owned& card,int unit) {
    if(card.charges<1 || !p.getCapitalCity() || unit<0 || unit>=GC.getNumUnitInfos()) return false;
    if(!eligiblePerson(p,unit)) return false;
    if(!chosen(card,unit)) return true;
    // Long Count permits repeats once every available class has been selected.
    for(int i=0;i<GC.getNumUnitInfos();++i)
        if(eligiblePerson(p,i) && !chosen(card,i)) return false;
    return true;
}

static PromotionTypes corps() {
    static const PromotionTypes id=(PromotionTypes)GC.getInfoTypeForString("PROMOTION_CHM_CORPS");
    return id;
}
static PromotionTypes army() {
    static const PromotionTypes id=(PromotionTypes)GC.getInfoTypeForString("PROMOTION_CHM_FIELD_ARMY");
    return id;
}

int FormationBonus(const CvUnit& unit) {
    return unit.isHasPromotion(army()) ? 60 : unit.isHasPromotion(corps()) ? 35 : 0;
}

// Older saves included the formation in the stored promotion total. Rebuild
// just that total from the current definitions to preserve other promotions.
int PromotionCombatPercent(const CvUnit& unit) {
    int total=0;
    for(int i=0;i<GC.getNumPromotionInfos();++i) {
        const PromotionTypes id=(PromotionTypes)i;
        if(unit.isHasPromotion(id)) total+=GC.getPromotionInfo(id)->GetCombatPercent();
    }
    return total;
}

static bool soldier(CvPlayer& p,const CvUnit* u) {
    return u && u->getOwner()==p.GetID() && u->getDomainType()==DOMAIN_LAND && u->IsCombatUnit()
        && !u->isDelayedDeath() && !u->isInCombat() && !u->isCargo() && !u->hasCargo()
        && !u->isHasPromotion(army()) && u->plot();
}

static bool pairAllowed(CvPlayer& p,int a,int b) {
    if(a<0 || b<0 || a==b) return false;
    CvUnit* x=p.getUnit(a);
    CvUnit* y=p.getUnit(b);
    if(!soldier(p,x) || !soldier(p,y) || x->getUnitType()!=y->getUnitType() ||
       plotDistance(x->getX(),x->getY(),y->getX(),y->getY())!=1) return false;
    const bool first=x->isHasPromotion(corps()),second=y->isHasPromotion(corps());
    if(first && second) return false;
    return !(first || second) || ChmSilverGold::tech(p,"TECH_REPLACEABLE_PARTS");
}

bool CanUse(CvPlayer& p,const Owned& card,int target,int option) {
    if(card.card==LongCount) return option==0 && choice(p,card,target);
    if(card.card==Corps) return Remaining(p,card) && pairAllowed(p,target,option);
    if(card.card!=Patronage || Remaining(p,card)<=0) return false;
    const int price=Price(p,target,option);
    return price>0 && price<=((option&1) ? p.GetFaith() : p.GetTreasury()->GetGold());
}

// The synchronized UseCard handler revalidates CanUse and the command revision
// immediately before this call. UI previews never spawn units or draw RNG.
bool Use(CvPlayer& p,Owned& card,int target,int option) {
    if(card.card==LongCount) {
        CvCity* c=p.GetGreatPersonSpawnCity((UnitTypes)target);
        if(!c) return false;
        --card.charges;
        card.usedTargets.push_back(GC.getUnitInfo((UnitTypes)target)->GetUnitClassType());
        c->GetCityCitizens()->DoSpawnGreatPerson((UnitTypes)target,true,false,card.card);
        return true;
    }
    if(card.card==Patronage) {
        const int price=Price(p,target,option);
        const UnitTypes unit=(UnitTypes)SpecialistUnit(p,option);
        const SpecialistTypes spec=(SpecialistTypes)(option/2);
        CvCity* c=p.getCity(target);
        card.lastTurn=p.GetCurrentEra();
        if(option&1) p.ChangeFaith(-price);
        else p.GetTreasury()->ChangeGold(-price);
#if defined(CHM_DEV_PANEL) && defined(CHM_GAMECORE)
        ChmSpectator::Spend(p.GetID(), price, "unit", unit, target, "Patronage", (option & 1) != 0);
#endif
        c->GetCityCitizens()->DoResetSpecialistGreatPersonProgressTimes100(spec);
        c->GetCityCitizens()->DoSpawnGreatPerson(unit,true,false,card.card);
        ChmPoolSG::SpawnGreat(*c,spec);
        return true;
    }
    if(card.card==Corps) {
        CvUnit* veteran=p.getUnit(target);
        CvUnit* recruit=p.getUnit(option);
        if(veteran->getExperience()<recruit->getExperience()) std::swap(veteran,recruit);
        const bool third=veteran->isHasPromotion(corps()) || recruit->isHasPromotion(corps());
        // Same unit type and HP cap. Flooring average damage rounds half HP up.
        const int damage=(veteran->getDamage()+recruit->getDamage())/2;
        // BNW applies each promotion's XP rate when its flag changes. Keeping
        // the veteran's XP and level also preserves its next promotion threshold.
        for(int i=0;i<GC.getNumPromotionInfos();++i) {
            const PromotionTypes id=(PromotionTypes)i;
            if(id!=corps() && recruit->isHasPromotion(id) && !veteran->isHasPromotion(id))
                veteran->setHasPromotion(id,true);
        }
        ChmUnits::TransferPromotionProgress(recruit->getOwner(),recruit->GetID(),*veteran);
        recruit->kill(false,NO_PLAYER);
        veteran->setHasPromotion(corps(),!third);
        if(third) veteran->setHasPromotion(army(),true);
        veteran->setDamage(damage,NO_PLAYER,0.0f,NULL,true);
        veteran->testPromotionReady();
        ChmEffects::ReportUnit(*veteran,Corps);
        return true;
    }
    return false;
}
}
