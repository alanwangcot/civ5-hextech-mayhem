#include "CvGameCoreDLLPCH.h"
#include "CHMUnits.h"
#include "OwnerPromotions.h"
#include "../pool/ChmConcept.h"
#include "../extra/CHMEconomy.h"
#include "CvGameCoreUtils.h"
#include "CvInternalGameCoreUtils.h"
#include "CvTechClasses.h"
#include <set>

namespace ChmUnits
{
    enum Card { ScoutMap=10, Experience=15, ThirdHit=28, Scouts=32, Cavalry=35,
                Sword=40, Kitchen=45, Glass=54, Fleet=63, Copy=68, Revival=74,
                Gate=75, Double=76, Hunter=79, Army=84, CoastGuard=108, FirstPromote=503 };

    static State& state() { return GC.getGame().GetChmEngine().units(); }
    static bool battle=false, support=false;
    static const CvUnit* capturedUnit=NULL;
#if defined(CHM_DEV_PANEL) || defined(CHM_MATCH_VIEW)
    // The game sets the actual captor only after applying melee damage.
    bool IsBeingCaptured(const CvUnit& unit)
    {
        return &unit==capturedUnit || unit.getCapturingPlayer()!=NO_PLAYER;
    }
#endif
    CombatScope::CombatScope(const CvUnit* captured)
        : firstFallen(state().fallen.size()),priorBattle(battle),priorCaptured(capturedUnit)
    { battle=true; capturedUnit=captured; }
    SupportScope::SupportScope(bool supporting) : prior(support){support=supporting;}
    SupportScope::~SupportScope(){support=prior;}

    static int value(const ChmEffects::Owned& item, const char* name)
    {
        return ChmEffects::Value(item.card,name,item.stage);
    }

    static ChmEffects::Owned* owned(int player, int card)
    {
        return GC.getGame().GetChmEffects().Find(player,card);
    }

    static bool used(const ChmEffects::Owned& item, int id)
    {
        return std::find(item.usedTargets.begin(),item.usedTargets.end(),id) != item.usedTargets.end();
    }

    static bool military(const CvUnit* unit)
    {
        return unit && !unit->isDelayedDeath() &&
               (unit->getUnitInfo().GetCombat() > 0 || unit->getUnitInfo().GetRangedCombat() > 0);
    }

    bool LandInfantry(const CvUnit& unit)
    {
        const int combat=unit.getUnitCombatType();
        return unit.getDomainType()==DOMAIN_LAND &&
               (combat==GC.getInfoTypeForString("UNITCOMBAT_MELEE") || combat==GC.getInfoTypeForString("UNITCOMBAT_GUN"));
    }

    static bool isLandRanged(const CvUnit& unit)
    {
        return unit.getDomainType()==DOMAIN_LAND && unit.getUnitInfo().GetRangedCombat()>0 &&
               unit.getUnitInfo().GetNukeDamageLevel()<0;
    }
    static PromotionTypes promotion(const char* name)
    {
        return (PromotionTypes)GC.getInfoTypeForString(name);
    }

    // A pair of P19 hunters shares the original card's quota even after a gift.
    // Each G10 or P19 record holds current owner, current unit ID, and that
    // unit's last healing turn or unspent promotion count.
    void TrackUnit(ChmEffects::Owned& source,const CvUnit& unit,int progress)
    {
        source.usedTargets.push_back(unit.getOwner());
        source.usedTargets.push_back(unit.GetID());
        source.usedTargets.push_back(progress);
    }

    ChmEffects::Owned* FindTrackedUnit(int card,int player,int id,int& index)
    {
        for(int p=0;p<MAX_MAJOR_CIVS;++p) {
            ChmEffects::Owned* item=owned(p,card);
            if(!item) continue;
            for(index=0;index+2<(int)item->usedTargets.size();index+=3)
                if(item->usedTargets[index]==player && item->usedTargets[index+1]==id) return item;
        }
        return NULL;
    }

