#include "CvGameCoreDLLPCH.h"
#include "CHMUnits.h"
#include "../pool/ChmConcept.h"
#include "../extra/CHMEconomy.h"
#include "CvGameCoreUtils.h"
#include "CvInternalGameCoreUtils.h"
#include "CvTechClasses.h"

namespace ChmUnits
{
    enum Card { Experience=15, ThirdHit=28, Scouts=32, Cavalry=35,
                Sword=40, Kitchen=45, Glass=54, Fleet=63, Copy=68, Revival=74,
                Gate=75, Double=76, Army=84 };

    static State& state() { return GC.getGame().GetChmEngine().units(); }
    static bool battle=false, support=false;
    static const CvUnit* capturedUnit=NULL;
    CombatScope::CombatScope(const CvUnit* captured) : priorBattle(battle),priorCaptured(capturedUnit)
    { battle=true; capturedUnit=captured; }
    CombatScope::~CombatScope(){battle=priorBattle;capturedUnit=priorCaptured;}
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
    static const ChmEffects::Owned* marked(const CvUnit& unit,int card)
    {
        ChmEffects::Owned* item=owned(unit.getOwner(),card);
        return item && used(*item,unit.GetID()) ? item : NULL;
    }

    static int strongestInfantry(CvPlayer& player, bool worldEra)
    {
        const int class1=GC.getInfoTypeForString("UNITCOMBAT_MELEE");
        const int class2=GC.getInfoTypeForString("UNITCOMBAT_GUN");
        int best = NO_UNIT;
        for (int type = 0; type < GC.getNumUnitInfos(); ++type)
        {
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

    void OnCapitalReady(CvPlayer& player)
    {
        const int ids[] = {Fleet,Gate};
        for (unsigned i=0; i<2; ++i) {
            ChmEffects::Owned* item=owned(player.GetID(),ids[i]);
            if (item) resolveTroop(player,*item);
        }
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
            u->setDamage(25);u->testPromotionReady();u->finishMoves();--revive->charges;queue.erase(queue.begin()+i);
            ChmEffects::ReportUnit(*u,Revival);
            ++revived[u->getUnitType()];
        }
        ChmEffects::ReportUnits(player,Revival,revived);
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

    void OnTrained(CvUnit& unit)
    {
        ChmEffects::Owned* item=owned(unit.getOwner(),Double);
        if(!item || item->charges<=0 || !isLandRanged(unit) || used(*item,unit.GetID())) return;
        if(unit.getUnitCombatType()!=GC.getInfoTypeForString("UNITCOMBAT_SIEGE") && !IsArcheryLine(unit)) return;
        item->usedTargets.push_back(unit.GetID());
        --item->charges;
        unit.setHasPromotion((PromotionTypes)GC.getInfoTypeForString("PROMOTION_LOGISTICS"),true);
    }

    int AttackBonus(const CvUnit& attacker,const CvUnit* defender,bool ranged)
    {
        int bonus=0;
        const ChmEffects::Owned* glass=ranged && isLandRanged(attacker) ? marked(attacker,Glass) : NULL;
        if(glass) bonus+=value(*glass,"AttackPercent");
        const ChmEffects::Owned* third=!support && military(defender) ? marked(attacker,ThirdHit) : NULL;
        if(third) {
            const std::map<std::pair<int,int>,int>& attacks=state().attacks;
            std::map<std::pair<int,int>,int>::const_iterator it=attacks.find(std::make_pair((int)attacker.getOwner(),attacker.GetID()));
            if(it!=attacks.end() && it->second==value(*third,"EveryNthAttack")-1) bonus+=value(*third,"AttackPercent");
        }
        return bonus;
    }

    int IncomingDamage(const CvUnit* unit,int damage)
    {
        const ChmEffects::Owned* glass=unit ? marked(*unit,Glass) : NULL;
        return glass ? damage*(100+value(*glass,"DamageTakenPercent"))/100 : damage;
    }

    void AfterAttack(int player,int id,bool targetedMilitary,bool melee)
    {
        if(support || player<0 || id<0) return;
        CvUnit* attacker=GET_PLAYER((PlayerTypes)player).getUnit(id);
        if(!military(attacker)) return;
        const ChmEffects::Owned* third=targetedMilitary ? marked(*attacker,ThirdHit) : NULL;
        if(third) {
            int& tally=state().attacks[std::make_pair(player,id)];
            tally=(tally+1)%value(*third,"EveryNthAttack");
        }
        ChmEffects::Owned* sword=owned(player,Sword);
        if(melee && sword && used(*sword,id) && sword->target!=GC.getGame().getElapsedGameTurns()) {
            sword->target=GC.getGame().getElapsedGameTurns();attacker->changeDamage(-value(*sword,"HitPoints"));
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
        Fallen f;f.owner=u.getOwner();f.previousID=u.GetID();f.turn=GC.getGame().getElapsedGameTurns()+value(*item,"DelayTurns");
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
        case ThirdHit: return !used(item,target);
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
            item.usedTargets.push_back(target);
            break;
        case Sword: {
            const int type=Infantry(player);
            const int spent=std::max(0,u->maxMoves()-u->getMoves());
            CvUnit* melee=player.initUnit((UnitTypes)type,u->getX(),u->getY(),NO_UNITAI,NO_DIRECTION,true);
            if(!melee) return false;
            melee->setExperience(u->getExperience());melee->testPromotionReady();melee->setDamage(u->getDamage(),NO_PLAYER,0.0f,NULL,true);
            melee->setMoves(std::max(0,melee->maxMoves()-spent));melee->CopyChmAttackCount(*u);
            ChmConcept::Upgrade(*u,*melee);
            u->kill(false);item.usedTargets.push_back(melee->GetID());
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
            CvPlot* to=ChmEffects::FindGrantPlot(player,u->getUnitType());
            CvUnit* copy=player.initUnit(u->getUnitType(),to->getX(),to->getY(),NO_UNITAI,NO_DIRECTION,true);
            if(!copy) return false;
            copy->setExperience(0);copy->finishMoves();item.usedTargets.push_back(u->getUnitInfo().GetUnitClassType());
            ChmEffects::ReportUnit(*copy,item.card);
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

    void OnUpgrade(const CvUnit& before,const CvUnit& after)
    {
        if(before.getOwner()!=after.getOwner()) return;
        ChmEconomy::OnUpgrade(before,after);
        const int tracked[]={Kitchen,ThirdHit,Glass,Double,Sword};
        for(unsigned i=0;i<sizeof(tracked)/sizeof(tracked[0]);++i) {
            ChmEffects::Owned* item=owned(before.getOwner(),tracked[i]);
            if(item) std::replace(item->usedTargets.begin(),item->usedTargets.end(),before.GetID(),after.GetID());
        }
        std::map<std::pair<int,int>,int>& attacks=state().attacks;
        std::pair<int,int> key=std::make_pair((int)before.getOwner(),before.GetID());
        std::map<std::pair<int,int>,int>::iterator it=attacks.find(key);
        if(it!=attacks.end()){const int n=it->second;attacks.erase(it);attacks[std::make_pair((int)after.getOwner(),after.GetID())]=n;}
    }
}
