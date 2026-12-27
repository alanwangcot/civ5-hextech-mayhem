#include "CvGameCoreDLLPCH.h"
#include "CHMRelations.h"
#include "../expansion/SilverGoldInternal.h"
#include "CvEspionageClasses.h"
#include "CvMinorCivAI.h"
#include "CvTradeClasses.h"

namespace ChmRelations
{
    using ChmSilverGold::held;
    using ChmSilverGold::type;
    enum Card {
        FirstEnvoy=334, Adwa=547, SpyCombat=550, Regional, Siphon, ListeningPost, Suzerain, Isolationism
    };

    bool Implemented(int card)
    {
        return card==FirstEnvoy || card==Adwa || (card>=SpyCombat && card<=Isolationism);
    }

    // Either team can initiate contact. The minor may already know the current
    // team when BNW delivers its greeting, but any earlier contact disqualifies it.
    static bool undiscovered(const CvPlayer& minor,int meetingTeam=NO_TEAM)
    {
        const CvTeam& team=GET_TEAM(minor.getTeam());
        for(int i=0;i<MAX_MAJOR_CIVS;++i) {
            const CvPlayer& major=GET_PLAYER((PlayerTypes)i);
            if(major.isEverAlive() && major.getTeam()!=meetingTeam && team.isHasMet(major.getTeam())) return false;
        }
        return true;
    }

    bool Eligible(const CvPlayer& player,int card)
    {
        if(card==FirstEnvoy) {
            for(int i=MAX_MAJOR_CIVS;i<MAX_CIV_PLAYERS;++i) {
                const CvPlayer& minor=GET_PLAYER((PlayerTypes)i);
                if(minor.isAlive() && undiscovered(minor)) return true;
            }
            return false;
        }
        if(card==SpyCombat || card==Siphon || card==ListeningPost) {
            if(GC.getGame().isOption(GAMEOPTION_NO_ESPIONAGE)) return false;
            if(card==SpyCombat) return true;
            const int renaissance=type("ERA_RENAISSANCE");
            for(int i=0;i<MAX_MAJOR_CIVS;++i) {
                const CvPlayer& major=GET_PLAYER((PlayerTypes)i);
                if(major.isEverAlive() && major.GetCurrentEra()>=renaissance) return true;
            }
            return false;
        }
        return card!=Isolationism || player.getNumCities()>=2;
    }

    void FirstContact(CvPlayer& minor,int team)
    {
        if(!undiscovered(minor,team)) return;
        for(int i=0;i<MAX_MAJOR_CIVS;++i) {
            const PlayerTypes id=(PlayerTypes)i;
            const CvPlayer& major=GET_PLAYER(id);
            if(major.isAlive() && major.getTeam()==team && held(id,FirstEnvoy))
                minor.GetMinorCivAI()->ChangeFriendshipWithMajor(id,30);
        }
    }

    static CvCity* surveillance(CvPlayerEspionage& spies,uint index)
    {
        if(spies.m_aSpyList[index].m_bIsDiplomat || !spies.HasEstablishedSurveillance(index)) return NULL;
        return spies.GetCityWithSpy(index);
    }

    int AdwaStrength(int owner)
    {
        if(!held(owner,Adwa)) return 0;
        return GC.getTraitInfo((TraitTypes)type("TRAIT_BONUS_AGAINST_TECH"))->GetCombatBonusVsLargerCiv();
    }

    void PreviewAdwa(const CvUnit& unit,const CvUnit* opponent,bool attacking,bool ranged,ChmCombat::Rows& rows)
    {
        if(!opponent || (attacking && ranged)) return;
        const int strength=AdwaStrength(unit.getOwner());
        if(!strength || !opponent->IsLargerCivThan(&unit)) return;
        // Ranged and air strikes can use the defender's ranged strength instead
        // of normal defense. Ships use normal defense, as do Impi against arrows.
        if(ranged && unit.getDomainType()!=DOMAIN_SEA &&
           (unit.isRangedSupportFire() ? opponent->getDomainType()==DOMAIN_AIR : unit.GetBaseRangedCombatStrength()>0)) return;
        ChmCombat::bonus(&rows,Adwa,strength);
    }

    int Combat(const CvUnit& unit,const CvUnit* opponent,const CvCity* city, ChmCombat::Rows* rows)
    {
        if(!opponent && !city) return 0;
        const PlayerTypes owner=unit.getOwner();
        const PlayerTypes enemy=city ? city->getOwner() : opponent->getOwner();
        if(enemy==NO_PLAYER || enemy>=MAX_MAJOR_CIVS || owner==enemy) return 0;
        const CvPlayer& player=GET_PLAYER(owner);
        if(held(owner,SpyCombat)) {
            CvPlayerEspionage& spies=*player.GetEspionage();
            for(uint i=0;i<spies.m_aSpyList.size();++i) {
                CvCity* target=surveillance(spies,i);
                if(target && target->getOwner()==enemy) return ChmCombat::bonus(rows,SpyCombat,15);
            }
        }
        return 0;
    }

    void Turn(CvPlayer& player)
    {
        ChmEffects::Owned* card=held(player.GetID(),Siphon);
        const int now=GC.getGame().getElapsedGameTurns();
        if(!card || card->lastTurn==now) return;
        card->lastTurn=now;
        CvPlayerEspionage& spies=*player.GetEspionage();
        for(uint i=0;i<spies.m_aSpyList.size();++i) {
            CvCity* target=surveillance(spies,i);
            if(!target || target->getTeam()==player.getTeam()) continue;
            CvTreasury& treasury=*GET_PLAYER(target->getOwner()).GetTreasury();
            const int amount=std::min(1000,std::min(treasury.GetGoldTimes100(),
                                                    target->getYieldRateTimes100(YIELD_GOLD,false)/20));
            if(amount<=0) continue;
            treasury.ChangeGoldTimes100(-amount);
            player.GetTreasury()->ChangeGoldTimes100(amount);
        }
    }