    void RestorePromotions()
    {
        RestoreOwnerPromotions();
        std::vector<ChmEffects::Owned>& cards=GC.getGame().GetChmEffects().owned;
        for(size_t i=0;i<cards.size();++i) {
            ChmEffects::Owned& c=cards[i];
            if(c.card==ScoutMap && c.target<0 && c.aux>0) c.charges=1;
            if(c.usedTargets.empty()) continue;
            const char* name;
            switch(c.card) {
            case ThirdHit: name="PROMOTION_CHM_THIRD_HIT"; break;
            case Sword: name="PROMOTION_CHM_DRAW_SWORD"; break;
            case Hunter: name="PROMOTION_CHM_HUNTER"; break;
            case CoastGuard: name="PROMOTION_CHM_COAST_GUARD"; break;
            case FirstPromote: name="PROMOTION_CHM_FRONT_DESK"; break;
            default: continue;
            }
            // Older saves contain at most two hunter IDs or one swordsman ID.
            if((c.card==Hunter || c.card==Sword) && c.usedTargets.size()>=3) continue;
            std::vector<int> old;
            old.swap(c.usedTargets);
            for(size_t j=0;j<old.size();++j) {
                CvUnit* unit=GET_PLAYER((PlayerTypes)c.player).getUnit(old[j]);
                if(!unit) continue;
                unit->setHasPromotion(promotion(name),true);
                if(c.card==Sword || c.card==Hunter) TrackUnit(c,*unit,c.card==Sword ? c.target : c.cityCredits[old[j]]);
                if(c.card==CoastGuard || c.card==FirstPromote || c.card==Hunter) unit->testPromotionReady();
            }
            if(c.card==Hunter) c.cityCredits.clear();
        }
    }

    static void transferSurvey(int player,int id,CvUnit& unit)
    {
        ChmEffects::Owned* card=owned(player,ScoutMap);
        const bool active=card && player==unit.getOwner() && card->aux>0 &&
                          (card->target==id || card->target==unit.GetID());
        if(active) card->target=unit.GetID();
        const PromotionTypes mark=promotion("PROMOTION_CHM_CARTOGRAPHER");
        if(active || unit.isHasPromotion(mark)) unit.setHasPromotion(mark,active);
    }

    static void transferTracked(int card,int player,int id,CvUnit& unit)
    {
        int index,existing;
        ChmEffects::Owned* source=FindTrackedUnit(card,player,id,index);
        if(!source) return;
        ChmEffects::Owned* kept=FindTrackedUnit(card,unit.getOwner(),unit.GetID(),existing);
        if(kept) {
            // Two copies of a promotion become one. Keep earned picks or the
            // latest healing turn without replenishing the original card quota.
            int& progress=kept->usedTargets[existing+2];
            const int incoming=source->usedTargets[index+2];
            progress=card==Hunter ? progress+incoming : std::max(progress,incoming);
            source->usedTargets.erase(source->usedTargets.begin()+index,source->usedTargets.begin()+index+3);
        } else {
            source->usedTargets[index]=unit.getOwner();
            source->usedTargets[index+1]=unit.GetID();
        }
    }

    void TransferPromotionProgress(int player,int id,CvUnit& unit)
    {
        transferSurvey(player,id,unit);
        if(unit.isHasPromotion(promotion("PROMOTION_CHM_THIRD_HIT"))) {
            std::map<std::pair<int,int>,int>& attacks=state().attacks;
            std::map<std::pair<int,int>,int>::iterator it=attacks.find(std::make_pair(player,id));
            if(it!=attacks.end()) {
                int n=it->second;
                attacks.erase(it);
                int& progress=attacks[std::make_pair((int)unit.getOwner(),unit.GetID())];
                progress=std::max(progress,n);
            }
        }
        if(unit.isHasPromotion(promotion("PROMOTION_CHM_HUNTER"))) transferTracked(Hunter,player,id,unit);
        if(unit.isHasPromotion(promotion("PROMOTION_CHM_DRAW_SWORD"))) transferTracked(Sword,player,id,unit);
    }