    static const int listeningRange=5;
    int SpyRange(const CvPlayer& player,bool diplomat)
    {
        return !diplomat && held(player.GetID(),ListeningPost) ? listeningRange : GC.getESPIONAGE_SURVEILLANCE_SIGHT_RANGE();
    }

    int SpyRange(const CvPlayer& player,CvCity* city)
    {
        CvPlayerEspionage& spies=*player.GetEspionage();
        const int index=spies.GetSpyIndexInCity(city);
        return SpyRange(player,index<0 || spies.m_aSpyList[index].m_bIsDiplomat);
    }

    // Replace each active spy's contribution in place. Ordinary spy movement,
    // capture and the engine's sight rebuild all use SpyRange from then on.
    static void refreshSight(CvPlayer& player,bool adding)
    {
        const int base=GC.getESPIONAGE_SURVEILLANCE_SIGHT_RANGE();
        CvPlayerEspionage& spies=*player.GetEspionage();
        for(uint i=0;i<spies.m_aSpyList.size();++i) {
            CvCity* city=surveillance(spies,i);
            if(!city) continue;
            city->plot()->changeAdjacentSight(player.getTeam(),adding ? listeningRange : base,true,NO_INVISIBLE,NO_DIRECTION,false);
            city->plot()->changeAdjacentSight(player.getTeam(),adding ? base : listeningRange,false,NO_INVISIBLE,NO_DIRECTION,false);
        }
    }

    int Happiness(const CvPlayer& player)
    {
        if(!held(player.GetID(),Regional)) return 0;
        // BNW retains the original Theatre class for the Zoo.
        const char* classes[]={"BUILDINGCLASS_COLOSSEUM","BUILDINGCLASS_THEATRE","BUILDINGCLASS_STADIUM"};
        int total=0,it;
        for(const CvCity* city=player.firstCity(&it);city;city=player.nextCity(&it)) {
            int seen=0,other;
            for(const CvCity* source=player.firstCity(&other);source && seen!=7;source=player.nextCity(&other)) {
                if(city==source || ChmSilverGold::distance(*city->plot(),*source->plot())>6) continue;
                for(int k=0;k<3;++k) {
                    if(!(seen & (1<<k)) && ChmSilverGold::hasBuilding(*source,classes[k])) {
                        seen|=1<<k;
                        ++total;
                    }
                }
            }
        }
        return total;
    }

    static bool allied(PlayerTypes owner,MinorCivTraitTypes trait)
    {
        if(!held(owner,Suzerain)) return false;
        for(int i=MAX_MAJOR_CIVS;i<MAX_CIV_PLAYERS;++i) {
            const CvPlayer& minor=GET_PLAYER((PlayerTypes)i);
            if(!minor.isAlive()) continue;
            const CvMinorCivAI& ai=*minor.GetMinorCivAI();
            if(ai.GetAlly()==owner && ai.GetTrait()==trait) return true;
        }
        return false;
    }

    int CityModifier(const CvCity& city,int yield)
    {
        if(yield==YIELD_FOOD && allied(city.getOwner(),MINOR_CIV_TRAIT_MARITIME)) return 5;
        if(yield==YIELD_GOLD && allied(city.getOwner(),MINOR_CIV_TRAIT_MERCANTILE)) return 5;
        return 0;
    }

    int ProductionModifier(const CvCity& city,int unit)
    {
        if(!allied(city.getOwner(),MINOR_CIV_TRAIT_MILITARISTIC)) return 0;
        // BNW also marks Work Boats and Caravans for military production.
        const CvUnitEntry& info=*GC.getUnitInfo((UnitTypes)unit);
        return info.GetCombat() || info.GetRangedCombat() || info.GetNukeDamageLevel()!=-1 ? 10 : 0;
    }

    int EmpireBonus(const CvPlayer& player,int yield,int base)
    {
        if(yield==YIELD_CULTURE && allied(player.GetID(),MINOR_CIV_TRAIT_CULTURED)) return base/20;
        if(yield==YIELD_FAITH && allied(player.GetID(),MINOR_CIV_TRAIT_RELIGIOUS)) return base/10;
        return 0;
    }

    int DomesticTrade100(const TradeConnection& route,bool origin,int yield)
    {
        if(origin || route.m_eOriginOwner!=route.m_eDestOwner || (yield!=YIELD_FOOD && yield!=YIELD_PRODUCTION)) return 0;
        return held(route.m_eOriginOwner,Isolationism) ? 300 : 0;
    }

    bool Closed(const CvPlayer& player)
    {
        const ChmEffects::Owned* card=held(player.GetID(),Isolationism);
        return card && GC.getGame().getElapsedGameTurns()<card->aux;
    }

    static void refresh(CvPlayer& player,int card,bool adding)
    {
        if(card==Regional) player.DoUpdateHappiness();
        if(card==ListeningPost) refreshSight(player,adding);
        if(card==Isolationism) player.GetTrade()->UpdateTradeConnectionValues();
    }

    void Pick(CvPlayer& player,ChmEffects::Owned& item)
    {
        if(item.card==Isolationism) item.aux=GC.getGame().getElapsedGameTurns()+ChmEffects::SpeedAmount(20);
        if(item.card==Siphon) item.lastTurn=GC.getGame().getElapsedGameTurns();
        refresh(player,item.card,true);
    }

    void AfterRevoke(CvPlayer& player,int card)
    {
        refresh(player,card,false);
    }
}