    static int strongestInfantry(CvPlayer& player, bool worldEra)
    {
        const int class1=GC.getInfoTypeForString("UNITCOMBAT_MELEE");
        const int class2=GC.getInfoTypeForString("UNITCOMBAT_GUN");
        // The Faith-only Fox Apostle inherits the Longswordsman's melee stats.
        const int apostle=GC.getInfoTypeForString("UNIT_CHM_FOX_APOSTLE");
        int best = NO_UNIT;
        for (int type = 0; type < GC.getNumUnitInfos(); ++type)
        {
            if (type==apostle) continue;
            CvUnitEntry* info = GC.getUnitInfo((UnitTypes)type);
            if (!info || info->GetDomainType()!=DOMAIN_LAND) continue;
            const UnitClassTypes unitClass=(UnitClassTypes)info->GetUnitClassType();
            if (player.getCivilizationInfo().getCivilizationUnits(unitClass)!=type) continue;
            if (info->GetRangedCombat()!=0 || (info->GetUnitCombatType()!=class1 && info->GetUnitCombatType()!=class2)) continue;
            if (best!=NO_UNIT) {
                const CvUnitEntry* prior=GC.getUnitInfo((UnitTypes)best);
                if (std::max(info->GetCombat(),info->GetRangedCombat())<=std::max(prior->GetCombat(),prior->GetRangedCombat())) continue;
            }
            bool needsResource=false;
            for (int res=0; res<GC.getNumResourceInfos(); ++res)
            {
                CvResourceInfo* resource=GC.getResourceInfo((ResourceTypes)res);
                if (resource && resource->getResourceUsage()==RESOURCEUSAGE_STRATEGIC && info->GetResourceQuantityRequirement(res)>0)
                { needsResource=true; break; }
            }
            if (needsResource) continue;
            if (worldEra) {
                const TechTypes tech=(TechTypes)info->GetPrereqAndTech();
                if(tech==NO_TECH || GC.getTechInfo(tech)->GetEra()<=GC.getGame().getCurrentEra()) best=type;
                continue;
            }
            int iter=0;
            for (CvCity* c=player.firstCity(&iter); c; c=player.nextCity(&iter))
                if (c->canTrain((UnitTypes)type)) { best=type; break; }
        }
        return best;
    }

    int Infantry(CvPlayer& player) { return strongestInfantry(player,false); }
    int WorldInfantry(CvPlayer& player) { return strongestInfantry(player,true); }
    int ArmyTroop(CvPlayer& player,int stage)
    {
        if(stage<=2) return GC.getInfoTypeForString("UNIT_EGYPTIAN_WARCHARIOT");
        if(stage<=5) return ChmEffects::CivilizationUnit(player,"UNITCLASS_HORSEMAN");
        return GC.getInfoTypeForString("UNIT_MONGOLIAN_KESHIK");
    }

    int GateTroop(CvPlayer& player,int stage)
    {
        const char* unitClass=stage<=1 ? "UNITCLASS_WARRIOR" : stage<=4 ? "UNITCLASS_SPEARMAN" :
            stage==5 ? "UNITCLASS_PIKEMAN" : "UNITCLASS_MUSKETMAN";
        return ChmEffects::CivilizationUnit(player,unitClass);
    }

    bool Implemented(int card)
    {
        switch (card) {
        case Experience: case Scouts: case Cavalry: case Kitchen:
        case Fleet: case Copy: case Gate: case Army: case ThirdHit: case Glass:
        case Double: case Sword: case Revival: return true;
        default: return false;
        }
    }

    static void resolveTroop(CvPlayer& player, ChmEffects::Owned& item)
    {
        if(item.target!=NO_UNIT) return;
        item.target=item.card==Fleet ? WorldInfantry(player) : GateTroop(player,item.stage);
        if(item.target==NO_UNIT) return;
        const int count=item.card==Gate ? value(item,"Infantry") : 1;
        const int xp=item.card==Gate ? value(item,"Experience") : 0;
        for(int i=0;i<count;++i) ChmEffects::QueueReward(player,item.card,item.target,NO_PROMOTION,xp);
    }

    static void resolveRevivals(CvPlayer& player)
    {
        ChmEffects::Owned* revive=owned(player.GetID(),Revival);
        if(!revive) return;
        std::vector<Fallen>& queue=state().fallen;
        std::map<int,int> revived;
        for(size_t i=0;i<queue.size();) {
            const Fallen& f=queue[i];
            if(f.owner!=player.GetID() || f.turn>GC.getGame().getElapsedGameTurns()) {++i;continue;}
            const CvCity* nearest=NULL;
            if(f.plot>=0) {
                const CvPlot* death=GC.getMap().plotByIndexUnchecked(f.plot);
                int best=INT_MAX,iter;
                for(const CvCity* city=player.firstCity(&iter);city;city=player.nextCity(&iter)) {
                    const int distance=plotDistance(death->getX(),death->getY(),city->getX(),city->getY());
                    if(!nearest || distance<best || (distance==best && city->GetID()<nearest->GetID())) { nearest=city; best=distance; }
                }
            }
            CvPlot* pos=ChmEffects::FindGrantPlot(player,f.type,nearest);
            if(!pos){++i;continue;}
            CvUnit* u=player.initUnit((UnitTypes)f.type,pos->getX(),pos->getY(),NO_UNITAI,NO_DIRECTION,true);
            if(!u){++i;continue;}
            u->setLevel(f.level);u->setExperience(f.xp);
            for(size_t j=0;j<f.promotions.size();++j)u->setHasPromotion((PromotionTypes)f.promotions[j],true);
            ApplyOwnerPromotions(*u);
            TransferPromotionProgress(f.owner,f.previousID,*u);
            u->setDamage(25);
            u->testPromotionReady();
            u->setMoves(u->maxMoves());
            u->setMadeAttack(false);
            --revive->charges;
            queue.erase(queue.begin()+i);
            ChmEffects::ReportUnit(*u,Revival);
            ++revived[u->getUnitType()];
        }
        ChmEffects::ReportUnits(player,Revival,revived);
    }

    CombatScope::~CombatScope()
    {
        battle=priorBattle;
        capturedUnit=priorCaptured;
        // Wait for all damage, movement and captures to finish before placing
        // replacements. A single combat can kill units from several players.
        const std::vector<Fallen>& queue=state().fallen;
        if(battle || firstFallen>=queue.size()) return;
        std::set<int> owners;
        for(size_t i=firstFallen;i<queue.size();++i) owners.insert(queue[i].owner);
        for(std::set<int>::const_iterator it=owners.begin();it!=owners.end();++it)
            resolveRevivals(GET_PLAYER((PlayerTypes)*it));
    }

    void OnCapitalReady(CvPlayer& player)
    {
        const int ids[] = {Fleet,Gate};
        for (unsigned i=0; i<2; ++i) {
            ChmEffects::Owned* item=owned(player.GetID(),ids[i]);
            if (item) resolveTroop(player,*item);
        }
        // Retry if there was no city or legal space when combat ended.
        if(!battle) resolveRevivals(player);
    }

    void OnTurn(CvPlayer& player)
    {
        ChmEffects::Owned* gate=owned(player.GetID(),Gate);
        if (gate) gate->charges=value(*gate,"UsesPerTurn");
        OnCapitalReady(player);
    }

    void Pick(CvPlayer& player, ChmEffects::Owned& item)
    {
        switch(item.card) {
        
        case Experience: item.charges=1; break;
        case Army: {
            ChmEffects::QueueType(player,GC.getInfoTypeForString("UNIT_MONGOLIAN_KHAN"));
            const int troop=ArmyTroop(player,item.stage);
            const int promotion=GC.getInfoTypeForString("PROMOTION_CHM_ARMY");
            for(int i=0;i<value(item,"Troops");++i) ChmEffects::QueueType(player,troop,promotion);
            break;
        }
        case ThirdHit: case Glass: case Double: item.charges=value(item,"Units"); break;
        case Sword: item.charges=value(item,"Converts");ChmEffects::QueueClass(player,"UNITCLASS_ARCHER");break;
        case Revival: item.charges=value(item,"Charges");break;
        case Copy: item.charges=value(item,"Copies"); break;
        case Gate: item.charges=value(item,"UsesPerTurn"); break;
        case Scouts: {
            for(int i=0;i<value(item,"Scouts");++i)
                ChmEffects::QueueType(player,GC.getInfoTypeForString("UNIT_SCOUT"),i==0 ? GC.getInfoTypeForString("PROMOTION_GOODY_HUT_PICKER") : NO_PROMOTION);
            break;
        }
        case Cavalry:
            player.changeNumResourceTotal((ResourceTypes)GC.getInfoTypeForString("RESOURCE_HORSE"),value(item,"Horses"));
            for(int i=0;i<value(item,"Units");++i) {
                const char* cls=item.stage<5 ? "UNITCLASS_HORSEMAN" : item.stage<7 ? "UNITCLASS_KNIGHT" : "UNITCLASS_CAVALRY";
                ChmEffects::QueueType(player,ChmEffects::CivilizationUnit(player,cls),NO_PROMOTION,value(item,"Experience"));
            }
            break;
        case Fleet: {
            int iter=0;
            for(CvUnit* u=player.firstUnit(&iter);u;u=player.nextUnit(&iter))
                if(LandInfantry(*u)) u->changeMoves(value(item,"Moves")*GC.getMOVE_DENOMINATOR());
            ChmEffects::QueueType(player,GC.getInfoTypeForString("UNIT_SHOSHONE_PATHFINDER"));
            break;
        }
        }
        if(item.card==Fleet || item.card==Gate) resolveTroop(player,item);
    }

    int ExtraMoves(const CvUnit& unit)
    {
        if(unit.getDomainType()!=DOMAIN_LAND) return 0;
        ChmEffects::Owned* item=LandInfantry(unit) ? owned(unit.getOwner(),Fleet) : NULL;
        return item ? value(*item,"Moves") : 0;
    }

    bool IsArcheryLine(const CvUnit& unit)
    {
        if(!isLandRanged(unit) || unit.getUnitCombatType()!=GC.getInfoTypeForString("UNITCOMBAT_ARCHER")) return false;
        const int cls=unit.getUnitClassType();
        // Keshiks and Camel Archers share the Knight class, even though they have Archer combat.
        return cls!=GC.getInfoTypeForString("UNITCLASS_CHARIOT_ARCHER") && cls!=GC.getInfoTypeForString("UNITCLASS_KNIGHT") &&
               cls!=GC.getInfoTypeForString("UNITCLASS_HORSEMAN") && cls!=GC.getInfoTypeForString("UNITCLASS_CAVALRY");
    }

    void OnTrainedOrPurchased(CvUnit& unit)
    {
        ChmEffects::Owned* item=owned(unit.getOwner(),Double);
        if(!item || item->charges<=0 || !isLandRanged(unit) || used(*item,unit.GetID())) return;
        if(unit.getUnitCombatType()!=GC.getInfoTypeForString("UNITCOMBAT_SIEGE") && !IsArcheryLine(unit)) return;
        item->usedTargets.push_back(unit.GetID());
        --item->charges;
        unit.setHasPromotion((PromotionTypes)GC.getInfoTypeForString("PROMOTION_LOGISTICS"),true);
    }

    // The attack and damage amounts are identical at every draft round.
    int GlassAttack(const CvUnit& attacker,bool ranged)
    {
        return ranged && isLandRanged(attacker) && attacker.isHasPromotion(promotion("PROMOTION_CHM_GLASS_CANNON")) ?
            ChmEffects::Value(Glass,"AttackPercent",0) : 0;
    }

    int ThirdAttack(const CvUnit& attacker,const CvUnit* defender)
    {
        if(support || !military(defender) || !attacker.isHasPromotion(promotion("PROMOTION_CHM_THIRD_HIT"))) return 0;
        const std::map<std::pair<int,int>,int>& attacks=state().attacks;
        std::map<std::pair<int,int>,int>::const_iterator it=attacks.find(std::make_pair((int)attacker.getOwner(),attacker.GetID()));
        return it!=attacks.end() && it->second==ChmEffects::Value(ThirdHit,"EveryNthAttack",0)-1 ?
            ChmEffects::Value(ThirdHit,"AttackPercent",0) : 0;
    }

    int AttackBonus(const CvUnit& attacker,const CvUnit* defender,bool ranged)
    {
        return GlassAttack(attacker,ranged)+ThirdAttack(attacker,defender);
    }

    int GlassIncoming(const CvUnit& unit)
    {
        return unit.isHasPromotion(promotion("PROMOTION_CHM_GLASS_CANNON")) ?
            ChmEffects::Value(Glass,"DamageTakenPercent",0) : 0;
    }

    int IncomingDamage(const CvUnit* unit,int damage)
    {
        const int penalty=unit ? GlassIncoming(*unit) : 0;
        return penalty ? damage*(100+penalty)/100 : damage;
    }

    void AfterAttack(int player,int id,bool targetedMilitary,bool melee)
    {
        if(support || player<0 || id<0) return;
        CvUnit* attacker=GET_PLAYER((PlayerTypes)player).getUnit(id);
        if(!military(attacker)) return;
        if(targetedMilitary && attacker->isHasPromotion(promotion("PROMOTION_CHM_THIRD_HIT"))) {
            int& tally=state().attacks[std::make_pair(player,id)];
            tally=(tally+1)%ChmEffects::Value(ThirdHit,"EveryNthAttack",0);
        }
        if(melee && attacker->isHasPromotion(promotion("PROMOTION_CHM_DRAW_SWORD"))) {
            int index;
            ChmEffects::Owned* sword=FindTrackedUnit(Sword,player,id,index);
            if(sword && sword->usedTargets[index+2]!=GC.getGame().getElapsedGameTurns()) {
                sword->usedTargets[index+2]=GC.getGame().getElapsedGameTurns();
                attacker->changeDamage(-value(*sword,"HitPoints"));
            }
        }
    }

    void CombatDeath(const CvUnit& u)
    {
        if(!battle || u.isDelayedDeath() || &u==capturedUnit || u.getCapturingPlayer()!=NO_PLAYER ||
           u.getDomainType()!=DOMAIN_LAND || u.getUnitInfo().GetNukeDamageLevel()>=0 ||
           !(u.getUnitInfo().GetCombat() || u.getUnitInfo().GetRangedCombat())) return;
        ChmEffects::Owned* item=owned(u.getOwner(),Revival);
        if(!item || item->charges<=0) return;
        std::vector<Fallen>& pending=state().fallen;
        int reserved=0;
        for(size_t i=0;i<pending.size();++i) if(pending[i].owner==u.getOwner()) {
            if(pending[i].previousID==u.GetID()) return;
            ++reserved;
        }
        if(reserved>=item->charges) return;
        Fallen f;f.owner=u.getOwner();f.previousID=u.GetID();f.turn=GC.getGame().getElapsedGameTurns();
        f.plot=u.plot()->GetPlotIndex();
        f.type=u.getUnitType();f.xp=u.getExperience();f.level=u.getLevel();
        for(int i=0;i<GC.getNumPromotionInfos();++i) if(u.isHasPromotion((PromotionTypes)i))f.promotions.push_back(i);
        pending.push_back(f);
    }

    int ExtraHealing(const CvUnit& unit)
    {
        ChmEffects::Owned* item=owned(unit.getOwner(),Kitchen);
        return item && military(&unit) && unit.getDomainType()==DOMAIN_LAND ? value(*item,"ExtraHealing") : 0;
    }

    void OnBattleKill(CvUnit* winner,CvUnit* loser)
    {
        if(winner && loser) ChmEconomy::OnKill(*winner,*loser);
        if(!military(winner) || !loser || winner->getDomainType()!=DOMAIN_LAND ||
           loser->getOwner()>=MAX_MAJOR_CIVS ||
           !(loser->getUnitInfo().GetCombat() || loser->getUnitInfo().GetRangedCombat())) return;
        ChmEffects::Owned* item=owned(winner->getOwner(),Kitchen);
        if(!item) return;
        const int turn=GC.getGame().getElapsedGameTurns();
        if(item->target!=turn) { item->target=turn; item->usedTargets.clear(); }
        if(used(*item,winner->GetID())) return;
        item->usedTargets.push_back(winner->GetID());
        winner->changeDamage(-value(*item,"OnKillHealing"));
    }

    static bool threatens(const CvUnit& unit,const CvPlot& destination)
    {
        for(int i=0;i<NUM_DIRECTION_TYPES;++i) {
            const CvPlot* p=plotDirection(destination.getX(),destination.getY(),(DirectionTypes)i);
            if(!p) continue;
            for(int index=0;index<p->getNumUnits();++index) {
                CvUnit* enemy=p->getUnitByIndex(index);
                if(military(enemy) && enemy->isEnemy(unit.getTeam(),p)) return true;
            }
        }
        return false;
    }

    static bool copyAllowed(CvPlayer& player,const CvUnit& unit)
    {
        if(unit.getUnitInfo().GetNukeDamageLevel()>=0 || !ChmEffects::FindGrantPlot(player,unit.getUnitType())) return false;
        for(int res=0;res<GC.getNumResourceInfos();++res) {
            const int need=unit.getUnitInfo().GetResourceQuantityRequirement(res);
            if(need>0 && player.getNumResourceAvailable((ResourceTypes)res)<need) return false;
        }
        return true;
    }

    bool CanUse(CvPlayer& player,const ChmEffects::Owned& item,int target,int option)
    {
        if(item.charges<=0) return false;
        if(item.card==Army) return false;
        CvUnit* u=player.getUnit(target);
        if(!military(u)) return false;
        if(item.card==Experience) return option==0;
        if(u->getDomainType()!=DOMAIN_LAND) return false;
        switch(item.card) {
        case ThirdHit: return !u->isHasPromotion(promotion("PROMOTION_CHM_THIRD_HIT"));
        case Sword: return u->getUnitInfo().GetUnitCombatType()==GC.getInfoTypeForString("UNITCOMBAT_ARCHER") &&
                    !u->plot()->isWater() && !u->plot()->isMountain() && !u->isCargo() && Infantry(player)!=NO_UNIT;
        case Copy: return !used(item,u->getUnitInfo().GetUnitClassType()) && copyAllowed(player,*u);
        case Gate: {
            const CvCity* from=u->plot()->getPlotCity();
            const CvCity* to=player.getCity(option);
            return from && from->getOwner()==player.GetID() && to && from!=to &&
                   u->canMoveInto(*to->plot(),CvUnit::MOVEFLAG_DESTINATION) && !threatens(*u,*to->plot());
        }
        default: return false;
        }
    }

    bool Use(CvPlayer& player,ChmEffects::Owned& item,int target,int option)
    {
        if(!CanUse(player,item,target,option)) return false;
        CvUnit* u=player.getUnit(target);
        switch(item.card) {
        case ThirdHit:
            u->setHasPromotion(promotion("PROMOTION_CHM_THIRD_HIT"),true);
            break;
        case Sword: {
            const int type=Infantry(player);
            const int spent=std::max(0,u->maxMoves()-u->getMoves());
            CvUnit* melee=player.initUnit((UnitTypes)type,u->getX(),u->getY(),NO_UNITAI,NO_DIRECTION,true);
            if(!melee) return false;
            melee->setExperience(u->getExperience());melee->testPromotionReady();melee->setDamage(u->getDamage(),NO_PLAYER,0.0f,NULL,true);
            melee->setMoves(std::max(0,melee->maxMoves()-spent));melee->CopyChmAttackCount(*u);
            transferSurvey(player.GetID(),u->GetID(),*melee);
            ChmConcept::Upgrade(*u,*melee);
            u->kill(false);
            melee->setHasPromotion(promotion("PROMOTION_CHM_DRAW_SWORD"),true);
            TrackUnit(item,*melee,-1);
            ChmEffects::ReportUnit(*melee,item.card);
            ChmEffects::ReportReward(player,item.card,ChmEffects::RewardUnit,1,melee->getUnitType());
            break;
        }
        case Experience: {
            u->changeExperience(value(item,"Experience")); u->testPromotionReady();
            CvUnit* nearest=NULL;
            int distance=value(item,"Radius"),iter;
            for(CvUnit* other=player.firstUnit(&iter);other;other=player.nextUnit(&iter)) {
                if(other==u || !military(other)) continue;
                int d=plotDistance(u->getX(),u->getY(),other->getX(),other->getY());
                if(d<distance || (d==distance && (!nearest || other->GetID()<nearest->GetID()))) {
                    nearest=other;distance=d;
                }
            }
            if(nearest) {
                nearest->changeExperience(value(item,"Experience")*value(item,"SharePercent")/100);nearest->testPromotionReady();
                ChmEffects::ReportUnit(*nearest,item.card);
            }
            break;
        }
        case Copy: {
            CvUnit* copy=ChmEffects::CreateRewardUnit(player,item.card,u->getUnitType());
            if(!copy) return false;
            item.usedTargets.push_back(u->getUnitInfo().GetUnitClassType());
            ChmEffects::ReportReward(player,item.card,ChmEffects::RewardUnit,1,copy->getUnitType());
            break;
        }
        case Gate: {
            CvCity* to=player.getCity(option);
            u->setXY(to->getX(),to->getY());break;
        }
        default: return false;
        }
        --item.charges;
        return true;
    }

    void OnUpgrade(const CvUnit& before,CvUnit& after)
    {
        // Older G131 Scouts (including Pathfinders) have the stock +2 Sight.
        // Convert it once without extending the Conquistador's native sight.
        if(before.getUnitClassType()==GC.getInfoTypeForString("UNITCLASS_SCOUT") &&
           before.isHasPromotion(promotion("PROMOTION_EXTRA_SIGHT_II")))
            after.setHasPromotion(promotion("PROMOTION_CHM_DIPLOMATIC_IMMUNITY"),true);
        TransferPromotionProgress(before.getOwner(),before.GetID(),after);
        if(after.isHasPromotion(promotion("PROMOTION_CHM_HUNTER")) ||
           after.isHasPromotion(promotion("PROMOTION_CHM_COAST_GUARD")) ||
           after.isHasPromotion(promotion("PROMOTION_CHM_FRONT_DESK"))) after.testPromotionReady();
        if(before.getOwner()!=after.getOwner()) {
            // BNW copies remaining moves but starts a new attack counter. A gift
            // must respect the recipient's movement limit and attacks already spent.
            after.setMoves(std::min(after.getMoves(),after.maxMoves()));
            after.CopyChmAttackCount(before);
            return;
        }
        const int tracked[]={Kitchen,Double};
        for(unsigned i=0;i<sizeof(tracked)/sizeof(tracked[0]);++i) {
            ChmEffects::Owned* item=owned(before.getOwner(),tracked[i]);
            if(item) std::replace(item->usedTargets.begin(),item->usedTargets.end(),before.GetID(),after.GetID());
        }
    }
}
